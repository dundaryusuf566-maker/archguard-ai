"""Iterative Kosaraju decomposition, in source-to-sink component order."""
from collections import defaultdict


def components(graph, nodes=()):
    reverse = defaultdict(list)
    vertices = set(nodes)
    for source, targets in graph.items():
        vertices.add(source)
        for target in targets:
            reverse[target].append(source)
            vertices.add(target)
    seen, finished = set(), []
    for root in vertices:
        if root in seen:
            continue
        seen.add(root)
        stack = [(root, iter(graph.get(root, ())))]
        while stack:
            node, children = stack[-1]
            child = next(children, None)
            if child is None:
                finished.append(node)
                stack.pop()
            elif child not in seen:
                seen.add(child)
                stack.append((child, iter(graph.get(child, ()))))
    owner, groups = {}, []
    for root in reversed(finished):
        if root in owner:
            continue
        index = len(groups)
        group = [root]
        owner[root] = index
        for node in group:
            for other in reverse.get(node, ()):
                if other not in owner:
                    owner[other] = index
                    group.append(other)
        groups.append(group)
    return owner, groups
