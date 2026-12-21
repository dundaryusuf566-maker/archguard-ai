"""Local trusted-host adapter for isolated workspace runs."""
from i18n import tr
import argparse
import contextlib
import hashlib
import hmac
import json
import os
from pathlib import Path
import re
import secrets
import sqlite3
import sys
import time

import archguard
import identity
import observability
import reliability
from ownership import load_catalog
from workspace_analysis import analyze

ROOT = Path(__file__).resolve().parent
HOME = ROOT / "lab-local/private"
DAY = 86400
TTL = {"cache": DAY, "report": 30 * DAY, "audit": 90 * DAY, "recovery": DAY}
# Derived from the role ↔ task matrix in identity.py (12.1.2).
ROLES = identity.vault_roles()


def encode(value):
    return json.dumps(value, separators=(",", ":"), allow_nan=False).encode()


def secret(value):
    if not isinstance(value, str) or not re.fullmatch("[0-9a-f]{64}", value):
        raise PermissionError()
    return bytes.fromhex(value)


class WrongKey(PermissionError):
    """The key does not open this vault; the message says which key version the vault expects."""


class RekeyRefused(ValueError):
    pass


DB = "vault.sqlite"
ROTATING = "vault.rotating.sqlite"
MARKER = "vault.rotation.json"
RETIRED = "vault-key{}.retired.sqlite"


def recover(folder):
    """Finish or discard a key change that stopped half way. Only renames and removes files, needs no key.

    The new copy is renamed into place only after it was fully written and verified, and the
    marker is written between those two points, so every interruption leaves one complete vault.
    """
    db, rotating, marker = folder / DB, folder / ROTATING, folder / MARKER
    notes = []
    if marker.is_file():
        state = json.loads(marker.read_bytes())
        if not db.exists() and rotating.is_file():
            os.replace(rotating, db)  # stopped between the two renames: the verified copy goes live
            notes.append(tr('anahtar değişimi tamamlandı (sürüm {0})', state['to']))
        elif rotating.is_file():
            rotating.unlink()  # stopped before the old file was moved: the old key stays in force
            notes.append(tr('yarım kalan anahtar değişimi geri alındı (sürüm {0} geçerli)', state['from']))
        marker.unlink()
    elif rotating.is_file():
        rotating.unlink()  # stopped before verification finished
        notes.append(tr('doğrulanmamış anahtar değişimi kopyası silindi'))
    return notes


class Vault:
    def __init__(self, home, customer, org, master, clock=time.time, db_name=DB):
        sys.path.insert(0, str(ROOT / ".ci-bin/security"))
        try:
            from cryptography.hazmat.primitives.ciphers.aead import AESGCM
        finally:
            sys.path.pop(0)
        for part in (customer, org):
            if not re.fullmatch("[a-z][a-z0-9-]{0,47}", part):
                raise PermissionError()
        self.customer, self.org = customer, org
        self.folder = home.resolve() / customer / org
        if self.folder.resolve(strict=True) != self.folder:
            raise PermissionError()
        self.recovered = recover(self.folder) if db_name == DB else []
        self.clock = clock
        self.scope = hashlib.sha256(encode([customer, org])).hexdigest()
        self.key = hmac.digest(secret(master), b"archguard-v1/" + self.scope.encode(), "sha256")
        self.cipher = AESGCM(hmac.digest(self.key, b"storage", "sha256"))
        db = self.folder / db_name
        if db.resolve() != db:
            raise PermissionError()
        self.db = sqlite3.connect(db, timeout=15)
        try:
            self.db.execute("PRAGMA secure_delete=ON")
            self.db.execute("""CREATE TABLE IF NOT EXISTS data(
                kind TEXT, id TEXT, expires INTEGER NOT NULL, payload BLOB NOT NULL,
                PRIMARY KEY(kind,id))""")
            columns = [row[1] for row in self.db.execute("PRAGMA table_info(data)")]
            if "fmt" not in columns:
                # Rows written before 12.1.3 bind their item name into the authentication data (fmt 1).
                self.db.execute("ALTER TABLE data ADD COLUMN fmt INTEGER NOT NULL DEFAULT 1")
            self.db.execute("CREATE TABLE IF NOT EXISTS meta(name TEXT PRIMARY KEY, value TEXT NOT NULL)")
            with self.db:
                self.db.execute("BEGIN IMMEDIATE")
                meta = dict(self.db.execute("SELECT name, value FROM meta"))
                if meta:
                    self.version = int(meta["keyVersion"])
                    if not hmac.compare_digest(meta["keyCheck"], self.key_check()):
                        raise WrongKey(self.wrong_key_message())
                elif self.read("check", "v1") is None:
                    if self.db.execute("SELECT 1 FROM data LIMIT 1").fetchone():
                        raise WrongKey("Bu anahtar kasayı açmıyor")
                    self.version = 1
                    self.write("check", "v1", True)
                    self.set_meta()
                else:
                    self.version = 1  # a vault from before key versions: its key is version 1
                    self.set_meta()
        except Exception:
            self.db.close()
            raise

    def key_check(self):
        return hmac.digest(self.key, b"key-check", "sha256").hex()[:32]

    def set_meta(self):
        self.db.executemany("INSERT OR REPLACE INTO meta VALUES(?,?)",
                            [("keyVersion", str(self.version)), ("keyCheck", self.key_check())])

    def wrong_key_message(self):
        expected = dict(self.db.execute("SELECT name, value FROM meta"))["keyVersion"]
        for retired in sorted(self.folder.glob("vault-key*.retired.sqlite")):
            try:
                with contextlib.closing(sqlite3.connect(f"file:{retired.as_posix()}?mode=ro", uri=True)) as old:
                    stored = dict(old.execute("SELECT name, value FROM meta"))
            except sqlite3.Error:
                continue
            if stored.get("keyCheck") == self.key_check():
                return (f"Bu anahtar iptal edildi (sürüm {stored['keyVersion']}); kasa şimdi anahtar sürümü "
                        f"{expected} ile açılıyor")
        return f"Bu anahtar kasayı açmıyor; kasa anahtar sürümü {expected} bekliyor"

    def file(self, name):
        path = self.folder / name
        if path.resolve(strict=True) != path:
            raise PermissionError()
        return path

    def tag(self, purpose, value):
        return hmac.digest(self.key, encode([purpose, value]), "sha256").hex()

    def index(self, kind, item):
        return item if kind in ("audit", "check") else self.tag(kind, item)

    def read(self, kind, item):
        index = self.index(kind, item)
        row = self.db.execute("SELECT expires,payload,fmt FROM data WHERE kind=? AND id=?", (kind, index)).fetchone()
        if row is None:
            return None
        expiry, blob, fmt = row
        if fmt == 1:
            plain = self.cipher.decrypt(blob[:12], blob[12:], encode([self.scope, kind, item, expiry]))
        else:
            stored, plain = self.open_row(kind, index, expiry, blob)
            if stored != item:
                raise PermissionError()
            plain = encode(plain)
        if kind == "check" or expiry > self.clock():
            return json.loads(plain)

    def open_row(self, kind, index, expiry, blob):
        """Decrypt a fmt 2 row by its index alone: (item, value). Key rotation needs exactly this."""
        item, value = json.loads(self.cipher.decrypt(blob[:12], blob[12:],
                                                     encode(["v2", self.scope, self.version, kind, index, expiry])))
        return item, value

    def write(self, kind, item, value, expiry=None):
        if expiry is None:
            expiry = 0 if kind == "check" else int(self.clock()) + TTL[kind]
        index = self.index(kind, item)
        nonce = secrets.token_bytes(12)
        blob = nonce + self.cipher.encrypt(nonce, encode([item, value]),
                                           encode(["v2", self.scope, self.version, kind, index, expiry]))
        self.db.execute("INSERT OR REPLACE INTO data(kind,id,expires,payload,fmt) VALUES(?,?,?,?,2)",
                        (kind, index, expiry, blob))

    def log(self, actor, action, status, item, metrics=None, auth=None, reason=None, details=None):
        event = dict(at=int(self.clock()), actor=actor, action=action, status=status, report=item)
        if details:
            event["details"] = details
        if auth:
            event["auth"] = auth
        if reason:
            event["reason"] = reason
        if metrics and "ms" in metrics:
            event["metrics"] = metrics
        self.write("audit", secrets.token_hex(16), event)

    def health(self):
        now = int(self.clock())
        rows = self.db.execute("""SELECT id FROM data WHERE kind='audit' AND expires>?
                                ORDER BY rowid DESC""", (now - observability.WINDOW + TTL["audit"],))
        recent = []
        for key, in rows:
            event = self.read("audit", key)
            if event and "metrics" in event:
                recent.append(event)
                if len(recent) == observability.MAX_SCANS:
                    break
        data = observability.summarize(reversed(recent), now, observability.budget(self.file, now))
        state = reliability.status(self)
        data["recovery"] = state
        if state["interrupted"]:
            data["alerts"].append("interrupted")
        if state["circuit"] != "closed":
            data["alerts"].append(state["circuit"])
        return data

    def events(self):
        for event, in self.db.execute("SELECT id FROM data WHERE kind='audit' ORDER BY rowid"):
            record = self.read("audit", event)
            if record is not None:
                yield record

    def enroll(self, public_hex, replace=False):
        """Pin the session issuer's public key. After this, only signed sessions open the vault.

        ``replace`` moves the vault to a new issuer key. The organization's directory must already be
        signed by the new key, so the change cannot lock everyone out; sessions of the old key stop at once.
        """
        if not isinstance(public_hex, str) or not re.fullmatch("[0-9a-f]{64}", public_hex):
            raise PermissionError()
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            pinned = self.read("check", "issuer")
            if pinned not in (None, public_hex) and not replace:
                raise PermissionError(tr('Kasa başka bir yayıncıya bağlı; değiştirmek için enroll --replace'))
            if pinned is None:
                self.write("check", "issuer", public_hex)
                self.write("check", "directory-serial", 0)
                self.log(None, "enroll", "ok", None, auth="issuer")
            elif pinned != public_hex:
                signed = json.loads(self.file(identity.DIRECTORY).read_bytes(),
                                    object_pairs_hook=archguard.unique_keys)
                body = identity.open_directory(signed, public_hex, self.customer, self.org,
                                               self.read("check", "directory-serial") or 0)
                self.write("check", "issuer", public_hex)
                self.log(None, "enroll", "ok", None, auth="issuer",
                         details=dict(replaced=identity.key_id(pinned), issuer=identity.key_id(public_hex),
                                      directorySerial=body["serial"]))
        return {"issuer": identity.key_id(public_hex), "enrolled": pinned != public_hex}

    # ------------------------------------------------------------------ key change (12.1.3)

    def rekey(self, new_master, drop_legacy=False, fail_at=None):
        """Re-encrypt every live row under a new master key, in a separate file, then switch over.

        1. Hold an exclusive lock and decrypt every row with the current key.
        2. Write all rows, re-encrypted and re-indexed, into vault.rotating.sqlite (key version +1).
        3. Re-open that copy with the new key and compare every row with the original.
        4. Write vault.rotation.json, move the old file aside as vault-keyN.retired.sqlite and
           move the verified copy into place. ``recover`` finishes or undoes steps 4 after a crash.
        Until ``retire_keys`` deletes the retired copy, the old key still opens that copy (not the vault).
        ``fail_at`` names a step at which to stop, for interruption tests.
        """
        secret(new_master)
        now = int(self.clock())
        rows, dropped, unreadable = [], 0, []
        self.db.execute("BEGIN EXCLUSIVE")
        try:
            for kind, index, expiry, blob, fmt in self.db.execute(
                    "SELECT kind,id,expires,payload,fmt FROM data ORDER BY rowid"):
                if kind != "check" and expiry <= now:
                    dropped += 1  # expired rows are not carried over
                    continue
                if fmt == 2:
                    item, value = self.open_row(kind, index, expiry, blob)
                elif kind in ("audit", "check"):
                    item = index
                    value = json.loads(self.cipher.decrypt(blob[:12], blob[12:],
                                                           encode([self.scope, kind, item, expiry])))
                else:
                    unreadable.append((kind, expiry))
                    continue
                rows.append((kind, item, value, expiry))
            if unreadable and not drop_legacy:
                latest = time.strftime("%Y-%m-%d", time.gmtime(max(expiry for _, expiry in unreadable)))
                raise RekeyRefused(
                    f"{len(unreadable)} kayıt 12.1.3 öncesi biçimde ve adı bilinmeden yeniden şifrelenemez "
                    f"(türler: {', '.join(sorted({k for k, _ in unreadable}))}; en geç {latest} tarihinde süresi "
                    "dolar). Bekleyin veya --drop-legacy ile bu kayıtları bırakarak değiştirin.")
            rotating = self.folder / ROTATING
            for leftover in (rotating, self.folder / MARKER):
                leftover.unlink(missing_ok=True)
            fresh = Vault(self.folder.parent.parent, self.customer, self.org, new_master, self.clock, ROTATING)
            try:
                if hmac.compare_digest(fresh.key_check(), self.key_check()):
                    raise RekeyRefused("Yeni anahtar eskisiyle aynı")
                with fresh.db:
                    fresh.db.execute("BEGIN IMMEDIATE")
                    fresh.db.execute("DELETE FROM data")
                    fresh.version = self.version + 1
                    fresh.set_meta()
                    for kind, item, value, expiry in rows:
                        fresh.write(kind, item, value, expiry)
                    fresh.log(None, "rekey", "ok", None, auth="master-key",
                              details=dict(fromVersion=self.version, toVersion=fresh.version, rows=len(rows),
                                           expiredDropped=dropped, legacyDropped=len(unreadable)))
                if fail_at == "copy":
                    raise RuntimeError("test: stopped after writing the copy")
                for kind, item, value, expiry in rows:  # verify every row through the normal read path
                    if kind != "check" and expiry <= fresh.clock():
                        continue
                    if fresh.read(kind, item) != value:
                        raise RuntimeError(tr('Doğrulama başarısız: {0}', kind))
                count = fresh.db.execute("SELECT COUNT(*) FROM data").fetchone()[0]
                if count != len(rows) + 1:
                    raise RuntimeError(tr('Doğrulama başarısız: kayıt sayısı'))
            finally:
                fresh.db.close()
            marker = self.folder / MARKER
            marker.write_text(json.dumps({"from": self.version, "to": self.version + 1}), encoding="utf-8")
            self.db.rollback()
            self.db.close()
            retired = self.folder / RETIRED.format(self.version)
            os.replace(self.folder / DB, retired)
            if fail_at == "swap":
                raise RuntimeError("test: stopped between the two renames")
            os.replace(rotating, self.folder / DB)
            marker.unlink()
        except BaseException:
            with contextlib.suppress(sqlite3.ProgrammingError):
                if self.db.in_transaction:
                    self.db.rollback()
            if fail_at is None and (self.folder / DB).exists():
                for leftover in (self.folder / ROTATING, self.folder / MARKER):
                    leftover.unlink(missing_ok=True)
            raise
        return {"from": self.version, "to": self.version + 1, "rows": len(rows), "expiredDropped": dropped,
                "legacyDropped": len(unreadable), "retired": retired.name}

    def retire_keys(self):
        """Delete retired copies: after this an old key opens nothing in this folder."""
        removed = []
        for path in sorted(self.folder.glob("vault-key*.retired.sqlite")):
            path.unlink()
            removed.append(path.name)
        with self.db:
            self.log(None, "retire-key", "ok", None, auth="master-key")
        return {"removed": removed, "keyVersion": self.version}

    def principal(self, token):
        """(actor, role, auth) for a credential: a signed session once enrolled, else a legacy token."""
        pinned = self.read("check", "issuer")
        if isinstance(token, str) and token.startswith(identity.SESSION_PREFIX):
            if pinned is None:
                raise identity.Denied("not-enrolled", tr('Kasa henüz bir oturum yayıncısına bağlı değil'))
            signed = json.loads(self.file(identity.DIRECTORY).read_bytes(), object_pairs_hook=archguard.unique_keys)
            seen = self.read("check", "directory-serial") or 0
            who = identity.authenticate(token, signed, pinned, self.customer, self.org, int(self.clock()), seen)
            if who.serial > seen:
                self.write("check", "directory-serial", who.serial)
            return who.user, who.role, "session"
        if pinned is not None:
            # No downgrade: an enrolled vault does not fall back to the shared-token file.
            raise identity.Denied("session-required", tr('Bu kasa yalnızca imzalı oturum kabul ediyor'))
        fingerprint = hashlib.sha256(secret(token)).hexdigest()
        grants = json.loads(self.file("access.json").read_bytes(), object_pairs_hook=archguard.unique_keys)
        return self.tag("actor", fingerprint)[:24], grants.get(fingerprint), "token"

    def execute(self, token, action, item=None):
        if action not in ROLES["admin"]:
            raise ValueError()
        if action in ("summary", "delete"):
            if not isinstance(item, str) or not re.fullmatch("[0-9a-f]{32}", item):
                raise ValueError()
        elif item is not None:
            raise ValueError()
        actor = None
        auth = None
        metrics = None
        logged = False
        try:
            with self.db:
                self.db.execute("BEGIN IMMEDIATE")
                actor, role, auth = self.principal(token)
                if role is None:
                    raise identity.Denied("no-access", tr('Bu kimliğin bu kuruluşta erişimi yok'))
                if action not in ROLES.get(role, ()):
                    raise identity.Denied("role", tr("{0} rolü '{1}' işlemine yetkili değil", role, action))
                if action == "scan":
                    metrics = {"outcome": "error"}
                    item, failures = reliability.reserve(self, metrics)
                    self.db.execute("SAVEPOINT measured_scan")
                    try:
                        with observability.measure(metrics):
                            result = reliability.run(self, item, metrics)
                    except Exception as exc:
                        self.db.execute("ROLLBACK TO measured_scan")
                        self.db.execute("RELEASE measured_scan")
                        metrics["repairs"] = 0
                        reliability.finish(self, failures, exc)
                        self.log(actor, action, "failed", item, metrics, auth)
                        self.db.commit()
                        logged = True
                        raise
                    self.db.execute("RELEASE measured_scan")
                    reliability.finish(self, failures)
                    metrics.update(outcome="finding" if result["result"] == "FAILED" else "clean",
                                   hits=result["cache"]["hits"], misses=result["cache"]["misses"])
                else:
                    result = self.dispatch(action, item)
                self.log(actor, action, "ok", item, metrics, auth)
                return result
        except Exception as exc:
            if logged:
                raise
            with self.db:
                if metrics is not None:
                    metrics = dict(metrics, outcome="error")
                status = "denied" if isinstance(exc, PermissionError) else "failed"
                self.log(actor, action, "paused" if isinstance(exc, reliability.Paused) else status, item, metrics,
                         auth, getattr(exc, "code", None))
            raise

    def dispatch(self, action, item, metrics=None):
        if action == "scan":
            if any(k in os.environ for k in ("GIT_DIR", "GIT_WORK_TREE", "GIT_COMMON_DIR",
                                            "GIT_OBJECT_DIRECTORY", "GIT_ALTERNATE_OBJECT_DIRECTORIES")):
                raise ValueError(tr('Git ortamı temiz olmalı'))
            policy = json.loads(self.file("architecture.json").read_bytes(), object_pairs_hook=archguard.unique_keys)
            catalog = load_catalog(self.file("services.json"))
            with open(os.devnull, "w") as sink, contextlib.redirect_stdout(sink), contextlib.redirect_stderr(sink):
                report = analyze(self.file("workspace.json"), policy, catalog,
                                 store=reliability.ScanCache(self, metrics))
            self.write("report", item, report)
        elif action in ("summary", "delete"):
            report = self.read("report", item)
            if report is None:
                raise LookupError()
            if action == "delete":
                self.db.execute("DELETE FROM data WHERE kind='report' AND id=?", (self.tag("report", item),))
                return {"deleted": 1}
        elif action == "audit":
            return list(self.events())
        elif action in ("health", "panel"):
            return self.health()
        elif action == "clear-cache":
            return {"deleted": self.db.execute("DELETE FROM data WHERE kind='cache'").rowcount}
        elif action == "purge":
            return {"deleted": self.db.execute("DELETE FROM data WHERE kind!='check' AND expires<=?",
                                               (int(self.clock()),)).rowcount}
        else:
            raise PermissionError()
        info = report["workspace"]
        return dict(report=item, result=report["result"], repositories=len(info["repositories"]),
                    findings=len(report["findings"]), violations=len(report["architecture"]["introduced"]),
                    cache=info["cache"])


def main(argv):
    parser = argparse.ArgumentParser(prog="archguard.py secure")
    parser.add_argument("customer")
    parser.add_argument("org")
    parser.add_argument("action", choices=sorted(ROLES["admin"] | {"enroll", "rekey", "retire-key"}))
    parser.add_argument("report", nargs="?")
    parser.add_argument("--drop-legacy", action="store_true",
                        help=tr('rekey: 12.1.3 öncesi biçimdeki, adı bilinmeyen kayıtları bırak'))
    parser.add_argument("--replace", action="store_true",
                        help=tr('enroll: yayıncı anahtarını değiştir (dizin önce yeni anahtarla imzalanmış olmalı)'))
    args = parser.parse_args(argv)
    new_master = os.environ.pop("ARCHGUARD_NEW_VAULT_KEY", None)
    master = os.environ.pop("ARCHGUARD_VAULT_KEY", None)
    token = os.environ.pop("ARCHGUARD_ACCESS_TOKEN", None)
    session = os.environ.pop("ARCHGUARD_SESSION", None)
    seed = os.environ.pop("ARCHGUARD_ISSUER_KEY", None)
    try:
        vault = Vault(HOME, args.customer, args.org, master)
        with contextlib.closing(vault.db):
            for note in vault.recovered:
                print(f"Not: {note}", file=sys.stderr)
            if args.action == "enroll":
                result = vault.enroll(identity.Issuer(seed).public, replace=args.replace)
            elif args.action == "rekey":
                result = vault.rekey(new_master, drop_legacy=args.drop_legacy)
                print(tr("Yeni anahtar devrede. Eski anahtar yalnızca iptal edilen kopyayı açar; yeni anahtarı gizli değer yöneticisine kaydettikten sonra 'retire-key' ile kopyayı silin."), file=sys.stderr)
            elif args.action == "retire-key":
                result = vault.retire_keys()
            else:
                result = vault.execute(session or token, args.action, args.report)
        if args.action == "panel":
            from health_view import render
            sys.stdout.buffer.write(render(result).encode("utf8"))
        else:
            print(json.dumps(result, indent=2))
        return int(args.action == "scan" and result["result"] == "FAILED")
    except reliability.Paused as exc:
        print(f"Tarama beklemede. {exc.seconds} saniye sonra tekrar deneyin.", file=sys.stderr)
        return 3
    except ImportError:
        print(tr('Kasa bağımlılıkları için python tools/project.py security çalıştırın.'), file=sys.stderr)
    except identity.Denied as exc:
        print(tr('Erişim reddedildi: {0}', exc), file=sys.stderr)
    except (WrongKey, RekeyRefused) as exc:
        print(str(exc) or tr('Bu anahtar kasayı açmıyor'), file=sys.stderr)
    except Exception:
        print(tr('Kasa işlemi tamamlanamadı. Erişim ve yapılandırmayı kontrol edin.'), file=sys.stderr)
    return 2
