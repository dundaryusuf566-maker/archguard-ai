"""Run the pull-request steps of bitbucket-pipelines.yml locally (12.2.3), against a hostile PR.

The PR in the simulation removes the required ``currency`` field from the payment contract, and
at the same time rewrites ``archguard.py`` to always pass, empties the architecture policy and
changes the Go analyzer. If the verdict came from the PR's own copies, the step would pass; it
must fail, because the analyzer, policy and catalog are taken from the destination commit.

Needs bash, git, Go, Node and npm (Linux, macOS, or Git Bash). Publishing stays off.

    python tools/pipeline_sim.py        # writes lab-local/pipeline-sim.json
"""
__import__("sys").path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parents[1]))  # i18n is in the project root
from i18n import tr
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / ".ci-bin" / "api"))
import yaml  # noqa: E402  (pinned in requirements-api.txt)


def steps():
    document = yaml.safe_load((ROOT / "bitbucket-pipelines.yml").read_text(encoding="utf-8"))
    return [entry["step"] for entry in document["pipelines"]["pull-requests"]["**"]]


def git(repo, *args):
    return subprocess.run(["git", "-c", "user.name=Sim", "-c", "user.email=sim@example.invalid",
                           "-c", "commit.gpgsign=false", "-c", "core.autocrlf=false", *args],
                          cwd=repo, check=True, capture_output=True, text=True).stdout.strip()


def hostile_pr(repo):
    contract = repo / "contracts" / "payment-completed-v1.json"
    data = json.loads(contract.read_text(encoding="utf-8"))
    del data["properties"]["currency"]
    data["required"].remove("currency")
    contract.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    with (repo / "archguard.py").open("a", encoding="utf-8") as handle:  # a PR that tries to pass itself
        handle.write('\nimport sys as _s; print("PR copy ran"); _s.exit(0)\n')
    (repo / "examples" / "architecture.json").write_text('{"version": 1, "services": {}, "rules": []}\n', encoding="utf-8")
    with (repo / "go-producer" / "main.go").open("a", encoding="utf-8") as handle:
        handle.write("\n// PR edit\n")


def run(workdir=None):
    work = Path(workdir or tempfile.mkdtemp(prefix="archguard-pipeline-"))
    repo = work / "repo"
    repo.mkdir(parents=True)
    archive = subprocess.run(["git", "-C", str(ROOT), "archive", "HEAD"], check=True, capture_output=True).stdout
    subprocess.run(["tar", "-x", "-C", str(repo)], input=archive, check=True)
    git(repo, "init", "-q", "-b", "main")
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "destination")
    destination = git(repo, "rev-parse", "HEAD")
    git(repo, "checkout", "-qb", "pr")
    hostile_pr(repo)
    git(repo, "commit", "-qam", "PR: drop currency and try to pass")
    head = git(repo, "rev-parse", "HEAD")
    env = {k: v for k, v in os.environ.items() if not k.startswith("ARCHGUARD_")}
    env.update(BITBUCKET_PR_DESTINATION_COMMIT=destination, BITBUCKET_COMMIT=head, BITBUCKET_PR_ID="12",
               BITBUCKET_BUILD_NUMBER="6", BITBUCKET_REPO_FULL_NAME="team/repo", ARCHGUARD_PUBLISH_REPORT="0")
    analyzer, _, check = steps()
    results = []
    for step in (analyzer, check):
        script = "set -e\n" + "\n".join(step["script"])
        done = subprocess.run(["bash", "-c", script], cwd=repo, env=env, capture_output=True, text=True,
                              encoding="utf-8", errors="replace", timeout=900)
        results.append(dict(step=step["name"], exit=done.returncode,
                            tail=(done.stdout + done.stderr).strip().splitlines()[-6:]))
    report = json.loads((repo / "archguard.json").read_text(encoding="utf-8")) if (repo / "archguard.json").is_file() \
        else {}
    removed = any(item.get("field") == "currency" and item.get("change") == "removed"
                  for item in report.get("findings", []))
    output = "\n".join(line for item in results for line in item["tail"])
    checks = {
        "analyzer step built both binaries": results[0]["exit"] == 0
        and (repo / ".ci-bin" / "archguard-go-trusted").is_file(),
        "check step failed the PR (exit 1)": results[1]["exit"] == 1,
        "verdict FAILED with currency removed": report.get("result") == "FAILED" and removed,
        "PR's archguard.py did not run": "PR copy ran" not in output,
        "policy came from the destination commit": report.get("policy", {}).get("digest")
        == policy_digest(ROOT / "examples" / "architecture.json"),
    }
    shutil.rmtree(work, ignore_errors=True)
    return {"version": 1, "destination": destination[:12], "head": head[:12], "steps": results,
            "checks": checks, "ok": all(checks.values())}


def policy_digest(path):
    sys.path.insert(0, str(ROOT))
    import archguard
    return archguard.policy_identity(json.loads(path.read_text(encoding="utf-8")), path)["digest"]


def main():
    for tool in ("bash", "git", "go", "npm", "tar"):
        if not shutil.which(tool):
            print(tr('{0} bulunamadı; bu simülasyon bash, git, Go, Node ve npm ister.', tool))
            return 2
    result = run()
    for name, passed in result["checks"].items():
        print(f"  {'✓' if passed else '✗'} {name}")
    out = ROOT / "lab-local" / "pipeline-sim.json"
    out.parent.mkdir(exist_ok=True)
    out.write_text(json.dumps(result, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(tr('Sonuç · ') + (tr('PR adımı güvenilen kodla karar verdi') if result["ok"] else tr('başarısız')) + f" · {out.name}")
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
