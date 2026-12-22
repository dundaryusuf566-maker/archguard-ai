import contextlib
import io
import json
from pathlib import Path
import tempfile
import unittest

from digital_twin import checkpoints, difference, reachability
from tools.workspace_demo import EXAMPLES, prepare_twin
from workspace_analysis import analyze, repositories
from archguard import git


class TwinTests(unittest.TestCase):
    def test_distinct_reach_through_diamond_cycle_and_isolate(self):
        services = {s: dict(team="team" if s != "d" else None, criticality="critical" if s == "d" else "standard")
                    for s in "abcde"}
        edges = [dict(provider=a, consumer=b) for a, b in ("ab", "ac", "bd", "cd", "da", "ab")]
        ranking = {r["service"]: r for r in reachability(services, edges)}
        self.assertEqual(ranking["a"], dict(service="a", direct=2, reachable=3, teams=1, critical=1))
        self.assertEqual(ranking["e"]["reachable"], 0)
        self.assertEqual(ranking["d"]["critical"], 0)

    def test_no_score_is_not_zero(self):
        empty = dict(health=dict(score=None, noncompliant=0), edges=[], services={})
        other = dict(health=dict(score=0, noncompliant=1), services={"a": {}, "b": {}},
                     edges=[dict(consumer="a", provider="b", kind="http", target="x", rules=["layer"])])
        result = difference(empty, other)
        self.assertIsNone(result["scoreDelta"])
        self.assertEqual(result["servicesAdded"], ["a", "b"])
        self.assertEqual(len(result["added"]), 1)

    def test_four_releases_and_invalid_order(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            manifest = prepare_twin(root)
            with contextlib.redirect_stdout(io.StringIO()):
                data = analyze(manifest, json.loads((EXAMPLES / "architecture.json").read_bytes()),
                               json.loads((EXAMPLES / "services.json").read_bytes()), timeline=EXAMPLES / "timeline.json")
            twin = data["twin"]
            versions = twin["versions"]
            self.assertEqual([v["health"]["score"] for v in versions], [100, 40, 33.33, 80])
            self.assertEqual([v["health"]["cyclicServices"] for v in versions], [0, 3, 3, 0])
            self.assertEqual(versions[0]["commits"]["checkout"], versions[2]["commits"]["checkout"])
            self.assertNotEqual(versions[2]["commits"]["checkout"], versions[-1]["commits"]["checkout"])
            self.assertEqual(versions[-1]["ranking"][0]["service"], "payments")
            self.assertEqual(versions[-1]["ranking"][0]["reachable"], 4)
            self.assertEqual(twin["transitions"][1]["servicesAdded"], ["billing"])
            self.assertEqual(len(twin["transitions"][2]["changed"]), 2)
            self.assertEqual(twin["overall"]["scoreDelta"], -20)
            self.assertEqual(data["result"], "FAILED")
            repos = repositories(manifest)
            rows = json.loads((EXAMPLES / "timeline.json").read_bytes())
            path = root / "bad.json"
            for values in (rows[::-1], [rows[0], rows[0]], [{"label": "x", "refs": {"bad": "main"}}],
                           [{"label": "x", "refs": {"accounting": "baseline"}}]):
                path.write_text(json.dumps(values), encoding="utf-8")
                with self.assertRaises(ValueError):
                    checkpoints(repos, path, git)
