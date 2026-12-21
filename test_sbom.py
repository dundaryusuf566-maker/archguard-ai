"""Tur 3: the CycloneDX SBOM is complete, valid, deterministic, and every licence is allowed or reviewed."""
import copy
import json
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "tools"))
import sbom  # noqa: E402


class SbomTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.bom, cls.policy = sbom.build()
        cls.refs = {c["bom-ref"]: c for c in cls.bom["components"]}

    def test_valid_cyclonedx_1_6(self):
        self.assertEqual(sbom.validate(self.bom), [])

    def test_the_validator_really_checks(self):
        broken = copy.deepcopy(self.bom)
        broken["components"][0]["licenses"] = [{"license": {"id": "Not-A-Real-Licence"}}]
        broken["components"][1]["type"] = "spaceship"
        self.assertGreaterEqual(len(sbom.validate(broken)), 2)

    def test_same_commit_same_file(self):
        again, _ = sbom.build()
        self.assertEqual(json.dumps(again, sort_keys=True), json.dumps(self.bom, sort_keys=True))
        self.assertRegex(self.bom["serialNumber"], r"^urn:uuid:[0-9a-f-]{36}$")

    def test_every_pinned_python_requirement_is_listed_with_a_reviewed_licence(self):
        pinned = set()
        for path in ROOT.glob("requirements-*.txt"):
            for line in path.read_text(encoding="utf-8").splitlines():
                spec = line.split("#")[0].split(";")[0].strip()
                if spec:
                    name, version = spec.split("==")
                    pinned.add(f"{re.sub(r'[-_.]+', '-', name).lower()}=={version}")
        listed = {f"{c['name']}=={c['version']}" for c in self.bom["components"] if c.get("purl", "").startswith("pkg:pypi/")}
        self.assertEqual(listed, pinned)
        self.assertEqual(set(self.policy["python"]), pinned, "update tools/license-policy.json when a pin changes")

    def test_every_npm_package_of_the_three_lock_files(self):
        names = set()
        for lock in sbom.LOCKS:
            for path, pkg in json.loads((ROOT / lock).read_text(encoding="utf-8"))["packages"].items():
                if path:
                    names.add((path.rsplit("node_modules/", 1)[-1], pkg["version"]))
        listed = {(c["name"], c["version"]) for c in self.bom["components"] if c.get("purl", "").startswith("pkg:npm/")}
        self.assertEqual(listed, names)
        typescript = self.refs["pkg:npm/typescript@5.9.3"]
        self.assertEqual(typescript["scope"], "required")
        self.assertEqual(len(typescript["hashes"][0]["content"]), 128)  # SHA-512 from the lock file's integrity
        esbuild = next(c for c in self.bom["components"] if c["name"] == "esbuild")
        self.assertEqual(esbuild["scope"], "excluded")  # dev dependency of the Jira app

    def test_licences_pass_the_policy(self):
        problems, reviewed = sbom.check_licences(self.bom, self.policy)
        self.assertEqual(problems, [])
        self.assertTrue(all(r["reason"] for r in reviewed))
        self.assertIn("pkg:deb/debian/git?distro=debian-12", {r["component"] for r in reviewed})

    def test_an_unreviewed_copyleft_licence_fails(self):
        bom = copy.deepcopy(self.bom)
        bom["components"].append({"type": "library", "bom-ref": "pkg:npm/left-pad@1.0.0", "name": "left-pad",
                                  "purl": "pkg:npm/left-pad@1.0.0", "licenses": [{"license": {"id": "GPL-3.0-only"}}]})
        bom["components"].append({"type": "library", "bom-ref": "pkg:npm/no-licence@1.0.0", "name": "no-licence",
                                  "purl": "pkg:npm/no-licence@1.0.0"})
        problems, _ = sbom.check_licences(bom, self.policy)
        self.assertEqual(len(problems), 2)

    def test_dual_licence_or_passes_and_with_needs_review(self):
        policy = dict(self.policy, reviewed=[])
        bom = {"components": [{"type": "library", "bom-ref": "a", "purl": "pkg:x/a",
                               "licenses": [{"expression": "Apache-2.0 OR BSD-3-Clause"}]},
                              {"type": "library", "bom-ref": "b", "purl": "pkg:x/b",
                               "licenses": [{"expression": "GPL-2.0-only WITH Classpath-exception-2.0"}]}]}
        problems, _ = sbom.check_licences(bom, dict(policy, python={}))
        self.assertEqual(len(problems), 1)
        self.assertIn("pkg:x/b", problems[0])

    def test_analyzers_have_no_third_party_dependencies(self):
        go = self.refs["pkg:golang/stdlib@1.27.5"]
        self.assertIn("go/parser", next(p["value"] for p in go["properties"] if p["name"] == "archguard:packages"))
        self.assertEqual(self.refs["archguard:jdk"]["type"], "platform")

    def test_docker_and_data_files(self):
        docker = [c for c in self.bom["components"] if c["type"] == "container"]
        self.assertEqual({c["name"] for c in docker}, {"golang", "node", "python"})
        schema = next(c for c in self.bom["components"] if c["name"] == "sarif-schema")
        self.assertEqual(len(schema["hashes"][0]["content"]), 64)
        root = self.bom["metadata"]["component"]
        self.assertEqual(root["licenses"], [{"license": {"id": "Apache-2.0"}}])
        graph = {d["ref"]: d["dependsOn"] for d in self.bom["dependencies"]}
        self.assertEqual(set(graph), {root["bom-ref"]} | set(self.refs))  # every component is in the graph


if __name__ == "__main__":
    unittest.main()
