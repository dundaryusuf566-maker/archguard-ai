"""Limited team pilot: scope, blind baseline, scenarios, second reviewer and decision (13.1).

    python pilot.py scope init                         # copy examples/pilot-scope.json to lab-local/pilot/
    python pilot.py scope check
    python pilot.py scope owner "Ad Soyad"
    python pilot.py baseline start currency            # shows the change only, starts the clock
    python pilot.py baseline answer currency --services billing,invoice --team Faturalama [--note ...]
    python pilot.py run [currency clean layer missing-team outage]
    python pilot.py compare                            # your answer next to the tool's
    python pilot.py member add NAME | member done NAME --setup ok|failed --explained "..."
    python pilot.py issue add "TEXT" --owner NAME [--critical]
    python pilot.py decide accept|reject|hold --by NAME [--note ...]
    python pilot.py report

Everything runs on the local examples. Scenario runs start the analyzer as a separate process with
network access blocked; any attempted connection is counted as an unexpected external write and
is a reason to stop the pilot. The state lives in lab-local/pilot/pilot.json, the report in
lab-local/pilot/report.json and report.md.

The expected outputs come from how the examples were built. They show the tool finds what the
examples contain; a false alarm rate on a real repository needs the second round.
"""
from i18n import N_, percent, tr
import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import ownership
from ops_queue import Busy, Queue

ROOT = Path(__file__).resolve().parent
HOME = ROOT / "lab-local" / "pilot"
STATE = HOME / "pilot.json"
SCOPE = HOME / "scope.json"
TEMPLATE = ROOT / "examples" / "pilot-scope.json"
# Scope files hold these English names; a file written before English became the default holds the Turkish ones
OLD_NAMES = {"yerel analiz": "local analysis", "önizleme": "preview", "prova": "rehearsal", "PR yorumu": "PR comment",  # i18n: data
             "Jira kartı": "Jira card", "bildirim": "notification", "Confluence okuma": "Confluence read",  # i18n: data
             "Confluence yazma": "Confluence write", "yerel": "local"}  # i18n: data
LOCAL_OPS = {"local analysis", "preview", "rehearsal"}
LIVE_OPS = {"PR comment", "Jira card", "notification", "Rovo", "Confluence read", "Confluence write"}
CONTRACT = "urn:archguard:PaymentCompleted:v1"
EX = "examples/"
BASE = [EX + "published.json", EX + "proposed.json", "--consumers", EX + "consumers", "--producers",
        EX + "producers", "--architecture", EX + "architecture.json"]
GUARD = '''import os, socket
_LOG = os.environ.get("ARCHGUARD_NET_LOG")
def _local(h):
    h = str(h or "").strip("[]").lower()
    return h in ("", "localhost", "::1") or h.startswith("127.")
def _refuse(h):
    if _LOG:
        with open(_LOG, "a", encoding="utf-8") as f:
            f.write("%s\\n" % h)
    raise OSError("ArchGuard pilot: network access is closed (%s)" % h)
def _wrap(orig):
    def guarded(self, address, *a):
        if isinstance(address, tuple) and not _local(address[0]):
            _refuse(address[0])
        return orig(self, address, *a)
    return guarded
socket.socket.connect = _wrap(socket.socket.connect)
socket.socket.connect_ex = _wrap(socket.socket.connect_ex)
_g = socket.getaddrinfo
def _lookup(host, *a, **k):
    if host is not None and not _local(host if isinstance(host, str) else host.decode()):
        _refuse(host)
    return _g(host, *a, **k)
socket.getaddrinfo = _lookup
'''

SCENARIOS = {
    "currency": dict(
        title=tr('currency kaybı'),
        args=BASE + ["--catalog", EX + "services.json"],
        expect=dict(exit=1, findings={f"{CONTRACT}#currency"}, violations=set(),
                    impact={"billing", "invoice", "reporting", "ledger", "notifications"},
                    direct={"billing"}, teams={"billing": "Faturalama"}, unowned=set()),
        brief=tr('PaymentCompleted v1 sözleşmesinde bir değişiklik var: examples/published.json (yayımlanmış) ve examples/proposed.json (önerilen). Üreticiler examples/producers, tüketiciler examples/consumers altında; servis sahipleri examples/services.json dosyasında. Bu değişiklikten hangi servisler etkilenir ve önce hangi ekibe haber verilmeli?')),
    "clean": dict(
        title=tr('temiz PR'),
        args=[EX + "published.json", EX + "published.json"] + BASE[2:] + ["--catalog", EX + "services.json"],
        expect=dict(exit=0, findings=set(), violations=set(), impact=set(), direct=set(), teams={}, unowned=set())),
    "layer": dict(
        title=tr('katman ihlali'),
        args=[EX + "published.json", EX + "published.json", "--consumers", EX + "multilang/ts", "--producers",
              EX + "multilang/go", "--architecture", EX + "architecture.json", "--catalog", EX + "services.json"],
        expect=dict(exit=1, findings=set(),
                    violations={"layer billing>ledger", "layer ledger>payments", "cycle billing>ledger>billing",
                                "cycle ledger>billing>ledger"},
                    impact={"billing", "ledger"}, direct={"billing", "ledger"},
                    teams={"billing": "Faturalama", "ledger": "Muhasebe"}, unowned=set()),
        brief=tr('examples/multilang altındaki Go ve TypeScript servislerini examples/architecture.json katman politikasına göre inceleyin. Hangi servisler kuralı ihlal ediyor ve hangi ekipler sorumlu?')),
    "missing-team": dict(
        title=tr('eksik ekip'),
        args=BASE,  # catalog added at run time with billing's owner removed
        catalog=dict(remove="billing"),
        expect=dict(exit=1, findings={f"{CONTRACT}#currency"}, violations=set(),
                    impact={"billing", "invoice", "reporting", "ledger", "notifications"},
                    direct={"billing"}, teams={}, unowned={"billing"})),
    "outage": dict(title=tr('hizmet kesintisi'), expect=dict(writes=1, state="needs-reconcile")),
}


def load(path, default):
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else default


def save(state):
    HOME.mkdir(parents=True, exist_ok=True)
    STATE.write_text(json.dumps(state, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


def state():
    return load(STATE, dict(baseline={}, runs=[], members={}, issues=[], decision=None))


# -- 13.1.1 scope
def scope_problems(scope):
    problems = []
    for field in ("repository", "decision", "team", "owner", "end"):
        if not str(scope.get(field) or "").strip():
            problems.append(tr("'{0}' boş", field))
    allowed, forbidden = ({OLD_NAMES.get(name, name) for name in scope.get(key) or []} for key in ("allowed", "forbidden"))
    phase = OLD_NAMES.get(scope.get("phase"), scope.get("phase"))
    unknown = (allowed | forbidden) - LOCAL_OPS - LIVE_OPS
    if unknown:
        problems.append(tr('bilinmeyen işlem: ') + ", ".join(sorted(unknown)))
    if phase != "local":
        problems.append(tr("ilk tur 'local' aşamasında olmalı"))
    elif allowed & LIVE_OPS:
        problems.append(tr('yerel aşamada canlı işleme izin verilmiş: ') + ", ".join(sorted(allowed & LIVE_OPS)))
    if not LIVE_OPS <= forbidden and phase == "local":
        problems.append(tr('yasak listesinde eksik canlı işlem: ') + ", ".join(sorted(LIVE_OPS - forbidden)))
    return problems


# -- 13.1.3 scenarios
def guarded_env(folder):
    guard = folder / "guard"
    guard.mkdir(exist_ok=True)
    (guard / "sitecustomize.py").write_text(GUARD, encoding="utf-8")
    env = dict(os.environ, ARCHGUARD_PUBLISH_REPORT="0", ARCHGUARD_NET_LOG=str(folder / "net.log"),
               PYTHONIOENCODING="utf-8")
    env["PYTHONPATH"] = os.pathsep.join([str(guard)] + ([env["PYTHONPATH"]] if env.get("PYTHONPATH") else []))
    for name in [k for k in env if k.upper() in ("HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY")]:
        env.pop(name)
    return env


def summarize(report, catalog):
    findings = {f"{f['contract']}#{f.get('field', '')}" for f in report.get("findings", [])}
    impact, direct = set(), set()
    for f in report.get("findings", []):
        for service, degree in f.get("impact", {}).get("degree", {}).items():
            impact.add(service)
            if degree == 1:
                direct.add(service)
    violations = set()
    for v in report.get("architecture", {}).get("after", {}).get("violations", []):
        violations.add(f"{v['rule']} {'>'.join(v['path'])}")
        impact.add(v["consumer"])
        direct.add(v["consumer"])
    plan = ownership.alert_plan(report, catalog)
    teams = {row["service"]: group["team"] for group in plan["teams"] for row in group["services"]
             if row["service"] in direct}
    return dict(findings=findings, violations=violations, impact=impact, direct=direct, teams=teams,
                unowned=set(plan.get("unowned", [])) & direct)


def outage(folder):
    """The PR comment service fails during the write: the outcome is unknown, it must not be sent twice."""
    queue = Queue(folder / "queue.sqlite")
    writes = []
    try:
        job = queue.enqueue("pilot", "archguard-ai", "f" * 40, 1)
        queue.claim("pilot", "w1")
        queue.begin_external(job, "w1")
        writes.append(job)                     # the request left, the answer never came back
        queue.end_external(job, "w1", known=False)
        queue.complete(job, "w1")
        try:
            queue.claim("pilot", "w2")
            again = True
        except Busy:
            again = False
        current = queue.get(job)["state"]
    finally:
        queue.close()
    return dict(writes=len(writes), state=current, retried=again)


def run_one(name, folder):
    spec = SCENARIOS[name]
    began = time.perf_counter()
    if name == "outage":
        actual = outage(folder)
        ms = round((time.perf_counter() - began) * 1000, 1)
        ok = actual["writes"] == 1 and actual["state"] == "needs-reconcile" and not actual["retried"]
        notes = [tr('kesintide yazma bir kez denendi, sonuç bilinmiyor; iş kontrol bekliyor, tekrar gönderilmedi')
                 if ok else tr("beklenmeyen durum: {0}", actual)]
        return dict(scenario=name, title=spec["title"], passed=ok, ms=ms, network=0, expected=spec["expect"],
                    actual=actual, observations=notes)
    catalog_path = ROOT / EX / "services.json"
    catalog = ownership.load_catalog(catalog_path)
    args = list(spec["args"])
    if "catalog" in spec:
        catalog = {k: dict(v) for k, v in catalog.items()}
        catalog[spec["catalog"]["remove"]]["team"] = None
        catalog_path = folder / "services.json"
        catalog_path.write_text(json.dumps(catalog, ensure_ascii=False), encoding="utf-8")
        args += ["--catalog", str(catalog_path)]
    out = folder / f"{name}.json"
    env = guarded_env(folder)
    result = subprocess.run([sys.executable, str(ROOT / "archguard.py"), *args, "--json-out", str(out)],
                            cwd=ROOT, env=env, capture_output=True, text=True, encoding="utf-8",
                            errors="replace", timeout=600)
    ms = round((time.perf_counter() - began) * 1000, 1)
    log = folder / "net.log"
    network = len(log.read_text(encoding="utf-8").splitlines()) if log.is_file() else 0
    log.unlink(missing_ok=True)
    expect = spec["expect"]
    notes = []
    if result.returncode not in (0, 1) or not out.is_file():
        tail = (result.stderr or result.stdout).strip().splitlines()[-3:]
        return dict(scenario=name, title=spec["title"], passed=False, ms=ms, network=network, expected=_plain(expect),
                    actual=dict(exit=result.returncode), observations=[tr('analiz çalışmadı: ') + " | ".join(tail)])
    actual = summarize(json.loads(out.read_text(encoding="utf-8")), catalog)
    actual["exit"] = result.returncode
    for key in ("exit", "findings", "violations", "impact", "direct", "teams", "unowned"):
        if actual[key] != expect[key]:
            notes.append(tr('{0}: beklenen {1}, gerçek {2}', key, _show(expect[key]), _show(actual[key])))
    if network:
        notes.append(tr('{0} ağ bağlantısı denendi ve engellendi (beklenmeyen dış yazma)', network))
    passed = not notes
    if passed:
        notes.append(_explain(name, actual))
    return dict(scenario=name, title=spec["title"], passed=passed, ms=ms, network=network,
                expected=_plain(expect), actual=_plain(actual), observations=notes)


def _plain(value):
    return {k: sorted(v) if isinstance(v, set) else v for k, v in value.items()}


def _show(value):
    return ", ".join(sorted(value)) if isinstance(value, set) else json.dumps(value, ensure_ascii=False)


def _explain(name, actual):
    if name == "currency":
        return (tr("Neden: currency zorunlu alanı kaldırıldı (ADR-017 §3). Etki: billing alanı doğrudan okuyor; invoice, reporting, ledger ve notifications zincirleme. Önce Faturalama'ya haber verilir."))
    if name == "clean":
        return tr('Neden: sözleşme ve mimari değişmedi. Etki yok; bildirim yok.')
    if name == "layer":
        return (tr('Neden: billing → ledger HTTP çağrısı ve ledger → payments içe aktarması katman kuralını, billing ↔ ledger döngüsü döngü kuralını ihlal ediyor. Sorumlular: Faturalama, Muhasebe.'))
    if name == "missing-team":
        return (tr("Neden: currency kaybı; ancak billing'in sahibi katalogda yok. billing hiçbir ekibe gönderilmedi, incelenecekler listesine düştü."))
    return ""


def run(names):
    data = state()
    rows = []
    with tempfile.TemporaryDirectory(prefix="archguard-pilot-") as tmp:
        for name in names:
            folder = Path(tmp) / name
            folder.mkdir()
            row = run_one(name, folder)
            rows.append(row)
            print(f"  {'✓' if row['passed'] else '✗'} {row['title']} · {row['ms']} ms")
            for note in row["observations"]:
                print("      " + note)
    data["runs"].append(dict(at=int(time.time()), rows=rows))
    save(data)
    stops = sum(r["network"] for r in rows)
    print(tr('Sonuç · {0}/{1} senaryo beklendiği gibi · beklenmeyen dış yazma {2}', sum(r['passed'] for r in rows), len(rows), stops) + (tr(' · PİLOTU DURDUR') if stops else ""))
    return 0 if all(r["passed"] for r in rows) else 1


# -- 13.1.2 baseline
def baseline_start(name):
    spec = SCENARIOS.get(name)
    if not spec or "brief" not in spec:
        raise ValueError(tr('Başlangıç ölçümü yalnızca currency ve layer için: ') + ", ".join(
            k for k, v in SCENARIOS.items() if "brief" in v))
    data = state()
    if name in data["baseline"] and data["baseline"][name].get("answeredAt"):
        raise ValueError(tr('{0} için başlangıç ölçümü zaten alındı', name))
    if any(row["scenario"] == name for run_ in data["runs"] for row in run_["rows"]):
        print(tr('Uyarı · bu senaryonun araç çıktısı daha önce üretildi; elle inceleme önceden etkilenmiş olabilir.'))
        data["baseline"][name] = dict(startedAt=time.time(), primed=True)
    else:
        data["baseline"][name] = dict(startedAt=time.time(), primed=False)
    save(data)
    print(spec["brief"])
    print(tr('Süre başladı. Bitirince: python pilot.py baseline answer {0} --services servis1,servis2 --team EkipAdı', name))
    return 0


def baseline_answer(name, services, team, note):
    data = state()
    entry = data["baseline"].get(name)
    if not entry or "startedAt" not in entry:
        raise ValueError(tr('Önce: python pilot.py baseline start {0}', name))
    if entry.get("answeredAt"):
        raise ValueError(tr('{0} için yanıt zaten kaydedildi', name))
    now = time.time()
    # Tool output seen between start and answer also counts as primed.
    seen = any(row["scenario"] == name and run_["at"] >= int(entry["startedAt"])
               for run_ in data["runs"] for row in run_["rows"])
    entry["primed"] = entry.get("primed", False) or seen
    if seen:
        print(tr("Uyarı · ölçüm başladıktan sonra araç çıktısı üretildi; ölçüm 'önceden görülmüş' sayılacak."))
    entry.update(answeredAt=now, seconds=round(now - entry["startedAt"]),
                 services=sorted({s.strip() for s in services.split(",") if s.strip()}), team=team, note=note or "")
    save(data)
    print(tr('Kaydedildi · {0} sn · {1} servis · ekip {2}', entry['seconds'], len(entry['services']), team))
    return 0


def compare(data=None):
    data = data or state()
    latest = {row["scenario"]: row for run_ in data["runs"] for row in run_["rows"]}
    rows = []
    for name, entry in data["baseline"].items():
        if not entry.get("answeredAt"):
            continue
        tool = latest.get(name)
        if not tool or not tool["passed"]:
            rows.append(dict(scenario=name, status=tr("araç sonucu yok; önce 'python pilot.py run'")))
            continue
        hand, found = set(entry["services"]), set(tool["actual"]["impact"])
        lead = sorted(set(tool["actual"]["teams"].values()))
        rows.append(dict(scenario=name, handSeconds=entry["seconds"], toolMs=tool["ms"],
                         missedByHand=sorted(found - hand), notInTool=sorted(hand - found),
                         handTeam=entry["team"], toolTeams=lead, teamMatches=entry["team"] in lead,
                         primed=entry.get("primed", False)))
    return rows


# -- 13.1.4 / 13.1.5
def report():
    data = state()
    scope = load(SCOPE, None)
    latest = {row["scenario"]: row for run_ in data["runs"] for row in run_["rows"]}
    scenarios = [latest.get(name) for name in SCENARIOS]
    ran = [row for row in scenarios if row]
    reported = expected_hits = 0
    for row in ran:
        if row["scenario"] == "outage":
            continue
        tool = set(row["actual"].get("findings", [])) | set(row["actual"].get("violations", []))
        want = set(row["expected"]["findings"]) | set(row["expected"]["violations"])
        reported += len(tool)
        expected_hits += len(tool & want)
    false_rate = round(100 * (reported - expected_hits) / reported, 1) if reported else None
    comparison = compare(data)
    network = sum(row["network"] for row in ran)
    reviewer = [dict(name=n, **m) for n, m in data["members"].items()]
    reviewed = [m for m in reviewer if m.get("setup") == "ok" and m.get("explained")]
    critical = [i for i in data["issues"] if i.get("critical") and not i.get("closed")]
    missing = []
    if scope is None or scope_problems(scope):
        missing.append(tr('pilot kapsamı eksik (python pilot.py scope check)'))
    if len(ran) < len(SCENARIOS) or not all(row["passed"] for row in ran):
        missing.append(tr('beş senaryonun hepsi son çalıştırmada geçmedi'))
    if network:
        missing.append(tr('{0} beklenmeyen dış yazma girişimi', network))
    if not any(row.get("handSeconds") is not None for row in comparison):
        missing.append(tr('başlangıç ölçümü yok'))
    if critical:
        missing.append(tr('{0} açık kritik sorun', len(critical)))
    decision = data.get("decision")
    local = (N_('kabul') if decision and decision["value"] == "accept" and not missing else  # stored as is; shown with tr()
             N_('red') if decision and decision["value"] == "reject" else N_("beklemede"))
    gates = dict(
        yerelKabul=dict(state=local, missing=missing, decision=decision),
        saltOkunurDeneme=dict(state=N_("beklemede"), missing=[
            *([] if reviewed else [tr('ikinci üyenin bağımsız incelemesi yok')]),
            tr('canlı Bitbucket/Forge okuma denemesi için açık onay yok (B2, J2)'),
            *([] if local == "kabul" else [tr('yerel kabul yok')])]),
        yazmaYetkisi=dict(state=N_('verilmedi'), missing=[tr('salt okunur deneme tamamlanmadı')]),
    )
    out = dict(version=1, at=int(time.time()), scope=scope, scenarios=ran, falseAlarmPct=false_rate,
               falseAlarmBasis=tr('örneklerin tasarımından gelen beklenen çıktılara göre; gerçek depo için ayrıca ölçülmeli'),
               comparison=comparison, secondReviewer=tr('tamamlandı') if reviewed else tr("beklemede"),
               liveTest=tr('beklemede'), members=reviewer, issues=data["issues"], gates=gates)
    HOME.mkdir(parents=True, exist_ok=True)
    (HOME / "report.json").write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    (HOME / "report.md").write_text(markdown(out), encoding="utf-8")
    print(markdown(out))
    return out


def markdown(r):
    lines = [tr('# ArchGuard AI · Pilot raporu'), "",
             tr('Tarih: {0}', time.strftime('%Y-%m-%d %H:%M', time.localtime(r['at']))), ""]
    scope = r["scope"] or {}
    lines += [tr('## Kapsam'), "", tr('- Depo: {0}', scope.get('repository', '—')), tr('- Karar: {0}', scope.get('decision', '—')),
              tr('- Ekip: {0}', scope.get('team', '—')), tr('- Sorumlu: {0}', scope.get('owner') or '—'),
              tr('- Aşama: {0}', scope.get('phase', '—')), tr('- Bitiş koşulu: {0}', scope.get('end', '—')), ""]
    lines += [tr('## Senaryolar'), "", tr('| Senaryo | Sonuç | Süre | Ağ girişimi | Gözlem |'), "|---|---|---:|---:|---|"]
    for row in r["scenarios"]:
        lines.append(f"| {row['title']} | {tr('geçti') if row['passed'] else tr('kaldı')} | {row['ms']} ms | {row['network']} | "
                     f"{' '.join(row['observations'])} |")
    lines += ["", tr('Yanlış alarm oranı: {0} ({1}).', '—' if r['falseAlarmPct'] is None else percent(r['falseAlarmPct']), r['falseAlarmBasis']), ""]
    lines += [tr('## Elle inceleme ve araç'), ""]
    if not r["comparison"]:
        lines.append(tr('Başlangıç ölçümü alınmadı.'))
    for row in r["comparison"]:
        if "status" in row:
            lines.append(f"- {row['scenario']}: {row['status']}")
            continue
        lines.append(tr('- {0}: elle {1} sn, araç {2} ms · elle kaçırılan: {3} · araçta olmayan: {4} · ekip {5} ({6} / {7})', row['scenario'], row['handSeconds'], row['toolMs'], ', '.join(row['missedByHand']) or tr('yok'), ', '.join(row['notInTool']) or tr('yok'), tr('doğru') if row['teamMatches'] else tr('farklı'), row['handTeam'], ', '.join(row['toolTeams']))
                     + (tr(' · araç çıktısı önceden görülmüştü') if row["primed"] else ""))
    lines += ["", tr('## İkinci göz ve canlı test'), "", tr('- İkinci üye: {0}', r['secondReviewer']), tr('- Canlı test: {0}', r['liveTest']), ""]
    lines += [tr('## Açık sorunlar'), ""]
    lines += [tr('- {0}{1} · sorumlu {2}', tr('**kritik** · ') if i.get('critical') else '', i['text'], i['owner'])
              + (tr(' · kapandı') if i.get("closed") else "") for i in r["issues"]] or [tr('- Kayıtlı sorun yok.')]
    lines += ["", tr('## Karar'), ""]
    names = dict(yerelKabul=tr('Yerel kabul'), saltOkunurDeneme=tr('Salt okunur deneme'), yazmaYetkisi=tr('Yazma yetkisi'))
    for key, gate in r["gates"].items():
        lines.append(f"- **{names[key]}:** {tr(gate['state'])}" + (tr(' · eksik: ') + "; ".join(gate["missing"]) if gate["missing"] else ""))
    return "\n".join(lines) + "\n"


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = parser.add_subparsers(dest="command", required=True)
    scope = sub.add_parser("scope")
    scope.add_argument("action", choices=["init", "check", "owner"])
    scope.add_argument("value", nargs="?", help=tr('owner için sorumlunun adı'))
    base = sub.add_parser("baseline")
    base.add_argument("action", choices=["start", "answer"])
    base.add_argument("scenario")
    base.add_argument("--services", default="")
    base.add_argument("--team", default="")
    base.add_argument("--note")
    runs = sub.add_parser("run")
    runs.add_argument("scenarios", nargs="*")
    sub.add_parser("compare")
    member = sub.add_parser("member")
    member.add_argument("action", choices=["add", "done"])
    member.add_argument("name")
    member.add_argument("--setup", choices=["ok", "failed"])
    member.add_argument("--explained")
    issue = sub.add_parser("issue")
    issue.add_argument("action", choices=["add", "close"])
    issue.add_argument("text")
    issue.add_argument("--owner")
    issue.add_argument("--critical", action="store_true")
    decide = sub.add_parser("decide")
    decide.add_argument("value", choices=["accept", "reject", "hold"])
    decide.add_argument("--by", required=True)
    decide.add_argument("--note", default="")
    sub.add_parser("report")
    args = parser.parse_args(argv)
    try:
        if args.command == "scope":
            if args.action == "init":
                HOME.mkdir(parents=True, exist_ok=True)
                if SCOPE.exists():
                    raise ValueError(tr('{0} zaten var', SCOPE))
                shutil.copyfile(TEMPLATE, SCOPE)
                print(tr('Oluşturuldu: {0} · sorumlu için: python pilot.py scope owner "Ad Soyad"', SCOPE))
                return 0
            if args.action == "owner":
                data = load(SCOPE, None)
                if data is None or not (args.value or "").strip():
                    raise ValueError(tr('Önce \'scope init\'; sonra: python pilot.py scope owner "Ad Soyad"'))
                data["owner"] = args.value.strip()
                SCOPE.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
            problems = scope_problems(load(SCOPE, {}))
            for item in problems:
                print("  ✗ " + item)
            print(tr('Sonuç · ') + (tr('kapsam tamam') if not problems else tr('kapsam eksik')))
            return 0 if not problems else 1
        if args.command == "baseline":
            if args.action == "start":
                return baseline_start(args.scenario)
            if not args.services or not args.team:
                raise ValueError(tr('--services ve --team gerekli'))
            return baseline_answer(args.scenario, args.services, args.team, args.note)
        if args.command == "run":
            names = args.scenarios or list(SCENARIOS)
            unknown = set(names) - set(SCENARIOS)
            if unknown:
                raise ValueError(tr('Bilinmeyen senaryo: ') + ", ".join(sorted(unknown)))
            return run(names)
        if args.command == "compare":
            rows = compare()
            for row in rows:
                print("  " + json.dumps(row, ensure_ascii=False))
            if not rows:
                print(tr('Karşılaştırılacak başlangıç ölçümü yok.'))
            return 0
        data = state()
        if args.command == "member":
            if args.action == "add":
                data["members"][args.name] = dict(role="reviewer", invitedAt=int(time.time()))
                print(tr("{0} inceleme yetkisiyle eklendi. Kimlik: python identity.py user add ... --role reviewer", args.name))
            else:
                if args.name not in data["members"] or not args.setup or not args.explained:
                    raise ValueError(tr("Önce 'member add'; sonra --setup ve --explained ile"))
                data["members"][args.name].update(setup=args.setup, explained=args.explained, at=int(time.time()))
            save(data)
            return 0
        if args.command == "issue":
            if args.action == "add":
                if not args.owner:
                    raise ValueError(tr('Her sorunun bir sorumlusu olmalı (--owner)'))
                data["issues"].append(dict(text=args.text, owner=args.owner, critical=args.critical,
                                           at=int(time.time())))
            else:
                hits = [i for i in data["issues"] if i["text"] == args.text]
                if not hits:
                    raise ValueError(tr('Sorun bulunamadı'))
                hits[0]["closed"] = int(time.time())
            save(data)
            return 0
        if args.command == "decide":
            data["decision"] = dict(value=args.value, by=args.by, note=args.note, at=int(time.time()))
            save(data)
            return 0
        if args.command == "report":
            out = report()
            return 0 if out["gates"]["yerelKabul"]["state"] == "kabul" else 1
    except (ValueError, OSError) as error:
        print(error, file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
