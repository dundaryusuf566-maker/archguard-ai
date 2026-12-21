"""Release candidate: pre-release checks, frozen record and signed decision (14.0).

    python tools/release_candidate.py preflight [--steps package,verify,...]
    python tools/release_candidate.py record
    python tools/release_candidate.py decide --by "Ad Soyad" --local yayınla|bekle --cloud bekle|kapsam-dışı \\
                                             --github bekle|kapsam-dışı [--note "..."]

``preflight`` (14.0.2) needs a clean working copy whose version is set everywhere. It builds the
package from the committed sources and then checks that package, in order:

    package     ZIP and SHA-256 from committed sources
    verify      unpack into a new folder and check digests, imports and critical files
    clean       full install and strict tests from the package itself (clean-check --package)
    readiness   local release checks on a 1,000-service workload
    load        cold and warm scan times against examples/ops-targets.json
    revoke      a revoked user's next request is refused (security demo)
    incidents   timeout, damaged cache, unknown quota, wrong team (incident drill)
    restore     backup, independent verification and restore (restore drill)
    rollback    install previous and new package side by side, switch back (handover)

Results go to lab-local/release/<version>/preflight.json. If any step fails, the result says the
release may only cover what was verified locally.

``record`` (14.0.1) freezes the candidate: commit, dependency lock digests, test summary, package
digests, pre-release results, drills and the open known limits, in lab-local/release/<version>/
record.json and record.md. It refuses a package whose manifest names another version or commit,
and lists any other ZIP in lab-local/release as not part of this candidate.

``decide`` (14.0.5) records the owner's decision separately for the local tool, the cloud
integrations and GitHub support, bound to the record's digest. It changes nothing else: no tag,
no push, no deployment.
"""
__import__("sys").path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parents[1]))  # i18n is in the project root
from i18n import tr
import argparse
import hashlib
import json
import re
import subprocess
import sys
import time
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT))
import release_package  # noqa: E402

PY = sys.executable
STEPS = ("package", "verify", "clean", "readiness", "load", "revoke", "incidents", "restore", "rollback")
LABELS = dict(package=tr('Paket'), verify=tr('Paket doğrulama'), clean="Temiz kurulum (paketten)", readiness=tr('Hazırlık'),
              load=tr('Ölçek ve süre'), revoke="Yetki iptali", incidents=tr('Kesinti senaryoları'),
              restore=tr('Yedek ve geri yükleme'), rollback=tr('Sürüm geri alma (devir provası)'))
LOCKS = ("package-lock.json", "forge/package-lock.json", "jira-graph/package-lock.json")
CHOICES = dict(local=("yayınla", "bekle"), cloud=("bekle", "kapsam-dışı"), github=("bekle", "kapsam-dışı"))  # i18n: data
# What each feature rests on, and whether it was ever exercised live.
FEATURES = (
    (tr('Sözleşme ve etki analizi (6 dil)'), ("clean", "readiness"), tr('gerekmez')),
    (tr('Mimari politika, geçmiş ve geri alma'), ("clean",), tr('gerekmez')),
    (tr('PR özeti, kanıt ve düzeltme önizlemesi'), ("clean",), tr('gerekmez')),
    (tr('Şifreli kasa, oturumlar ve yetki iptali'), ("revoke", "restore"), tr('gerekmez')),
    (tr('Saklama ve kuruluş yalıtımı'), ("clean",), tr('gerekmez')),
    (tr('Kuyruk, kota ve olay kılavuzu'), ("incidents", "restore", "load"), tr('gerekmez')),
    (tr('Paket, kurulum ve sürüm geri alma'), ("package", "verify", "clean", "rollback"), tr('gerekmez')),
    (tr('Bitbucket PR doğrulaması ve Forge'), ("clean",), tr('canlı doğrulanmadı (B2)')),
    (tr('Teamwork Graph ve Jira kayıtları'), ("clean",), tr('canlı doğrulanmadı (J2)')),
    (tr('Confluence ADR ve Rovo taslakları'), ("clean",), tr('canlı doğrulanmadı (C2)')),
    (tr('GitHub uyarlaması'), (), tr('yok (15.0)')),
)


def git(*args):
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, encoding="utf-8",
                          check=True).stdout.strip()


def version():
    return release_package.versions(ROOT)["package.json"]


def folder(ver):
    return ROOT / "lab-local" / "release" / ver


def sha(data):
    return hashlib.sha256(data).hexdigest()


def run(command, timeout=3600):
    began = time.time()
    try:
        out = subprocess.run(command, cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace",
                             timeout=timeout, env=dict(__import__("os").environ, PYTHONIOENCODING="utf-8"))
        code, text = out.returncode, (out.stdout + out.stderr)
    except subprocess.TimeoutExpired:
        code, text = -1, tr('zaman aşımı')
    return code, text.strip().splitlines()[-8:], round(time.time() - began, 1)


def preflight(steps=STEPS):
    problems = release_package.version_problems(ROOT)
    if git("status", "--porcelain", "--untracked-files=no"):
        problems.append(tr("commit'lenmemiş değişiklik var"))
    if problems:
        raise ValueError(tr('Ön kontrol başlamadı: ') + "; ".join(problems))
    ver, head = version(), git("rev-parse", "HEAD")
    out = folder(ver)
    out.mkdir(parents=True, exist_ok=True)
    zip_path = ROOT / "lab-local" / "release" / f"ArchGuard-AI-{ver}.zip"
    release = [PY, str(ROOT / "tools/release.py")]
    commands = dict(
        package=release + ["package", "--json-out", str(out / "package.json")],
        verify=release + ["verify-package", str(zip_path), "--json-out", str(out / "verify.json")],
        clean=release + ["clean-check", "--package", str(zip_path), "--json-out", str(out / "clean-check.json")],
        readiness=[PY, str(ROOT / "tools/project.py"), "readiness"],
        load=[PY, str(ROOT / "tools/load_profile.py"), "--repeats", "3", "--out", str(out / "load-report.json")],
        revoke=[PY, str(ROOT / "tools/security_demo.py")],
        incidents=[PY, str(ROOT / "tools/incident_drill.py")],
        restore=[PY, str(ROOT / "tools/restore_drill.py")],
        rollback=release + ["handover", "--package", str(zip_path), "--json-out", str(out / "handover.json")],
    )
    rows = []
    for step in steps:
        print(f"  … {LABELS[step]}", flush=True)
        code, tail, seconds = run(commands[step])
        passed = code == 0
        note = ""
        if step == "revoke" and passed:
            data = json.loads((ROOT / "lab-local/security.json").read_text(encoding="utf-8"))
            passed = data.get("sessions", {}).get("revokedUserNextRequest") == "refused"
            note = tr('kaldırılan kullanıcının sonraki isteği reddedildi') if passed else tr('iptal doğrulanamadı')
        rows.append(dict(step=step, label=LABELS[step], passed=passed, exit=code, seconds=seconds, note=note,
                         tail=[] if passed else tail))
        print(tr('  {0} {1} · {2} sn', '✓' if passed else '✗', LABELS[step], seconds) + (f" · {note}" if note else ""))
        for line in ([] if passed else tail[-4:]):
            print("      " + line)
        if step in ("package", "verify") and not passed:
            break  # nothing after this is meaningful without a verified package
    failed = [r["label"] for r in rows if not r["passed"]]
    missing = [LABELS[s] for s in STEPS if s not in {r["step"] for r in rows}]
    result = dict(version=ver, commit=head, at=int(time.time()), steps=rows,
                  status="tam" if not failed and not missing else "yalnızca doğrulanmış yerel kapsam",  # i18n: data
                  failed=failed, notRun=missing)
    (out / "preflight.json").write_text(json.dumps(result, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(tr('Sonuç · {0}', result['status']) + (tr(' · başarısız: {0}', ', '.join(failed)) if failed else "")
          + (tr(' · çalışmadı: {0}', ', '.join(missing)) if missing else ""))
    return result


def open_limits(text):
    head, _, closed = text.partition("\n## Kapandı")
    row = re.compile(r"^\| ([A-Z]\d+[a-z]?) \| ([^|]+)\|", re.M)
    return ([dict(id=m.group(1), text=m.group(2).strip()) for m in row.finditer(head)],
            [m.group(1) for m in row.finditer(closed)])


def load_json(path):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def record():
    ver, head = version(), git("rev-parse", "HEAD")
    out = folder(ver)
    pre = load_json(out / "preflight.json")
    if not pre:
        raise ValueError(tr('Önce: python tools/release_candidate.py preflight'))
    if pre["commit"] != head:
        raise ValueError(tr('Ön kontrol {0} için yapıldı, HEAD {1}; ön kontrolü yeniden çalıştırın', pre['commit'][:12], head[:12]))
    if git("status", "--porcelain", "--untracked-files=no"):
        raise ValueError(tr("Commit'lenmemiş değişiklik var"))
    zip_path = ROOT / "lab-local" / "release" / f"ArchGuard-AI-{ver}.zip"
    if not zip_path.is_file():
        raise ValueError(tr('Paket yok: {0}', zip_path.name))
    with zipfile.ZipFile(zip_path) as bundle:
        name = next(n for n in bundle.namelist() if n.endswith("/" + release_package.MANIFEST))
        manifest = json.loads(bundle.read(name))
    if (manifest["version"], manifest["commit"]) != (ver, head):
        raise ValueError(tr('Paket {0} · {1} için; aday {2} · {3}', manifest['version'], manifest['commit'][:12], ver, head[:12]))
    others = sorted(p.relative_to(ROOT).as_posix() for p in (ROOT / "lab-local" / "release").rglob("*.zip")
                    if p != zip_path)
    locks = {}
    for path in LOCKS + tuple(sorted(git("ls-files", "requirements-*.txt").split())):
        try:
            locks[path] = sha(subprocess.run(["git", "show", f"HEAD:{path}"], cwd=ROOT, capture_output=True,
                                             check=True).stdout)
        except subprocess.CalledProcessError:
            locks[path] = None
    clean = load_json(out / "clean-check.json") or {}
    strict = load_json(ROOT / "lab-local/strict-tests.json") or {}
    limits, closed = open_limits((ROOT / "docs/Bilinen-Sinirlar.md").read_text(encoding="utf-8"))
    drills = {}
    for key, path in (("incidents", "lab-local/incident-drill.json"), ("restore", "lab-local/restore-drill.json"),
                      ("isolation", "lab-local/isolation.json"), ("pilot", "lab-local/pilot/report.json")):
        data = load_json(ROOT / path)
        if data is not None:
            drills[key] = dict(file=path, at=data.get("at"), passed=data.get("passed"))
            if key == "pilot":
                drills[key]["gates"] = {k: v["state"] for k, v in data["gates"].items()}
    passed = {row["step"] for row in pre["steps"] if row["passed"]}
    features = [dict(feature=name, evidence=[LABELS[s] for s in steps],
                     local=tr('doğrulandı') if steps and set(steps) <= passed else tr('eksik kanıt') if steps else "—",
                     live=live) for name, steps, live in FEATURES]
    rec = dict(version=ver, commit=head, commitDate=manifest["commitDate"], frozenAt=int(time.time()),
               package=dict(zip=zip_path.name, sha256=sha(zip_path.read_bytes()), contentDigest=manifest["contentDigest"],
                            files=manifest["fileCount"]),
               otherPackages=others, locks=locks,
               tests=dict(cleanInstall=[dict(step=s["step"], passed=s["passed"]) for s in clean.get("steps", [])],
                          strictLocal=dict(at=strict.get("at"), tests=strict.get("tests"), passed=strict.get("passed"))),
               preflight=dict(status=pre["status"], failed=pre["failed"], notRun=pre["notRun"],
                              steps=[dict(step=r["step"], passed=r["passed"], seconds=r["seconds"]) for r in pre["steps"]]),
               drills=drills, features=features, openLimits=limits, closedLimits=closed)
    rec["digest"] = sha(json.dumps(rec, ensure_ascii=False, sort_keys=True).encode())
    (out / "record.json").write_text(json.dumps(rec, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    (out / "record.md").write_text(markdown(rec), encoding="utf-8")
    print(markdown(rec))
    return rec


def markdown(rec):
    lines = [tr('# ArchGuard AI {0} · Sürüm kaydı', rec['version']), "",
             f"- Commit: `{rec['commit']}` ({rec['commitDate']})",
             tr('- Paket: `{0}` · {1} dosya', rec['package']['zip'], rec['package']['files']),
             f"- ZIP SHA-256: `{rec['package']['sha256']}`",
             tr('- İçerik özeti: `{0}`', rec['package']['contentDigest']),
             tr('- Kayıt özeti: `{0}`', rec['digest']), "",
             tr('## Yayın öncesi doğrulama'), "", tr('Durum: **{0}**', rec['preflight']['status']), ""]
    lines += [tr('- {0} {1} · {2} sn', '✓' if s['passed'] else '✗', LABELS[s['step']], s['seconds']) for s in rec["preflight"]["steps"]]
    lines += [tr('- – {0} · çalışmadı', name) for name in rec["preflight"]["notRun"]]
    lines += ["", tr('## Özellikler'), "", tr('| Özellik | Yerel | Canlı | Kanıt |'), "|---|---|---|---|"]
    lines += [f"| {f['feature']} | {f['local']} | {f['live']} | {', '.join(f['evidence']) or '—'} |" for f in rec["features"]]
    lines += ["", tr('## Bağımlılık kilitleri'), ""]
    lines += [f"- `{path}` · {digest[:16] + '…' if digest else tr('yok')}" for path, digest in rec["locks"].items()]
    if rec["otherPackages"]:
        lines += ["", tr('## Bu adaya ait olmayan paketler'), ""]
        lines += [f"- `{name}`" for name in rec["otherPackages"]]
    lines += ["", tr('## Açık bilinen sınırlar ({0})', len(rec['openLimits'])), ""]
    lines += [f"- **{item['id']}** {item['text'][:140]}" for item in rec["openLimits"]]
    if rec.get("decision"):
        d = rec["decision"]
        lines += ["", tr('## Karar'), "", tr('- Yerel araç: {0}', d['local']), tr('- Bulut entegrasyonları: {0}', d['cloud']),
                  tr('- GitHub desteği: {0}', d['github']), tr('- İmza: {0} · {1}', d['by'], time.strftime('%Y-%m-%d %H:%M', time.localtime(d['at'])))
                  + (f" · {d['note']}" if d.get("note") else "")]
    return "\n".join(lines) + "\n"


def decide(by, local, cloud, github, note=""):
    ver = version()
    path = folder(ver) / "record.json"
    rec = load_json(path)
    if not rec:
        raise ValueError(tr('Önce: python tools/release_candidate.py record'))
    if not by.strip():
        raise ValueError(tr('İmza için ad gerekli'))
    body = {k: v for k, v in rec.items() if k not in ("digest", "decision")}
    if sha(json.dumps(body, ensure_ascii=False, sort_keys=True).encode()) != rec["digest"]:
        raise ValueError(tr("Kayıt dosyası değiştirilmiş; 'record' komutunu yeniden çalıştırın"))
    if local == "yayınla" and rec["preflight"]["status"] != "tam":
        raise ValueError(tr("Yayın öncesi doğrulama tam değil; yerel araç için yalnızca 'bekle' seçilebilir"))
    rec["decision"] = dict(local=local, cloud=cloud, github=github, by=by.strip(), note=note, at=int(time.time()),
                           recordDigest=rec["digest"],
                           meaning=tr('Bu karar etiket, push, Forge dağıtımı veya duyuru yapmaz; her biri ayrı onay ister.'))
    path.write_text(json.dumps(rec, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    (path.parent / "record.md").write_text(markdown(rec), encoding="utf-8")
    print(tr('Karar kaydedildi · yerel araç {0} · bulut {1} · GitHub {2} · {3}', local, cloud, github, by))
    return rec


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = parser.add_subparsers(dest="command", required=True)
    pre = sub.add_parser("preflight")
    pre.add_argument("--steps", default=",".join(STEPS))
    sub.add_parser("record")
    dec = sub.add_parser("decide")
    dec.add_argument("--by", required=True)
    for key, values in CHOICES.items():
        dec.add_argument("--" + key, required=True, choices=values)
    dec.add_argument("--note", default="")
    args = parser.parse_args(argv)
    try:
        if args.command == "preflight":
            steps = [s for s in args.steps.split(",") if s]
            unknown = set(steps) - set(STEPS)
            if unknown:
                raise ValueError(tr('Bilinmeyen adım: ') + ", ".join(sorted(unknown)))
            return 0 if preflight(steps)["status"] == "tam" else 1
        if args.command == "record":
            record()
            return 0
        decide(args.by, args.local, args.cloud, args.github, args.note)
        return 0
    except (ValueError, OSError, StopIteration) as error:
        print(error, file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
