"""Run the secure CLI in disposable workspaces with ephemeral credentials."""
from contextlib import redirect_stdout, redirect_stderr
from hashlib import sha256
import io
import json
import os
from pathlib import Path
import secrets
import shutil
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import secure_store as ss
from tools.workspace_demo import prepare, EXAMPLES


def demo(home):
    ss.HOME = home
    master = secrets.token_hex(32)
    tokens = {role: secrets.token_hex(32) for role in ss.ROLES}

    def call(org, role, action, *args, expected=0):
        os.environ["ARCHGUARD_VAULT_KEY"] = master
        os.environ["ARCHGUARD_ACCESS_TOKEN"] = tokens[role]
        out = io.StringIO()
        with redirect_stdout(out), redirect_stderr(io.StringIO()):
            code = ss.main(["demo", org, action, *args])
        if code != expected:
            raise RuntimeError(f"{org} / {role} / {action} failed ({code})")
        return json.loads(out.getvalue()) if code != 2 else None

    for org in ("alpha", "beta"):
        folder = home / "demo" / org
        folder.mkdir(parents=True)
        prepare(folder)
        for name in ("architecture.json", "services.json"):
            shutil.copyfile(EXAMPLES / name, folder / name)
        grants = {sha256(bytes.fromhex(t)).hexdigest(): r for r, t in tokens.items()}
        (folder / "access.json").write_text(json.dumps(grants))

    cold = call("alpha", "operator", "scan", expected=1)
    warm = call("alpha", "operator", "scan", expected=1)
    other = call("beta", "operator", "scan", expected=1)
    item = cold["report"]
    call("alpha", "reviewer", "summary", item)
    call("beta", "reviewer", "summary", item, expected=2)
    call("alpha", "reviewer", "delete", item, expected=2)
    call("alpha", "admin", "delete", item)
    call("alpha", "reviewer", "summary", item, expected=2)
    call("alpha", "reviewer", "summary", warm["report"])
    events = call("alpha", "auditor", "audit")
    hits = [scan["cache"]["hits"] for scan in (cold, warm, other)]
    if hits[0] or hits[2] or not hits[1] or [e["status"] for e in events] != [
            "ok", "ok", "ok", "denied", "ok", "failed", "ok"]:
        raise RuntimeError("Unexpected cache or audit results")
    return dict(mode="local-fixture", repositories=cold["repositories"], findings=cold["findings"],
                cacheHits=dict(alphaFirst=hits[0], alphaRepeat=hits[1], betaFirst=hits[2]),
                crossOrgRead="blocked", reviewerDelete="denied", deletedReport="unavailable",
                secondReport="available", alphaAudit=[e["status"] for e in events])


if __name__ == "__main__":
    for name in ("ARCHGUARD_VAULT_KEY", "ARCHGUARD_ACCESS_TOKEN"):
        os.environ.pop(name, None)
    with tempfile.TemporaryDirectory() as tmp:
        evidence = demo(Path(tmp))
    path = ROOT / "lab-local/security.json"
    path.parent.mkdir(exist_ok=True)
    path.write_text(json.dumps(evidence, indent=2), encoding="utf8")
    print(path)
