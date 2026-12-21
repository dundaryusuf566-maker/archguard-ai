"""Build an offline ArchGuard dashboard from version 1 analysis reports."""
from i18n import tr
import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import erosion
import policy as policies
from ownership import load_catalog, unique_keys

ROOT = Path(__file__).parent
DEFAULT = Path("lab-local/Dashboard.html")


def validate_snapshot(snapshot):
    if not isinstance(snapshot, dict):
        raise ValueError(tr('Mimari özet eksik.'))
    total, bad = snapshot.get("dependencies"), snapshot.get("noncompliant")
    if type(total) is not int or type(bad) is not int or not 0 <= bad <= total:
        raise ValueError(tr('Bağlantı sayıları tutarsız.'))
    score = snapshot.get("score")
    if isinstance(score, bool) or score != (round(100 * (total - bad) / total, 2) if total else None):
        raise ValueError(tr('Uyum puanı bağlantı sayılarıyla uyuşmuyor.'))
    edges = snapshot.get("edges", [])
    if not isinstance(edges, list) or ("edges" in snapshot and len(edges) != total):
        raise ValueError(tr('Bağlantı listesi eksik.'))
    for edge in edges:
        if not isinstance(edge, dict) or not all(isinstance(edge.get(k), str) and edge[k].strip()
                                                for k in ("consumer", "provider")):
            raise ValueError(tr('Bağlantı uçları geçersiz.'))
    violations = snapshot.get("violations")
    if not isinstance(violations, list) or any(
            not isinstance(v, dict) or not isinstance(v.get("path"), list) for v in violations):
        raise ValueError(tr('İhlal listesi geçersiz.'))


def build(reports, output=DEFAULT, *, demo=False, architecture=None, catalog=None):
    if output.suffix.lower() != ".html":
        raise ValueError(tr('Çıktı uzantısı .html olmalı.'))
    context = {}
    if architecture:
        policy = json.loads(architecture.read_bytes(), object_pairs_hook=unique_keys)
        erosion.validate(policy)
        engine = policies.to_engine(policy)
        context["policy"] = {k: engine[k] for k in ("layers", "allows", "forbidden")}
    if catalog:
        services = load_catalog(catalog)
        context["teams"] = {s: entry["team"] for s, entry in services.items()}
        context["criticality"] = {s: entry["criticality"] for s, entry in services.items()}
    items = []
    for path in reports:
        data = json.loads(path.read_bytes(), object_pairs_hook=unique_keys)
        if not (isinstance(data, dict) and type(data.get("version")) is int and data["version"] == 1
                and data.get("result") in ("PASSED", "FAILED")
                and isinstance(data.get("findings"), list)
                and all(isinstance(f, dict) for f in data["findings"])):
            raise ValueError(tr('{0} geçerli bir ArchGuard analiz raporu değil.', path))
        if "architecture" in data:
            delta = data["architecture"]
            if not isinstance(delta, dict):
                raise ValueError(tr('{0} mimari verisi geçersiz.', path))
            validate_snapshot(delta.get("after"))
            if "before" in delta:
                validate_snapshot(delta["before"])
        items.append(dict(name=path.name, demo=demo, data=data, **context))
    if not items:
        raise ValueError(tr('En az bir rapor gerekli.'))
    payload = json.dumps(items, ensure_ascii=False, allow_nan=False).replace("<", r"\u003c")
    template = (ROOT / "dashboard.html").read_text(encoding="utf-8")
    script = "\n".join((ROOT / name).read_text(encoding="utf-8-sig") for name in
                       ("simulation.js", "explorer.js", "recommendations.js", "executive.js", "twin.js", "dashboard.js"))
    page = template.replace("/*SCRIPT*/", script).replace("%%REPORTS%%", payload)
    if output.resolve() == (ROOT / "dashboard.html").resolve():
        raise ValueError(tr('Şablonun üzerine yazılamaz.'))
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output.parent) as staging:
        temporary = Path(staging) / "dashboard.html"
        temporary.write_text(page, encoding="utf-8")
        temporary.replace(output)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reports", nargs="+", type=Path)
    parser.add_argument("--out", type=Path, default=DEFAULT)
    parser.add_argument("--demo", action="store_true", help=tr('Örnek verileri işaretle'))
    parser.add_argument("--architecture", type=Path, help=tr('Simülasyon için analizle aynı politika'))
    parser.add_argument("--catalog", type=Path, help=tr('Simülasyonda gösterilecek servis sahipleri'))
    args = parser.parse_args()
    try:
        build(args.reports, args.out, demo=args.demo, architecture=args.architecture, catalog=args.catalog)
    except (ValueError, OSError) as exc:
        parser.error(str(exc))
    print(args.out.resolve())
