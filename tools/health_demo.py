"""Generate a local dashboard from disposable Git histories and a simulated quota."""
import contextlib
import hashlib
import json
import os
from pathlib import Path
import secrets
import shutil
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from health_view import render
from secure_store import Vault
from tools.workspace_demo import prepare, EXAMPLES


def demo(home):
    folder = home / "sample" / "lab"
    folder.mkdir(parents=True)
    manifest = prepare(folder)
    token = secrets.token_hex(32)
    actor = hashlib.sha256(bytes.fromhex(token)).hexdigest()
    (folder / "access.json").write_text(json.dumps({actor: "operator"}), encoding="utf-8")
    (folder / "automation-state.json").write_text('{"requests":72}', encoding="utf-8")
    (folder / "automation.json").write_text('{"requestLimit":100}', encoding="utf-8")
    for name in ("architecture.json", "services.json"):
        shutil.copyfile(EXAMPLES / name, folder / name)
    vault = Vault(home, "sample", "lab", secrets.token_hex(32))
    with contextlib.closing(vault.db):
        original = manifest.read_bytes()
        clean = json.loads(original)
        clean["repositories"][0]["head"] = "published"
        for payload in (original, original, b"{}", json.dumps(clean).encode(), original, original):
            manifest.write_bytes(payload)
            try:
                vault.execute(token, "scan")
            except ValueError:
                if payload != b"{}":
                    raise
        data = vault.execute(token, "health")
        if (data["scans"], data["errors"], data["quota"]["state"]) != (6, 1, "near"):
            raise RuntimeError("Unexpected demo results")
        return dict(data, demo=True)


if __name__ == "__main__":
    for name in ("ARCHGUARD_VAULT_KEY", "ARCHGUARD_ACCESS_TOKEN"):
        os.environ.pop(name, None)
    with tempfile.TemporaryDirectory() as tmp:
        data = demo(Path(tmp))
    out = ROOT / "lab-local"
    out.mkdir(exist_ok=True)
    (out / "health.json").write_text(json.dumps(data, indent=2), encoding="utf8")
    (out / "health.html").write_text(render(data, demo=True), encoding="utf8")
    print(out / "health.html")
