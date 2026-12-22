# Installation

Turkish: [docs/Kurulum.md](../Kurulum.md)

Pick the way that fits. All of them give the same `archguard` command and the same results.

| Way | For | You need |
|---|---|---|
| [1. One-step installer](#1-one-step-installer) | A developer machine: Windows, macOS, Linux | Git, Python, Node.js, Go (the installer says how to get each) |
| [2. GitHub Action](#2-github-action) | Checking every pull request on GitHub | Nothing: the action installs itself on the runner |
| [3. Docker](#3-docker) | CI systems, servers, any OS with Docker | Docker |
| [4. Release package](#4-release-package) | Installing a fixed, verified version side by side | Same as 1 |

## Supported platforms

| Platform | Installer | Docker image | Verified by |
|---|---|---|---|
| Windows 10/11 x64 | `install.ps1` | via Docker Desktop | CI (windows-2025) and the project owner's machine |
| macOS 14+ (Apple silicon and Intel) | `install.sh` | via Docker Desktop (arm64 image) | CI nightly run and manual trigger (macos-15, Apple silicon) |
| Linux x64 (Debian, Ubuntu, Fedora, RHEL family, others) | `install.sh` | linux/amd64 | CI (ubuntu-24.04) |
| Linux arm64 | `install.sh` | linux/arm64 | CI image build (ubuntu-24.04-arm) |
| WSL 2 | `install.sh` inside WSL | — | same as Linux |

## 1. One-step installer

```bash
git clone https://github.com/dundaryusuf566-maker/archguard-ai.git
cd archguard-ai
./install.sh                    # macOS, Linux, WSL
```

```powershell
git clone https://github.com/dundaryusuf566-maker/archguard-ai.git
cd archguard-ai
.\install.ps1                   # Windows; if scripts are blocked: powershell -ExecutionPolicy Bypass -File .\install.ps1
```

The installer:
1. Checks Python 3.10+, Git, Node.js 20+ with npm and Go 1.22+ (the JDK 17+ is optional, for Java). For anything missing or too old it prints the install command for your platform (winget, Homebrew, apt, dnf, or the download page when the distribution's package is too old) and stops. **It never installs system software and never asks for administrator rights.**
2. Builds the Go analyzer and installs the npm packages from the lock file.
3. Installs the parsers of the profile under `.ci-bin/`, pinned to exact versions:
   - `--profile core`: SARIF and SBOM validation (Go, TypeScript, Python, Java and contracts need nothing more);
   - `--profile full` (default): also C#, Rust, API contracts, batch moves, the encrypted vault and memory sampling.
4. Writes the `archguard` command to `.ci-bin/bin/` and prints the line that adds it to your PATH.
5. Proves the result: `archguard version`, the toolchain check and the sample analysis, which must find the known contract break.

Every step goes to `lab-local/install.json`. Nothing is written outside the folder. Running it again after `git pull` is safe.

| Option | Effect |
|---|---|
| `--check` | Only check the prerequisites; install nothing |
| `--profile core` / `full` | Parsers to install (see above) |
| `--apps` | Also the packages of the Forge and Jira apps |
| `--offline` | npm from the local cache only; parser installation skipped |

Next: `archguard demo`, then open `lab-local/Pilot.html`. The full test suite: `archguard test --strict` (a skipped test counts as a failure).

## 2. GitHub Action

```yaml
- uses: actions/checkout@v4
  with:
    fetch-depth: 0
- uses: dundaryusuf566-maker/archguard-ai@v0.14.0      # pin a release tag or a commit
  with:
    args: contracts/published.json contracts/proposed.json --consumers services --producers services --architecture architecture.json --sarif-out archguard.sarif
```

| Input | Default | Meaning |
|---|---|---|
| `args` | — | Arguments as you would type them after `archguard <command>` |
| `command` | `check` | `check` (files) or `pr` (two commits: `--base … --head …`) |
| `profile` | `core` | `full` adds C#, Rust and API contracts |
| `java` | `false` | `true` installs a JDK for Java sources |
| `language` | `en` | `en` or `tr` |
| `fail-on-findings` | `true` | `false` keeps the step green on violations; read the `exit-code` output instead |

The action runs on Linux, macOS and Windows runners and writes only the files named in `args`. A ready workflow with the PR comment and code-scanning upload (both off until you switch them on) is [.github/workflows/archguard.yml](../../.github/workflows/archguard.yml). GitLab: [examples/gitlab-ci.yml](../../examples/gitlab-ci.yml).

## 3. Docker

Build it yourself today:

```bash
docker build -t archguard-ai .
docker run --rm archguard-ai version
docker run --rm --user "$(id -u):$(id -g)" -v "$PWD:/work" archguard-ai check old.json new.json --consumers src --sarif-out archguard.sarif
```

From the first tagged release on, a ready image for linux/amd64 and linux/arm64 is published by [.github/workflows/release.yml](../../.github/workflows/release.yml):

```bash
docker run --rm -v "$PWD:/work" ghcr.io/dundaryusuf566-maker/archguard-ai:<version> check …
```

The image contains every parser and runs as an unprivileged user. On Windows use `${PWD}` in PowerShell and leave out `--user`.

## 4. Release package

```bash
python tools/release.py package
python tools/release.py verify-package lab-local/release/ArchGuard-AI-<version>.zip
python tools/release.py clean-check --package lab-local/release/ArchGuard-AI-<version>.zip
```

Each installed version stays in its own `releases/<version>-<commit>/` folder and `current.json` points to the active one, so going back needs no reinstall. Tagged releases also attach the ZIP, its SHA-256 and the SBOM to the GitHub Release.

## Output language

```bash
export ARCHGUARD_LANG=tr      # Turkish; English is the default. PowerShell: $env:ARCHGUARD_LANG = "tr"
```

## Troubleshooting

| Symptom | What to do |
|---|---|
| The installer reports a missing tool | Run the command it prints, open a **new** console (so PATH is refreshed) and run the installer again. |
| Node.js or Go "too old" on Debian/Ubuntu | The distribution packages lag behind; install from nodejs.org / go.dev as printed, or unpack Go into `.ci-bin/go`. |
| `install.ps1 cannot be loaded because running scripts is disabled` | `powershell -ExecutionPolicy Bypass -File .\install.ps1` (applies to this run only). |
| `python` opens the Microsoft Store | Install Python with `winget install Python.Python.3.13`; the installer also tries the `py` launcher. |
| `archguard: command not found` | Add `.ci-bin/bin` to PATH with the line the installer printed, or run `.ci-bin/bin/archguard` directly. |
| Behind a proxy | Set `HTTPS_PROXY` before running the installer; pip and npm use it. |
| Anything else | `python tools/project.py doctor` and `lab-local/install.json`; see [Support](Support.md). |

## Data

Source code is only read locally; the analysis makes no network connection. The installer downloads only pinned packages from PyPI and the npm registry. Details: [Data processing](Data-Processing.md).
