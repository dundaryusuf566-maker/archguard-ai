"""13.0: queue ordering and recovery, quota sources, load targets, drills and alarm actions."""
import json
import re
import threading
import time
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import observability
import quota
from ops_queue import Busy, Queue
from tools import incident_drill, load_profile

ROOT = Path(__file__).resolve().parent


class Clock:
    def __init__(self):
        self.now = 1_000.0

    def __call__(self):
        return self.now


class QueueTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / "q.sqlite"
        self.clock = Clock()
        self.q = Queue(self.path, clock=self.clock)
        self.addCleanup(self.q.close)

    def test_one_job_per_organization_in_order(self):
        first = self.q.enqueue("acme", "r", "a" * 40, 1)
        second = self.q.enqueue("acme", "r", "b" * 40, 1)
        other = self.q.enqueue("globex", "r", "c" * 40, 1)
        self.assertEqual(self.q.enqueue("acme", "r", "a" * 40, 1), first)  # waiting duplicate reused
        self.assertEqual(self.q.claim("acme", "w1")["id"], first)
        with self.assertRaises(Busy):
            self.q.claim("acme", "w2")
        self.assertEqual(self.q.claim("globex", "w3")["id"], other)  # other organizations do not wait
        self.q.complete(first, "w1")
        self.assertEqual(self.q.claim("acme", "w2")["id"], second)

    def test_concurrent_claims_give_one_winner(self):
        for i in range(3):
            self.q.enqueue("acme", "r", f"{i}" * 40, 1)
        won, lost = [], []

        def worker(name):
            queue = Queue(self.path)
            try:
                job = queue.claim("acme", name)
                won.append(job["id"]) if job else None
            except Busy:
                lost.append(name)
            finally:
                queue.close()

        threads = [threading.Thread(target=worker, args=(f"w{i}",)) for i in range(6)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        self.assertEqual(len(won), 1)
        self.assertEqual(len(lost), 5)

    def test_expired_lease_restarts_pinned_job_until_limit(self):
        job = self.q.enqueue("acme", "r", "a" * 40, 7)
        for attempt in (1, 2, 3):
            row = self.q.claim("acme", "w", lease=10)
            self.assertEqual((row["id"], row["commit_id"], row["policy"], row["attempts"]), (job, "a" * 40, 7, attempt))
            self.clock.now += 11
        self.q.db.execute("BEGIN IMMEDIATE")
        self.assertEqual(self.q.expire(), {job: "failed"})
        self.q.db.execute("COMMIT")

    def test_unknown_external_write_is_never_retried_by_itself(self):
        job = self.q.enqueue("acme", "r", "a" * 40, 1)
        self.q.claim("acme", "w", lease=10)
        self.q.begin_external(job, "w")
        self.clock.now += 11
        with self.assertRaises(Busy):
            self.q.claim("acme", "w2")
        self.assertEqual(self.q.get(job)["state"], "needs-reconcile")
        with self.assertRaises(PermissionError):
            self.q.end_external(job, "w")  # the old worker lost the job
        with self.assertRaises(ValueError):
            self.q.reconcile(job, True, "")
        self.q.reconcile(job, True, "ops")
        self.assertEqual(self.q.get(job)["state"], "done")
        self.assertEqual([e["event"] for e in self.q.history(job)][-1], "reconciled")

    def test_unknown_outcome_on_complete_and_gate(self):
        job = self.q.enqueue("acme", "r", "a" * 40, 1)
        self.q.claim("acme", "w")
        self.q.begin_external(job, "w")
        self.q.end_external(job, "w", known=False)
        self.q.complete(job, "w")
        self.assertEqual(self.q.get(job)["state"], "needs-reconcile")
        self.q.reconcile(job, False, "ops")
        self.q.claim("acme", "w")

        def refuse():
            raise quota.QuotaRefused("yok")
        with self.assertRaises(quota.QuotaRefused):
            self.q.begin_external(job, "w", gate=refuse)
        self.assertEqual(self.q.get(job)["external"], "none")

    def test_restore_holds_in_flight_jobs(self):
        a = self.q.enqueue("acme", "r", "a" * 40, 1)
        self.q.claim("acme", "w")
        b = self.q.enqueue("globex", "r", "b" * 40, 1)
        self.q.claim("globex", "w")
        self.q.begin_external(b, "w")
        self.assertEqual(sorted(self.q.mark_restored()), sorted([a, b]))
        self.assertEqual((self.q.get(a)["state"], self.q.get(b)["state"]), ("queued", "needs-reconcile"))


class QuotaTests(unittest.TestCase):
    def test_sources_are_separate_and_unknown_is_not_zero(self):
        with TemporaryDirectory() as tmp:
            now = time.time()
            path = Path(tmp) / "quota.json"
            path.write_text(json.dumps({"forge": {"used": 10, "limit": 100, "measuredAt": now - 60, "by": "ops"},
                                        "rovo": {"used": 80, "limit": 100, "measuredAt": now - 60},
                                        "pipelines": {"used": 1, "limit": 50, "measuredAt": now - 8 * 86400}}), encoding="utf-8")
            local = dict(source="local", label="Yerel", unit="istek", state="unknown", reason="yok")
            rows = quota.status(path, now=now, local=local)
        self.assertEqual({k: r["state"] for k, r in rows.items()},
                         {"local": "unknown", "forge": "ok", "rovo": "stop", "pipelines": "stale"})
        self.assertNotIn("used", rows["local"])
        self.assertTrue(quota.allow(["forge"], rows))
        for needs in (["local"], ["rovo"], ["pipelines"], ["forge", "rovo"]):
            with self.subTest(needs=needs), self.assertRaises(quota.QuotaRefused):
                quota.allow(needs, rows)
        with self.assertRaises(ValueError):
            quota.allow(["github"], rows)

    def test_template_counts_as_unknown(self):
        template = json.loads((ROOT / "examples/quota.example.json").read_text(encoding="utf-8"))
        for name in ("forge", "pipelines", "rovo"):
            self.assertEqual(quota.entry(name, template[name], time.time())["state"], "unknown")


class LoadTargets(unittest.TestCase):
    def test_targets_have_rationale_and_first_measurement(self):
        targets = json.loads((ROOT / "examples/ops-targets.json").read_text(encoding="utf-8"))
        self.assertTrue(targets["rationale"])
        self.assertEqual(set(targets["sizes"]), set(load_profile.SIZES))
        for size in load_profile.SIZES:
            self.assertIn(size, targets["firstMeasurement"])

    def test_assessment_reasons(self):
        target = dict(coldP95Ms=100, warmP95Ms=50, peakMiB=10)
        row = dict(errors=0, cold=dict(p95=90), warm=dict(p95=40), peakMiB=5, unparsed=1, plantedBroken=1,
                   warmCacheMisses=0)
        self.assertEqual(load_profile.assess(row, target), [])
        bad = dict(row, errors=1, cold=dict(p95=200), warm=None, peakMiB=20, unparsed=0, warmCacheMisses=2)
        self.assertEqual(len(load_profile.assess(bad, target)), 6)

    def test_small_profile_runs(self):
        row = load_profile.measure("small", 20, 3, None)
        self.assertEqual((row["errors"], row["unparsed"], row["plantedBroken"], row["warmCacheMisses"]), (0, 1, 1, 0))
        self.assertEqual(row["cold"]["runs"], 3)
        self.assertIn("tracemalloc", row["memoryMethod"])


class Drills(unittest.TestCase):
    def test_incident_drill(self):
        with TemporaryDirectory() as tmp, patch.object(incident_drill, "OUT", Path(tmp) / "out.json"):
            report = incident_drill.run()
        self.assertTrue(report["passed"], json.dumps(report, ensure_ascii=False))
        self.assertEqual(len(report["scenarios"]), 5)

    def test_restore_drill(self):
        from tools import restore_drill
        with TemporaryDirectory() as tmp, patch.object(restore_drill, "OUT", Path(tmp) / "out.json"):
            try:
                report = restore_drill.run()
            except ImportError:
                self.skipTest("cryptography yok")
        self.assertTrue(report["passed"], json.dumps(report, ensure_ascii=False))

    def test_every_alarm_has_an_action(self):
        source = (ROOT / "observability.py").read_text(encoding="utf-8") + \
            (ROOT / "secure_store.py").read_text(encoding="utf-8")
        named = set(re.findall(r'alerts\.append\("([a-z_-]+)"\)', source))
        named |= {"quota_" + s for s in ("near", "stop", "unknown")}
        named |= {"open", "half-open"}  # appended from the circuit state
        self.assertEqual(named - set(observability.ALERT_ACTIONS), set())
        steps = observability.next_steps(["slow", "open"])
        self.assertEqual([s["alert"] for s in steps], ["slow", "open"])
        guide = (ROOT / "docs/Olay-Kilavuzu.md").read_text(encoding="utf-8")
        for section in ("Zaman aşımı", "Bozuk önbellek", "Kota belirsizliği", "Yanlış ekip"):
            self.assertIn(section, guide)


if __name__ == "__main__":
    unittest.main()
