"""Local impact analysis. Downstream edges point from provider to dependent."""

from collections import defaultdict, deque


def event_graph(publications, subscriptions):
    """Index SDK call sites by service pair, retaining topic and both locations."""
    listeners = defaultdict(list)
    for site in subscriptions:
        listeners[site["topic"]].append(site)
    graph = defaultdict(dict)
    for publisher in publications:
        for listener in listeners[publisher["topic"]]:
            source, target = publisher["service"], listener["service"]
            if source != target:
                graph[source].setdefault(target, []).append({
                    "publisher": publisher, "subscriber": listener,
                })
    return graph


def analyze_impact(finding, graph):
    """Attach evidence for the selected paths, excluding unrelated services."""
    impact = blast_radius(finding, graph)
    # Degree counts hops from the changed contract, not failure probability.
    impact["degree"] = {service: 1 for service in impact["direct"]}
    impact["degree"].update({service: len(path) for service, path in impact["potential"].items()})
    readers = {(hit["file"], hit["subscriptionLine"]) for hit in finding["consumers"]}
    edges = []
    for source in sorted({hit["service"] for hit in finding["producers"]}):
        for service in impact["direct"]:
            edges.extend(edge for edge in graph.get(source, {}).get(service, [])
                         if edge["publisher"]["topic"] == finding["contract"]
                         and (edge["subscriber"]["file"], edge["subscriber"]["line"]) in readers)
    for path in impact["potential"].values():
        edges.extend(graph[path[-2]][path[-1]])
    impact["edges"] = edges
    return impact


def blast_radius(finding, downstream):
    """Return one shortest potential path per indirectly exposed service."""
    producers = {hit["service"] for hit in finding["producers"]}
    direct = sorted({hit["service"] for hit in finding["consumers"]})
    seen = producers.union(direct)
    queue = deque([service] for service in direct)
    potential = {}
    while queue:
        path = queue.popleft()
        for dependent in sorted(downstream.get(path[-1], ())):
            if dependent in seen:
                continue
            seen.add(dependent)
            potential[dependent] = path + [dependent]
            queue.append(potential[dependent])
    return {"direct": direct, "potential": potential}
