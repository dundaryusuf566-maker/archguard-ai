"""Identity boundary (stage 12.1.1): signed sessions and a signed user directory.

Who is calling, and for which organization, comes from a session that a trusted issuer
signed; never from a customer or organization name that the caller typed. Roles are not
in the session: they are read from the organization's signed directory on every request,
so a role change or a revocation applies to the next request.

* Issuer key: an Ed25519 seed (64 hex characters) held only by the administrator or the
  server that issues sessions (``ARCHGUARD_ISSUER_KEY``). Verifiers need only the public key,
  which a vault pins at enrolment, so an edited public key file cannot be slipped in.
* Directory: ``<org folder>/directory.json`` holds users, roles, status and revoked session
  ids with a serial number, signed by the issuer. Editing it by hand breaks the signature;
  an older signed copy is refused once a newer serial has been seen.
* Session: ``ags1.<payload>.<signature>`` (base64url). The payload names the customer,
  organization, user, a random session id and an expiry (at most 12 hours).

Administration (all need ``ARCHGUARD_ISSUER_KEY``; nothing secret is written to disk):

    python identity.py public-key
    python identity.py init CUSTOMER ORG
    python identity.py user add CUSTOMER ORG USER --role reviewer --name "Ad Soyad"
    python identity.py user role|revoke|restore CUSTOMER ORG USER [--role ROLE]
    python identity.py session issue CUSTOMER ORG USER [--hours 8]
    python identity.py session revoke CUSTOMER ORG SESSION_ID
    python identity.py show CUSTOMER ORG
    python identity.py roles
    python identity.py rotate-issuer CUSTOMER ORG     (ARCHGUARD_ISSUER_KEY old, ARCHGUARD_NEW_ISSUER_KEY new)

Stores outside the vault (policy history, review feedback) are pinned to an organization and
issuer with a binding file (``identity.json``); after that their commands take the actor from
``ARCHGUARD_SESSION`` and check the role against ``TASKS`` instead of trusting a typed name.
"""
from i18n import tr
import argparse
import base64
import hashlib
import json
import os
import re
import secrets
import sys
import time
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent
HOME = ROOT / "lab-local/private"
ROLES = ("reviewer", "operator", "auditor", "admin")
# Role ↔ task matrix (12.1.2): the single place that says who may do what, in every component.
# The auditor only reads, so the person who checks the record never changes it; the reviewer sees
# report summaries and gives feedback but runs nothing; policy changes need an operator or admin
# to draft and a different admin to approve (four eyes, enforced on authenticated users).
TASKS = {
    "vault.summary": ("reviewer", "operator", "admin"),
    "vault.scan": ("operator", "admin"),
    "vault.health": ("operator", "auditor", "admin"),
    "vault.panel": ("operator", "auditor", "admin"),
    "vault.audit": ("auditor", "admin"),
    "vault.delete": ("admin",),
    "vault.purge": ("admin",),
    "vault.clear-cache": ("admin",),
    "policy.draft": ("operator", "admin"),
    "policy.approve": ("admin",),
    "policy.activate": ("admin",),
    "policy.rollback": ("admin",),
    "review.feedback": ("reviewer", "operator", "admin"),
}
TASK_NAMES = {
    "vault.summary": tr('Rapor özetini oku'), "vault.scan": tr('Depoları tara'), "vault.health": tr('Sağlık durumunu gör'),
    "vault.panel": tr('İzleme panelini üret'), "vault.audit": tr('Denetim kaydını oku'), "vault.delete": tr('Raporu sil'),
    "vault.purge": tr('Süresi dolan kayıtları temizle'), "vault.clear-cache": tr('Önbelleği temizle'),
    "policy.draft": tr('Politika taslağı hazırla'), "policy.approve": tr('Politika taslağını onayla'),
    "policy.activate": tr('Politikayı yürürlüğe al'), "policy.rollback": tr('Önceki politikaya dön'),
    "review.feedback": tr('Bulguya geri bildirim ver'),
}
BINDING = "identity.json"
NAME = re.compile(r"[a-z][a-z0-9-]{0,47}")
USER = re.compile(r"[a-z][a-z0-9._-]{0,63}")
SESSION_PREFIX = "ags1."
MAX_HOURS = 12
DIRECTORY = "directory.json"
DIRECTORY_SCHEMA = "archguard.directory/v1"


class Denied(PermissionError):
    """Authentication or authorization failed; ``code`` is stable, the message is for people."""

    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


@dataclass(frozen=True)
class Principal:
    customer: str
    org: str
    user: str
    name: str
    role: str
    session: str
    serial: int


def _crypto():
    sys.path.insert(0, str(ROOT / ".ci-bin/security"))
    try:
        from cryptography.exceptions import InvalidSignature
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey
        from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
    finally:
        sys.path.pop(0)
    return Ed25519PrivateKey, Ed25519PublicKey, InvalidSignature, Encoding, PublicFormat


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False).encode()


def b64(data):
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def unb64(text):
    if not re.fullmatch(r"[A-Za-z0-9_-]+", text or ""):
        raise ValueError("base64url")
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def key_id(public_hex):
    return hashlib.sha256(bytes.fromhex(public_hex)).hexdigest()[:16]


class Issuer:
    """Signs directories and sessions. Lives only where the issuer seed is (admin or server)."""

    def __init__(self, seed_hex):
        if not isinstance(seed_hex, str) or not re.fullmatch("[0-9a-f]{64}", seed_hex):
            raise PermissionError(tr('ARCHGUARD_ISSUER_KEY 64 küçük onaltılık karakter olmalı'))
        private, _, _, encoding, formats = _crypto()
        self._key = private.from_private_bytes(bytes.fromhex(seed_hex))
        self.public = self._key.public_key().public_bytes(encoding.Raw, formats.Raw).hex()

    def sign(self, domain, payload):
        return self._key.sign(domain + payload)

    def directory(self, document):
        body = dict(document, issuer=key_id(self.public))
        return {"directory": body, "signature": b64(self.sign(b"archguard-directory/v1.", canonical(body)))}

    def session(self, customer, org, user, hours=8, now=None):
        if not 0 < hours <= MAX_HOURS:
            raise ValueError(tr('Oturum süresi 0–{0} saat olmalı', MAX_HOURS))
        now = int(time.time() if now is None else now)
        payload = canonical(dict(v=1, iss=key_id(self.public), cust=customer, org=org, sub=user,
                                 sid=secrets.token_hex(12), iat=now, exp=now + int(hours * 3600)))
        return SESSION_PREFIX + b64(payload) + "." + b64(self.sign(b"archguard-session/v1.", payload))


def verify_signature(public_hex, domain, payload, signature):
    _, public, invalid, _, _ = _crypto()
    try:
        public.from_public_bytes(bytes.fromhex(public_hex)).verify(signature, domain + payload)
        return True
    except (invalid, ValueError):
        return False


def empty_directory(customer, org):
    return {"schema": DIRECTORY_SCHEMA, "customer": customer, "org": org, "serial": 0, "issuedAt": 0,
            "users": {}, "revokedSessions": {}}


def open_directory(signed, public_hex, customer, org, min_serial=0):
    """Return the directory body after checking signature, scope and serial."""
    if not isinstance(signed, dict) or set(signed) != {"directory", "signature"}:
        raise Denied("directory-format", tr('Kullanıcı dizini biçimi geçersiz'))
    body = signed["directory"]
    try:
        signature = unb64(signed["signature"])
    except (ValueError, TypeError):
        raise Denied("directory-signature", tr('Kullanıcı dizininin imzası geçersiz')) from None
    if not isinstance(body, dict) or not verify_signature(public_hex, b"archguard-directory/v1.", canonical(body),
                                                          signature):
        raise Denied("directory-signature", tr('Kullanıcı dizininin imzası geçersiz; dizin elle değiştirilmiş olabilir'))
    if body.get("schema") != DIRECTORY_SCHEMA or body.get("issuer") != key_id(public_hex):
        raise Denied("directory-issuer", tr('Kullanıcı dizini bu kasanın güvendiği yayıncıya ait değil'))
    if (body.get("customer"), body.get("org")) != (customer, org):
        raise Denied("directory-scope", tr('Kullanıcı dizini başka bir kuruluşa ait'))
    if not isinstance(body.get("serial"), int) or body["serial"] < min_serial:
        raise Denied("directory-rollback", tr('Kullanıcı dizininin daha yeni bir sürümü görülmüştü; eski kopya reddedildi'))
    return body


def read_session(token, public_hex):
    if not isinstance(token, str) or not token.startswith(SESSION_PREFIX) or token.count(".") != 2:
        raise Denied("session-format", tr('Oturum biçimi geçersiz'))
    _, body, signature = token.split(".")
    try:
        payload, signature = unb64(body), unb64(signature)
    except ValueError:
        raise Denied("session-format", tr('Oturum biçimi geçersiz')) from None
    if not verify_signature(public_hex, b"archguard-session/v1.", payload, signature):
        raise Denied("session-signature", tr('Oturum imzası geçersiz'))
    claims = json.loads(payload)
    if claims.get("v") != 1 or claims.get("iss") != key_id(public_hex):
        raise Denied("session-issuer", tr('Oturum bu kasanın güvendiği yayıncıdan değil'))
    return claims


def authenticate(token, signed_directory, public_hex, customer, org, now, min_serial=0):
    """Principal for this request, or Denied. ``customer`` and ``org`` are what the caller asked for."""
    claims = read_session(token, public_hex)
    if (claims.get("cust"), claims.get("org")) != (customer, org):
        # A valid session of one organization never opens another, whatever name is typed.
        raise Denied("wrong-organization", tr('Oturum başka bir kuruluşa ait; istenen kuruluş için yetki yok'))
    if not isinstance(claims.get("iat"), int) or not isinstance(claims.get("exp"), int):
        raise Denied("session-format", tr('Oturum biçimi geçersiz'))
    if claims["iat"] > now + 60:
        raise Denied("session-future", tr('Oturum ileri tarihli'))
    if claims["exp"] <= now:
        raise Denied("session-expired", tr('Oturumun süresi doldu; yeni oturum alın'))
    directory = open_directory(signed_directory, public_hex, customer, org, min_serial)
    user = directory["users"].get(claims.get("sub"))
    if user is None:
        raise Denied("unknown-user", tr('Kullanıcı bu kuruluşun dizininde yok'))
    if user.get("status") != "active":
        raise Denied("revoked-user", tr('Kullanıcının erişimi kaldırıldı'))
    if claims["iat"] < user.get("notBefore", 0):
        raise Denied("revoked-session", tr('Bu oturum erişim değişikliğinden önce açılmış; yeni oturum alın'))
    if claims.get("sid") in directory.get("revokedSessions", {}):
        raise Denied("revoked-session", tr('Oturum iptal edildi'))
    if user.get("role") not in ROLES:
        raise Denied("unknown-role", tr('Kullanıcının rolü tanımsız'))
    return Principal(customer, org, claims["sub"], user.get("name", claims["sub"]), user["role"], claims["sid"],
                     directory["serial"])


def allowed(role, task):
    return role in TASKS.get(task, ())


def vault_roles():
    """secure_store's role → action sets, derived from the matrix."""
    return {role: {task.split(".", 1)[1] for task, roles in TASKS.items() if task.startswith("vault.") and role in roles}
            for role in ROLES}


# ------------------------------------------------------------------ bound stores (policy, feedback)

def read_binding(path):
    path = Path(path)
    if not path.is_file():
        return None
    data = json.loads(path.read_bytes())
    if set(data) != {"customer", "org", "issuer", "serialSeen"} or not re.fullmatch("[0-9a-f]{64}", data["issuer"]):
        raise Denied("binding-format", tr('Kimlik bağlama dosyası geçersiz: {0}', path.name))
    return data


def _write_binding(path, data):
    partial = path.with_name(path.name + ".partial")
    partial.write_text(json.dumps(data, indent=1) + "\n", encoding="utf-8")
    partial.replace(path)


def rebind(path, previous_public, public_hex):
    """Move a bound store to a new issuer key. Only the holder of the previous key may do this."""
    path = Path(path)
    current = read_binding(path)
    if current is None:
        raise ValueError(tr('Depo bir kuruluşa bağlı değil'))
    if current["issuer"] != previous_public:
        raise ValueError(tr('Önceki yayıncı anahtarı bu depoyu bağlayan anahtar değil'))
    data = dict(current, issuer=public_hex)
    _write_binding(path, data)
    return data


def bind(path, public_hex, customer, org):
    """Pin a store to one organization and issuer. After this its commands need a session."""
    path = Path(path)
    for part in (customer, org):
        if not NAME.fullmatch(part or ""):
            raise ValueError(tr("Müşteri ve kuruluş adı küçük harfle başlamalı; küçük harf, rakam ve '-' içerebilir"))
    current = read_binding(path)
    if current is not None:
        if (current["customer"], current["org"], current["issuer"]) != (customer, org, public_hex):
            raise ValueError(tr('Depo başka bir kuruluşa veya yayıncıya bağlı; bağlama değiştirilmez'))
        return current
    path.parent.mkdir(parents=True, exist_ok=True)
    data = dict(customer=customer, org=org, issuer=public_hex, serialSeen=0)
    _write_binding(path, data)
    return data


def authorize(binding_path, token, task, home=None, now=None):
    """Principal allowed to do ``task`` in the store pinned by ``binding_path``, or Denied."""
    binding = read_binding(binding_path)
    if binding is None:
        raise Denied("not-bound", tr('Depo bir kuruluşa bağlı değil'))
    if not token:
        raise Denied("session-required", tr('Bu depo imzalı oturum ister: ARCHGUARD_SESSION ayarlayın'))
    folder = Path(home or HOME) / binding["customer"] / binding["org"]
    try:
        signed = json.loads((folder / DIRECTORY).read_bytes())
    except (OSError, ValueError):
        raise Denied("directory-missing", tr('Kuruluşun kullanıcı dizini bulunamadı')) from None
    now = int(time.time() if now is None else now)
    who = authenticate(token, signed, binding["issuer"], binding["customer"], binding["org"], now,
                       binding["serialSeen"])
    if not allowed(who.role, task):
        raise Denied("role", tr('{0} rolü bu işi yapamaz: {1}', who.role, TASK_NAMES.get(task, task)))
    if who.serial > binding["serialSeen"]:
        _write_binding(Path(binding_path), dict(binding, serialSeen=who.serial))
    return who


def matrix_lines():
    width = max(len(name) for name in TASK_NAMES.values())
    yield f"{tr('İş'):<{width}}  " + "  ".join(f"{role:<8}" for role in ROLES)
    for task, roles in TASKS.items():
        yield f"{TASK_NAMES[task]:<{width}}  " + "  ".join(f"{'✓' if role in roles else '·':<8}" for role in ROLES)


# ------------------------------------------------------------------ administration

def org_folder(home, customer, org):
    for part in (customer, org):
        if not NAME.fullmatch(part or ""):
            raise ValueError(tr("Müşteri ve kuruluş adı küçük harfle başlamalı; küçük harf, rakam ve '-' içerebilir"))
    folder = home / customer / org
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def load(home, issuer, customer, org):
    path = org_folder(home, customer, org) / DIRECTORY
    if not path.is_file():
        raise FileNotFoundError(tr('Önce dizini oluşturun: python identity.py init {0} {1}', customer, org))
    return open_directory(json.loads(path.read_bytes()), issuer.public, customer, org)


def save(home, issuer, body, now):
    # A session lives at most MAX_HOURS, so a revocation older than that has nothing left to stop.
    revoked = {sid: at for sid, at in body["revokedSessions"].items() if at > now - MAX_HOURS * 3600}
    body = dict(body, serial=body["serial"] + 1, issuedAt=int(now), revokedSessions=revoked)
    body.pop("issuer", None)
    path = org_folder(home, body["customer"], body["org"]) / DIRECTORY
    partial = path.with_suffix(".json.partial")
    partial.write_text(json.dumps(issuer.directory(body), ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    partial.replace(path)
    return body


def change_user(body, user, action, role=None, name=None, now=0):
    if not USER.fullmatch(user or ""):
        raise ValueError(tr("Kullanıcı kimliği küçük harfle başlamalı; küçük harf, rakam, '.', '_' ve '-' içerebilir"))
    users = dict(body["users"])
    current = users.get(user)
    if action == "add":
        if current is not None:
            raise ValueError(tr('{0} zaten var', user))
        if role not in ROLES:
            raise ValueError(tr('Rol şunlardan biri olmalı: {0}', ', '.join(ROLES)))
        users[user] = dict(name=name or user, role=role, status="active", notBefore=0)
    elif current is None:
        raise ValueError(tr('{0} dizinde yok', user))
    elif action == "role":
        if role not in ROLES:
            raise ValueError(tr('Rol şunlardan biri olmalı: {0}', ', '.join(ROLES)))
        # Roles are read from the directory on every request, so open sessions get the new role at once.
        users[user] = dict(current, role=role)
    elif action == "revoke":
        users[user] = dict(current, status="revoked", notBefore=int(now))
    elif action == "restore":
        users[user] = dict(current, status="active", notBefore=int(now))
    return dict(body, users=users)


def main(argv=None, now=None):
    parser = argparse.ArgumentParser(prog="identity.py", description=__doc__.split("\n\n")[0])
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("public-key", help=tr('Yayıncı açık anahtarını yazdır (kasaya kayıt için)'))
    commands.add_parser("roles", help=tr('Rol ve iş eşlemesini göster'))
    rotate = commands.add_parser("rotate-issuer",
                                 help=tr('Dizini yeni yayıncı anahtarıyla yeniden imzala (ARCHGUARD_NEW_ISSUER_KEY)'))
    init = commands.add_parser("init", help=tr('Kuruluş için boş, imzalı kullanıcı dizini oluştur'))
    show = commands.add_parser("show", help=tr('Dizindeki kullanıcıları göster'))
    user = commands.add_parser("user", help=tr('Kullanıcı ekle, rolünü değiştir, erişimini kaldır veya geri ver'))
    user.add_argument("action", choices=("add", "role", "revoke", "restore"))
    session = commands.add_parser("session", help=tr('Oturum aç veya iptal et'))
    session.add_argument("action", choices=("issue", "revoke"))
    for command in (init, show, user, session, rotate):
        command.add_argument("customer")
        command.add_argument("org")
    user.add_argument("user")
    user.add_argument("--role", choices=ROLES)
    user.add_argument("--name")
    session.add_argument("subject", metavar="USER|SESSION_ID")
    session.add_argument("--hours", type=float, default=8)
    args = parser.parse_args(argv)
    if args.command == "roles":
        print("\n".join(matrix_lines()))
        return 0
    now = int(time.time() if now is None else now)
    seed = os.environ.pop("ARCHGUARD_ISSUER_KEY", None)
    new_seed = os.environ.pop("ARCHGUARD_NEW_ISSUER_KEY", None)
    try:
        issuer = Issuer(seed)
    except ImportError:
        print(tr('Kimlik bağımlılıkları için python tools/project.py security çalıştırın.'), file=sys.stderr)
        return 2
    except PermissionError as error:
        print(error, file=sys.stderr)
        return 2
    try:
        if args.command == "public-key":
            print(issuer.public)
            return 0
        if args.command == "init":
            path = org_folder(HOME, args.customer, args.org) / DIRECTORY
            if path.exists():
                raise ValueError(tr('Dizin zaten var; yeniden oluşturmak geçmiş sürümleri geçersiz kılmaz, bu yüzden yapılmaz'))
            body = save(HOME, issuer, empty_directory(args.customer, args.org), now)
            print(tr('Dizin oluşturuldu · {0}/{1} · sürüm {2}', args.customer, args.org, body['serial']))
            print(tr('Kasayı bu yayıncıya bağlayın: python archguard.py secure {0} {1} enroll', args.customer, args.org))
            return 0
        body = load(HOME, issuer, args.customer, args.org)
        if args.command == "rotate-issuer":
            successor = Issuer(new_seed)
            if successor.public == issuer.public:
                raise ValueError(tr('Yeni yayıncı anahtarı eskisiyle aynı'))
            body = save(HOME, successor, body, now)
            print(tr('Dizin yeni yayıncıyla imzalandı · {0}/{1} · yayıncı {2} · sürüm {3}. Eski anahtarın oturumları kasa yeni anahtara bağlandığı anda geçersiz olur: python archguard.py secure {4} {5} enroll --replace', args.customer, args.org, key_id(successor.public), body['serial'], args.customer, args.org))
            return 0
        if args.command == "show":
            print(tr('{0}/{1} · dizin sürümü {2} · yayıncı {3}', args.customer, args.org, body['serial'], body['issuer']))
            for name, row in sorted(body["users"].items()):
                print(f"  {name:<20} {row['role']:<9} {tr('etkin') if row['status'] == 'active' else tr('erişimi kaldırıldı')}"
                      f" · {row['name']}")
            print(tr('  İptal edilmiş oturum: {0}', len(body['revokedSessions'])))
            return 0
        if args.command == "user":
            body = save(HOME, issuer, change_user(body, args.user, args.action, args.role, args.name, now), now)
            print(tr('{0} · {1} · dizin sürümü {2}', args.user, args.action, body['serial']))
            return 0
        if args.action == "issue":
            row = body["users"].get(args.subject)
            if row is None or row["status"] != "active":
                raise ValueError(tr('{0} etkin bir kullanıcı değil', args.subject))
            token = issuer.session(args.customer, args.org, args.subject, args.hours, now)
            claims = json.loads(unb64(token.split(".")[1]))
            print(tr('Oturum · {0} ({1}) · kimlik {2} · {3:g} saat geçerli', args.subject, row['role'], claims['sid'], args.hours), file=sys.stderr)
            print(token)
            return 0
        if not re.fullmatch("[0-9a-f]{24}", args.subject):
            raise ValueError(tr('Oturum kimliği 24 onaltılık karakter olmalı'))
        body = save(HOME, issuer, dict(body, revokedSessions=dict(body["revokedSessions"], **{args.subject: now})), now)
        print(tr('Oturum iptal edildi · dizin sürümü {0}', body['serial']))
        return 0
    except (ValueError, FileNotFoundError, PermissionError) as error:
        print(error, file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
