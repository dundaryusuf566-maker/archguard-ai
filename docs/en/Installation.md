# Installation

ArchGuard runs from a source checkout or from the Docker image. A plain `pip install` of a wheel is not supported yet: several commands need the examples, the Go analyzer and the Node parsers that live next to the Python modules.

## 1. Tools

| Tool | Version | Needed for |
|---|---|---|
| Git | any recent | PR mode, multi-repository analysis |
| Python | 3.10+ (tested with 3.13) | everything |
| Node.js and npm | 20+ (Forge apps use 22) | TypeScript parsing, Node tests |
| Go | 1.22+ | Go producer analysis |
| JDK | 17+ | Java and Spring analysis |

`python tools/project.py doctor` prints the versions it finds, the missing parsers and the command that installs each one.

## 2. Setup from a checkout

```bash
git clone https://github.com/dundaryusuf566-maker/archguard-ai.git
cd archguard-ai
python tools/project.py setup          # Go analyzer + npm ci from the lock file
python tools/project.py security       # encrypted local store (cryptography)
python tools/project.py csharp         # optional parsers, each pinned in requirements-*.txt
python tools/project.py rust
python tools/project.py api
python tools/project.py migrate
python tools/project.py sarif          # SARIF schema validation
pip install -e .                       # the "archguard" command (or: pipx install --editable .)
python tools/project.py check --strict # full test suite; a skipped test counts as a failure
```

Optional parsers and tools are installed into `.ci-bin/`, never into the global Python environment.

## 3. Docker

```bash
docker build -t archguard-ai:0.13.0-rc.1 .
docker run --rm archguard-ai:0.13.0-rc.1 version
docker run --rm --user "$(id -u):$(id -g)" -v "$PWD:/work" archguard-ai:0.13.0-rc.1 check old.json new.json --consumers src --sarif-out archguard.sarif
```

The image contains every parser. It runs as an unprivileged user and reads the mounted folder at `/work`.

## 4. Release package

A versioned ZIP of the committed sources can be built, verified and installed side by side with the previous version:

```bash
python tools/release.py package
python tools/release.py verify-package lab-local/release/ArchGuard-AI-0.13.0-rc.1.zip
python tools/release.py clean-check --package lab-local/release/ArchGuard-AI-0.13.0-rc.1.zip
```

Each installed version stays in its own `releases/<version>-<commit>/` folder; `current.json` points to the active one, so going back needs no reinstall.

## 5. Output language

```bash
export ARCHGUARD_LANG=en      # PowerShell: $env:ARCHGUARD_LANG = "en"
```

## Data

Source code is only read locally; the analyzer makes no network connections. Reports, cache and audit log of the protected mode are stored encrypted per organization under `lab-local/private/`. Nothing is sent to GitHub, GitLab, Bitbucket or Atlassian unless the corresponding switch is set in CI (see the README).
