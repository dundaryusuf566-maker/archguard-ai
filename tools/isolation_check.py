"""Isolation check (stage 12.1.5): organizations with the same repository and report names stay apart.

Three vaults in one home: acme/alpha, acme/beta and globex/alpha (same organization name, another
customer). Every one holds the same three repositories. The check runs, with signed sessions:

* wrong organization: a session of one vault opens neither the sibling nor the same-named one;
* same report name: a report id present in two vaults returns each vault's own report;
* revoked access: the next request of the revoked user fails, other organizations are unaffected;
* key change: one vault changes key; the old key is refused there, the others keep working;
* deleted report and restore: deleting a report in one vault leaves the same-named report in
  another; a backup copy restores it, and a backup taken before a key change opens only with the
  key it was made with (bilinen sınır I3);
* nothing leaks: a random canary planted in the repositories' source and every key, issuer seed
  and session value are searched for in every file the run produced (raw database bytes
  included), in every command's output and in the decrypted audit logs.

    python tools/isolation_check.py          # writes lab-local/isolation.json
"""
__import__("sys").path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parents[1]))  # i18n is in the project root
from i18n import tr
from contextlib import redirect_stderr, redirect_stdout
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
import identity  # noqa: E402
import secure_store as ss  # noqa: E402
from tools.workspace_demo import EXAMPLES, commit, prepare  # noqa: E402

VAULTS = (("acme", "alpha"), ("acme", "beta"), ("globex", "alpha"))
USERS = {"ops": "operator", "rev": "reviewer", "aud": "auditor", "adm": "admin"}


class Run:
    def __init__(self, home):
        self.home = home
        ss.HOME = identity.HOME = home
        self.seed = secrets.token_hex(32)
        self.issuer = identity.Issuer(self.seed)
        self.masters = {vault: secrets.token_hex(32) for vault in VAULTS}
        self.sessions = {}
        self.outputs = []  # every command's stdout and stderr, checked for leaks at the end
        self.canary = "ARCHGUARD-CANARY-" + secrets.token_hex(12)
        self.checks = []
        self.retired_keys = []

    def check(self, name, passed, note=""):
        self.checks.append(dict(check=name, passed=bool(passed), note=note))
        if not passed:
            raise AssertionError(f"{name}: {note}")

    def admin(self, *argv, keep_output=True):
        os.environ["ARCHGUARD_ISSUER_KEY"] = self.seed
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = identity.main(list(argv))
        if code != 0:
            raise RuntimeError(f"identity {argv[:2]} failed: {err.getvalue().strip()}")
        if keep_output:  # a session value printed for the administrator is the command's purpose
            self.outputs.append(out.getvalue())
        self.outputs.append(err.getvalue())
        return out.getvalue().strip()

    def call(self, vault, user, action, *args, session_of=None, master=None):
        """Run the vault command line as ``user`` with a session of ``session_of`` (default: same vault)."""
        customer, org = vault
        os.environ["ARCHGUARD_VAULT_KEY"] = master or self.masters[vault]
        os.environ["ARCHGUARD_SESSION"] = self.sessions[session_of or vault][user]
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = ss.main([customer, org, action, *args])
        self.outputs += [out.getvalue(), err.getvalue()]
        return code, (json.loads(out.getvalue()) if out.getvalue().strip() else None), err.getvalue()

    def vault(self, vault, master=None):
        return ss.Vault(self.home, *vault, master or self.masters[vault])

    def prepare(self):
        for vault in VAULTS:
            customer, org = vault
            folder = self.home / customer / org
            folder.mkdir(parents=True)
            prepare(folder)
            for name in ("architecture.json", "services.json"):
                shutil.copyfile(EXAMPLES / name, folder / name)
            source = folder / "accounting" / "python" / "invoice" / "consumer.py"
            with source.open("a", encoding="utf-8") as handle:
                handle.write(f"\n# {self.canary}\n")
            commit(folder / "accounting")
            self.admin("init", customer, org)
            for user, role in USERS.items():
                self.admin("user", "add", customer, org, user, "--role", role)
            os.environ.update(ARCHGUARD_VAULT_KEY=self.masters[vault], ARCHGUARD_ISSUER_KEY=self.seed)
            with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
                if ss.main([customer, org, "enroll"]) != 0:
                    raise RuntimeError("enroll failed")
            self.sessions[vault] = {user: self.admin("session", "issue", customer, org, user, keep_output=False)
                                    for user in USERS}

    def run(self):
        self.prepare()
        a, b, g = VAULTS
        reports = {}
        for vault in VAULTS:
            code, result, _ = self.call(vault, "ops", "scan")
            self.check(tr('tarama · {0}', '/'.join(vault)), code == 1 and result["repositories"] == 3,
                       tr('aynı üç depo adı: checkout, accounting, analytics · rapor {0}…', result['report'][:8]))
            reports[vault] = result["report"]
        item = reports[a]

        for target in (b, g):
            code, _, err = self.call(target, "rev", "summary", item, session_of=a)
            self.check(tr('yanlış kuruluş · acme/alpha oturumu → {0}', '/'.join(target)),
                       code == 2 and (tr("Oturum başka bir kuruluşa ait; istenen kuruluş için yetki yok") in err or tr("Kullanıcı dizini başka bir kuruluşa ait") in err), tr('reddedildi (wrong-organization)'))

        twin = self.vault(b)
        with twin.db:
            twin.write("report", item, dict(self.vault_report(a, item), result="BETA-OWN-COPY"))
        twin.db.close()
        _, mine, _ = self.call(a, "rev", "summary", item)
        _, theirs, _ = self.call(b, "rev", "summary", item)
        self.check(tr('aynı rapor adı · iki kasa'), mine["result"] != theirs["result"] == "BETA-OWN-COPY",
                   tr('aynı kimlikli rapor her kasada kendi içeriğini döndürdü'))

        self.admin("user", "revoke", "acme", "alpha", "rev")
        code, _, err = self.call(a, "rev", "summary", item)
        self.check(tr('erişim kaldırıldı · sonraki istek'), code == 2 and tr("Kullanıcının erişimi kaldırıldı") in err, tr("reddedildi"))
        code, _, _ = self.call(b, "rev", "summary", item)
        self.check(tr('erişim kaldırıldı · diğer kuruluş etkilenmedi'), code == 0, tr('acme/beta inceleyicisi okuyabildi'))

        backup_before_rekey = self.home / "backup-acme-alpha-key1.sqlite"
        shutil.copyfile(self.home / "acme" / "alpha" / ss.DB, backup_before_rekey)
        old = self.masters[a]
        self.retired_keys.append(old)
        self.masters[a] = new = secrets.token_hex(32)
        os.environ.update(ARCHGUARD_VAULT_KEY=old, ARCHGUARD_NEW_VAULT_KEY=new)
        with redirect_stdout(io.StringIO()) as out, redirect_stderr(io.StringIO()) as err:
            code = ss.main(["acme", "alpha", "rekey"])
        self.outputs += [out.getvalue(), err.getvalue()]
        self.check(tr('anahtar değişimi · acme/alpha'), code == 0, json.loads(out.getvalue())["retired"])
        code, _, err = self.call(a, "aud", "audit", master=old)
        self.check(tr('anahtar değişimi · eski anahtar reddedildi'), code == 2 and tr("Bu anahtar iptal edildi (sürüm {0}); kasa şimdi anahtar sürümü {1} ile açılıyor").split("{0}")[0] in err, "acme/alpha")
        for other in (b, g):
            code, _, _ = self.call(other, "aud", "audit")
            self.check(tr('anahtar değişimi · {0} etkilenmedi', '/'.join(other)), code == 0, tr('kendi anahtarıyla açıldı'))
        code, result, _ = self.call(a, "aud", "audit")
        self.check(tr('anahtar değişimi · yeni anahtarla okundu'), code == 0 and result[-1]["action"] == "rekey",
                   tr('denetim kaydı taşındı'))

        backup = self.home / "backup-acme-beta.sqlite"
        shutil.copyfile(self.home / "acme" / "beta" / ss.DB, backup)
        code, _, _ = self.call(b, "adm", "delete", item)
        self.check(tr('rapor silindi · acme/beta'), code == 0, item[:8] + "…")
        code, _, _ = self.call(b, "rev", "summary", item)
        self.check(tr('rapor silindi · artık okunmuyor'), code == 2, "acme/beta")
        code, _, _ = self.call(a, "adm", "summary", item)
        self.check(tr('rapor silindi · aynı adlı rapor diğer kasada duruyor'), code == 0, "acme/alpha")
        shutil.copyfile(backup, self.home / "acme" / "beta" / ss.DB)
        code, restored, _ = self.call(b, "rev", "summary", item)
        self.check(tr('geri yükleme · yedekten dönen rapor okunuyor'), code == 0 and restored["result"] == "BETA-OWN-COPY",
                   tr('acme/beta kendi anahtarıyla'))
        restore_dir = self.home / "restore-check" / "acme" / "alpha"
        restore_dir.mkdir(parents=True)
        shutil.copyfile(backup_before_rekey, restore_dir / ss.DB)
        opened_with_old = self.opens(restore_dir.parent.parent, old)
        opened_with_new = self.opens(restore_dir.parent.parent, new)
        self.check(tr('geri yükleme · anahtar değişiminden önceki yedek'), opened_with_old and not opened_with_new,
                   tr('yalnızca eski anahtarla açılıyor (bilinen sınır I3: eski yedekler anahtarla birlikte imha edilmeli)'))

        self.leak_checks()
        return self.checks

    def vault_report(self, vault, item):
        store = self.vault(vault)
        try:
            return store.read("report", item)
        finally:
            store.db.close()

    @staticmethod
    def opens(home, master):
        try:
            ss.Vault(home, "acme", "alpha", master).db.close()
            return True
        except ss.WrongKey:
            return False

    def leak_checks(self):
        secrets_used = {tr("kasa anahtarı"): [*self.masters.values(), *self.retired_keys], tr("yayıncı anahtarı"): [self.seed],
                        tr("oturum değeri"): [s for users in self.sessions.values() for s in users.values()]}
        sources = {"workspace.json"}
        produced = []
        for path in sorted(self.home.rglob("*")):
            if not path.is_file():
                continue
            parts = path.relative_to(self.home).parts
            # the repositories themselves (their files and .git) legitimately hold the source
            if len(parts) > 2 and parts[2] in ("checkout", "accounting", "analytics") or parts[-1] in sources:
                continue
            produced.append(path)
        texts = [(str(p.relative_to(self.home)), p.read_bytes()) for p in produced]
        texts += [(tr('komut çıktısı {0}', i), text.encode()) for i, text in enumerate(self.outputs)]
        for vault in VAULTS:
            store = self.vault(vault)
            try:
                texts.append((tr('denetim kaydı {0}', '/'.join(vault)), json.dumps(list(store.events())).encode()))
                texts.append((tr('rapor {0}', '/'.join(vault)),
                              json.dumps(store.read("report", self.first_report(store))).encode()))
            finally:
                store.db.close()
        found = [name for name, data in texts if self.canary.encode() in data]
        self.check(tr('kaynak içeriği sızmadı'), not found,
                   tr('rastgele işaret {0} dosya, çıktı ve kayıtta arandı', len(texts)) if not found else ", ".join(found))
        for label, values in secrets_used.items():
            hits = sorted({name for name, data in texts for value in values if value.encode() in data})
            self.check(tr('{0} sızmadı', label), not hits,
                       tr('{0} değer, {1} kaynakta arandı', len(values), len(texts)) if not hits else ", ".join(hits))

    @staticmethod
    def first_report(store):
        for event in store.events():
            if event["action"] == "scan" and event.get("report"):
                return event["report"]
        return ""


def check(home):
    run = Run(home)
    try:
        run.run()
    finally:
        for name in ("ARCHGUARD_VAULT_KEY", "ARCHGUARD_NEW_VAULT_KEY", "ARCHGUARD_SESSION", "ARCHGUARD_ISSUER_KEY"):
            os.environ.pop(name, None)
    return {"version": 1, "vaults": ["/".join(v) for v in VAULTS], "repositoriesPerVault": 3,
            "checks": run.checks, "ok": all(c["passed"] for c in run.checks)}


def main():
    for name in ("ARCHGUARD_VAULT_KEY", "ARCHGUARD_NEW_VAULT_KEY", "ARCHGUARD_SESSION", "ARCHGUARD_ISSUER_KEY",
                 "ARCHGUARD_ACCESS_TOKEN"):
        os.environ.pop(name, None)
    with tempfile.TemporaryDirectory() as tmp:
        try:
            result = check(Path(tmp).resolve())
        except AssertionError as error:
            print(f"✗ {error}")
            return 1
    for item in result["checks"]:
        print(f"  {'✓' if item['passed'] else '✗'} {item['check']}" + (f" · {item['note']}" if item["note"] else ""))
    out = ROOT / "lab-local" / "isolation.json"
    out.parent.mkdir(exist_ok=True)
    out.write_text(json.dumps(result, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(tr('Sonuç · {0} · {1}', tr('yalıtım doğrulandı') if result['ok'] else tr('yalıtım başarısız'), out.relative_to(ROOT)))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
