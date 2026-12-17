from collections import defaultdict
import json
from pathlib import Path
from random import Random
import tempfile
import unittest
from unittest.mock import patch

from archguard import read_blobs
from digital_twin import reachability
import erosion
from tools.scale import assess, ROOT


class ScaleTests(unittest.TestCase):
    def test_random_graphs_match_independent_walks(self):
        rng = Random(1101)
        for size in (1, 5, 20, 45):
            names = [str(i) for i in range(size)]
            services = {n: dict(team=rng.choice([None, "A", "B", "C"]),
                                criticality=rng.choice(["critical", "standard"])) for n in names}
            for p in (0, .03, .12, .4):
                adjacency = defaultdict(set)
                refs = []
                for a in names:
                    for b in names:
                        if a != b and rng.random() < p:
                            adjacency[a].add(b)
                            refs.append(dict(service=a, provider=b, kind="project", target=b, file=a, line=1))
                policy = dict(layers=dict.fromkeys(names, "app"), allows={"app": ["app"]}, forbidden=[])
                graph = erosion.inspect([dict(publications=[], subscriptions=[], references=refs)], policy)
                expected = {(a, b): path for a, targets in adjacency.items() for b in targets
                            if (path := erosion.cycle_path(adjacency, a, b))}
                self.assertEqual({(v["consumer"], v["provider"]): v["path"] for v in graph["violations"]}, expected)
                for row in reachability(services, graph["edges"]):
                    name = row["service"]
                    reached = {name}
                    for _ in names:
                        reached.update([n for n, targets in adjacency.items() if targets & reached])
                    reached.remove(name)
                    self.assertEqual(row["reachable"], len(reached))
                    self.assertEqual(row["teams"], len({services[s]["team"] for s in reached} - {None}))
                    self.assertEqual(row["critical"], sum(services[s]["criticality"] == "critical" for s in reached))

    def test_deep_chain_does_not_recurse(self):
        services = {i: dict(team="shared", criticality=None) for i in range(5000)}
        rows = reachability(services, [dict(provider=i, consumer=i+1) for i in range(4999)])
        self.assertEqual(rows[0]["reachable"], 4999)
        self.assertEqual(rows[-1]["teams"], 0)

    def test_batch_preserves_binary_boundaries(self):
        with tempfile.TemporaryDirectory() as tmp:
            paths = [(b"abc", Path(tmp) / str(i)) for i in range(65)]
            data = b"abc blob 3\nx\x00\n\n"
            with patch("archguard.git", side_effect=[data*64, data]) as call:
                read_blobs(tmp, paths)
                self.assertEqual(call.call_count, 2)
            self.assertTrue(all(p.read_bytes() == b"x\x00\n" for _, p in paths))
            for bad in (b"abc missing\n", b"abc blob 10\nx\n", b"wrong blob 0\n\n"):
                with patch("archguard.git", return_value=bad), self.assertRaises(ValueError):
                    read_blobs(tmp, [(b"abc", Path(tmp) / "bad")])

    def test_performance_gate_and_result_equivalence(self):
        limits = json.loads((ROOT / "examples/performance-limits.json").read_bytes())
        sample = dict(wallMs=100, cpuMs=120, peakRssMiB=50, cpuCores=1.2, services=60, reportHash="a")
        runs = [dict(sample, workers=n) for n in (1, 3, 3, 1)]
        baseline = assess(sample, runs, limits)
        self.assertEqual(baseline["status"], "PASSED")
        self.assertEqual(assess(dict(sample, wallMs=125), runs, limits, baseline)["status"], "PASSED")
        self.assertIn("large.wallMs.regression", assess(dict(sample, wallMs=126), runs, limits, baseline)["reasons"])
        self.assertIn("large.peakRssMiB.limit", assess(dict(sample, peakRssMiB=1000), runs, limits)["reasons"])
        runs[0]["reportHash"] = "b"
        self.assertIn("reportMismatch", assess(sample, runs, limits)["reasons"])
        with self.assertRaises(ValueError):
            assess(sample, runs[:2], limits, baseline)
