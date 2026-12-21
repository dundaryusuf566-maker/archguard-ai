# Local production readiness

Turkish original: [examples/readiness.md](../../examples/readiness.md)

## Setup

Besides the basic development tools you need JDK 17+, an rustc that supports Rust 2021, the .NET 8 SDK for C# (or Roslyn on Windows) and Chrome. Verified on Python 3.12 and Windows x64. Setup downloads packages. `setup --apps` reinstalls the relevant npm dependencies from the lock files and builds the Jira interface.

```powershell
python tools/project.py setup --apps
python tools/project.py csharp
python tools/project.py rust
python tools/project.py api
python tools/project.py migrate
python tools/project.py security
```

On Windows x64 without suitable Rust and C# compilers, `python tools/project.py windows-compilers` installs pinned tools under `.ci-bin`. The SHA-256 of the four downloaded archives is verified. The command does not change the system PATH. `tools/project.py rust` installs only the parser.

## Running

```powershell
# Chrome, Chromium or Edge are found in their standard folders; for another path:
# $env:ARCHGUARD_BROWSER = 'D:\Tools\chrome.exe'
python tools/project.py readiness --workers 2 --services 1000
```

The readiness run executes the sample code and this project's tests. Run it only in a project copy you trust. It takes no customer repository parameter.

Exit code 0 means the local checks passed. A missing tool, build error, timeout, skipped test or failed check gives 1; wrong command options give 2. Review the results in `lab-local/readiness.html` or `lab-local/readiness.json`. Before the command finishes, the report may belong to an older run. For detailed test failures run `python tools/project.py check`.

## Scope

| Check | Evaluation |
|---|---|
| Product build | A fresh build of the Go analyzer is compared with the installed one on two samples. The JDK scanner and the Jira interface are built in a temporary folder. |
| Six languages | The migration patch is applied to a temporary copy of the sources. Each language's sample runs with its local test dependencies before and after; the expected value is 25 in both runs. |
| Load | A Git tree of 2–5,000 services is generated, with three Python files per service and a single dependency chain. File scanning, link resolution and reachability are measured. |
| Recovery | A corrupt cache is recomputed. A trial subprocess stops at its timeout. A special trial variable is checked not to leak into the build subprocess. |
| Source scan | Committed and new non-ignored files are searched for known sensitive-content patterns. |
| Regression | Python, Chrome and Node.js tests and graph measurements run. Skipped tests block the result. |

`scanMs` is the scan time of the Python files in the working folder. `graphMs` is the time for the architecture check and impact ranking. Creating and cleaning the Git tree count only towards the total load test time. The measurements represent one run on one machine. Link counts and expected reachability are verified; no enterprise service-level target is defined for timing.

`--workers` limits concurrent build tasks in the readiness command. In multi-repository analysis the same option scans independent language folders concurrently, for example `python archguard.py workspace ../workspace.json --architecture examples/architecture.json --catalog examples/services.json --workers 3 --json-out workspace-report.json`; results are merged in manifest order. The upper limit is 4 in both commands. This is not an operating-system CPU or memory quota.

This report does not verify live service traffic, enterprise identity and permission configuration, compatibility of customer dependencies or cloud deployment. Evaluate these separately in a real pilot environment before deciding on live use.
