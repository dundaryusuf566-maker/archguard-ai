"""Measure ArchGuard on public repositories it was not written for (Tur 1).

    python tools/real_repo_eval.py [--only NAME] [--role geliştirme|ayrılmış] [--cache lab-local/real-repos]

Each repository in examples/real-repos.json is cloned at its pinned commit (read-only; nothing is
written back), analysed twice - with the syntax scanners only, and with deployment configuration
read as well (--config-root) - and the runtime links found are compared with the documented links
in the file. Build-level links (project references, imports) are counted separately: they are real
but are not what the documentation draws. The result goes to lab-local/real-repos.json.
"""
__import__("sys").path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parents[1]))  # i18n is in the project root
from i18n import tr
import argparse
import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / "examples" / "real-repos.json"
OUT = ROOT / "lab-local" / "real-repos.json"
BUILD = {"import", "project", "cargo"}


def fetch(entry, cache):
    folder = cache / entry["name"]
    if not (folder / ".git").is_dir():
        folder.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(["git", "clone", "--quiet", "--filter=blob:none", "--no-checkout", entry["url"], str(folder)],
                       check=True)
    has = subprocess.run(["git", "-C", str(folder), "cat-file", "-e", entry["commit"] + "^{commit}"], capture_output=True)
    if has.returncode:
        subprocess.run(["git", "-C", str(folder), "fetch", "--quiet", "origin", entry["commit"]], check=True)
    subprocess.run(["git", "-C", str(folder), "checkout", "--quiet", "--force", entry["commit"]], check=True)
    return folder


def policy_for(folder, entry, path):
    """Every folder with source code under a root is a service (config_links.CODE); folders with only
    configuration (a collector, a database, a third-party daemon) are left to the analysis as external."""
    import config_links
    services = set()
    for root in {r for v in entry["roots"].values() for r in (v if isinstance(v, list) else [v])}:
        base = folder / root
        services.update(d.name for d in base.iterdir() if d.is_dir() and not d.name.startswith(".")
                        and any(p.suffix in config_links.CODE for p in config_links.walk(d)))
    path.write_text(json.dumps({"layers": {s: "app" for s in sorted(services)}, "allows": {"app": ["app"]},
                                "forbidden": []}), encoding="utf-8")


def analyse(folder, entry, with_config, work):
    out = work / f"{entry['name']}-{int(with_config)}.json"
    command = [sys.executable, str(ROOT / "archguard.py"), str(ROOT / "examples/published.json"),
               str(ROOT / "examples/published.json"), "--architecture", str(work / "policy.json"),
               "--allow-unparsed", "--json-out", str(out)]
    for flag, value in entry["roots"].items():
        for root in value if isinstance(value, list) else [value]:
            command += [flag, str(folder / root)]
    if with_config:
        for root in entry["config"]:
            command += ["--config-root", str(folder / root)]
    began = time.perf_counter()
    run = subprocess.run(command, capture_output=True, text=True, encoding="utf-8", errors="replace",
                         env=dict(os.environ, PYTHONIOENCODING="utf-8"), timeout=1800)
    seconds = round(time.perf_counter() - began, 1)
    if run.returncode not in (0, 1) or not out.is_file():
        raise RuntimeError(tr('{0}: analiz çalışmadı: {1}', entry['name'], (run.stderr or run.stdout)[-400:]))
    after = json.loads(out.read_text(encoding="utf-8"))["architecture"]["after"]
    ignore = entry.get("ignore", {})
    skipped = lambda pair: (pair[0] in ignore.get("consumers", ()) or  # noqa: E731
                            bool(set(pair) & set(ignore.get("services", ()))))
    runtime = {(e["consumer"], e["provider"]) for e in after["edges"] if e["kind"] not in BUILD}
    ignored = sorted(map(list, {pair for pair in runtime if skipped(pair)}))
    runtime -= {tuple(pair) for pair in ignored}
    build = {(e["consumer"], e["provider"]) for e in after["edges"] if e["kind"] in BUILD}
    truth = {tuple(pair) for pair in entry["truth"]}
    found = runtime & truth
    return dict(seconds=seconds, runtimeLinks=len(runtime), buildLinks=len(build),
                truePositives=len(found), recall=round(100 * len(found) / len(truth), 1),
                precision=round(100 * len(found) / len(runtime), 1) if runtime else None,
                missed=sorted(map(list, truth - runtime)), unexpected=sorted(map(list, runtime - truth)), ignored=ignored,
                unresolved=len(after["unresolvedReferences"]), unresolvedByKind=after["coverage"]["unresolvedByKind"],
                unparsed=len(after["unparsed"]))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--only")
    parser.add_argument("--role", help=tr("Yalnızca rolü bu metinle başlayan depolar (geliştirme, ayrılmış)"))
    parser.add_argument("--cache", type=Path, default=ROOT / "lab-local" / "real-repos")
    parser.add_argument("--discover", action="store_true",
                        help=tr("Kökleri elle yazılanlar yerine archguard init ile bul (kurulum ölçümü)"))
    args = parser.parse_args(argv)
    out = OUT.with_name(OUT.stem + "-discover.json") if args.discover else OUT
    entries = json.loads(CONFIG.read_text(encoding="utf-8"))["repositories"]
    rows = []
    with tempfile.TemporaryDirectory(prefix="archguard-real-") as tmp:
        work = Path(tmp)
        for entry in entries:
            if args.only and entry["name"] != args.only:
                continue
            if args.role and not entry.get("role", "").startswith(args.role):
                continue
            folder = fetch(entry, args.cache)
            if args.discover:
                import discover
                scope = entry.get("scope", ".")  # a sub-project of a repository holding several examples
                found = discover.discover(folder / scope)

                def under(value):
                    return [str(Path(scope) / v) for v in value] if isinstance(value, list) else str(Path(scope) / value)
                entry = dict(entry, roots={k: under(v) for k, v in found["roots"].items()},
                             config=[str(Path(scope) / c) for c in (found["config"] or ["."])])
                print(tr('  {0} · init kökleri {1}', entry['name'], found['roots']), flush=True)
            policy_for(folder, entry, work / "policy.json")
            before, after = analyse(folder, entry, False, work), analyse(folder, entry, True, work)
            rows.append(dict(name=entry["name"], commit=entry["commit"], truth=len(entry["truth"]), source=entry["source"],
                             syntaxOnly=before, withConfig=after))
            print(tr('  {0} · doğru bağ {1} · yalnız sözdizimi: bulunan {2} (%{3}) · yapılandırmayla: bulunan {4} (%{5}), isabet %{6} · kaçan {7} · beklenmeyen {8}', entry['name'], len(entry['truth']), before['truePositives'], before['recall'], after['truePositives'], after['recall'], after['precision'], len(after['missed']), len(after['unexpected'])),
                  flush=True)
    total = sum(r["truth"] for r in rows)
    report = dict(version=1, at=int(time.time()), repositories=rows,
                  recallSyntaxOnly=round(100 * sum(r["syntaxOnly"]["truePositives"] for r in rows) / total, 1) if total else None,
                  recallWithConfig=round(100 * sum(r["withConfig"]["truePositives"] for r in rows) / total, 1) if total else None)
    out.parent.mkdir(exist_ok=True)
    out.write_text(json.dumps(report, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(tr('Sonuç · {0} doğru bağ · yalnız sözdizimi %{1} · yapılandırmayla %{2} · {3}', total, report['recallSyntaxOnly'], report['recallWithConfig'], out))
    return 0


if __name__ == "__main__":
    sys.exit(main())
