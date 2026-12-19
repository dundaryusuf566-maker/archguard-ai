"""Local trusted-host adapter for isolated workspace runs."""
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
ROLES = {
    "reviewer": {"summary"},
    "operator": {"scan", "summary", "health", "panel"},
    "auditor": {"audit", "health", "panel"},
    "admin": {"scan", "summary", "audit", "delete", "purge", "clear-cache", "health", "panel"},
}


def encode(value):
    return json.dumps(value, separators=(",", ":"), allow_nan=False).encode()


def secret(value):
    if not isinstance(value, str) or not re.fullmatch("[0-9a-f]{64}", value):
        raise PermissionError()
    return bytes.fromhex(value)


class Vault:
    def __init__(self, home, customer, org, master, clock=time.time):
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
        self.clock = clock
        self.scope = hashlib.sha256(encode([customer, org])).hexdigest()
        self.key = hmac.digest(secret(master), b"archguard-v1/" + self.scope.encode(), "sha256")
        self.cipher = AESGCM(hmac.digest(self.key, b"storage", "sha256"))
        db = self.folder / "vault.sqlite"
        if db.resolve() != db:
            raise PermissionError()
        self.db = sqlite3.connect(db, timeout=15)
        try:
            self.db.execute("PRAGMA secure_delete=ON")
            self.db.execute("""CREATE TABLE IF NOT EXISTS data(
                kind TEXT, id TEXT, expires INTEGER NOT NULL, payload BLOB NOT NULL,
                PRIMARY KEY(kind,id))""")
            with self.db:
                self.db.execute("BEGIN IMMEDIATE")
                if self.read("check", "v1") is None:
                    if self.db.execute("SELECT 1 FROM data LIMIT 1").fetchone():
                        raise PermissionError()
                    self.write("check", "v1", True)
        except Exception:
            self.db.close()
            raise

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
        row = self.db.execute("SELECT expires,payload FROM data WHERE kind=? AND id=?",
                              (kind, self.index(kind, item))).fetchone()
        if row is None:
            return None
        expiry, blob = row
        plain = self.cipher.decrypt(blob[:12], blob[12:], encode([self.scope, kind, item, expiry]))
        if kind == "check" or expiry > self.clock():
            return json.loads(plain)

    def write(self, kind, item, value):
        expiry = 0 if kind == "check" else int(self.clock()) + TTL[kind]
        nonce = secrets.token_bytes(12)
        blob = nonce + self.cipher.encrypt(nonce, encode(value), encode([self.scope, kind, item, expiry]))
        self.db.execute("INSERT OR REPLACE INTO data VALUES(?,?,?,?)",
                        (kind, self.index(kind, item), expiry, blob))

    def log(self, actor, action, status, item, metrics=None, auth=None, reason=None):
        event = dict(at=int(self.clock()), actor=actor, action=action, status=status, report=item)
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

    def enroll(self, public_hex):
        """Pin the session issuer's public key. After this, only signed sessions open the vault."""
        if not isinstance(public_hex, str) or not re.fullmatch("[0-9a-f]{64}", public_hex):
            raise PermissionError()
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            pinned = self.read("check", "issuer")
            if pinned not in (None, public_hex):
                raise PermissionError("Kasa başka bir yayıncıya bağlı; anahtar değişimi ayrı bir işlemdir")
            if pinned is None:
                self.write("check", "issuer", public_hex)
                self.write("check", "directory-serial", 0)
                self.log(None, "enroll", "ok", None, auth="issuer")
        return {"issuer": identity.key_id(public_hex), "enrolled": pinned is None}

    def principal(self, token):
        """(actor, role, auth) for a credential: a signed session once enrolled, else a legacy token."""
        pinned = self.read("check", "issuer")
        if isinstance(token, str) and token.startswith(identity.SESSION_PREFIX):
            if pinned is None:
                raise identity.Denied("not-enrolled", "Kasa henüz bir oturum yayıncısına bağlı değil")
            signed = json.loads(self.file(identity.DIRECTORY).read_bytes(), object_pairs_hook=archguard.unique_keys)
            seen = self.read("check", "directory-serial") or 0
            who = identity.authenticate(token, signed, pinned, self.customer, self.org, int(self.clock()), seen)
            if who.serial > seen:
                self.write("check", "directory-serial", who.serial)
            return who.user, who.role, "session"
        if pinned is not None:
            # No downgrade: an enrolled vault does not fall back to the shared-token file.
            raise identity.Denied("session-required", "Bu kasa yalnızca imzalı oturum kabul ediyor")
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
                    raise identity.Denied("no-access", "Bu kimliğin bu kuruluşta erişimi yok")
                if action not in ROLES.get(role, ()):
                    raise identity.Denied("role", f"{role} rolü '{action}' işlemine yetkili değil")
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
                raise ValueError("Git ortamı temiz olmalı")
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
    parser.add_argument("action", choices=sorted(ROLES["admin"] | {"enroll"}))
    parser.add_argument("report", nargs="?")
    args = parser.parse_args(argv)
    master = os.environ.pop("ARCHGUARD_VAULT_KEY", None)
    token = os.environ.pop("ARCHGUARD_ACCESS_TOKEN", None)
    session = os.environ.pop("ARCHGUARD_SESSION", None)
    seed = os.environ.pop("ARCHGUARD_ISSUER_KEY", None)
    try:
        vault = Vault(HOME, args.customer, args.org, master)
        with contextlib.closing(vault.db):
            if args.action == "enroll":
                result = vault.enroll(identity.Issuer(seed).public)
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
        print("Kasa bağımlılıkları için python tools/project.py security çalıştırın.", file=sys.stderr)
    except identity.Denied as exc:
        print(f"Erişim reddedildi: {exc}", file=sys.stderr)
    except Exception:
        print("Kasa işlemi tamamlanamadı. Erişim ve yapılandırmayı kontrol edin.", file=sys.stderr)
    return 2
