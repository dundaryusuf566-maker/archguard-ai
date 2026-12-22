"""Handover rehearsal (stage 12.0.5).

    python tools/release.py handover [--package NEW.zip] [--previous OLD.zip] [--keep DIR]

A new team member receives two verified packages and nothing else. In a fresh folder the
rehearsal installs both side by side under releases/, keeps the active one in current.json,
and runs the sample pull-request analysis of a separate customer repository with every
cloud path closed:

* credential-like environment variables (tokens, passwords, Atlassian, Bitbucket, GitHub…)
  are removed and Code Insights publishing is forced off;
* Python and Node children load a guard that refuses and logs any connection or DNS lookup
  to a non-loopback host. Proxy variables are removed, so a request goes to its real host
  and is refused there (a local proxy would otherwise count as loopback). The Go analyzer
  only reads local files and is not wrapped.
  The guard itself is tested first: a deliberate request must be blocked and logged.

Order: install previous → analyse → install new and switch (upgrade) → analyse → switch back
(rollback, no reinstall, no network) → check that the previous installation was not modified
→ analyse again; the rollback report must equal the first one. Installation (Go build, npm ci)
may reach the package registries; analysis and rollback may not reach anything.
"""
__import__("sys").path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parents[1]))  # i18n is in the project root
from i18n import N_, tr
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import release  # noqa: E402
import release_package  # noqa: E402

SECRET_NAME = re.compile(r"(?i)(TOKEN|SECRET|PASSW|API_?KEY|CREDENTIAL|AUTH|COOKIE|SESSION|ATLASSIAN|BITBUCKET|"
                         r"JIRA|CONFLUENCE|FORGE|ROVO|GITHUB|^GH_|GITLAB|AWS_|AZURE_|GOOGLE_APPLICATION)")
PROXIES = {"HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "NO_PROXY", "NODE_EXTRA_CA_CERTS", "GLOBAL_AGENT_HTTP_PROXY"}
# Mirrors the pull-requests step of bitbucket-pipelines.yml with its default paths.
PR_ARGS = ("pr", "--base", "main", "--head", "HEAD", "--contracts", "contracts", "--consumers", "examples/consumers",
           "--producers", "examples/producers", "--architecture", "examples/architecture.json",
           "--catalog", "examples/services.json")
CUSTOMER = ("contracts", "examples/consumers", "examples/producers", "examples/architecture.json",
            "examples/services.json")
CHANGED = "contracts/payment-completed-v1.json"

PY_GUARD = r'''"""ArchGuard handover rehearsal: refuse network access outside loopback (loaded via PYTHONPATH)."""
import os
import socket

_LOG = os.environ.get("ARCHGUARD_NET_LOG")


def _local(host):
    host = str(host or "").strip("[]").lower()
    return host in ("", "localhost", "::1") or host.startswith("127.")


def _refuse(host):
    if _LOG:
        with open(_LOG, "a", encoding="utf-8") as log:
            log.write("python %s\n" % host)
    raise OSError("ArchGuard handover rehearsal: network access is closed (%s)" % host)


def _wrap(original):
    def guarded(self, address, *args):
        if isinstance(address, tuple) and not _local(address[0]):
            _refuse(address[0])
        return original(self, address, *args)
    return guarded


socket.socket.connect = _wrap(socket.socket.connect)
socket.socket.connect_ex = _wrap(socket.socket.connect_ex)
_getaddrinfo = socket.getaddrinfo


def _lookup(host, *args, **kwargs):
    if host is not None and not _local(host if isinstance(host, str) else host.decode()):
        _refuse(host)
    return _getaddrinfo(host, *args, **kwargs)


socket.getaddrinfo = _lookup
'''

NODE_GUARD = r'''// ArchGuard handover rehearsal: refuse network access outside loopback (loaded via NODE_OPTIONS).
const net = require("net");
const dns = require("dns");
const fs = require("fs");
const log = process.env.ARCHGUARD_NET_LOG;
const local = h => { h = String(h || "").replace(/^\[|\]$/g, "").toLowerCase(); return !h || h === "localhost" || h === "::1" || h.startsWith("127."); };
const refuse = h => { if (log) fs.appendFileSync(log, `node ${h}\n`); throw new Error(`ArchGuard handover rehearsal: network access is closed (${h})`); };
const connect = net.Socket.prototype.connect;
net.Socket.prototype.connect = function (...args) {
  let first = Array.isArray(args[0]) ? args[0][0] : args[0];
  let host = "localhost";
  if (first && typeof first === "object") host = first.path ? "localhost" : (first.host || "localhost");
  else if (typeof first === "number" || /^\d+$/.test(String(first))) host = typeof args[1] === "string" ? args[1] : "localhost";
  if (!local(host)) refuse(host);
  return connect.apply(this, args);
};
for (const name of ["lookup", "resolve", "resolve4", "resolve6"]) {
  const original = dns[name];
  dns[name] = function (host, ...rest) { if (!local(host)) refuse(host); return original.call(this, host, ...rest); };
}
'''


def tree_digest(folder, manifest):
    """Re-hash the packaged files of an installed release; list the ones that changed or disappeared."""
    changed = []
    for entry in manifest["files"]:
        path = folder / entry["path"]
        if not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest() != entry["sha256"]:
            changed.append(entry["path"])
    return changed


def comparable(report):
    """Report fields that must not change between two runs of the same release on the same repository."""
    return {key: report.get(key) for key in ("result", "findings", "decision", "architecture", "review", "alerts",
                                              "base", "head")}


def rehearse(package, previous, workspace=None, keep=False, offline=False):
    started = time.time()
    folder = Path(workspace) if workspace else Path(tempfile.mkdtemp(prefix="archguard-handover-"))
    folder.mkdir(parents=True, exist_ok=True)
    steps, state = [], {"ok": True}
    base_env, notes = release.child_environment()
    removed = sorted(name for name in base_env if SECRET_NAME.search(name) and not name.startswith("ARCHGUARD_NET"))
    guard = folder / "guard"
    net_log = folder / "network-attempts.log"
    current = folder / "current.json"
    history = []

    def record(step, passed, note=None, tail=None, seconds=0.0):
        state["ok"] = state["ok"] and passed
        steps.append(dict(step=step, passed=passed, note=note, tail=tail or [], seconds=round(seconds, 1)))
        print(f"  {'✓' if passed else '✗'} {step}" + (f" · {note}" if note else ""), flush=True)
        for line in (tail or [])[-6:] if not passed else []:
            print("      " + line)
        return passed

    def offline_env():
        env = {k: v for k, v in base_env.items() if k not in removed and k.upper() not in PROXIES}
        env.update(ARCHGUARD_PUBLISH_REPORT="0", ARCHGUARD_NET_LOG=str(net_log),
                   PYTHONPATH=os.pathsep.join([str(guard)] + ([env["PYTHONPATH"]] if env.get("PYTHONPATH") else [])),
                   NODE_OPTIONS=f'--require "{(guard / "net-guard.cjs").as_posix()}"', GOPROXY="off",
                   npm_config_offline="true")
        return env

    def run(command, cwd, env, timeout=900):
        began = time.time()
        result = subprocess.run(command, cwd=cwd, env=env, capture_output=True, text=True, encoding="utf-8",
                                errors="replace", timeout=timeout)
        tail = (result.stdout + result.stderr).strip().splitlines()[-10:]
        return result.returncode, tail, time.time() - began

    def activate(name, action):
        history.append(dict(at=time.strftime("%Y-%m-%dT%H:%M:%S"), action=action, release=name))
        current.write_text(json.dumps({"active": name, "history": history}, ensure_ascii=False, indent=1) + "\n",
                           encoding="utf-8")

    def analyse(label):
        active = json.loads(current.read_text(encoding="utf-8"))["active"]
        out = folder / "reports" / f"{label}.json"
        out.parent.mkdir(exist_ok=True)
        code, tail, seconds = run([sys.executable, str(folder / "releases" / active / "archguard.py"), *PR_ARGS,
                                   "--json-out", str(out)], folder / "customer-repo", offline_env())
        report = json.loads(out.read_bytes()) if out.is_file() else {}
        removed_field = any(f.get("field") == "currency" and f.get("change") == "removed"
                            and any(c.get("service") == "billing" for c in f.get("consumers", []))
                            for f in report.get("findings", []))
        passed = code == 1 and report.get("result") == "FAILED" and removed_field
        record(tr("PR analizi · {0} ({1})", label, active), passed,
               tr('çıkış {0}, sonuç {1}, {2} bulgu', code, report.get('result'), len(report.get('findings', [])))
               + (tr(', billing etkisi bulundu') if removed_field else tr(', beklenen bulgu yok')), tail, seconds)
        if passed:
            review = folder / "reports" / f"{label}-review.html"
            rcode, rtail, rseconds = run([sys.executable, str(folder / "releases" / active / "review.py"), str(out),
                                          "--repo", ".", "--catalog", "examples/services.json",
                                          "--html-out", str(review)], folder / "customer-repo", offline_env())
            record(tr('inceleme paketi · {0}', label), rcode == 0 and review.is_file(), review.name, rtail, rseconds)
        return report

    try:
        print(tr('Devir provası · {0}', folder), flush=True)
        packages = {}
        for role, path in ((N_("önceki"), previous), (N_("yeni"), package)):  # keys; shown with tr()
            verified = release_package.verify(path)
            failed = [c["step"] for c in verified["checks"] if not c["passed"]]
            record(tr('paket doğrula · {0}', tr(role)), verified["ok"],
                   f"{Path(path).name} · {verified.get('version')} · commit {str(verified.get('commit'))[:12]}"
                   + (tr(' · başarısız: {0}', ', '.join(failed)) if failed else ""))
            packages[role] = verified
        if not state["ok"]:
            return finish(folder, steps, state, started, keep, removed, notes, history)
        if packages["önceki"].get("contentDigest") == packages["yeni"].get("contentDigest"):
            record(tr('iki farklı paket'), False, tr('önceki ve yeni paketin içeriği aynı; geri dönüş anlamlı sınanamaz'))
            return finish(folder, steps, state, started, keep, removed, notes, history)

        names = {}
        for role, path in ((N_("önceki"), previous), (N_("yeni"), package)):  # keys; shown with tr()
            info = packages[role]
            name = f"ArchGuard-AI-{info['version']}-{info['commit'][:12]}"
            target = folder / "releases" / name
            target.mkdir(parents=True)
            manifest = release_package.unpack_package(path, target)
            code, tail, seconds = run([sys.executable, "tools/project.py", "setup"] + (["--offline"] if offline else []),
                                      target, base_env)
            record(tr("kurulum · {0}", tr(role)), code == 0, name, tail, seconds)
            names[role] = (name, manifest)
            if code != 0:
                return finish(folder, steps, state, started, keep, removed, notes, history)

        guard.mkdir()
        (guard / "sitecustomize.py").write_text(PY_GUARD, encoding="utf-8")
        (guard / "net-guard.cjs").write_text(NODE_GUARD, encoding="utf-8")
        code_py, tail_py, _ = run([sys.executable, "-c", "import urllib.request; urllib.request.urlopen("
                                   "'https://api.atlassian.com', timeout=5)"], folder, offline_env(), 60)
        code_js, tail_js, _ = run(["node", "-e", "require('https').get('https://api.bitbucket.org').on('error', e => "
                                   "{ console.error(e.message); process.exit(3); })"], folder, offline_env(), 60)
        attempts = net_log.read_text(encoding="utf-8").split() if net_log.is_file() else []
        blocked = code_py != 0 and code_js != 0 and "api.atlassian.com" in attempts and "api.bitbucket.org" in attempts
        record(tr('ağ engeli sınaması'), blocked, tr('Atlassian ve Bitbucket istekleri engellendi ve kaydedildi') if blocked
               else tr('engel çalışmadı'), tail_py + tail_js)
        net_log.unlink(missing_ok=True)
        if not blocked:
            return finish(folder, steps, state, started, keep, removed, notes, history)
        record(tr('bulut kimlik bilgileri çıkarıldı'), True,
               tr('{0} değişken: {1}', len(removed), ', '.join(removed)) if removed else tr('ortamda yoktu'))

        repo = folder / "customer-repo"
        source = folder / "releases" / names["önceki"][0]
        for item in CUSTOMER:
            (repo / item).parent.mkdir(parents=True, exist_ok=True)
            (shutil.copytree if (source / item).is_dir() else shutil.copy2)(source / item, repo / item)
        git = ["git", "-c", "user.name=ArchGuard Rehearsal", "-c", "user.email=rehearsal@example.invalid",
               "-c", "commit.gpgsign=false", "-c", "core.autocrlf=false"]
        for args in (["init", "-q", "-b", "main"], ["add", "-A"], ["commit", "-qm", tr('Örnek müşteri deposu')],
                     ["checkout", "-qb", "pr/drop-currency"]):
            subprocess.run(git + args, cwd=repo, check=True, capture_output=True)
        contract = json.loads((repo / CHANGED).read_bytes())
        del contract["properties"]["currency"]
        contract["required"].remove("currency")
        (repo / CHANGED).write_text(json.dumps(contract, indent=2) + "\n", encoding="utf-8")
        subprocess.run(git + ["commit", "-qam", tr('PR: currency alanı kaldırıldı')], cwd=repo, check=True,
                       capture_output=True)
        record(tr('örnek PR hazır'), True, tr("{0} içinden zorunlu 'currency' alanı kaldırıldı", CHANGED))

        activate(names["önceki"][0], tr("kurulum"))
        first = analyse("1-onceki")
        activate(names["yeni"][0], tr('yükseltme'))
        upgraded = analyse("2-yeni")
        record(tr('yükseltme sonucu'), bool(upgraded),
               tr('önceki sürümle aynı karar') if comparable(upgraded) == comparable(first)
               else tr('karar önceki sürümden farklı; değişiklik CHANGELOG ile açıklanmalı'))
        activate(names["önceki"][0], tr('geri dönüş'))
        changed = tree_digest(folder / "releases" / names["önceki"][0], names["önceki"][1])
        record(tr('geri dönüş · eski kurulum bozulmadı'), not changed,
               tr('{0} dosya manifestle aynı', len(names['önceki'][1]['files'])) if not changed
               else tr('{0} dosya değişmiş: {1}', len(changed), ', '.join(changed[:5])))
        again = analyse("3-geri-donus")
        record(tr('geri dönüş · aynı sonuç'), comparable(again) == comparable(first),
               tr('ilk çalıştırmayla birebir aynı rapor') if comparable(again) == comparable(first)
               else tr('rapor ilk çalıştırmadan farklı'))
        attempts = net_log.read_text(encoding="utf-8").splitlines() if net_log.is_file() else []
        record(tr('analiz sırasında ağ girişimi yok'), not attempts,
               tr('0 girişim') if not attempts else tr('{0} girişim: {1}', len(attempts), ', '.join(attempts[:5])))
        return finish(folder, steps, state, started, keep, removed, notes, history)
    except Exception as error:  # report, do not hide, an unexpected failure of the rehearsal itself
        record(tr('prova beklenmedik hatayla durdu'), False, f"{error.__class__.__name__}: {error}")
        return finish(folder, steps, state, started, keep, removed, notes, history)


def finish(folder, steps, state, started, keep, removed, notes, history):
    if not keep:
        shutil.rmtree(folder, ignore_errors=True)
    return {"version": 1, "ok": state["ok"], "folder": str(folder) if keep else None,
            "seconds": round(time.time() - started, 1), "removedVariables": removed, "notes": notes,
            "history": history, "steps": steps}
