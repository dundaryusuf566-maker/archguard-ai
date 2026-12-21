"""Build a self-contained view with priorities scoped to each finding."""

import json
from pathlib import Path

from i18n import page_script
from ownership import review_plan


def write_map(path, report, catalog):
    views = []
    for finding in report["findings"]:
        plan = review_plan([finding], catalog or {})
        services = []
        for source in plan["sources"]:
            name = source["service"]
            services.append({**source, "degree": 0,
                             "criticality": (catalog or {}).get(name, {}).get("criticality")})
        for group in plan["teams"]:
            for item in group["services"]:
                services.append({**item, "team": group["team"]})
        views.append(services)
    data = json.dumps({"report": report, "views": views, "catalog": catalog is not None},
                      ensure_ascii=False).replace("<", r"\u003c")
    template = Path(__file__).with_name("impact_map.html").read_text(encoding="utf-8")
    script = page_script(template, "impact_map.js")
    path.write_text(template.replace("/*SCRIPT*/", script).replace("<!--REPORT-->", data), encoding="utf-8")
