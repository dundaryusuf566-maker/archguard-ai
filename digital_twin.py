"""Versioned workspace topology under one fixed policy and ownership catalog."""
from i18n import tr
from collections import Counter, defaultdict
from graph_components import components
import json

from ownership import unique_keys


def checkpoints(repos, timeline, git):
    """Resolve each intermediate release against already pinned comparison endpoints."""
    start = {name: cfg["ancestor"] for name, cfg in repos.items()}
    end = {name: cfg["head"] for name, cfg in repos.items()}
    points = [(tr('Başlangıç'), start)]
    if timeline is not None:
        rows = json.loads(timeline.read_bytes(), object_pairs_hook=unique_keys)
        if not isinstance(rows, list):
            raise ValueError(tr('Ara sürümler bir JSON listesi olmalı'))
        labels = {tr('Başlangıç'), tr('Hedef')}
        for row in rows:
            if (not isinstance(row, dict) or set(row) != {"label", "refs"}
                    or not isinstance(row["label"], str) or not row["label"].strip()
                    or row["label"].strip() in labels or not isinstance(row["refs"], dict)
                    or not row["refs"] or row["refs"].keys() - repos.keys()):
                raise ValueError(tr('Ara sürüm etiketi veya depo eşlemesi geçersiz'))
            label = row["label"].strip()
            labels.add(label)
            previous = points[-1][1]
            selected = previous.copy()
            for name, ref in row["refs"].items():
                if not isinstance(ref, str) or not ref.strip() or "\0" in ref:
                    raise ValueError(tr('{0}: Git referansı geçersiz', label))
                repo = repos[name]["repo"]
                commit = git(repo, "rev-parse", "--verify", "--end-of-options", ref + "^{commit}").decode().strip()
                for a, b in ((previous[name], commit), (commit, end[name])):
                    if a != b and git(repo, "merge-base", a, b).decode().strip() != a:
                        raise ValueError(tr('{0}: {1} commit sırası geçersiz', label, name))
                selected[name] = commit
            if selected == previous or selected == end:
                raise ValueError(tr('{0}: yinelenen sürüm', label))
            points.append((label, selected))
    return points + [(tr('Hedef'), end)]


def reachability(services, edges):
    """Count distinct downstream services once, including in cycles and diamonds."""
    children = defaultdict(set)
    for edge in edges:
        children[edge["provider"]].add(edge["consumer"])
    # Collapse cycles, then union downstream bitsets once per component.
    owner, groups = components(children, services)
    targets = [{owner[t] for n in group for t in children[n] if owner[t] != i}
               for i, group in enumerate(groups)]
    remaining = Counter(child for group in targets for child in group)
    positions = {name: i for i, name in enumerate(services)}
    critical = sum(1 << i for name, i in positions.items() if services[name]["criticality"] == "critical")
    team_ids, masks, ranking = {}, {}, []
    for i in reversed(range(len(groups))):
        members = groups[i]
        downstream = teams = 0
        for child in targets[i]:
            nodes, owners = masks[child]
            downstream |= nodes
            teams |= owners
            remaining[child] -= 1
            if not remaining[child]:
                del masks[child]
        counts = Counter(services[n]["team"] for n in members if services[n]["team"])
        local = sum(1 << team_ids.setdefault(team, len(team_ids)) for team in counts)
        team_count = (teams | local).bit_count()
        total = downstream | sum(1 << positions[n] for n in members)
        if remaining[i]:
            masks[i] = total, teams | local
        affected, high = total.bit_count() - 1, (total & critical).bit_count()
        for name in members:
            team = services[name]["team"]
            own_only = bool(team and counts[team] == 1 and not teams & (1 << team_ids[team]))
            ranking.append(dict(service=name, direct=len(children[name] - {name}), reachable=affected,
                                teams=team_count - own_only,
                                critical=high - (services[name]["criticality"] == "critical")))
    return sorted(ranking, key=lambda r: (-r["reachable"], -r["critical"], -r["direct"], r["service"]))


def topology(label, commits, snapshot, catalog):
    arch = snapshot.arch
    edges = [{k: e[k] for k in ("consumer", "provider", "kind", "target", "rules")} for e in arch["edges"]]
    names = set(snapshot.services)
    cyclic = set()
    for e in edges:
        pair = e["consumer"], e["provider"]
        names.update(pair)
        if "cycle" in e["rules"]:
            cyclic.update(pair)
    services = {name: dict(repository=snapshot.services.get(name, (None,))[0],
                           team=catalog.get(name, {}).get("team"),
                           criticality=catalog.get(name, {}).get("criticality")) for name in sorted(names)}
    health = dict(score=arch["score"], dependencies=len(edges), noncompliant=arch["noncompliant"],
                  services=len(services), cyclicServices=len(cyclic),
                  owned=sum(bool(s["team"]) for s in services.values()),
                  unresolvedTopics=len(arch["unresolvedTopics"]),
                  unresolvedReferences=len(arch["unresolvedReferences"]),
                  sharedDatabases=sum(len(db["services"]) > 1 for db in arch["databases"]))
    return dict(label=label, commits=commits, health=health, services=services, edges=edges,
                ranking=reachability(services, edges))


def difference(before, after):
    def index(point):
        return {(e["consumer"], e["provider"], e["kind"], e["target"]): e for e in point["edges"]}

    a, b = index(before), index(after)
    old, new = before["health"], after["health"]
    score = None if None in (old["score"], new["score"]) else round(new["score"] - old["score"], 2)
    return dict(added=[b[k] for k in sorted(b.keys() - a.keys())],
                removed=[a[k] for k in sorted(a.keys() - b.keys())],
                changed=[dict(edge=b[k], previousRules=a[k]["rules"]) for k in sorted(a.keys() & b.keys())
                         if set(a[k]["rules"]) != set(b[k]["rules"])],
                servicesAdded=sorted(after["services"].keys() - before["services"].keys()),
                servicesRemoved=sorted(before["services"].keys() - after["services"].keys()),
                scoreDelta=score, noncompliantDelta=new["noncompliant"] - old["noncompliant"])


def build(points, snapshots, catalog):
    versions = [topology(label, commits, snapshot, catalog)
                for (label, commits), snapshot in zip(points, snapshots, strict=True)]
    return dict(versions=versions,
                transitions=[difference(a, b) for a, b in zip(versions, versions[1:])],
                overall=difference(versions[0], versions[-1]))
