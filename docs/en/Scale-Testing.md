# Scale test and performance regression

Turkish original: [examples/scale.md](../../examples/scale.md)

## Running

You need the basic setup, JDK 17+, the Go analyzer and the TypeScript, Rust and C# parsers. Run the commands from the project root. Setup downloads packages; the measurement needs no remote repository, Forge or Jira.

```powershell
python tools/project.py setup
python tools/project.py csharp
python tools/project.py rust
python tools/project.py perf
python tools/project.py scale
```

The default run uses two different synthetic datasets. `lab-local/scale.html` shows the measurements; `lab-local/scale.json` holds the raw rounds, resource use and check results.

| Profile | Workload | Measured part |
|---|---|---|
| Python | 5,000 services, 15,000 files, 4,999 HTTP links | AST scan of the files in the Git tree, architecture check and impact ranking |
| Mixed | 600 services, six languages, 599 cross-language module links | The multi-repository engine on one commit: Git reads, language scans, graph, digital twin and report summary |

In the mixed repository Python, Go, TypeScript, Rust, Java and C# services follow each other in turn. Single-worker and three-worker analyses each run three times, with the order reversed every round. Each measurement is a fresh Python process. No persistent analysis cache is used; unchanged folders are reused within the same run. The operating-system file cache is not flushed.

Every service must be reachable from the first service of the dependency chain. The full serial and parallel reports are compared with SHA-256 over key-sorted JSON. Git ids can change between measurement sessions, so report digests are compared within one session.

## Thresholds

Keep the first successful report under a separate name. Run again on the same machine, with a similar load and the same options.

```powershell
Copy-Item -LiteralPath lab-local/scale.json -Destination lab-local/reference.json
python tools/project.py scale --baseline lab-local/reference.json
```

The [local starting thresholds](../../examples/performance-limits.json) check duration, CPU time and observed peak memory separately. For stricter targets edit a copy of this file and select it with `--limits`. With a reference, an increase of more than 25% in any metric also blocks the run; a value equal to the threshold passes. The defaults are not contractual service levels.

- `--services` sets the Python workload between 2 and 5,000 services.
- `--mixed` sets the mixed workload between 6 and 5,000 services.
- `--workers` chooses 2–4 parallel workers; the serial comparison always uses one.
- `--repeats` takes 1–10 measurements per mixed order; the Python profile is a single measurement.

Exit code 0 means every check passed. A threshold breach or mismatched reports give `BLOCKED` and code 1. A tool or input error also fails the command. A measurement that does not finish does not update an earlier report.

## Limits of the measurements

Building the Git tree, cleaning temporary files and starting the measuring process are excluded. In the mixed test, starting the language tools and extracting sources from the commit are included. The median is taken for wall time and CPU, the highest observed value for RSS. Main-process CPU time is measured directly, subprocesses about every 50 ms; short-lived subprocesses can be missed and part of shared memory may be counted more than once. `cpuCores` is CPU time divided by wall time.

These profiles measure the scanning cost along a chain. Real systems with dense cycles, where a return path is built for each violation, and large source files can cost differently. Profile results are not a forecast of real customer traffic or cloud capacity.
