"""Measure analysis accuracy against a labelled reference dataset (stage 11.6).

Every case in ``expected.json`` names a language, a link kind, a service and a
label:

* ``positive``  the link exists and must be found (true positive / false negative)
* ``negative``  look-alike code that must not produce a link (false positive)
* ``ambiguous`` a runtime-only target that must be reported as unresolved, never
  dropped silently

API cases compare a published and a proposed contract per service and state
whether the change must be reported as breaking (field removal, rename, type
change, newly required input) or not (optional addition).

The source line of each case comes from an ``ACC[case-id]`` marker in the fixture
files, so labels stay correct when fixtures are edited. Any link the analyzers
report that no case explains is counted as an unlabelled false positive.

    python accuracy.py --json-out lab-local/accuracy.json --html-out lab-local/accuracy.html
    python accuracy.py --baseline examples/accuracy/baseline.json        # regression gate
    python accuracy.py --update-baseline examples/accuracy/baseline.json # record a new reference
"""
from i18n import language, percent, tr
import argparse
import html
import json
import re
import sys
from collections import defaultdict
from pathlib import Path

import archguard
import events_config

ROOT = Path(__file__).resolve().parent
DATASET = ROOT / "examples" / "accuracy"
MARKER = re.compile(r"ACC\[([a-z0-9-]+)\]")
KINDS = ("event-publish", "event-subscribe", "http", "import")
GROUP = {"event-publish": "event", "event-subscribe": "event", "http": "http", "import": "import", "contract": "contract"}
LABELS = ("positive", "negative", "ambiguous")
ORDER = {"tp": 0, "flagged": 0, "clean": 0, "fn": 1, "silent": 1, "fp": 1, "unavailable": 1}


def scanner(language, root):
    roots = dict(python_root=None, java_root=None, csharp_root=None, rust_root=None)
    if language == "typescript":
        return archguard.scan_services(root, None)
    if language == "go":
        return archguard.scan_services(None, root)
    roots["java_root" if language == "kotlin" else f"{language}_root"] = root  # Kotlin shares the JVM root
    return archguard.scan_services(None, None, **roots)


def markers(dataset):
    found = {}
    for path in sorted(dataset.rglob("*")):
        if not path.is_file() or path.suffix in (".json", ".md"):
            continue
        for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
            for case_id in MARKER.findall(line):
                if case_id in found:
                    raise ValueError(tr('ACC[{0}] işareti birden fazla kez kullanılmış', case_id))
                found[case_id] = (path.relative_to(dataset).as_posix(), number)
    return found


def load(dataset):
    data = json.loads((dataset / "expected.json").read_text(encoding="utf-8"))
    places = markers(dataset)
    ids = [case["id"] for case in data["cases"]]
    if len(set(ids)) != len(ids):
        raise ValueError(tr('expected.json içinde yinelenen vaka kimliği var'))
    missing, orphan = set(ids) - set(places), set(places) - set(ids)
    if missing or orphan:
        raise ValueError(tr('İşaret ve vaka eşleşmiyor: ') + ", ".join(sorted(missing | orphan)))
    for case in data["cases"]:
        if case["language"] not in data["languages"] or case["kind"] not in KINDS or case["label"] not in LABELS:
            raise ValueError(tr('{0}: geçersiz dil, tür veya etiket', case['id']))
        if case["label"] != "ambiguous" and not case.get("target"):
            raise ValueError(tr('{0}: hedef gerekli', case['id']))
        case["file"], case["line"] = places[case["id"]]
    return data


def relative(file, dataset):
    path = Path(file)
    if not path.is_absolute():
        path = Path.cwd() / path
    try:
        return path.resolve().relative_to(dataset.resolve()).as_posix()
    except ValueError:
        return Path(file).as_posix()


def observations(scans, dataset, prefixes):
    """Flatten scanner output into comparable (kind, service, target, file, line) items."""
    items = []
    for scan in scans:
        for key, kind in (("publications", "event-publish"), ("subscriptions", "event-subscribe")):
            for site in scan.get(key, []):
                items.append(dict(kind=kind, service=site["service"], target=site["topic"],
                                  file=relative(site["file"], dataset), line=site["line"]))
        for ref in scan.get("references", []):
            if ref["kind"] == "http" or (ref["kind"] == "import" and ref["target"]
                                         and any(ref["target"].startswith(p) for p in prefixes)):
                items.append(dict(kind=ref["kind"], service=ref["service"], target=ref["target"] or "",
                                  file=relative(ref["file"], dataset), line=ref["line"]))
        for site in scan.get("unresolved", []):
            kind = "event-" + site["role"] if site.get("kind") == "event" else site.get("kind")
            if kind in KINDS:
                items.append(dict(kind=kind, service=site["service"], target="", file=relative(site["file"], dataset),
                                  line=site["line"], reason=site.get("reason", "")))
    unique = {(i["kind"], i["service"], i["target"], i["file"], i["line"]): i for i in items}
    return [unique[key] for key in sorted(unique)]


def evaluate(language, cases, found, tolerance):
    used, outcomes = set(), {}
    for case in (c for c in cases if c["label"] == "positive"):
        match = next((n for n, item in enumerate(found) if n not in used and item["kind"] == case["kind"]
                      and item["service"] == case["service"] and item["target"] == case["target"]
                      and item["file"] == case["file"] and abs(item["line"] - case["line"]) <= tolerance), None)
        outcomes[case["id"]] = "tp" if match is not None else "fn"
        if match is not None:
            used.add(match)
    for case in (c for c in cases if c["label"] == "ambiguous"):
        match = next((n for n, item in enumerate(found) if n not in used and item["kind"] == case["kind"]
                      and not item["target"] and item["file"] == case["file"]
                      and abs(item["line"] - case["line"]) <= 1), None)
        outcomes[case["id"]] = "flagged" if match is not None else "silent"
        if match is not None:
            used.add(match)
    for case in (c for c in cases if c["label"] == "negative"):
        hits = [n for n, item in enumerate(found) if n not in used and (
            item["target"] == case["target"] or (item["file"] == case["file"] and item["line"] == case["line"]))]
        outcomes[case["id"]] = "fp" if hits else "clean"
        used.update(hits)
    unlabelled = [dict(item, language=language) for n, item in enumerate(found) if n not in used]
    return outcomes, unlabelled


def measure(dataset=DATASET, languages=None, use_events_config=True):
    data = load(dataset)
    previous = events_config._current
    sdks = None
    if use_events_config and data.get("eventsConfig"):
        sdks = events_config.load(dataset / data["eventsConfig"])
    events_config.configure(sdks)
    try:
        return _measure(dataset, data, languages)
    finally:
        events_config.configure(previous)


def _measure(dataset, data, languages):
    selected = languages or list(data["languages"])
    result = {"dataset": dataset.relative_to(ROOT).as_posix() if dataset.is_relative_to(ROOT) else str(dataset),
              "languages": {}, "cases": [], "unlabelled": [], "unavailable": {}}
    for language in selected:
        config = data["languages"][language]
        cases = [c for c in data["cases"] if c["language"] == language]
        try:
            scans = scanner(language, dataset / config["root"])
        except (ValueError, OSError) as error:
            result["unavailable"][language] = str(error).splitlines()[0][:300]
            for case in cases:
                result["cases"].append(dict(case, outcome="unavailable"))
            continue
        found = observations(scans, dataset, config["internalPrefixes"])
        outcomes, unlabelled = evaluate(language, cases, found, data["lineTolerance"])
        for case in cases:
            result["cases"].append(dict(case, outcome=outcomes[case["id"]]))
        result["unlabelled"].extend(unlabelled)
    if "api" in data and (languages is None or "api" in languages):
        measure_api(dataset, data["api"], result)
    result["metrics"] = metrics(result)
    result["critical"] = [c["id"] for c in result["cases"]
                          if c.get("critical") and c["outcome"] in ("fn", "silent", "unavailable")]
    return result


def measure_api(dataset, config, result):
    """Breaking-change detection on published versus proposed contracts."""
    from api_analysis import Inventory
    from api_links import differences
    cases = config["cases"]
    try:
        old_root, new_root = dataset / config["published"], dataset / config["proposed"]
        old, new = Inventory(old_root, old_root, {}), Inventory(new_root, new_root, {})
        reported = defaultdict(list)
        for (kind, service, operation), site, reason in differences(old, new):
            reported[service].append(f"{operation}: {reason}")
    except (ValueError, OSError, ImportError) as error:
        result["unavailable"]["api"] = str(error).splitlines()[0][:300]
        for case in cases:
            result["cases"].append(dict(case, language=case["protocol"], kind="contract", label="api",
                                        file=f"{config['proposed']}/{case['service']}", line=0, outcome="unavailable"))
        return
    for case in cases:
        found = bool(reported.get(case["service"]))
        outcome = ("tp" if found else "fn") if case["breaking"] else ("fp" if found else "clean")
        result["cases"].append(dict(case, language=case["protocol"], kind="contract", label="api",
                                    target=case["change"], file=f"{config['proposed']}/{case['service']}", line=0,
                                    outcome=outcome, reported=reported.get(case["service"], [])))
    known = {case["service"] for case in cases}
    for service in sorted(set(reported) - known):
        result["unlabelled"].append(dict(language="api", kind="contract", target=service, file=config["proposed"],
                                         line=0, service=service))


def metrics(result):
    table = defaultdict(lambda: dict(tp=0, fp=0, fn=0, flagged=0, silent=0))
    for case in result["cases"]:
        key = case["language"], GROUP[case["kind"]]
        outcome = case["outcome"]
        if outcome in ("tp", "fn", "fp", "flagged", "silent"):
            table[key][outcome] += 1
    for item in result["unlabelled"]:
        table[item["language"], GROUP[item["kind"]]]["fp"] += 1
    rows = []
    for (language, group), counts in sorted(table.items()):
        tp, fp, fn = counts["tp"], counts["fp"], counts["fn"]
        rows.append(dict(language=language, kind=group, **counts,
                         precision=round(tp / (tp + fp), 3) if tp + fp else None,
                         recall=round(tp / (tp + fn), 3) if tp + fn else None))
    total = {k: sum(r[k] for r in rows) for k in ("tp", "fp", "fn", "flagged", "silent")}
    total["precision"] = round(total["tp"] / (total["tp"] + total["fp"]), 3) if total["tp"] + total["fp"] else None
    total["recall"] = round(total["tp"] / (total["tp"] + total["fn"]), 3) if total["tp"] + total["fn"] else None
    return {"rows": rows, "total": total}


def regressions(result, baseline):
    previous = {case["id"]: case["outcome"] for case in baseline["cases"]}
    worse = []
    for case in result["cases"]:
        before = previous.get(case["id"])
        if before is not None and ORDER.get(case["outcome"], 1) > ORDER.get(before, 1):
            worse.append(dict(id=case["id"], before=before, after=case["outcome"]))
    missing = sorted(set(previous) - {case["id"] for case in result["cases"]})
    return worse, missing


def baseline_of(result):
    return {"version": 1, "dataset": result["dataset"], "metrics": result["metrics"],
            "cases": [{"id": c["id"], "outcome": c["outcome"]} for c in result["cases"]]}


def lines(result):
    def pct(value):
        return "—" if value is None else percent(f"{value * 100:.0f}")
    yield tr('Doğruluk ölçümü · {0}', result['dataset'])
    yield tr('Dil         Tür     DP  YP  YN  Belirsiz(bildirilen/sessiz)  Kesinlik  Duyarlılık')
    for row in result["metrics"]["rows"]:
        yield (f"{row['language']:<11} {row['kind']:<7} {row['tp']:>3} {row['fp']:>3} {row['fn']:>3}  "
               f"{row['flagged']:>3}/{row['silent']:<3}                    {pct(row['precision']):>6}  {pct(row['recall']):>8}")
    total = result["metrics"]["total"]
    yield (tr('Toplam · DP {0} · YP {1} · YN {2} · belirsiz bildirilen {3} · sessiz {4} · kesinlik {5} · duyarlılık {6}', total['tp'], total['fp'], total['fn'], total['flagged'], total['silent'], pct(total['precision']), pct(total['recall'])))
    for language, reason in result["unavailable"].items():
        yield tr('Ölçülemedi · {0} · {1}', language, reason)
    for case in result["cases"]:
        if case["outcome"] in ("fn", "fp", "silent"):
            yield f"{case['outcome'].upper():<7} {case['id']} · {case['file']}:{case['line']} · {case.get('note', '')}"
    for item in result["unlabelled"]:
        yield tr('ETİKETSİZ {0} · {1} · {2} · {3}:{4}', item['language'], item['kind'], item['target'] or tr('çözülemedi'), item['file'], item['line'])
    if result["critical"]:
        yield tr('Kritik başarısızlık · {0}', ", ".join(result["critical"]))


def render_html(result):
    esc = html.escape
    pct = lambda v: "—" if v is None else f"{v * 100:.0f}%"
    rows = "".join(
        f"<tr><td>{esc(r['language'])}</td><td>{esc(r['kind'])}</td><td>{r['tp']}</td><td>{r['fp']}</td>"
        f"<td>{r['fn']}</td><td>{r['flagged']}</td><td>{r['silent']}</td><td>{pct(r['precision'])}</td>"
        f"<td>{pct(r['recall'])}</td></tr>" for r in result["metrics"]["rows"])
    names = {"tp": tr("Bulundu"), "fn": tr('Kaçırıldı'), "fp": tr('Yanlış alarm'), "clean": tr("Temiz"), "flagged": tr("Bildirildi"),
             "silent": tr('Sessiz geçti'), "unavailable": tr('Ölçülemedi')}
    cases = "".join(
        f"<tr class='{esc(c['outcome'])}'><td>{esc(c['id'])}</td><td>{esc(c['label'])}</td><td>{esc(c['kind'])}</td>"
        f"<td>{esc(c.get('target') or '')}</td><td>{esc(c['file'])}:{c['line']}</td>"
        f"<td>{names.get(c['outcome'], c['outcome'])}{tr(' · kritik') if c.get('critical') else ''}</td>"
        f"<td>{esc(c.get('note', ''))}</td></tr>" for c in result["cases"])
    extra = "".join(f"<li>{esc(i['language'])} · {esc(i['kind'])} · {esc(i['target'] or tr('çözülemedi'))} · "
                    f"{esc(i['file'])}:{i['line']}</li>" for i in result["unlabelled"]) or f"<li>{tr('Yok')}</li>"
    total = result["metrics"]["total"]
    status = tr('Kritik başarısızlık: {0}', ", ".join(result["critical"])) if result["critical"] else tr('Kritik vakaların tümü geçti')
    return f"""<!DOCTYPE html><html lang="{language()}"><head><meta charset="utf-8"><title>{tr('ArchGuard doğruluk ölçümü')}</title>
<style>body{{font:14px/1.5 system-ui,sans-serif;margin:32px;color:#102740}}table{{border-collapse:collapse;margin:12px 0 28px}}
th,td{{border-bottom:1px solid #D5E1E8;padding:6px 10px;text-align:left}}th{{background:#EFF5F8}}
.fn,.fp,.silent,.unavailable{{background:#FDECEC}}.tp,.flagged,.clean{{background:#F2FAF7}}.status{{font-weight:600}}</style></head>
<body><h1>{tr('ArchGuard doğruluk ölçümü')}</h1><p>{tr('{0} · kesinlik {1} · duyarlılık {2} · belirsiz vaka {3} bildirildi / {4} sessiz', esc(result['dataset']), pct(total['precision']), pct(total['recall']), total['flagged'], total['silent'])}</p><p class="status">{esc(status)}</p>
<h2>{tr('Dil ve bağlantı türü')}</h2><table><tr><th>{tr('Dil')}</th><th>{tr('Tür')}</th><th>{tr('Doğru')}</th><th>{tr('Yanlış alarm')}</th><th>{tr('Kaçırılan')}</th>
<th>{tr('Belirsiz bildirilen')}</th><th>{tr('Belirsiz sessiz')}</th><th>{tr('Kesinlik')}</th><th>{tr('Duyarlılık')}</th></tr>{rows}</table>
<h2>{tr('Vakalar')}</h2><table><tr><th>{tr('Kimlik')}</th><th>{tr('Etiket')}</th><th>{tr('Tür')}</th><th>{tr('Hedef')}</th><th>{tr('Konum')}</th><th>{tr('Sonuç')}</th><th>{tr('Not')}</th></tr>{cases}</table>
<h2>{tr('Etiketsiz bulgular')}</h2><ul>{extra}</ul></body></html>"""


def main(argv=None):
    parser = argparse.ArgumentParser(description=tr('Etiketli veri kümesiyle analiz doğruluğunu ölç'))
    parser.add_argument("--dataset", type=Path, default=DATASET)
    parser.add_argument("--language", action="append", help=tr('Yalnızca bu dili ölç (tekrarlanabilir)'))
    parser.add_argument("--json-out", type=Path)
    parser.add_argument("--html-out", type=Path)
    parser.add_argument("--baseline", type=Path, help=tr('Bu referansa göre gerilemeyi denetle'))
    parser.add_argument("--update-baseline", type=Path, help=tr('Sonucu yeni referans olarak yaz'))
    parser.add_argument("--allow-missing", action="store_true", help=tr('Araç eksikliğinden ölçülemeyen dili hata sayma'))
    parser.add_argument("--without-events-config", action="store_true",
                        help=tr('Veri kümesinin olay SDK yapılandırmasını kullanma (yalnızca pilot SDK)'))
    args = parser.parse_args(argv)
    try:
        result = measure(args.dataset.resolve(), args.language, not args.without_events_config)
    except (ValueError, OSError, json.JSONDecodeError) as error:
        print(tr('Hata: {0}', error), file=sys.stderr)
        return 2
    status = 0
    if args.baseline:
        baseline = json.loads(args.baseline.read_text(encoding="utf-8"))
        worse, missing = regressions(result, baseline)
        result["regressions"], result["missingFromRun"] = worse, missing
        if worse:
            status = 1
    for line in lines(result):
        print(line)
    for item in result.get("regressions", []):
        print(f"Gerileme · {item['id']} · {item['before']} -> {item['after']}")
    if result["critical"] or (result["unavailable"] and not args.allow_missing):
        status = 1
    if args.json_out:
        args.json_out.parent.mkdir(parents=True, exist_ok=True)
        args.json_out.write_text(json.dumps(result, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    if args.html_out:
        args.html_out.parent.mkdir(parents=True, exist_ok=True)
        args.html_out.write_text(render_html(result), encoding="utf-8")
    if args.update_baseline:
        args.update_baseline.write_text(json.dumps(baseline_of(result), ensure_ascii=False, indent=1) + "\n",
                                        encoding="utf-8")
    return status


if __name__ == "__main__":
    sys.exit(main())
