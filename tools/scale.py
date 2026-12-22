"""Synthetic stress and real multi-language Git comparisons in isolated processes."""
__import__("sys").path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parents[1]))  # i18n is in the project root
from i18n import tr
import json
import math
from pathlib import Path
from statistics import median
import sys
import tempfile

from tools.build_checks import command, ROOT
from tools.workspace_demo import git, commit
from migration import write_file
from tools.scale_view import render

LANGUAGES = {
    "python": ("py", "from pilot.{prev} import Money\n", "pilot.{prev}"),
    "go": ("go", 'package app\nimport amount "pilot.test/{prev}"\n', "pilot.test/{prev}"),
    "typescript": ("ts", 'import type {{Money}} from "@pilot/{prev}";\n', "@pilot/{prev}"),
    "rust": ("rs", "use {prev}::money::Money;\n", "{prev}::money::Money"),
    "java": ("java", "package app.{name};\nimport pilot.{prev}.Money;\n", "pilot.{prev}.Money"),
    "csharp": ("cs", "using Pilot.{prev}.Money;\nnamespace App.{name};\n", "Pilot.{prev}.Money"),
}


def generate(root, count):
    """Round-robin languages so every link crosses a language boundary."""
    repo = root / "multi"
    repo.mkdir()
    git(repo, "init", "-b", "main")
    modules, layers = {}, {}
    for i in range(count):
        lang = list(LANGUAGES)[i % len(LANGUAGES)]
        ext, source, module = LANGUAGES[lang]
        name, prev = f"svc{i:04d}", f"svc{i-1:04d}"
        layers[name] = "app"
        folder = repo / lang / name
        folder.mkdir(parents=True)
        if i:
            modules[module.format(prev=prev)] = prev
        text = source.format(prev=prev, name=name) if i else "class Money: pass\n"
        (folder / ("client." + ext)).write_text(text, encoding="utf8")
    commit(repo)
    policy = dict(layers=layers, allows={"app": ["app"]}, forbidden=[], modules=modules)
    manifest = dict(repositories=[dict(id="multi", path="multi", roots={k: k for k in LANGUAGES})])
    (root / "policy.json").write_text(json.dumps(policy), encoding="utf-8")
    (root / "workspace.json").write_text(json.dumps(manifest), encoding="utf-8")


def worker(kind, root, size):
    data = command(sys.executable, ROOT / "tools/scale_worker.py", kind, root, str(size), timeout=600)
    result = json.loads(data)
    print(f"{kind} · {size} · {result['wallMs']} ms · {result['peakRssMiB']} MiB", flush=True)
    return result


def mixed_runs(root, count, workers, repeats):
    generate(root, count)
    rows = []
    for i in range(repeats):
        for n in ((1, workers) if i % 2 == 0 else (workers, 1)):
            rows.append(worker("mixed", root, n))
    return rows


def summary(rows):
    return dict(wallMs=round(median(r["wallMs"] for r in rows), 2),
                cpuMs=round(median(r["cpuMs"] for r in rows), 2),
                cpuCores=round(median(r["cpuCores"] for r in rows), 2),
                peakRssMiB=max(r["peakRssMiB"] for r in rows))


def validate_inputs(profile, limits, baseline):
    def number(value):
        return type(value) in (int, float) and math.isfinite(value) and value >= 0

    if baseline is not None and (not isinstance(baseline, dict) or baseline.get("profile") != profile
                                 or baseline.get("status") != "PASSED" or baseline.get("version") != 1):
        raise ValueError(tr('Referans rapor başarılı ve aynı yük profiline ait olmalı'))
    if not isinstance(limits, dict) or not number(limits.get("regressionPct")):
        raise ValueError(tr('Geçersiz tolerans'))
    for table in ([limits, baseline.get("measurements")] if baseline else [limits]):
        for name in ("large", "serial", "parallel"):
            if not isinstance(table, dict) or not isinstance(table.get(name), dict) or not all(
                    number(table[name].get(k)) for k in ("wallMs", "cpuMs", "peakRssMiB")):
                raise ValueError(tr('Geçersiz eşik veya referans ölçümü'))


def assess(large, rows, limits, baseline=None):
    serial = [r for r in rows if r["workers"] == 1]
    parallel = [r for r in rows if r["workers"] != 1]
    if not serial or len(serial) != len(parallel):
        raise ValueError(tr('Eksik karşılaştırma'))
    profile = dict(services=large["services"], mixed=serial[0]["services"],
                   workers=parallel[0]["workers"], repeats=len(serial))
    measurements = {"large": summary([large]), "serial": summary(serial), "parallel": summary(parallel)}
    reasons = []
    if len({r["reportHash"] for r in rows}) != 1:
        reasons.append("reportMismatch")
    validate_inputs(profile, limits, baseline)
    for name, result in measurements.items():
        for metric in ("wallMs", "peakRssMiB", "cpuMs"):
            if result[metric] > limits[name][metric]:
                reasons.append(f"{name}.{metric}.limit")
            if baseline is not None:
                reference = baseline["measurements"][name][metric]
                if result[metric] > reference * (1 + limits["regressionPct"] / 100):
                    reasons.append(f"{name}.{metric}.regression")
    speedup = round(measurements["serial"]["wallMs"] / measurements["parallel"]["wallMs"], 3)
    return dict(version=1, status="BLOCKED" if reasons else "PASSED", profile=profile,
                limits=limits, baseline=baseline["measurements"] if baseline else None, reasons=reasons,
                measurements=measurements, speedup=speedup, large=large, runs=rows)


def run(profile, limits, baseline=None):
    validate_inputs(profile, limits, baseline)
    with tempfile.TemporaryDirectory() as folder:
        large = worker("large", Path(folder), profile["services"])
    with tempfile.TemporaryDirectory() as folder:
        rows = mixed_runs(Path(folder), profile["mixed"], profile["workers"], profile["repeats"])
    return assess(large, rows, limits, baseline)


def main(args):
    limits = json.loads(args.limits.read_bytes())
    prior = json.loads(args.baseline.read_bytes()) if args.baseline else None
    profile = {k: getattr(args, k) for k in ("services", "mixed", "workers", "repeats")}
    output = ROOT / "lab-local"
    output.mkdir(exist_ok=True)
    if any(p and p.resolve() in {output / "scale.json", output / "scale.html"} for p in (args.limits, args.baseline)):
        raise ValueError(tr('Referans raporu ve eşikleri çıktıdan ayrı kaydedin'))
    report = run(profile, limits, prior)
    write_file(output / "scale.json", json.dumps(report, indent=2).encode())
    write_file(output / "scale.html", render(report).encode("utf-8"))
    print(report["status"], report["reasons"])
    return int(report["status"] != "PASSED")
