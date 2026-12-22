"""Team impact drafts (stage 12.3.3): one draft per team, each exposure classified by its evidence.

* ``doğrudan``: the service's own code reads the changed field, or itself creates the dependency the
  policy forbids (file and line given).
* ``zincirleme``: the service is reached through events, and every hop of the chain is backed by a
  publisher and a subscriber found in code. Whether the changed field travels along is not proven.
* ``varsayımsal``: a hop of the chain has no code evidence. Listed for checking, never sent.

A service reached in several ways keeps its strongest class; the same cycle reported from different
starting points is counted once. Each draft names the rule, the reason, the services, and the next step.
Drafts for teams without an owner or without a verified team identity are marked as not sendable.

    python impact_draft.py lab-local/archguard.json [--catalog examples/services.json]
                           [--team-ids lab-local/team-ids.json] [--out lab-local/impact-drafts.json]
"""
from i18n import N_, tr
import argparse
import json
import sys
from pathlib import Path

from ownership import load_catalog, unique_keys

ROOT = Path(__file__).resolve().parent
STRENGTH = {N_('doğrudan'): 0, N_('zincirleme'): 1, N_('varsayımsal'): 2}  # stored as is; shown with tr()
NEXT = {
    "contract": tr('Alanı zorunlu tutun ya da sözleşmenin yeni sürümünü yayımlayıp tüketiciyi ona taşıyın.'),
    "zincirleme": tr('Doğrudan tüketicinin düzeltmesini izleyin; bu servisin olay akışını uçtan uca test edin.'),
    "varsayımsal": tr('Bağlantıyı koddan doğrulayın; kanıt bulunana kadar ekibe bildirim gönderilmez.'),
    "architecture": tr('Bağımlılığı kaldırın ya da sahibi ve bitiş tarihi olan bir politika istisnası isteyin.'),
}


def cycle_key(path):
    """The same cycle seen from another starting service is the same cycle."""
    ring = list(path[:-1]) if len(path) > 1 and path[0] == path[-1] else list(path)
    if not ring:
        return tuple(path)
    start = min(range(len(ring)), key=lambda i: ring[i])
    ring = ring[start:] + ring[:start]
    return tuple(ring + [ring[0]])


def contract_exposures(finding):
    impact = finding.get("impact") or {}
    edges = impact.get("edges", [])
    hops = {(e["publisher"]["service"], e["subscriber"]["service"]): e for e in edges}
    import schema_compat
    change = schema_compat.label(finding["change"]) if finding.get("change") else tr('değişti')
    reason = f"{finding['contract']} · {finding.get('field', '')} {change}".strip()
    advice = (finding.get("repair") or {}).get("manual") or NEXT["contract"]
    for service, degree in sorted(impact.get("degree", {}).items()):
        if degree == 1:
            sites = [f"{hit['file']}:{hit['line']}" for hit in finding.get("consumers", []) if hit["service"] == service]
            yield dict(service=service, kind="doğrudan", rule=finding.get("rule", ""), reason=reason,  # i18n: data
                       path=[finding["contract"], service], evidence=sites, next=advice)
            continue
        chain = impact.get("potential", {}).get(service, [])
        proven = [hops.get(pair) for pair in zip(chain, chain[1:])]
        kind = "zincirleme" if chain and all(proven) else "varsayımsal"  # i18n: data
        last = proven[-1] if proven and proven[-1] else None
        yield dict(service=service, kind=kind, rule=finding.get("rule", ""), reason=reason,
                   path=[finding["contract"], *chain],
                   evidence=[f"{last['subscriber']['file']}:{last['subscriber']['line']}"] if last else [],
                   next=NEXT[kind])


def architecture_exposures(report):
    architecture = report.get("architecture") or {}
    violations = architecture.get("introduced")
    if violations is None:
        violations = (architecture.get("after") or {}).get("violations", [])
    seen = set()
    for violation in violations:
        path = violation.get("path") or [violation["consumer"], violation.get("provider", "")]
        key = (violation["rule"], cycle_key(path))
        if key in seen:
            continue
        seen.add(key)
        site = (violation.get("evidence") or [{}])[0]
        location = site.get("caller") or site.get("subscriber") or {}
        evidence = [f"{location['file']}:{location['line']}"] if location.get("file") else []
        yield dict(service=violation["consumer"], kind="doğrudan", rule=violation["rule"],  # i18n: data
                   reason=f"{violation['rule']} · {' -> '.join(path)}", path=list(path), evidence=evidence,
                   next=NEXT["architecture"])


def drafts(report, catalog):
    exposures = [e for finding in report.get("findings", []) for e in contract_exposures(finding)]
    exposures += list(architecture_exposures(report))
    teams = {}
    for exposure in exposures:
        entry = catalog.get(exposure["service"])
        team = entry["team"] if entry else None
        ari = entry.get("teamAri") if entry else None
        key = (team or "", ari or "")
        draft = teams.setdefault(key, dict(team=team, teamAri=ari, services={}, catalogued=entry is not None))
        row = draft["services"].setdefault(exposure["service"], dict(
            service=exposure["service"], kind=exposure["kind"], criticality=(entry or {}).get("criticality", "unknown"),
            items=[]))
        if STRENGTH[exposure["kind"]] < STRENGTH[row["kind"]]:
            row["kind"] = exposure["kind"]
        item = {k: exposure[k] for k in ("kind", "rule", "reason", "path", "evidence", "next")}
        if item not in row["items"]:
            row["items"].append(item)
    result = []
    for (team, ari), draft in sorted(teams.items()):
        services = sorted(draft["services"].values(), key=lambda r: (STRENGTH[r["kind"]], r["service"]))
        sendable = [s for s in services if s["kind"] != "varsayımsal"]
        if draft["team"] is None:
            status = N_('katalogda yok') if not draft["catalogued"] else N_('sahipsiz')
        elif not draft["teamAri"]:
            status = N_('ekip kimliği doğrulanmadı')
        elif not sendable:
            status = N_('yalnızca varsayımsal etki')
        else:
            status = N_('gönderilebilir')
        result.append(dict(team=draft["team"], teamAri=draft["teamAri"], status=status,
                           sendable=status == "gönderilebilir", services=services,  # i18n: data
                           counts={kind: sum(s["kind"] == kind for s in services) for kind in STRENGTH}))
    return {"version": 1, "pr": report.get("pullRequest"), "result": report.get("result"),
            "teams": result, "draftsPerTeam": 1}


def markdown(document):
    lines = []
    for draft in document["teams"]:
        lines.append(f"## {draft['team'] or tr('Sahipsiz servisler')} · {tr(draft['status'])}")
        for service in draft["services"]:
            lines.append(f"- **{service['service']}** ({tr(service['kind'])}, {service['criticality']})")
            for item in service["items"]:
                evidence = tr(' · kanıt {0}', ', '.join(item['evidence'])) if item["evidence"] else tr(' · kod kanıtı yok')
                lines.append(f"  - {item['reason']} · {' → '.join(item['path'])}{evidence}")
                lines.append(tr('    Sonraki adım: {0}', item['next']))
        lines.append("")
    return "\n".join(lines)


def main(argv=None):
    parser = argparse.ArgumentParser(prog="impact_draft.py", description=__doc__.split("\n\n")[0])
    parser.add_argument("report", type=Path)
    parser.add_argument("--catalog", type=Path, default=ROOT / "examples" / "services.json")
    parser.add_argument("--team-ids", type=Path)
    parser.add_argument("--out", type=Path, default=ROOT / "lab-local" / "impact-drafts.json")
    args = parser.parse_args(argv)
    try:
        report = json.loads(args.report.read_text(encoding="utf-8-sig"), object_pairs_hook=unique_keys)
        document = drafts(report, load_catalog(args.catalog, args.team_ids))
    except (ValueError, OSError, KeyError, TypeError) as error:
        print(tr('Hata: {0}', error), file=sys.stderr)
        return 2
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(document, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(markdown(document))
    sendable = sum(d["sendable"] for d in document["teams"])
    print(tr('Taslak · {0} ekip · gönderilebilir {1} · {2}', len(document['teams']), sendable, args.out.name))
    return 0


if __name__ == "__main__":
    sys.exit(main())
