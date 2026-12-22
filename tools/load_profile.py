"""Cold and warm scan times on small, medium and large workspaces (13.0.1).

    python tools/load_profile.py [--repeats 5] [--sizes small,medium,large] [--targets examples/ops-targets.json]

Each size is a generated Git workspace of Python services in a chain, with one deliberately broken
file per 50 services so "taranamayan dosya" is never trivially zero. A cold run starts with an
empty cache folder; a warm run reuses the cache of a previous run on the same commit. For each
size the report gives median, P95 and maximum duration, peak memory, the number of files that
could not be parsed and the number of failed runs, and compares them with the targets.

Memory is the process RSS when psutil is installed (python tools/project.py perf); otherwise it
is Python's own allocation peak (tracemalloc) and the report says so, because that figure leaves
out the interpreter itself. The report goes to lab-local/load-report.json.
"""
__import__("sys").path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parents[1]))  # i18n is in the project root
from i18n import tr
import argparse
import json
import math
import platform
import sys
import tempfile
import time
import tracemalloc
from pathlib import Path
from statistics import median

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from tools.workspace_demo import git, commit  # noqa: E402
from workspace_analysis import analyze  # noqa: E402

SIZES = {"small": 20, "medium": 100, "large": 400}
TARGETS = ROOT / "examples" / "ops-targets.json"
OUT = ROOT / "lab-local" / "load-report.json"


def generate(root, services):
    repo = root / "ws"
    repo.mkdir()
    git(repo, "init", "-b", "main")
    layers, modules = {}, {}
    broken = 0
    for i in range(services):
        name, prev = f"svc{i:04d}", f"svc{i-1:04d}"
        layers[name] = "app"
        folder = repo / "python" / name
        folder.mkdir(parents=True)
        if i:
            modules[f"pilot.{prev}"] = prev
        (folder / "client.py").write_text(f"from pilot.{prev} import Money\n" if i else "class Money: pass\n",
                                          encoding="utf-8")
        (folder / "models.py").write_text("class Invoice:\n    total = 0\n", encoding="utf-8")
        if i % 50 == 3:
            (folder / "broken.py").write_text("def (:\n", encoding="utf-8")
            broken += 1
    commit(repo)
    policy = dict(layers=layers, allows={"app": ["app"]}, forbidden=[], modules=modules)
    manifest = root / "workspace.json"
    manifest.write_text(json.dumps(dict(repositories=[dict(id="ws", path="ws", roots={"python": "python"})])),
                        encoding="utf-8")
    return manifest, policy, broken


def psutil_module():
    sys.path.insert(0, str(ROOT / ".ci-bin/perf"))
    try:
        import psutil
        return psutil
    except ImportError:
        return None
    finally:
        sys.path.pop(0)


def one(manifest, policy, cache):
    start = time.perf_counter()
    try:
        report = analyze(manifest, policy, {}, cache_dir=cache)
    except Exception as error:  # noqa: BLE001 - a failed run is a measurement, not a crash
        return dict(ms=round((time.perf_counter() - start) * 1000, 1), error=type(error).__name__)
    ms = round((time.perf_counter() - start) * 1000, 1)
    after = report["architecture"]["after"]
    return dict(ms=ms, result=report["result"], unparsed=len(after.get("unparsed", [])),
                hits=report["workspace"]["cache"]["hits"], misses=report["workspace"]["cache"]["misses"])


def stats(values):
    values = sorted(values)
    if not values:
        return None
    return dict(median=round(median(values), 1), p95=values[math.ceil(0.95 * len(values)) - 1], max=values[-1],
                runs=len(values))


def memory(manifest, policy, cache, psutil):
    if psutil:
        before = psutil.Process().memory_info().rss
        one(manifest, policy, cache)
        return round(max(before, psutil.Process().memory_info().rss) / 1048576, 1), tr('psutil RSS (süreç)')
    tracemalloc.start()
    try:
        one(manifest, policy, cache)
        peak = tracemalloc.get_traced_memory()[1]
    finally:
        tracemalloc.stop()
    return round(peak / 1048576, 1), tr('tracemalloc (yalnızca Python ayırması; yorumlayıcı dahil değil)')


def measure(size, services, repeats, psutil):
    with tempfile.TemporaryDirectory(prefix="archguard-load-") as folder:
        root = Path(folder)
        manifest, policy, broken = generate(root, services)
        cold, warm = [], []
        for i in range(repeats):
            cache = root / f"cold-{i}"
            cache.mkdir()
            cold.append(one(manifest, policy, cache))
        shared = root / "warm"
        shared.mkdir()
        one(manifest, policy, shared)  # prime
        for _ in range(repeats):
            warm.append(one(manifest, policy, shared))
        peak, method = memory(manifest, policy, root / "warm", psutil)
    runs = cold + warm
    ok = [r for r in runs if "error" not in r]
    return dict(size=size, services=services, files=services * 2 + broken, plantedBroken=broken,
                cold=stats([r["ms"] for r in cold if "error" not in r]),
                warm=stats([r["ms"] for r in warm if "error" not in r]),
                warmCacheMisses=sum(r.get("misses", 0) for r in warm),
                peakMiB=peak, memoryMethod=method,
                unparsed=max((r["unparsed"] for r in ok), default=None),
                errors=len(runs) - len(ok), errorKinds=sorted({r["error"] for r in runs if "error" in r}))


def assess(row, target):
    reasons = []
    if row["errors"]:
        reasons.append(tr('{0} çalıştırma hata verdi', row['errors']))
    for kind in ("cold", "warm"):
        if row[kind] is None:
            reasons.append(tr('{0} ölçümü yok', kind))
        elif row[kind]["p95"] > target[f"{kind}P95Ms"]:
            reasons.append(tr("{0} P95 {1} ms > hedef {2} ms", kind, row[kind]['p95'], target[kind + 'P95Ms']))
    if row["peakMiB"] > target["peakMiB"]:
        reasons.append(tr("bellek {0} MiB > hedef {1} MiB", row['peakMiB'], target['peakMiB']))
    if row["unparsed"] != row["plantedBroken"]:
        reasons.append(tr('taranamayan dosya {0}, beklenen {1}', row['unparsed'], row['plantedBroken']))
    if row["warmCacheMisses"]:
        reasons.append(tr('sıcak çalıştırmada {0} önbellek kaçağı', row['warmCacheMisses']))
    return reasons


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--repeats", type=int, default=5)
    parser.add_argument("--sizes", default="small,medium,large")
    parser.add_argument("--targets", type=Path, default=TARGETS)
    parser.add_argument("--out", type=Path, default=OUT)
    args = parser.parse_args(argv)
    if not 3 <= args.repeats <= 30:
        print(tr('Tekrar sayısı 3 ile 30 arasında olmalı'), file=sys.stderr)
        return 2
    targets = json.loads(args.targets.read_text(encoding="utf-8"))
    psutil = psutil_module()
    rows = []
    for size in args.sizes.split(","):
        if size not in SIZES:
            print(tr('Bilinmeyen boyut: {0}', size), file=sys.stderr)
            return 2
        row = measure(size, SIZES[size], args.repeats, psutil)
        row["reasons"] = assess(row, targets["sizes"][size])
        rows.append(row)
        print(tr('  {0} · {1} servis · soğuk P95 {2} ms · sıcak P95 {3} ms · {4} MiB · taranamayan {5} · hata {6} · ', size, row['services'], row['cold']['p95'] if row['cold'] else '-', row['warm']['p95'] if row['warm'] else '-', row['peakMiB'], row['unparsed'], row['errors'])
              + ("hedefte" if not row["reasons"] else "; ".join(row["reasons"])), flush=True)
    report = dict(version=1, at=int(time.time()), platform=platform.platform(), python=platform.python_version(),
                  repeats=args.repeats, targets=str(args.targets.name), rows=rows,
                  status="PASSED" if not any(r["reasons"] for r in rows) else "BLOCKED",
                  note=tr('P95, tekrar sayısı küçükken en yavaş ölçüme eşittir.'))
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(tr('Sonuç · {0} · {1}', report['status'], args.out))
    return 0 if report["status"] == "PASSED" else 1


if __name__ == "__main__":
    sys.exit(main())
