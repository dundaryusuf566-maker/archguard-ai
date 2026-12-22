"""Known limitation K1: configurable event SDKs for Go, Python and TypeScript."""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import events_config
from python_analysis import scan_python

ROOT = Path(__file__).resolve().parent
EXAMPLE = ROOT / "examples/accuracy/events.json"


def sdk(**fields):
    return dict({"id": "x", "language": "python", "module": "acme.bus", "publish": ["emit"]}, **fields)


class ConfigTest(unittest.TestCase):
    def tearDown(self):
        events_config.configure(None)

    def test_defaults_are_the_pilot_sdks_and_can_be_disabled(self):
        self.assertEqual([s["id"] for s in events_config.validate({"version": 1})],
                         ["archguard-python", "archguard-typescript", "archguard-go"])
        only = events_config.validate({"version": 1, "includeDefaults": False, "sdks": [sdk()]})
        self.assertEqual([s["id"] for s in only], ["x"])
        self.assertEqual(only[0]["topicArg"], 0)
        self.assertEqual(len(events_config.load(EXAMPLE)), 9)

    def test_invalid_configurations_are_rejected(self):
        bad = {
            "version": {"version": 2},
            "unknown field": {"version": 1, "sdks": [sdk(extra=1)]},
            "duplicate id": {"version": 1, "sdks": [sdk(), sdk()]},
            "default id": {"version": 1, "sdks": [sdk(id="archguard-go")]},
            "language": {"version": 1, "sdks": [sdk(language="cobol")]},
            "both targets": {"version": 1, "sdks": [sdk(client="a.B")]},
            "client outside python": {"version": 1, "sdks": [{"id": "x", "language": "go", "client": "a.B", "publish": ["P"]}]},
            "client without class": {"version": 1, "sdks": [{"id": "x", "language": "python", "client": "Producer", "publish": ["p"]}]},
            "no roles": {"version": 1, "sdks": [{"id": "x", "language": "python", "module": "m"}]},
            "bad name": {"version": 1, "sdks": [sdk(publish=["emit()"])]},
            "same role name": {"version": 1, "sdks": [sdk(subscribe=["emit"])]},
            "index": {"version": 1, "sdks": [sdk(topicArg=-1)]},
            "keyword outside python": {"version": 1, "sdks": [sdk(language="go", topicKeyword="t")]},
            "property outside ts": {"version": 1, "sdks": [sdk(topicProperty="topic")]},
        }
        for name, data in bad.items():
            with self.subTest(name), self.assertRaises(ValueError):
                events_config.validate(data)

    def test_environment_variable_and_digest(self):
        default = events_config.digest()
        with mock.patch.dict(os.environ, {events_config.CONFIG_ENV: str(EXAMPLE)}):
            events_config.configure(None)
            self.assertEqual(len(events_config.current()), 9)
            self.assertNotEqual(events_config.digest(), default)
            payload = json.loads(events_config.environment("go")[events_config.ENV])
            self.assertEqual([s["id"] for s in payload], ["archguard-go", "acme-go"])

    def test_workspace_cache_key_depends_on_configuration(self):
        import workspace_analysis
        events_config.configure(None)
        before = workspace_analysis.engine_version()
        events_config.configure(events_config.load(EXAMPLE))
        self.assertNotEqual(workspace_analysis.engine_version(), before)


class PythonScannerTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def write(self, name, text):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")

    def test_client_scope_shadowing_and_lists(self):
        self.write("svc/app.py", (
            "from confluent_kafka import Producer\n"
            "producer = Producer({})\n\n"
            "def a():\n    producer.produce('t.a', value=1)\n\n"
            "def b(producer):\n    producer.produce('t.b', value=1)\n\n"
            "def c():\n    local = Producer({})\n    local.produce(topic='t.c', value=1)\n\n"
            "def d(name):\n    producer.produce([name, 't.d'], value=1)\n"))
        sdks = events_config.validate({"version": 1, "includeDefaults": False, "sdks": [
            {"id": "p", "language": "python", "client": "confluent_kafka.Producer", "publish": ["produce"],
             "topicKeyword": "topic"}]})
        graph = scan_python(self.root, sdks=sdks)
        self.assertEqual(sorted(p["topic"] for p in graph["publications"]), ["t.a", "t.c", "t.d"])
        self.assertEqual([(u["line"], u["role"]) for u in graph["unresolved"]], [(15, "publish")])

    def test_required_payload_argument(self):
        self.write("svc/app.py", "from acme.bus import emit\nemit('t.only')\nemit('t.full', {})\n")
        sdks = events_config.validate({"version": 1, "includeDefaults": False, "sdks": [
            sdk(payloadArg=1, payloadKeyword="payload")]})
        self.assertEqual([p["topic"] for p in scan_python(self.root, sdks=sdks)["publications"]], ["t.full"])


class CommandLineTest(unittest.TestCase):
    def test_events_config_flag_and_report_record(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp, "report.json")
            base = [sys.executable, "archguard.py", "examples/published.json", "examples/published.json",
                    "--python-root", "examples/accuracy/python", "--architecture", "examples/architecture.json",
                    "--json-out", str(out)]
            subprocess.run(base, cwd=ROOT, capture_output=True, text=True, encoding="utf-8")
            plain = json.loads(out.read_text(encoding="utf-8"))
            subprocess.run(base + ["--events-config", str(EXAMPLE)], cwd=ROOT, capture_output=True, text=True, encoding="utf-8")
            configured = json.loads(out.read_text(encoding="utf-8"))
            bad = Path(tmp, "bad.json")
            bad.write_text('{"version": 9}', encoding="utf-8")
            failed = subprocess.run(base + ["--events-config", str(bad)], cwd=ROOT, capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(len(plain["eventSdks"]["ids"]), 3)
        self.assertIn("confluent-producer", configured["eventSdks"]["ids"])
        topics = {e["target"] for e in configured["architecture"]["after"]["edges"] if e["kind"] == "event"}
        self.assertIn("urn:acc:OrderBilled:v1", topics)
        self.assertNotIn("urn:acc:OrderBilled:v1",
                         {e["target"] for e in plain["architecture"]["after"]["edges"] if e["kind"] == "event"})
        self.assertEqual(failed.returncode, 2)
        self.assertIn("Olay SDK yapılandırması", failed.stderr + failed.stdout)


if __name__ == "__main__":
    unittest.main()
