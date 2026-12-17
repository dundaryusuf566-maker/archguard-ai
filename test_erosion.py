import json
from pathlib import Path
import unittest

import erosion
from publish_report import summary


POLICY = json.loads((Path(__file__).parent / "examples/architecture.json").read_bytes())


def snapshot(*edges):
    scan = {"subscriptions": [], "publications": []}
    for number, (consumer, provider, topic) in enumerate(edges, start=1):
        for key, service in (("subscriptions", consumer), ("publications", provider)):
            scan[key].append(dict(service=service, topic=topic, file=service + ".ts", line=number))
    return erosion.inspect([scan], POLICY)


class ErosionTest(unittest.TestCase):
    def test_direction_and_explicit_denial(self):
        result = snapshot(("billing", "payments", "a"), ("notifications", "billing", "b"),
                          ("payments", "invoice", "c"))
        self.assertEqual([v["rule"] for v in result["violations"]], ["forbidden", "layer"])
        self.assertEqual(result["score"], 33.33)

    def test_cycle_witness_and_deduplication(self):
        edge = ("billing", "payments", "a")
        result = snapshot(edge, edge, ("payments", "billing", "b"))
        self.assertEqual(result["dependencies"], 2)
        self.assertEqual(result["score"], 0)
        self.assertEqual(len(result["violations"]), 3)
        self.assertEqual(result["violations"][0]["path"], ["billing", "payments", "billing"])

    def test_line_changes_do_not_introduce_regressions(self):
        edge = ("payments", "ledger", "a")
        old = snapshot(edge)
        result = erosion.compare_snapshots(old, snapshot(("invoice", "billing", "b"), edge))
        self.assertEqual(result["existing"], 1)
        self.assertEqual(result["introduced"], [])
        self.assertEqual(len(erosion.compare_snapshots(old, snapshot())["resolved"]), 1)

    def test_new_topic_and_resolved_at_same_score(self):
        result = erosion.compare_snapshots(snapshot(("payments", "billing", "a")),
                                           snapshot(("payments", "billing", "b")))
        self.assertEqual(len(result["introduced"]), 1)
        self.assertEqual(len(result["resolved"]), 1)
        self.assertIn("Katman ihlali", summary([], architecture=result))

    def test_incomplete_coverage(self):
        self.assertIsNone(snapshot()["score"])
        self.assertEqual(snapshot(("new", "payments", "a"))["violations"][0]["rule"], "unmapped")
        data = erosion.inspect([{"subscriptions": [{"topic": "orphan"}], "publications": []}], POLICY)
        self.assertEqual(data["unresolvedTopics"], ["orphan"])
        with self.assertRaises(ValueError):
            erosion.validate(dict(POLICY, forbidden=[["unknown", "payments"]]))
