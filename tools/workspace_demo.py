"""Create isolated local Git histories for the workspace demo and integration tests."""
from pathlib import Path
import json
import shutil
import subprocess

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"


def git(repo, *args):
    subprocess.run(["git", "-c", "user.name=ArchGuard Demo", "-c", "user.email=demo@example.invalid",
                    "-c", "commit.gpgsign=false", "-c", "core.hooksPath=" + str(repo / ".git/no-hooks"),
                    "-c", "core.autocrlf=false", *args], cwd=repo, check=True, capture_output=True)


def commit(repo):
    git(repo, "add", "-A")
    git(repo, "commit", "-m", "Local fixture")


def prepare(folder):
    manifest = folder / "workspace.json"
    shutil.copyfile(EXAMPLES / manifest.name, manifest)
    for name in ("checkout", "accounting", "analytics"):
        repo = folder / name
        repo.mkdir()
        git(repo, "init", "-b", "main")
        if name == "checkout":
            shutil.copytree(EXAMPLES / "producers/payments", repo / "go/payments")
            (repo / "contracts").mkdir()
            contract = repo / "contracts/payment.json"
            shutil.copyfile(EXAMPLES / "published.json", contract)
            commit(repo)
            git(repo, "branch", "published")
            shutil.copyfile(EXAMPLES / "proposed.json", contract)
        elif name == "accounting":
            shutil.copytree(EXAMPLES / "producers/ledger", repo / "go/ledger")
            shutil.copytree(EXAMPLES / "trilingual/python", repo / "python")
        else:
            shutil.copytree(EXAMPLES / "trilingual/ts/reporting", repo / "ts/viewer")
        commit(repo)
    return manifest


def prepare_twin(folder):
    manifest = prepare(folder)
    repo = folder / "accounting"
    source = repo / "python/invoice/consumer.py"
    original = source.read_text(encoding="utf8")
    clean = original.replace('    requests.get("https://reporting.test/status")', '')
    source.write_text(clean, encoding="utf8")
    commit(repo)
    git(repo, "branch", "baseline")
    source.write_text(original, encoding="utf8")
    commit(repo)
    git(repo, "branch", "loop")
    client = repo / "python/billing/client.py"
    client.parent.mkdir()
    client.write_text('import requests\nrequests.get("https://ledger.test/status")\n', encoding="utf8")
    commit(repo)
    git(repo, "branch", "billing")
    source.write_text(clean, encoding="utf8")
    commit(repo)
    data = json.loads(manifest.read_bytes())
    for cfg in data["repositories"]:
        if cfg["id"] == "accounting":
            cfg["base"] = "baseline"
    manifest.write_text(json.dumps(data), encoding="utf-8")
    return manifest
