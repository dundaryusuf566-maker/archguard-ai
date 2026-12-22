"""What viewer.js draws, read from the Android app's own sources (strings, colours, icons, sample reports)."""
import html
import json
import re
import xml.etree.ElementTree as ET
from pathlib import Path

MAIN = Path(__file__).resolve().parents[2] / "android" / "app" / "src" / "main"
ANDROID = "{http://schemas.android.com/apk/res/android}"
SAMPLES = ["storefront.json", "payment-contract.json", "contract-changes.json", "architecture-cycle.json",
           "dynamic-topics.json"]  # the order of SAMPLES in ViewerApp.kt; ScreenshotTest checks the first and the last


def text(value):
    return re.sub(r"\\(.)", r"\1", html.unescape(value or ""))


def strings(folder):
    out = {}
    for node in ET.parse(MAIN / "res" / folder / "strings.xml").getroot():
        if node.tag == "string":
            out[node.get("name")] = text("".join(node.itertext()))
        elif node.tag == "plurals":
            for item in node:
                out[f"{node.get('name')}.{item.get('quantity')}"] = text("".join(item.itertext()))
    return out


def theme():
    source = next(MAIN.rglob("Theme.kt")).read_text(encoding="utf-8")
    out = {}
    for name, body in re.findall(r"private val (Light|Dark) = \w+\((.*?)\n\)", source, re.S):
        colours = dict(re.findall(r"(\w+) = Color\(0xFF(\w{6})\)", body))
        out[name.lower()] = {k: "#" + v for k, v in colours.items()} | {
            k: "#FFFFFF" for k in re.findall(r"(\w+) = Color\.White", body)}
    return out


def report(name):
    """The same fields Report.kt reads."""
    r = json.loads((MAIN / "assets" / "samples" / name).read_text(encoding="utf-8"))
    after = (r.get("architecture") or {}).get("after") or {}
    findings = []
    for f in r.get("findings", []):
        impact = f.get("impact") or {}
        place = [f"{c['service']} · {c['file']}:{c['line']}" for c in f.get("consumers", []) + f.get("producers", [])]
        findings.append({"field": f["field"], "change": f["change"], "contract": f["contract"], "rule": f.get("rule", ""),
                         "detail": f.get("detail", ""), "breaks": f.get("breaks", []), "evidence": place,
                         "advice": (f.get("repair") or {}).get("manual", ""), "direct": impact.get("direct", []),
                         "degrees": sorted((impact.get("degree") or {}).items(), key=lambda x: (x[1], x[0]))})
    teams = sorted((r.get("alerts") or {}).get("teams", []), key=lambda t: (t["risk"], -t["priority"]))
    return {"result": r["result"], "decision": (r.get("decision") or {}).get("id"), "policy": (r.get("policy") or {}).get("id"),
            "findings": findings, "violations": len(after.get("violations", [])),
            "score": f"{after['score']:.0f}" if after.get("score") is not None else "—",
            "affected": sorted({s for f in findings for s in [*dict(f["degrees"]), *f["direct"]]}),
            "teams": [{"team": t["team"], "risk": t["risk"], "priority": t["priority"],
                       "services": sorted(t["services"], key=lambda s: -s["score"])} for t in teams]}


def load():
    icons = {}
    for name in ("ic_back", "ic_delete", "ic_open", "ic_shield"):
        path = ET.parse(MAIN / "res" / "drawable" / f"{name}.xml").getroot().find("path")
        icons[name] = path.get(ANDROID + "pathData")
    return {"strings": {"en": strings("values"), "tr": strings("values-tr")}, "theme": theme(), "icons": icons,
            "reports": {name: report(name) for name in SAMPLES}, "samples": SAMPLES,
            "opened": {"en": "Dec 22, 2026, 9:41 AM", "tr": "22 Ara 2026 09:41"}}
