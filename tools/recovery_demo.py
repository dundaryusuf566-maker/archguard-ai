"""Exercise crash recovery and cache replacement only in a disposable local fixture."""
from contextlib import closing
import hashlib
import json
import os
from pathlib import Path
import secrets
import shutil
import subprocess
import sys
import tempfile
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import health_view
import reliability
import secure_store
from tools.workspace_demo import prepare, EXAMPLES


def interrupt(home, master, token):
    vault = secure_store.Vault(home, "demo", "lab", master)

    def partial(action, item, metrics):
        vault.write("report", item, {"incomplete": True})
        os._exit(41)  # Disposable subprocess only. Skip SQLite cleanup on purpose.

    with patch.object(vault, "dispatch", side_effect=partial):
        vault.execute(token, "scan")


def demo(home):
    folder = home / "demo" / "lab"
    folder.mkdir(parents=True)
    prepare(folder)
    token, master = secrets.token_hex(32), secrets.token_hex(32)
    actor = hashlib.sha256(bytes.fromhex(token)).hexdigest()
    (folder / "access.json").write_text(json.dumps({actor: "operator"}), encoding="utf-8")
    for name in ("architecture.json", "services.json"):
        shutil.copyfile(EXAMPLES / name, folder / name)
    now = int(secure_store.time.time())

    def connect():
        return secure_store.Vault(home, "demo", "lab", master, lambda: now)

    vault = connect()
    with closing(vault.db):
        start = vault.execute(token, "scan")
        with vault.db:
            changed = vault.db.execute("""UPDATE data SET payload=zeroblob(32) WHERE rowid=(
                    SELECT rowid FROM data WHERE kind='cache' LIMIT 1)""").rowcount
        if changed != 1:
            raise RuntimeError("Missing sample cache")

    code = subprocess.run([sys.executable, __file__, "--fixture-child"], input=json.dumps(
        [str(home), master, token]).encode(), timeout=30).returncode
    if code != 41:
        raise RuntimeError("Unexpected child exit")
    vault = connect()
    with closing(vault.db):
        pending = vault.read("recovery", "scan")["pending"]
        if vault.read("report", pending) is not None:
            raise RuntimeError("Partial report persisted")
        now += 1
        real = secure_store.analyze
        calls = 0

        def flaky(*args, **kwargs):
            nonlocal calls
            calls += 1
            if calls == 1:
                raise TimeoutError()
            return real(*args, **kwargs)

        with patch.object(secure_store, "analyze", side_effect=flaky):
            recovered = vault.execute(token, "scan")
        row = vault.execute(token, "health")["rows"][-1]
        if (not row["restarted"] or row["retries"] != 1 or row["repairs"] != 1
                or recovered["findings"] != start["findings"]):
            raise RuntimeError("Recovery mismatch")
        with patch.object(secure_store, "analyze", side_effect=TimeoutError()) as failing:
            for _ in range(3):
                now += 1
                try:
                    vault.execute(token, "scan")
                except TimeoutError:
                    pass
            try:
                vault.execute(token, "scan")
            except reliability.Paused as pause:
                wait = pause.seconds
            else:
                raise RuntimeError("Circuit did not open")
            if failing.call_count != 9 or wait != 60:
                raise RuntimeError("Retry limit mismatch")
        now += wait
        probe = vault.execute(token, "scan")
        health = vault.execute(token, "health")
        if (not health["rows"][-1]["probe"] or health["recovery"]["circuit"] != "closed"
                or probe["cache"]["misses"] or probe["findings"] != start["findings"]):
            raise RuntimeError("Probe mismatch")
        return dict(demo=True, simulatedClock=True, partialReportVisible=False, retryAfter=wait,
                    probeCacheHits=probe["cache"]["hits"], health=health)


if __name__ == "__main__":
    for key in ("ARCHGUARD_VAULT_KEY", "ARCHGUARD_ACCESS_TOKEN"):
        os.environ.pop(key, None)
    if sys.argv[1:] == ["--fixture-child"]:
        root, master, token = json.load(sys.stdin)
        interrupt(Path(root), master, token)
        raise SystemExit(2)
    with tempfile.TemporaryDirectory() as tmp:
        evidence = demo(Path(tmp))
    out = ROOT / "lab-local"
    out.mkdir(exist_ok=True)
    (out / "recovery.json").write_text(json.dumps(evidence, indent=2), encoding="utf8")
    html = health_view.render(evidence["health"], demo=True).replace(
        "ÖRNEK KOTA VE KONTROLLÜ HATA", "KONTROLLÜ KESİNTİ VE ÖRNEK SAAT")  # i18n: data (HTML panel, Tur 5)
    (out / "recovery.html").write_text(html, encoding="utf8")
    print(out / "recovery.html")
