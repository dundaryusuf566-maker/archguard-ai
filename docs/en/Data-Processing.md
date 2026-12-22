# ArchGuard AI · Data processing description

After version `0.13.0-rc.1` · 21 December 2026 · Turkish original: [docs/Veri-Isleme.md](../Veri-Isleme.md)

This document describes:
- which data ArchGuard reads and what it produces;
- where the data stays;
- when and where it connects to a network;
- how data is deleted.

It is written for a company's security, compliance or data protection team evaluating the tool. You can use it to fill in records of processing (GDPR Article 30, or the KVKK data inventory in Türkiye). **It is not legal advice.** The final assessment belongs to your data protection officer.

## Summary

- **ArchGuard is software that runs on your own computers and in your own CI pipeline.** No data goes to the project owner or any other third party. There is no usage statistics, telemetry, licence server or "phone home".
- **Analysis runs without network.** The steps that read source code and produce reports make no network connection. This was tested with a network block in the handover rehearsal (`python tools/release.py handover`). Known limitation O7 applies: the block covers Python and Node processes; the Go analyzer only reads local files.
- **External writes are off by default.** A PR comment, a code-scanning upload, a Code Insights report or a Jira card goes out only when you switch it on. It goes only to the platform you already use.
- **You are the controller.** ArchGuard runs on your infrastructure, so the project owner is not a processor. When you switch integrations on, data goes to the platform you already have a contract with (GitHub, GitLab, Atlassian) and is processed under its terms.

## 1. Data read

| Data | From | Purpose | Can it contain personal data? |
|---|---|---|---|
| Source code | The source roots you give, or two pinned commits in Git | Find service links and field reads | Yes: comments, constants or sample data in code may hold personal data. ArchGuard does not tell them apart. |
| Git metadata | The local Git repository | Commit ids, changed files, the PR's target and source revision | Analysis does not read commit authors. Only `release.py history-check` reads author identities, and only for ArchGuard's own repository. |
| Deployment configuration | `--config-root` (Kubernetes, Compose, `.env`, Spring, Aspire) | Resolve links made through environment variables and service names | `.env` files may hold secrets such as passwords. ArchGuard uses only variables named as addresses (`*_ADDR`, `*_URL`, `*_HOST`…). For a link it writes the resolved service name. For an outside address, or a value it cannot read, it writes the variable name, the address and the file location. User names, passwords and query strings are always removed from addresses first (`amqp://guest:guest@rabbitmq/x?heartbeat=…` becomes `amqp://rabbitmq/x`). Other variables are never copied into the report. |
| Contracts, policy, service catalog | Your JSON files | Rule checks, ownership and priority | The catalog holds team names. Real team ids (Atlassian team ARIs) live in a local file, not in the shared catalog. |
| User directory and sessions | `lab-local/private/<customer>/<organization>/` | Who may do which job | Yes: user id, display name, role. |
| Confluence decision page | Only on request, read-only (`adr.py`, `sync_adr.py`) | Read the architecture decision rule | The page may show an author name. ArchGuard keeps only the numbered section text and the rule line. |

## 2. Data produced and where it stays

| Output | Location | Contents | Personal data |
|---|---|---|---|
| JSON and HTML reports | The file you name, usually in `lab-local/` | Service names, file paths and line numbers, contract fields, team names, commit ids | File paths and team names. Code excerpts appear only in the review package (below). |
| Review package (`review.py`) | Local file | Findings and evidence; by default each evidence line's code (at most 160 characters) | A code line may hold personal data. `--no-excerpts` removes code lines from packages meant for sharing. |
| Encrypted vault | `lab-local/private/<customer>/<organization>/vault.sqlite` | Reports, cache, audit log (AES-256-GCM) | The audit log holds user id, operation and time. The session value is never written. |
| Policy repository, feedback log | A folder you choose under `lab-local/` | Policy versions, approvals, exceptions; verdicts on findings | Names or user ids of authors, approvers and reviewers. |
| Pilot and release records | `lab-local/pilot/`, `lab-local/release/` | Pilot measurements, release decision | Names of pilot members and of the person who signed the decision. |
| SBOM | `lab-local/sbom/` | Dependencies and their licences | None. |
| PR comment (if switched on) | GitHub, GitLab or Bitbucket | Summary lines: service, file:line, contract field, policy id | No code excerpts. File paths and service names. |
| SARIF / Code Quality (if switched on) | GitHub code scanning or GitLab | Rule, message, file and line | No code excerpts. |
| Jira card (if switched on, after preview and approval) | Your Jira project | Affected services, reason, next step | Team name. Notifications follow the Jira project's settings. |
| Android viewer | The app's private storage on the phone | Copies of the JSON reports you open | Service, team and file names in the report. Left out of backups and device transfer; removable in the app. Details: [Android viewer](Android-Viewer.md). |

## 3. Network connections (complete list)

Analysis makes no network connection. The rows below cover setup, optional integrations and development tools.

| When | Where | What is sent | Default |
|---|---|---|---|
| Setup (`tools/project.py setup` and the parser commands) | PyPI, the npm registry | Package download requests | You start the setup. `--offline` uses only the npm cache. |
| Windows compilers (`windows-compilers`) | static.rust-lang.org, api.nuget.org | Download requests; files verified by SHA-256 | Only if you run the command. |
| Docker image build | Docker Hub, the Debian archive | Download requests | Only if you build the image. |
| GitHub PR comment (`pr_review.py github`) | GitHub API (`GITHUB_API_URL`) | Comment text (summary lines) | Off; switched on with the repository variable `ARCHGUARD_COMMENT=1`. |
| GitHub code scanning | GitHub (official `upload-sarif` action) | The SARIF file | Off; switched on with `ARCHGUARD_SARIF=1`. |
| GitLab MR note (`pr_review.py gitlab`) | GitLab API | Note text | Only if you give a project token. |
| Bitbucket Code Insights (`publish_report.py`) | The local Bitbucket Pipelines proxy (`localhost:29418`) | Report summary and lines | Off; switched on with `ARCHGUARD_PUBLISH_REPORT=1`. |
| Forge app | Bitbucket API (inside Atlassian's platform) | Reads the PR and report, writes one comment | Only if you install the app. Not yet tried live with this version. |
| Jira app | Jira and Teamwork Graph (inside Atlassian's platform) | A card draft; one card after approval | Only if you install the app. Writing needs approval. |
| Confluence decision read (`adr.py --live`, `sync_adr.py`) | api.atlassian.com | Read-only GET. The e-mail and API token are used only for that request and never saved. | Only if you run the command. |
| Rovo draft | Rovo (Atlassian) | Only the numbered section text of the decision page; no code and no ready rule line | The live stage is off and needs a readiness check. |
| Real repository measurement (`tools/real_repo_eval.py`) | github.com | Clones of open-source repositories | Only if you run the command. None of your code is sent. |
| Building the Android viewer (`android/`) | services.gradle.org, Google Maven, Maven Central, Gradle Plugin Portal | Download requests | Only if you build the app. The app itself never connects to the network (no internet permission). |

## 4. Retention and deletion

- **Inside the vault:** cache 1 day, reports 30 days, audit log 90 days. `python archguard.py secure <customer> <organization> purge` deletes expired records.
- **Files outside the vault:** every kind of file has an owner and a period in `examples/retention.json`. `python retention.py plan` lists what would be deleted and deletes nothing. `python retention.py apply --plan …` deletes only listed files that have not changed.
- **One person's data:** revoke the user's access (`identity.py user revoke`). Then review the audit log, feedback and policy history entries that name them under your organization's retention rules. These records are audit evidence, so the tool never deletes them on its own.
- **All data of one customer:** remove access, then delete the `lab-local/private/<customer>/` folder.
- **Known limitation (I3):** deleted content can survive for a while on SSDs and in backups. Label backups with the key version and destroy an old version's backups together with the key.
- **CI outputs** (`archguard.json`, SARIF) follow your CI service's own retention period.

Details: [Security guide](Security.md#retention).

## 5. Security measures

- **Encrypted vault per organization:** a key derived from the master key with HMAC-SHA256, and AES-256-GCM. Keys can be rotated, and an interrupted rotation is recovered.
- **Identity and roles:** signed sessions, a signed user directory, a role table and the four-eyes rule. Revoked access takes effect on the next request.
- **Secrets never sit in files** (keys, access values, sessions). `python tools/project.py doctor` scans the working folder for them.
- **Isolation between organizations** is tested with `python tools/isolation_check.py`. The check also searches every output and record for a marker planted in the source code and for every key.
- **Trusted code decides PRs:** the decision is made with the code of the target branch. A PR under review cannot change the analyzer, the policy or the catalog.
- **Pinned dependencies with checked licences:** see the [SBOM](#6-software-bill-of-materials-sbom).

## 6. Software bill of materials (SBOM)

`python tools/project.py sbom` writes a CycloneDX 1.6 SBOM to `lab-local/sbom/`. It also:
- validates the file against the official schema;
- checks every dependency's licence against `tools/license-policy.json`.

The SBOM lists:
- every Python package in the `requirements-*.txt` files;
- the npm packages of the three `package-lock.json` files, with their SHA-512 hashes;
- what the Go and Java analyzers depend on (the standard library and the JDK only);
- the Docker base images and Debian packages;
- the optional Windows compilers;
- the schema files copied into the repository.

The same commit gives the same SBOM on every machine, and CI keeps it as an artifact on every run.

Licences outside the allow-list are recorded with their reason under `reviewed`:
- the Atlassian Forge SDK, used only by apps that run on Atlassian and never packaged;
- git and OpenJDK in the Docker image;
- the OASIS SARIF schema.

**Limit:** the SBOM does not list the operating-system packages inside the Docker base images. List those with an image scanner (for example `docker sbom` or syft) before redistributing the image. This version has no vulnerability scan. You can feed the SBOM to a tool such as OSV-Scanner or Dependency-Track.

## 7. Sub-processors and international transfers

ArchGuard itself has no sub-processors and makes no international transfer. If you switch integrations on, data is processed in the region of the platform you chose (GitHub, GitLab, Atlassian), under your contract with that platform.

## 8. How to verify it yourself

```powershell
python tools/release.py handover          # analysis under a network block: network attempts are in the report
python tools/isolation_check.py           # leaks between organizations, search for secret values
python tools/project.py doctor            # any secret values in the working folder?
python tools/project.py sbom              # dependencies and licences
```

## 9. Limits (said plainly)

- **Personal data inside code is not recognised.** If the source holds personal data, it can appear in the review package's code lines. Use `--no-excerpts` when sharing.
- **Names are not verified in unbound records.** In a policy repository or feedback log that is not bound to an organization, names come from the command line.
- **Some records are unsigned local files:** the release decision and the Rovo review log (known limitations O8 and C3).
- **Network-free analysis rests partly on code review.** The Go analyzer is not wrapped by the network block. The SBOM test checks that it imports nothing outside the standard library (known limitation O7).
- **There is no ready-made DPIA or data processing agreement template.** This document is input for them.
