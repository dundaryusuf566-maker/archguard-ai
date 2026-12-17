"""One isolated measurement per Python process. The parent controls the fixture."""
from pathlib import Path
import json
import sys
import threading
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / ".ci-bin/perf"))

from tools.readiness import prepare_stress, measure_tree, require
from workspace_analysis import analyze, digest


def measure(task):
    try:
        import psutil
    except ImportError as exc:
        raise ValueError("Install the measurement dependency with python tools/project.py perf") from exc

    current = psutil.Process()
    done = threading.Event()
    children, samples = {}, []

    def sample():
        rss = current.memory_info().rss
        for proc in current.children(recursive=True):
            try:
                with proc.oneshot():
                    usage = proc.cpu_times()
                    children[proc.pid, proc.create_time()] = usage.user + usage.system
                    rss += proc.memory_info().rss
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                continue
        samples.append(rss)

    def monitor():
        while not done.wait(0.05):
            sample()

    sample()
    thread = threading.Thread(target=monitor, daemon=True)
    thread.start()
    start, cpu = time.perf_counter(), time.process_time()
    try:
        result = task()
        elapsed = time.perf_counter() - start
        used = time.process_time() - cpu
    finally:
        done.set()
        thread.join()
    sample()
    used += sum(children.values())
    return dict(wallMs=round(elapsed*1000, 2), cpuMs=round(used*1000, 2),
                cpuCores=round(used/elapsed, 2), peakRssMiB=round(max(samples)/1048576, 2),
                samples=len(samples), **result)


def mixed(root, workers):
    policy = json.loads((root / "policy.json").read_bytes())
    report = analyze(root / "workspace.json", policy, {}, workers=workers)
    n = len(policy["layers"])
    after = report["architecture"]["after"]
    require(report["result"] == "PASSED" and after["dependencies"] == n-1 and after["score"] == 100)
    require(report["twin"]["versions"][-1]["ranking"][0]["reachable"] == n-1)
    require(len(report["workspace"]["services"]) == n)
    return dict(workers=workers, services=n, edges=after["dependencies"], reportHash=digest(report))


if __name__ == "__main__":
    kind, folder, value = sys.argv[1:]
    root = Path(folder)
    if kind == "large":
        policy = prepare_stress(root, int(value))
        result = measure(lambda: measure_tree(root, policy))
    elif kind == "mixed":
        result = measure(lambda: mixed(root, int(value)))
    else:
        raise ValueError("Unknown measurement")
    print(json.dumps(result))
