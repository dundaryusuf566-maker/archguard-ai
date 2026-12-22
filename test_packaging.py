"""15.0.2: pyproject, the single archguard command, Docker image and CI definitions."""
import io
import re
import unittest
from contextlib import redirect_stdout, redirect_stderr
from pathlib import Path

import archguard_cli

ROOT = Path(__file__).resolve().parent


class PackagingTests(unittest.TestCase):
    def test_every_root_module_is_packaged(self):
        text = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
        listed = set(re.findall(r'^\s+"(\w+)",?$', text.split("py-modules = [", 1)[1].split("]", 1)[0], re.M))
        modules = {p.stem for p in ROOT.glob("*.py") if not p.name.startswith("test_")}
        self.assertEqual(listed, modules)
        self.assertIn('archguard = "archguard_cli:main"', text)
        self.assertIn('license = "Apache-2.0"', text)

    def test_versions_agree_including_pyproject(self):
        import sys
        sys.path.insert(0, str(ROOT / "tools"))
        import release_package
        found = release_package.versions(ROOT)
        self.assertEqual(found["pyproject.toml"], found["package.json"])
        self.assertEqual(release_package.pep440("0.13.0-rc.1"), "0.13.0rc1")
        self.assertEqual(release_package.from_pep440("1.2.3b4"), "1.2.3-beta.4")
        self.assertEqual(release_package.pep440("1.0.0"), "1.0.0")

    def test_cli_dispatch(self):
        out = io.StringIO()
        with redirect_stdout(out):
            self.assertEqual(archguard_cli.main(["version"]), 0)
        self.assertRegex(out.getvalue().strip(), r"^\d+\.\d+\.\d+")
        with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            self.assertEqual(archguard_cli.main(["nope"]), 2)
            code = archguard_cli.main(["check", "examples/published.json", "examples/published.json"])
        self.assertEqual(code, 0)
        for name, (script, _) in archguard_cli.COMMANDS.items():
            self.assertTrue((ROOT / script).is_file(), name)

    def test_image_and_ci(self):
        docker = (ROOT / "Dockerfile").read_text(encoding="utf-8")
        for part in ("go build", "npm ci", "openjdk-17", "pip install --no-cache-dir --no-deps -e .", "USER archguard",
                     'ENTRYPOINT ["archguard"]'):
            self.assertIn(part, docker)
        ignore = (ROOT / ".dockerignore").read_text(encoding="utf-8").split()
        for path in (".git", "lab-local", ".ci-bin", "node_modules"):
            self.assertIn(path, ignore)
        ci = (ROOT / ".github/workflows/ci.yml").read_text(encoding="utf-8")
        self.assertIn("check --strict", ci)
        self.assertIn("windows-2025", ci)
        self.assertIn("ubuntu-24.04", ci)
        for _, ref in re.findall(r"uses: ([^@\s]+)@(\S+)", ci):
            self.assertRegex(ref, r"^[0-9a-f]{40}$")
        self.assertIn("macos-15", ci)
        self.assertIn("ubuntu-24.04-arm", ci)
        self.assertIn("uses: ./", ci)  # the GitHub Action is tested on every run

    def test_every_workflow_pins_actions(self):
        for workflow in (ROOT / ".github/workflows").glob("*.yml"):
            text = workflow.read_text(encoding="utf-8")
            for _, ref in re.findall(r"uses: ([^@\s]+)@(\S+)", text):
                self.assertRegex(ref, r"^[0-9a-f]{40}$", workflow.name)
            self.assertNotIn("pull_request_target", text, workflow.name)

    def test_android_release(self):
        # Tur 7: the signing key comes only from secrets, through env, and is deleted after the build.
        text = (ROOT / ".github/workflows/android-release.yml").read_text(encoding="utf-8")
        run_lines = [line for line in text.splitlines() if "secrets." in line]
        self.assertTrue(run_lines)
        self.assertTrue(all(re.match(r"\s+[A-Z0-9_]+: \$\{\{ secrets\.[A-Z0-9_]+ \}\}$", line) for line in run_lines), run_lines)
        self.assertIn('rm -f "$RUNNER_TEMP/release.jks"', text)
        self.assertIn("apksigner", text)
        gradle = (ROOT / "android/app/build.gradle.kts").read_text(encoding="utf-8")
        self.assertIn('System.getenv("ARCHGUARD_KEYSTORE")', gradle)
        self.assertIn("lockAllConfigurations()", gradle)
        ignore = (ROOT / "android/.gitignore").read_text(encoding="utf-8").split()
        self.assertIn("*.jks", ignore)

    def test_android_lockfiles(self):
        # Tur 7: a version changed in build.gradle.kts without refreshing the lockfile fails here, before CI.
        app = (ROOT / "android/app/build.gradle.kts").read_text(encoding="utf-8")
        locked = (ROOT / "android/app/gradle.lockfile").read_text(encoding="utf-8").splitlines()
        modules = {line.split("=")[0] for line in locked if ":" in line and not line.startswith("#")}
        direct = re.findall(r'"([\w.-]+:[\w.-]+:[\w.-]+)"', app)
        self.assertGreaterEqual(len(direct), 5)
        self.assertEqual([m for m in direct if m not in modules], [])
        self.assertIn("releaseRuntimeClasspath", "\n".join(locked))
        plugins = (ROOT / "android/build.gradle.kts").read_text(encoding="utf-8")
        script = (ROOT / "android/buildscript-gradle.lockfile").read_text(encoding="utf-8")
        android = re.search(r'com\.android\.application"\) version "([^"]+)"', plugins).group(1)
        self.assertIn(f"com.android.tools.build:gradle:{android}=", script)

    def test_github_action(self):
        action = (ROOT / "action.yml").read_text(encoding="utf-8")
        self.assertIn("using: composite", action)
        self.assertIn("tools/install.py", action)
        steps = "\n".join(line for line in action.splitlines() if not line.lstrip().startswith("#"))
        for _, ref in re.findall(r"uses: ([^@\s]+)@(\S+)", steps):
            self.assertRegex(ref, r"^[0-9a-f]{40}$")
        self.assertNotIn("${{ inputs.args }}\n", action.split("run: |")[-1])  # inputs reach the shell through env


if __name__ == "__main__":
    unittest.main()
