"""Backup and restore rehearsal on a sample organization (13.0.4).

    python tools/restore_drill.py

Builds a throwaway sample in a temporary folder: an encrypted vault with audit records, a policy
store with two activated versions and a scan queue with jobs in every state, including one that
had started a PR comment when the "backup" was taken. Then it

1. takes a backup into a separate folder (SQLite files through SQLite's own backup API, so the
   copy is consistent even while the vault is open) with a manifest of file digests, key version,
   key check, audit count and active policy version;
2. verifies the backup on its own: digests, the key opens it, the audit count and the policy
   version match, the policy version record is intact;
3. shows that a wrong key and a changed backup file are refused;
4. restores into a third folder and drains the queue with a counting fake "external write".
   A job that was in the middle of an external write must not write again by itself; it waits
   for a person to check (ops_queue reconcile).

Nothing outside the temporary folders is touched and nothing is sent. The result goes to
lab-local/restore-drill.json. Needs the cryptography package (python tools/project.py security).
"""
__import__("sys").path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parents[1]))  # i18n is in the project root
from i18n import tr
import hashlib
import json
import secrets
import shutil
import sqlite3
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import policy  # noqa: E402
from ops_queue import Busy, Queue  # noqa: E402
from secure_store import Vault, WrongKey  # noqa: E402

OUT = ROOT / "lab-local" / "restore-drill.json"
CUSTOMER, ORG = "drill", "alpha"
DOCUMENT = ROOT / "examples" / "policies" / "organization.json"


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def sample(home, master):
    folder = home / CUSTOMER / ORG
    folder.mkdir(parents=True)
    vault = Vault(home, CUSTOMER, ORG, master)
    with vault.db:
        for i in range(5):
            vault.log("ops", "scan", "ok", f"report-{i}")
        vault.write("report", "report-4", {"result": "PASSED"})
    vault.db.close()
    store = policy.PolicyStore(home / "policy-store", approvers={"mimar", "cto"})
    document = json.loads(DOCUMENT.read_text(encoding="utf-8"))
    for _ in range(2):
        number = store.create_draft(document, "dev")["version"]
        store.approve(number, "mimar")
        store.activate(number, "cto")
    queue = Queue(home / "queue.sqlite")
    done = queue.enqueue(ORG, "pilot", "a" * 40, 2)
    queue.complete(queue.claim(ORG, "w1")["id"], "w1")
    writing = queue.enqueue(ORG, "pilot", "b" * 40, 2)
    queue.claim(ORG, "w1")
    queue.begin_external(writing, "w1")          # backup taken while the PR comment was being sent
    other = Queue(home / "queue.sqlite")
    waiting = other.enqueue(ORG, "pilot", "c" * 40, 2)
    other.close()
    queue.close()
    return dict(done=done, writing=writing, waiting=waiting)


def backup(home, dest):
    """Consistent copy of the sample into ``dest`` with a manifest."""
    dest.mkdir(parents=True)
    files = {}
    for src in sorted(home.rglob("*")):
        if not src.is_file() or src.name.endswith(("-wal", "-shm", ".lock")):
            continue
        rel = src.relative_to(home)
        target = dest / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        if src.suffix == ".sqlite":
            source, copy = sqlite3.connect(src), sqlite3.connect(target)
            with copy:
                source.backup(copy)
            source.close()
            copy.close()
        else:
            shutil.copy2(src, target)
        files[rel.as_posix()] = sha(target)
    db = sqlite3.connect(dest / CUSTOMER / ORG / "vault.sqlite")
    meta = dict(db.execute("SELECT name, value FROM meta"))
    audits = db.execute("SELECT COUNT(*) FROM data WHERE kind='audit'").fetchone()[0]
    db.close()
    head = json.loads((dest / "policy-store" / "HEAD.json").read_text(encoding="utf-8"))
    manifest = dict(version=1, at=int(time.time()), customer=CUSTOMER, org=ORG, files=files,
                    keyVersion=int(meta["keyVersion"]), keyCheck=meta["keyCheck"], audits=audits,
                    policy=dict(active=head["active"], digest=head["digest"]))
    (dest / "backup-manifest.json").write_text(json.dumps(manifest, indent=1), encoding="utf-8")
    return manifest


def verify(dest, master):
    """Check a backup without the original. Returns the list of problems (empty = usable)."""
    manifest = json.loads((dest / "backup-manifest.json").read_text(encoding="utf-8"))
    problems = []
    for rel, digest in manifest["files"].items():
        path = dest / rel
        if not path.is_file():
            problems.append(tr('eksik dosya: {0}', rel))
        elif sha(path) != digest:
            problems.append(tr('özet tutmuyor: {0}', rel))
    if problems:
        return problems
    try:
        vault = Vault(dest, manifest["customer"], manifest["org"], master)
    except WrongKey:
        return [tr('anahtar bu yedeği açmıyor')]
    try:
        if vault.version != manifest["keyVersion"]:
            problems.append(tr('anahtar sürümü {0}, beklenen {1}', vault.version, manifest['keyVersion']))
        events = list(vault.events())
        if len(events) != manifest["audits"]:
            problems.append(tr('denetim kaydı {0}, beklenen {1}', len(events), manifest['audits']))
    finally:
        vault.db.close()
    store = policy.PolicyStore(dest / "policy-store")
    head = store.head()
    if (head["active"], head["digest"]) != (manifest["policy"]["active"], manifest["policy"]["digest"]):
        problems.append(tr('yürürlükteki politika sürümü yedekle eşleşmiyor'))
    try:
        store.record(head["active"])
    except policy.PolicyError as error:
        problems.append(str(error))
    return problems


def restore(dest, target, master):
    """Copy the backup into place, verify the copy, then hold every job that was in flight."""
    shutil.copytree(dest, target)
    problems = verify(target, master)
    if problems:
        raise ValueError(tr('Geri yüklenen kopya doğrulanamadı: ') + "; ".join(problems))
    queue = Queue(target / "queue.sqlite")
    try:
        return queue.mark_restored()
    finally:
        queue.close()


def drain(target, jobs):
    """A worker that would comment on PRs. Counts external writes; must stop at the unchecked job."""
    writes, notes = [], []
    queue = Queue(target / "queue.sqlite")
    try:
        while True:
            try:
                job = queue.claim(ORG, "restored-worker")
            except Busy as error:
                notes.append(str(error))
                break
            if job is None:
                break
            queue.begin_external(job["id"], "restored-worker")
            writes.append(job["id"])
            queue.end_external(job["id"], "restored-worker")
            queue.complete(job["id"], "restored-worker")
        states = {name: queue.get(job)["state"] for name, job in jobs.items()}
    finally:
        queue.close()
    return writes, notes, states


def run():
    checks = []

    def check(name, ok, detail=""):
        checks.append(dict(name=name, passed=bool(ok), detail=detail))
        print(f"  {'✓' if ok else '✗'} {name}" + (f" · {detail}" if detail else ""))

    master = secrets.token_hex(32)
    with tempfile.TemporaryDirectory(prefix="archguard-drill-") as tmp:
        base = Path(tmp).resolve()
        home, dest, target = base / "live", base / "backup", base / "restored"
        jobs = sample(home, master)
        manifest = backup(home, dest)
        check(tr('yedek ayrı klasöre alındı'), len(manifest["files"]) >= 5, tr('{0} dosya', len(manifest['files'])))
        problems = verify(dest, master)
        check(tr('yedek tek başına doğrulandı'), not problems, "; ".join(problems) or
              tr('anahtar sürümü {0}, {1} denetim kaydı, politika sürümü {2}', manifest['keyVersion'], manifest['audits'], manifest['policy']['active']))
        wrong = verify(dest, secrets.token_hex(32))
        check(tr('yanlış anahtar reddedildi'), wrong == [tr("anahtar bu yedeği açmıyor")], "; ".join(wrong))
        spoiled = base / "spoiled"
        shutil.copytree(dest, spoiled)
        head = spoiled / "policy-store" / "HEAD.json"
        head.write_text(head.read_text(encoding="utf-8").replace('"active": 2', '"active": 1'), encoding="utf-8")
        bad = verify(spoiled, master)
        check(tr('değiştirilmiş yedek dosyası fark edildi'), any(p.startswith(tr("özet tutmuyor: {0}").split("{0}")[0]) for p in bad), "; ".join(bad))
        changed = restore(dest, target, master)
        check(tr('geri yüklenen kopya doğrulandı, yarım işler işaretlendi'), jobs["writing"] in changed,
              tr('{0} iş kontrol bekliyor', len(changed)))
        writes, notes, states = drain(target, jobs)
        check(tr('yarım kalan PR yorumu kendiliğinden tekrar yazılmadı'),
              jobs["writing"] not in writes and states["writing"] == "needs-reconcile",
              tr("durum {0}", states['writing']))
        check(tr('kontrol beklenirken aynı kuruluşun sıradaki işi bekledi'),
              states["waiting"] == "queued" and not writes, notes[0] if notes else "")
        check(tr('tamamlanmış iş yeniden çalışmadı'), states["done"] == "done")
        queue = Queue(target / "queue.sqlite")
        queue.reconcile(jobs["writing"], found=True, by="tatbikat")
        queue.close()
        writes, notes, states = drain(target, jobs)
        check(tr('kontrolden sonra yalnızca sıradaki iş bir kez çalıştı'),
              writes == [jobs["waiting"]] and states["writing"] == "done" and states["waiting"] == "done",
              tr('{0} dış yazma', len(writes)))
    report = dict(version=1, at=int(time.time()), checks=checks,
                  passed=all(c["passed"] for c in checks),
                  note=tr('Örnek kuruluşla geçici klasörde yapılan prova; gerçek kasa ve politika deposu kullanılmadı.'))
    OUT.parent.mkdir(exist_ok=True)
    OUT.write_text(json.dumps(report, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(tr('Sonuç · {0}/{1} kontrol · {2}', sum(c['passed'] for c in checks), len(checks), OUT))
    return report


if __name__ == "__main__":
    try:
        sys.exit(0 if run()["passed"] else 1)
    except ImportError as error:
        print(tr("Bu prova cryptography paketi ister ({0}). Kurulum: python tools/project.py security", error),
              file=sys.stderr)
        sys.exit(2)
