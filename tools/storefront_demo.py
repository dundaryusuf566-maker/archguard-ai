"""Storefront demo (Tur 7): an English sample repository and one pull request, checked end to end.

    python tools/project.py demo --storefront     (or: archguard demo --storefront)

The repository is built from examples/storefront (main) and examples/storefront-pr (the pull request) in
lab-local/storefront as a real Git repository with two commits, then checked the way a team would:

    archguard scan lab-local/storefront --base main

Four services in four languages share one Kafka topic, orders.placed, described by an AsyncAPI 3 contract.
checkout (Go) publishes it; billing (Python), shipping (TypeScript) and loyalty (Kotlin) read it. The pull
request sends totalAmount as text, drops TRY from the currencies and makes the postal code optional. The check
must fail with exactly these three findings and name the reader of each field by file and line. Nothing is sent
anywhere and no network is used.
"""
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / "examples" / "storefront"
CHANGE = ROOT / "examples" / "storefront-pr"
EXPECTED = {
    ("totalAmount", "type-changed"): {"billing", "loyalty"},
    ("currency", "enum-narrowed"): {"billing"},
    ("shippingAddress.postalCode", "optional"): {"shipping"},
}
IDENTITY = ["-c", "user.name=Storefront Demo", "-c", "user.email=demo@storefront.invalid",
            "-c", "commit.gpgsign=false", "-c", "core.autocrlf=false"]


def git(repo, *args):
    subprocess.run(["git", *IDENTITY, *args], cwd=repo, check=True, stdout=subprocess.DEVNULL)


def prepare(target):
    """Build the demo repository: main holds examples/storefront, branch money-as-text the pull request."""
    target = Path(target)
    if target.exists():
        shutil.rmtree(target)
    shutil.copytree(BASE, target)
    git(target, "init", "-q", "-b", "main")
    git(target, "add", "-A")
    git(target, "commit", "-q", "-m", "Storefront: checkout, billing, shipping and loyalty")
    git(target, "checkout", "-q", "-b", "money-as-text")
    shutil.copytree(CHANGE, target, dirs_exist_ok=True)
    git(target, "add", "-A")
    git(target, "commit", "-q", "-m", "Send totalAmount as text so no precision is lost")
    return target


def findings(report):
    found = {}
    for item in report["findings"]:
        readers = {hit["service"] for hit in item.get("consumers", []) if isinstance(hit, dict) and hit.get("service")}
        found[(item.get("field"), item.get("change"))] = readers
    return found


def run(folder):
    repo = prepare(Path(folder) / "storefront")
    env = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONUTF8="1")
    command = [sys.executable, str(ROOT / "archguard_cli.py"), "scan", str(repo), "--base", "main"]
    print("+ archguard scan", repo, "--base main", flush=True)
    status = subprocess.run(command, cwd=repo, env=env).returncode
    out = repo / "archguard-report"
    report = json.loads((out / "report.json").read_text(encoding="utf-8"))
    if status != 1 or report.get("result") != "FAILED":
        raise SystemExit(f"Storefront demo: expected a failed check, got exit {status}")
    if findings(report) != EXPECTED:
        raise SystemExit(f"Storefront demo: unexpected findings {findings(report)}")
    return out


if __name__ == "__main__":
    print(run(Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "lab-local"))
