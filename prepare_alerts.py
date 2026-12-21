"""Recompute team routing locally for a trusted Bitbucket PR artifact."""
from i18n import tr
import argparse
import json
import re
import sys
from pathlib import Path

from ownership import alert_plan, load_catalog, review_plan, unique_keys


def prepare(report, catalog):
    pr = report.get("pullRequest", {})
    if (report.get("version") != 1 or not isinstance(pr, dict) or
            pr.get("repo") != "archguard-ai-pilot/archguard-ai" or
            any(type(pr.get(k)) is not int or pr[k] < 1 for k in ("number", "build")) or
            not re.fullmatch("[0-9a-f]{40}", report.get("head", "")) or
            not isinstance(report.get("findings"), list) or
            not isinstance(report.get("architecture", {}).get("introduced"), list)):
        raise ValueError(tr('Eksik veya farklı depoya ait PR raporu'))
    failed = bool(report["findings"] or report["architecture"]["introduced"])
    if report.get("result") != ("FAILED" if failed else "PASSED"):
        raise ValueError(tr('PR sonucu bulgularla uyuşmuyor'))
    return dict(report, review=review_plan(report["findings"], catalog),
                alerts=alert_plan(report, catalog))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("report", type=Path)
    parser.add_argument("catalog", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--team-ids", type=Path, help=tr('Yerel ekip kimliği dosyası (paylaşılan katalogda tutulmaz)'))
    args = parser.parse_args()
    try:
        data = json.loads(args.report.read_text(encoding="utf-8-sig"), object_pairs_hook=unique_keys)
        result = prepare(data, load_catalog(args.catalog, args.team_ids))
        with args.output.open("x", encoding="utf-8") as output:
            json.dump(result, output, ensure_ascii=False, indent=2)
    except (ValueError, OSError, TypeError, KeyError, AttributeError) as error:
        print(tr('Uyarı raporu hazırlanamadı: {0}', error), file=sys.stderr)
        sys.exit(2)
