"""Pilot review priorities for ADR-017. Scores are ordering hints, not probabilities."""

import json
import re
from collections import defaultdict


CRITICALITY = {"standard": 0, "important": 20, "critical": 40}
TEAM_ARI = re.compile(r"ari:cloud:identity::team/[\da-f]{8}(?:-[\da-f]{4}){3}-[\da-f]{12}", re.ASCII)


def unique_keys(pairs):
    obj = {}
    for key, value in pairs:
        if key in obj:
            raise ValueError(f"Servis kataloğunda yinelenen anahtar: {key}")
        obj[key] = value
    return obj


def load_catalog(path):
    catalog = json.loads(path.read_text(encoding="utf-8-sig"), object_pairs_hook=unique_keys)
    if not isinstance(catalog, dict):
        raise ValueError("Servis kataloğu JSON nesnesi olmalı")
    for service, entry in catalog.items():
        if (not service or service != service.strip() or not service.isprintable()
                or not isinstance(entry, dict) or set(entry) - {"team", "criticality", "teamAri"}
                or not {"team", "criticality"} <= entry.keys()
                or ("teamAri" in entry and (not isinstance(entry["teamAri"], str)
                                           or not TEAM_ARI.fullmatch(entry["teamAri"])))
                or not isinstance(entry["team"], str) or not entry["team"].isprintable()
                or not entry["team"] or entry["team"] != entry["team"].strip()
                or not isinstance(entry["criticality"], str) or entry["criticality"] not in CRITICALITY):
            raise ValueError(f"Geçersiz servis kaydı: {service!r} (team, criticality)")
    return catalog


def review_plan(findings, catalog):
    """Use the shortest exposure per service across all findings. Keep sources separate."""
    degrees = {}
    sources = set()
    unassessed = set()
    for item in findings:
        sources.update(hit["service"] for hit in item["producers"])
        impact = item.get("impact", {})
        if not impact.get("degree"):
            unassessed.add(item["contract"])
        for service, degree in impact.get("degree", {}).items():
            degrees[service] = min(degree, degrees.get(service, degree))

    groups = defaultdict(list)
    for service, degree in degrees.items():
        entry = catalog.get(service, {})
        level = entry.get("criticality", "unknown")
        distance = 60 if degree == 1 else max(15, 35 - 10 * (degree - 2))
        # Missing ownership must never silently lower priority.
        importance = CRITICALITY.get(level, CRITICALITY["critical"])
        groups[(entry.get("team"), entry.get("teamAri"))].append({
            "service": service, "degree": degree, "criticality": level,
            "score": distance + importance,
            "points": {"distance": distance, "criticality": importance},
        })

    teams = []
    for (team, ari), services in groups.items():
        services.sort(key=lambda row: (-row["score"], row["service"]))
        teams.append({"team": team, **({"teamAri": ari} if ari else {}),
                      "priority": services[0]["score"], "services": services})
    teams.sort(key=lambda row: (-row["priority"], row["team"] or "", row.get("teamAri", "")))
    source_rows = []
    for name in sorted(sources):
        entry = catalog.get(name, {})
        source = {"service": name, "team": entry.get("team")}
        if "teamAri" in entry:
            source["teamAri"] = entry["teamAri"]
        source_rows.append(source)
    return {
        "sources": source_rows,
        "teams": teams, "unassessed": sorted(unassessed),
        "uncatalogued": sorted((sources | degrees.keys()) - catalog.keys()),
    }


def review_lines(plan):
    lines = []
    for source in plan["sources"]:
        lines.append(f"Kaynak · {source['service']} ({source['team'] or 'ekip bilinmiyor'})")
    if plan["uncatalogued"]:
        lines.append("Katalogda eksik · " + ", ".join(plan["uncatalogued"]))
    if plan["unassessed"]:
        lines.append("Ekip etkisi belirlenemedi · " + ", ".join(plan["unassessed"]))
    if plan["teams"]:
        lines.append("İnceleme önceliği /100 · yakınlık + kritiklik")
    for group in plan["teams"]:
        labels = []
        for row in group["services"]:
            kind = "doğrudan" if row["degree"] == 1 else f"olası {row['degree']}. derece"
            points = row["points"]
            labels.append(f"{row['service']} ({kind}, {points['distance']}+{points['criticality']}={row['score']})")
        lines.append(f"{group['team'] or 'Ekip bilinmiyor'} · " + ", ".join(labels))
    return lines


def alert_plan(report, catalog):
    """Group contract exposure and newly violating consumers by ownership."""
    items = list(report["findings"])
    evidence = defaultdict(set)
    for item in items:
        for service, degree in item.get("impact", {}).get("degree", {}).items():
            effect = "doğrudan" if degree == 1 else f"olası {degree}. derece"
            evidence[service].add(f"{item['contract']} · {item.get('field', '')} · {effect}")
            repair = item.get("repair")
            if repair:
                field = item.get("field", "")
                advice = repair.get("manual") or (
                    f"{field} tanımını geri yükleyip required listesine ekleyin." if repair.get("restore")
                    else f"{field} alanını required listesine ekleyin.")
                evidence[service].add("Öneri · " + advice)
    architecture = report.get("architecture")
    if architecture:
        violations = architecture["introduced"] if "introduced" in architecture else architecture["after"]["violations"]
        for violation in violations:
            service = violation["consumer"]
            site = violation["evidence"][0]
            location = site.get("caller") or site["subscriber"]
            evidence[service].add(f"{violation['rule']} · {violation.get('kind', 'event')} · "
                                  f"{' -> '.join(violation['path'])} · {location['file']}:{location['line']}")
            items.append({"contract": violation["topic"], "producers": [],
                          "impact": {"degree": {service: 1}}})
    plan = review_plan(items, catalog)
    for group in plan["teams"]:
        score = group["priority"]
        group["risk"] = "P1" if score >= 80 else "P2" if score >= 50 else "P3"
        for row in group["services"]:
            row["evidence"] = sorted(evidence[row["service"]])
    return plan
