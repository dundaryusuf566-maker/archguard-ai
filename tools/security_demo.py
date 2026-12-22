"""Run the secure CLI in disposable workspaces with ephemeral credentials."""
__import__("sys").path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parents[1]))  # i18n is in the project root
from i18n import tr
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
        (folder / "access.json").write_text(json.dumps(grants), encoding="utf-8")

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


def sessions(home):
    """12.1.1: the same two organizations, opened by signed sessions instead of the shared-token file."""
    import identity
    ss.HOME = identity.HOME = home
    master, seed = secrets.token_hex(32), secrets.token_hex(32)
    issuer = identity.Issuer(seed)
    users = {"ayse": "operator", "bora": "reviewer", "can": "auditor"}
    legacy = secrets.token_hex(32)

    def admin(*argv):
        os.environ["ARCHGUARD_ISSUER_KEY"] = seed
        out = io.StringIO()
        with redirect_stdout(out), redirect_stderr(io.StringIO()):
            code = identity.main(list(argv))
        if code != 0:
            raise RuntimeError(f"identity {' '.join(argv)} failed ({code})")
        return out.getvalue().strip()

    def call(org, session, action, *args, expected=0):
        os.environ["ARCHGUARD_VAULT_KEY"] = master
        os.environ["ARCHGUARD_SESSION" if session else "ARCHGUARD_ACCESS_TOKEN"] = session or legacy
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = ss.main(["demo", org, action, *args])
        if code != expected:
            raise RuntimeError(f"{org} / {action} failed ({code}): {err.getvalue().strip()}")
        return json.loads(out.getvalue()) if code != 2 else err.getvalue().strip()

    tokens = {}
    for org in ("alpha", "beta"):
        folder = home / "demo" / org
        folder.mkdir(parents=True)
        prepare(folder)
        for name in ("architecture.json", "services.json"):
            shutil.copyfile(EXAMPLES / name, folder / name)
        (folder / "access.json").write_text(json.dumps({sha256(bytes.fromhex(legacy)).hexdigest(): "admin"}), encoding="utf-8")
        admin("init", "demo", org)
        for user, role in users.items():
            admin("user", "add", "demo", org, user, "--role", role)
        os.environ["ARCHGUARD_VAULT_KEY"] = master
        os.environ["ARCHGUARD_ISSUER_KEY"] = seed
        with redirect_stdout(io.StringIO()):
            ss.main(["demo", org, "enroll"])
        tokens[org] = {user: admin("session", "issue", "demo", org, user) for user in users}
    scan = call("alpha", tokens["alpha"]["ayse"], "scan", expected=1)
    call("alpha", tokens["alpha"]["bora"], "summary", scan["report"])
    wrong_site = call("beta", tokens["alpha"]["bora"], "summary", scan["report"], expected=2)
    other_org = call("beta", tokens["beta"]["bora"], "summary", scan["report"], expected=2)
    legacy_after = call("alpha", None, "audit", expected=2)
    admin("user", "revoke", "demo", "alpha", "bora")
    revoked = call("alpha", tokens["alpha"]["bora"], "summary", scan["report"], expected=2)
    events = call("alpha", tokens["alpha"]["can"], "audit")
    wrong = (tr("Oturum başka bir kuruluşa ait; istenen kuruluş için yetki yok"), tr("Kullanıcı dizini başka bir kuruluşa ait"))
    for message, needles in ((wrong_site, wrong), (legacy_after, (tr("Bu kasa yalnızca imzalı oturum kabul ediyor"),)),
                             (revoked, (tr("Kullanıcının erişimi kaldırıldı"),))):
        if not any(needle in message for needle in needles):
            raise RuntimeError(f"Unexpected refusal: {message}")
    actors = sorted({e["actor"] for e in events if e.get("auth") == "session"})
    reasons = [e.get("reason") for e in events if e["status"] == "denied"]
    if actors != ["ayse", "bora"] or reasons != ["session-required", "revoked-user"]:
        raise RuntimeError(f"Unexpected audit: {actors} {reasons}")
    # 12.1.3: change the vault key through a verified copy, then retire the old one
    new_master = secrets.token_hex(32)
    os.environ.update(ARCHGUARD_VAULT_KEY=master, ARCHGUARD_NEW_VAULT_KEY=new_master)
    with redirect_stdout(io.StringIO()) as out, redirect_stderr(io.StringIO()):
        if ss.main(["demo", "alpha", "rekey"]) != 0:
            raise RuntimeError("rekey failed")
    rotation = json.loads(out.getvalue())
    old_key = call("alpha", tokens["alpha"]["can"], "audit", expected=2)
    master = new_master
    after = call("alpha", tokens["alpha"]["ayse"], "summary", scan["report"])
    os.environ["ARCHGUARD_VAULT_KEY"] = master
    with redirect_stdout(io.StringIO()) as out, redirect_stderr(io.StringIO()):
        ss.main(["demo", "alpha", "retire-key"])
    retired = json.loads(out.getvalue())["removed"]
    if tr("Bu anahtar iptal edildi (sürüm {0}); kasa şimdi anahtar sürümü {1} ile açılıyor").split("{0}")[0] not in old_key or after["report"] != scan["report"] or len(retired) != 1:
        raise RuntimeError(f"Unexpected key change: {old_key} {retired}")
    return dict(mode="signed-sessions", users=users, wrongSiteRead="refused (wrong-organization)",
                keyRotation=dict(fromVersion=rotation["from"], toVersion=rotation["to"], rows=rotation["rows"],
                                 oldKey="refused (retired)", reportAfter="readable", retiredCopies=len(retired)),
                otherOrgReport="unavailable", legacyTokenAfterEnroll="refused", revokedUserNextRequest="refused",
                auditActors=actors, auditDenials=reasons)


if __name__ == "__main__":
    for name in ("ARCHGUARD_VAULT_KEY", "ARCHGUARD_ACCESS_TOKEN", "ARCHGUARD_SESSION", "ARCHGUARD_ISSUER_KEY",
                 "ARCHGUARD_NEW_VAULT_KEY"):
        os.environ.pop(name, None)
    with tempfile.TemporaryDirectory() as tmp:
        evidence = demo(Path(tmp))
    with tempfile.TemporaryDirectory() as tmp:
        evidence["sessions"] = sessions(Path(tmp))
    path = ROOT / "lab-local/security.json"
    path.parent.mkdir(exist_ok=True)
    path.write_text(json.dumps(evidence, indent=2), encoding="utf8")
    print(path)
