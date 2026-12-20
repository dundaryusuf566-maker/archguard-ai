"""Pilot review priorities for ADR-017. Scores are ordering hints, not probabilities."""

import json
import re
from collections import defaultdict
from pathlib import Path


CRITICALITY = {"standard": 0, "important": 20, "critical": 40}
TEAM_ARI = re.compile(r"ari:cloud:identity::team/[\da-f]{8}(?:-[\da-f]{4}){3}-[\da-f]{12}", re.ASCII)
SERVICE_ID = re.compile(r"[a-z][a-z0-9-]{1,62}", re.ASCII)
FIELDS = {"id", "repository", "team", "criticality", "teamAri"}


def unique_keys(pairs):
    obj = {}
    for key, value in pairs:
        if key in obj:
            raise ValueError(f"Servis kataloğunda yinelenen anahtar: {key}")
        obj[key] = value
    return obj


def _text(value):
    return isinstance(value, str) and value and value == value.strip() and value.isprintable()


def load_catalog(path, team_ids=None):
    """Service catalog: id, repository, team (null = no owner yet), criticality; teamAri only from an overlay.

    ``team_ids`` is an optional local file mapping service → team ARI. Real team identities stay out of
    the shared catalog (12.3.1); the shared one may still carry them for older setups.
    """
    catalog = json.loads(path.read_text(encoding="utf-8-sig"), object_pairs_hook=unique_keys)
    if not isinstance(catalog, dict):
        raise ValueError("Servis kataloğu JSON nesnesi olmalı")
    ids = {}
    for service, entry in catalog.items():
        if (not _text(service) or not isinstance(entry, dict) or set(entry) - FIELDS
                or not {"team", "criticality"} <= entry.keys()
                or ("teamAri" in entry and (not isinstance(entry["teamAri"], str)
                                           or not TEAM_ARI.fullmatch(entry["teamAri"])))
                or not (entry["team"] is None or _text(entry["team"]))
                or ("teamAri" in entry and entry["team"] is None)
                or ("id" in entry and not (isinstance(entry["id"], str) and SERVICE_ID.fullmatch(entry["id"])))
                or ("repository" in entry and not _text(entry["repository"]))
                or not isinstance(entry["criticality"], str) or entry["criticality"] not in CRITICALITY):
            raise ValueError(f"Geçersiz servis kaydı: {service!r} (id, repository, team, criticality)")
        if "id" in entry:
            if entry["id"] in ids:
                raise ValueError(f"Servis kimliği iki kez kullanılmış: {entry['id']} ({ids[entry['id']]}, {service})")
            ids[entry["id"]] = service
    if team_ids is not None:
        catalog = apply_team_ids(catalog, json.loads(Path(team_ids).read_text(encoding="utf-8-sig"),
                                                     object_pairs_hook=unique_keys))
    return catalog


def apply_team_ids(catalog, overlay):
    """Merge a local {"services": {service: team ARI}} file into the catalog."""
    if not isinstance(overlay, dict) or set(overlay) != {"services"} or not isinstance(overlay["services"], dict):
        raise ValueError('Ekip kimliği dosyası {"services": {"servis": "ari:cloud:identity::team/..."}} biçiminde olmalı')
    merged = {name: dict(entry) for name, entry in catalog.items()}
    for service, ari in overlay["services"].items():
        if service not in merged:
            raise ValueError(f"Ekip kimliği katalogda olmayan servise verilmiş: {service}")
        if not isinstance(ari, str) or not TEAM_ARI.fullmatch(ari):
            raise ValueError(f"Geçersiz ekip kimliği: {service}")
        if merged[service]["team"] is None:
            raise ValueError(f"Sahibi olmayan servise ekip kimliği verilemez: {service}")
        merged[service]["teamAri"] = ari
    return merged


def catalog_problems(catalog, shared=False):
    """Review list for a catalog: errors block use, review items need an owner's attention."""
    problems = []
    names = defaultdict(set)
    for service, entry in sorted(catalog.items()):
        if entry["team"] is None:
            problems.append(dict(level="review", service=service, problem="sahibi yok"))
        for key in ("id", "repository"):
            if key not in entry:
                problems.append(dict(level="review", service=service, problem=f"{key} eksik"))
        if shared and "teamAri" in entry:
            problems.append(dict(level="error", service=service,
                                 problem="gerçek ekip kimliği paylaşılan katalogda; yerel ekip kimliği dosyasına taşıyın"))
        if entry["team"] is not None:
            names[entry["team"]].add(entry.get("teamAri"))
    for team, aris in sorted(names.items()):
        known = {ari for ari in aris if ari}
        if len(known) > 1:
            problems.append(dict(level="info", service="*", problem=f"'{team}' adlı {len(known)} ayrı ekip; "
                                                                     "kimlikleriyle ayrı tutuluyor"))
        if known and None in aris:
            problems.append(dict(level="review", service="*", problem=f"'{team}' ekibinin bazı servislerinde kimlik yok"))
    return problems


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
    # A service without an owner is never sent anywhere; it goes to the review list instead (12.3.1).
    plan["unowned"] = sorted(row["service"] for group in plan["teams"] if group["team"] is None
                             and group["services"][0]["criticality"] != "unknown" for row in group["services"])
    plan["teams"] = [group for group in plan["teams"] if group["team"] is not None]
    for group in plan["teams"]:
        score = group["priority"]
        group["risk"] = "P1" if score >= 80 else "P2" if score >= 50 else "P3"
        for row in group["services"]:
            row["evidence"] = sorted(evidence[row["service"]])
    return plan
