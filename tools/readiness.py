"""Offline release checks for the bundled examples, not an authorization to deploy."""
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]
if __name__ == "__main__":
    sys.path.insert(0, str(ROOT))

import erosion
import migration
from digital_twin import reachability
from python_analysis import scan_python
from tools import build_checks as builds
from tools.hygiene import findings
from tools.readiness_view import render
from workspace_analysis import Cache


def check(name, task):
    start = time.monotonic()
    try:
        result = dict(status="passed", metrics=task())
    except FileNotFoundError:
        result = dict(status="blocked", reason="tool-or-input-missing")
    except subprocess.TimeoutExpired:
        result = dict(status="failed", reason="timeout")
    except subprocess.CalledProcessError as exc:
        result = dict(status="failed", reason="command", exitCode=exc.returncode)
    except Exception as exc:
        # Raw exceptions can include paths, source code and environment values.
        result = dict(status="failed", reason=type(exc).__name__)
    result.update(name=name, seconds=round(time.monotonic() - start, 3))
    print(f"{name} · {result['status']} · {result['seconds']}s", flush=True)
    return result


def require(condition):
    if not condition:
        raise ValueError("Readiness invariant failed")


def hygiene():
    names = subprocess.check_output(["git", "ls-files", "--cached", "--others", "--exclude-standard", "-z"],
                                    cwd=ROOT, env=builds.environment()).decode().split("\0")[:-1]
    require(names)
    for name in names:
        path = ROOT / name
        require(not path.is_symlink() and path.is_file() and not list(findings(Path(name), path.read_bytes())))
    return dict(files=len(names))


def stress(services):
    """Generate a real local Git tree and scan the working files. No per-blob Git extraction."""
    if not 2 <= services <= 5000:
        raise ValueError("Service count outside supported range")
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        policy = prepare_stress(root, services)
        return measure_tree(root, policy)


def prepare_stress(root, services):
    builds.command("git", "init", "-q", cwd=root)
    layers, hosts = {}, {}
    for i in range(services):
        name = f"svc{i:04d}"
        layers[name] = "app"
        hosts[name + ".test"] = name
        folder = root / "src" / name
        folder.mkdir(parents=True)
        code = "import requests\n"
        if i:
            code += f'requests.get("https://svc{i-1:04d}.test/health")\n'
        for file, src in (("client.py", code), ("models.py", "class Invoice: pass\n"),
                          ("service.py", "def status(): return True\n")):
            (folder / file).write_text(src, encoding="utf-8")
    builds.command("git", "-c", "core.autocrlf=false", "add", "--", "src", cwd=root)
    tree = builds.command("git", "write-tree", cwd=root)
    files = builds.command("git", "ls-tree", "-r", "--name-only", tree, cwd=root).splitlines()
    require(len(files) == services * 3)
    return dict(layers=layers, allows={"app": ["app"]}, forbidden=[], hosts=hosts)


def measure_tree(root, policy):
    layers = policy["layers"]
    services = len(layers)
    start = time.monotonic()
    scan = scan_python(root / "src")
    scanned = time.monotonic()
    arch = erosion.inspect([scan], policy)
    rank = reachability({s: dict(team=None, criticality=None) for s in layers}, arch["edges"])
    done = time.monotonic()
    require(arch["dependencies"] == services - 1 and arch["score"] == 100
            and rank[0]["reachable"] == services - 1 and rank[-1]["reachable"] == 0)
    return dict(services=services, files=services * 3, edges=arch["dependencies"],
                scanMs=round(1000 * (scanned-start)), graphMs=round(1000 * (done-scanned)),
                reachable=rank[0]["reachable"])


def resilience():
    sentinel = "ARCHGUARD_SYNTHETIC_PRIVATE_VALUE"
    code = "import os,sys;sys.exit(int(" + repr(sentinel) + " in os.environ))"
    # Restoring the entire Windows environment can lose empty Git config values.
    previous = os.environ.get(sentinel)
    try:
        os.environ[sentinel] = "probe"
        builds.command(sys.executable, "-I", "-c", code)
    finally:
        if previous is None:
            os.environ.pop(sentinel, None)
        else:
            os.environ[sentinel] = previous
    try:
        builds.command(sys.executable, "-I", "-c", "import time;time.sleep(5)", timeout=0.3)
    except subprocess.TimeoutExpired:
        pass
    else:
        raise ValueError("timeout not enforced")
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        Cache(folder).get(["test"], lambda: ["clean"])
        next(folder.glob("*.json")).write_bytes(b"{corrupt")
        fresh = Cache(folder)
        require(fresh.get(["test"], lambda: ["recomputed"]) == ["recomputed"])
        require(fresh.stats["misses"] == 1)
    return dict(environmentProbe=True, timeoutEnforced=True, corruptCacheRebuilt=True)


def fixtures(pool):
    """Use the exact same patch generator and Git validation as migrate."""
    base = ROOT / "examples/migration"
    policy = json.loads((ROOT / "examples/architecture.json").read_bytes())
    plan = json.loads((base / "plan.json").read_bytes())
    roots, rules = migration.configuration(plan, policy)
    files = migration.snapshot(base / "src", roots)
    candidate, changes = migration.preview(files, roots, rules, policy)
    require(len(changes) == 6 and len(candidate["moves"]) == 6 and not candidate["delta"]["introduced"])
    with tempfile.TemporaryDirectory() as tmp:
        after = Path(tmp)
        for name, data in {**files, **changes}.items():
            path = after / name
            path.parent.mkdir(exist_ok=True, parents=True)
            path.write_bytes(data)

        def compare(lang):
            original = builds.money(lang, base / "src", False)
            proposed = builds.money(lang, after, True)
            require(original == proposed == "25")
            return dict(before=original, after=proposed)

        return list(pool.map(lambda lang: check("fixture." + lang, lambda: compare(lang)), sorted(roots)))


def regression():
    env = builds.environment()
    sys.path.insert(0, str(ROOT))
    try:
        import local_browser
        chrome = local_browser.path()
    finally:
        sys.path.remove(str(ROOT))
    if chrome:
        env.setdefault("ARCHGUARD_BROWSER", chrome)
    with tempfile.TemporaryFile() as log:
        run = subprocess.run([sys.executable, "tools/project.py", "check"], cwd=ROOT, env=env,
                             stdout=log, stderr=subprocess.STDOUT, timeout=600)
        log.seek(0)
        text = log.read().decode("utf8", errors="replace")
    if run.returncode:
        raise subprocess.CalledProcessError(run.returncode, "project check")
    python = re.search(r"Ran (\d+) tests?", text)
    node = re.search(r"\bpass (\d+)", text)
    skipped = sum(int(n) for n in re.findall(r"skipped[= ](\d+)", text))
    require(python and node and int(python[1]) and int(node[1]) and not skipped)
    return dict(python=int(python[1]), node=int(node[1]), skipped=skipped)


def run_all(workers, services):
    if not 1 <= workers <= 4:
        raise ValueError("1–4 workers required")
    results = [check("source-hygiene", hygiene), check("recovery", resilience)]
    with ThreadPoolExecutor(max_workers=workers) as pool:
        results.extend(pool.map(lambda name: check("build." + name, lambda: builds.product(name)),
                                ("go", "java", "jira")))
        def batch():
            rows = fixtures(pool)
            results.extend(rows)
            require(len(rows) == 6 and all(row["status"] == "passed" for row in rows))
            return {"languages": len(rows)}
        results.append(check("migration", batch))
    results.append(check("load", lambda: stress(services)))
    results.append(check("regression", regression))
    return dict(version=1, scope="offline-fixtures", workers=workers,
                status="PASSED" if all(r["status"] == "passed" for r in results) else "BLOCKED",
                checks=results)


def main(workers, services):
    report = run_all(workers, services)
    folder = ROOT / "lab-local"
    folder.mkdir(exist_ok=True)
    dest = folder / "readiness.json"
    migration.write_file(dest, json.dumps(report, indent=2).encode())
    migration.write_file(folder / "readiness.html", render(report).encode())
    print(report["status"], dest, flush=True)
    return 0 if report["status"] == "PASSED" else 1
