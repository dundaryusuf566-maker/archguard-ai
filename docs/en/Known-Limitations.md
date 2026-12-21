# ArchGuard AI · Known limitations

Last updated: 21 December 2026 · after Tur 2 · Turkish original: [docs/Bilinen-Sinirlar.md](../Bilinen-Sinirlar.md)

This list collects what ArchGuard cannot do today, or does only in part. Each row gives the impact, the safe behaviour used for now and where the limit will be handled. When a limit is closed, the row is not deleted: it moves to "Closed" with the commit.

## Analysis coverage

| # | Limit | Impact | For now | Handled in |
|---|---|---|---|---|
| K1a | The event SDK configuration recognises function calls and methods of imported objects. In Python an instance of a configured class assigned to a local or module variable is recognised too. Not recognised: a client kept in an object attribute (`self.producer = Producer()`), a client built by a chain in TypeScript (`new Kafka().producer()`), a topic in a struct field in Go (`kafka.Writer{Topic: ...}`), a client created in another file and imported. | Event calls written in these patterns are not seen. | A single function that wraps the SDK (e.g. `publish_event(topic, payload)`) can be added to the configuration. | Prioritised by the patterns met in the pilot. |
| K2 | Constants imported from another module, reassigned variables, topics read from configuration and wrapper functions are not resolved. | The link does not match exactly. | Never silent. Reported as unresolved, lowers the coverage ratio, full compliance is not claimed. | Cross-file constant resolution, separate work. |
| K4 | The accuracy dataset is small and written inside the team. The measured 100% precision and recall belong to this dataset only. | The rate will differ on real company code. | Stated plainly in the guide and the report. | Pilot measurement and external validation. New misses go into the dataset first. |
| K5 | The policy preview (`policy.py preview`) does not cover the API root (`--api-root`). | Links coming from API calls are not shown in the preview. | Stated in the guide. | Next policy work. |

## Policy and identity

| # | Limit | Impact | For now | Handled in |
|---|---|---|---|---|
| P2 | A `.lock` file may stay behind after an interrupted operation in the policy repository. | The next operation fails with "in use". | The guide has a manual removal step. | Expiring lock and recovery. |
| P3 | The audit record is added after `HEAD.json` is written. An interruption in between publishes the version but may leave the record missing. | There may be a gap in the audit trail. | The activation history in `HEAD.json` is a second source. | Backup and restore rehearsal. |
| I1 | In a local pilot the session issuer key (`ARCHGUARD_ISSUER_KEY`) and the vault key may sit on the same computer. Someone with access to both can open a session for themselves. | Separation between people depends on who holds the keys. | Users only get a session value; the issuer key stays with the administrator. Verification needs only the public key, so the design is ready to move to a server. | Sessions issued by a server users cannot reach. |
| I2 | Session expiry is checked against the local clock. The vault keeps the newest directory version, but a new vault that has never seen a directory accepts the first valid one. | On a computer with its clock set back an expired session can open. | The clock must be synced by the operating system. | Clock drift check in the operations rehearsal. |
| I3 | `retire-key` deletes the old copy as a file. On SSDs and in backups the deleted content can survive for a while. Backups carry copies encrypted with the old key. | If the old key leaked, an old backup can be opened with it. | Label backups with the key version; destroy the backups of an old version together with the key. | Retention scope; backup rehearsal. |
| I4 | No other process may use the vault during a key rotation. On Windows an open file cannot be renamed; the rotation fails and keeps the old key. Report and cache records in the pre-12.1.3 format block the rotation for up to 30 days (`--drop-legacy` drops them). | Needs a maintenance window. | Written as a step in the guide. | Maintenance mode in the operations rehearsal. |
| I5 | Retention cleanup only looks at `lab-local` in the project folder and `archguard-*` folders in the system temp folder. `*.archguard-backup.json` files left by fixes in scanned repositories and outputs on the CI server are outside this tool. Deleting does not destroy a file beyond recovery (I3). | Backups in repositories must be cleaned by hand. | Fix backups show up in `git status`; CI retention is a Bitbucket setting. | Operations rehearsal. |
| B1 | `bitbucket-pipelines.yml` is read from the PR's own branch. A PR that changes it can run any script in the pipeline and write a Code Insights report to its own commit. | A fake report can appear in Bitbucket. | The Forge comment does not accept the result when the pipeline file differs from the target branch and says "Pipeline changed". Analysis, policy and catalog come from the target branch. | Repository setting: mandatory admin approval for `bitbucket-pipelines.yml` changes; on GitHub the `pull_request_target` pattern. |
| B2 | PR validation was only tested locally. The Forge app on the site runs pre-12.2 code. | Live behaviour is not proven. | Marked "local verification only". | Tur 8: a single test PR with explicit approval. |
| J1 | The shared registry lives in one process. Automation uses one lock file, so two automation processes cannot run at once. Two Jira tabs, or automation and the page sending at the same moment, can open a second record for the same team if the index lags. | A rare duplicate card. | The stable `ag-rec-…` label makes the second record easy to find; the guide warns not to send the same PR from several places. | Shared lock in Forge storage. |
| J2 | A new card notifies according to the KAN project's notification scheme; the tool cannot turn this off. The Graph and Jira flows were only tested locally; they were not run again on the live site after the 3.0.0 trial on 15 December. | Recipients depend on the project setting; live behaviour is not proven again. | Separate "notification" approval for card creation; state "local verification only". | Tur 8 live trial with explicit approval. |

## Decisions and Rovo

| # | Limit | Impact | For now | Handled in |
|---|---|---|---|---|
| C1 | Draft evaluation relies on word patterns ("önerilir", "kaldırılabilir", "yok say"…). It was written for Turkish and for one decision (ADR-017 §3); a reservation or instruction written another way can slip through. | A "recommendable" result does not prove the text was read correctly. | Approval always needs a person; a draft that differs from the open rule needs the decision owner's name. 10-case evaluation set. | The evaluation set grows with each new decision and language. |
| C2 | No live trial with Rovo. Rovo access, credits and scope were not verified; the readiness file is empty. Evaluation used local drafts. | How real agent answers pass these checks is unknown. | `rovo_adr.py readiness` holds the live stage. State "local verification only". | A single-instance trial if the details are verified and approved. |
| C3 | The review log (`rovo-log.jsonl`) is a local, unsigned file. Anyone who can write to it can add the record an approval needs. | The log is no proof against cheating; it only prevents a review skipped by mistake. | The pilot file carries the draft digest, so the draft cannot change after approval. | Signed audit trail. |

## Operations and resilience

| # | Limit | Impact | For now | Handled in |
|---|---|---|---|---|
| D1 | The scan queue (`ops_queue.py`) is a SQLite file on one computer and is not yet wired to the Bitbucket pipeline, the Forge app or Jira automation. Those flows run with their own safeguards. | Per-organization ordering and the external-write check apply only to local operation. | The queue's behaviour is shown by tests and the incident rehearsal. | Local automation uses the queue in the pilot. |
| D2 | Load is measured only on generated workspaces of Python services. Without psutil, memory is Python allocation only (interpreter not included). Targets were set with a 10x margin over the first cloud measurement. | Timing on a real multi-language repository may differ. | Multi-language measurement with `tools/scale.py`. The report states the memory method. | Windows measurement (20 Dec) stayed within targets. Real repository measurement in the pilot. |
| D3 | Forge, build-minute and Rovo quotas are not read automatically; a person copies them from the provider page into `lab-local/quota.json`. | A wrong value leads to a wrong decision. | The read time is mandatory; an old or missing value counts as "unknown" and stops live work. | When provider read APIs are evaluated. |
| D4 | Backup and restore were rehearsed only with the sample organization. There is no separate backup command for a real vault; the rehearsal steps are followed by hand. | A real restore has not been tried. | The rehearsal shows every step (separate folder, independent verification, wrong key, changed file, queue) with tests. | Once with the real pilot vault. |

## Pilot

| # | Limit | Impact | For now | Handled in |
|---|---|---|---|---|
| E1 | The manual baseline measurement uses local samples that were seen many times during the project. The tool can only mark a scenario run earlier inside the pilot as "seen beforehand". | Manual review time and missed-service counts do not represent a real team's first encounter. | Marked in the report; measure by hand first, then with the tool. The 20 December measurement had been seen before and its answer matched the guide's example; its manual time (233 s) and missed-service count must not be used as evidence. | A second round with a real change the reviewer has not seen. |
| E2 | Expected outputs in the scenarios come from how the samples were built. The false-alarm rate is computed against these expectations. | 0% false alarms does not mean 0% on a real repository. | The report states the basis of the calculation. | Read-only trial with real PRs. |
| E3 | No second member and no live test. | Independent review and live behaviour are not proven. | Both are "waiting" in the report; the read-only trial and write-access gates stay closed. | When a second member is available and a live trial is explicitly approved. |

## Going to market

| # | Limit | Impact | For now | Handled in |
|---|---|---|---|---|
| G1 | The PR workflow (`archguard.yml`) has not run on GitHub yet (no PR opened). `ci.yml` passed on 21 December (36e48f6) in the Ubuntu, Windows and image jobs. The GitLab flow was tried only with a fake provider; there is no GitLab project. | PR comments and code-scanning upload are not proven on a real PR. | Comment and code-scanning writes are off by default; a wrong repository id only skips the comment. 18-event rehearsal. | Tur 8: a single test PR with separate approval. |
| D5 | The Python modules were not moved into a package folder; `pyproject.toml` lists the 44 root modules one by one. Only an editable install from the source folder (`pip install -e .`) and Docker are supported. | In a shared Python environment names such as `policy` or `review` can clash with other packages; a wheel would not include the samples, the Go tool or the Node packages. | `pipx install --editable .` or Docker is recommended; a test compares the list with the root modules. | Moving the modules into an `archguard` package (separate, large change). |
| D6 | Docker base images are pinned by version tag, not by digest. | The same tag can give different content over time. | 20 December: the image built in GitHub CI and the analysis gave the right result in the container. | Digest pinning after the first successful build. |
| K6 | Installation (Tur 4): macOS is verified only in GitHub CI (macos-15, Apple silicon); no person has tried it on a real Mac. The arm64 image is built and smoke-tested in CI but has not run on Apple hardware. The release workflow (`release.yml`: GHCR image, GitHub Release) has never run; it runs at the first pushed tag. The installer does not install Python, Git, Node.js or Go itself; it prints the command. | The first real macOS user or the first tag may hit a problem CI does not show. | CI tests the one-step installation with the full test suite and the GitHub Action on three operating systems on every run. Not installing system software is a deliberate security choice. | First tag (v0.14.0) and a macOS user. |
| S1 | The SBOM (`tools/sbom.py`) lists everything ArchGuard pins or ships, but not the operating-system packages inside the Docker base images. There is no vulnerability scan. Python licences were read once from package metadata into `tools/license-policy.json`; a few (cryptography, pycparser, psutil, setuptools, tomli) were entered by hand from the project's licence file. | Whoever distributes the image must list its contents separately; known vulnerabilities do not show up from the SBOM by itself. | Each licence's source is in the SBOM's `licenseBasis` property; a changed pin forces a licence review through the tests. The SBOM can be fed to OSV-Scanner or Dependency-Track. | When image and vulnerability scanning are added to CI. |
| L1 | Since Tur 2, every Python command output, error message, `--help` text, Markdown report, PR/MR comment, SARIF and the description fields of the JSON report are in English with `ARCHGUARD_LANG=en`; the guides under `docs/en/` too. Still Turkish: the HTML pages (dashboard, impact map, review, accuracy, health, scale and readiness pages; redesigned bilingual in Tur 5), the Forge and Jira app screens and the Atlassian guides, the category labels in `examples/retention.json` (configuration you can edit), the roadmap and CHANGELOG history, and the user's own data. The coverage check finds Turkish strings by their letters; a Turkish word written only with English letters ("durum", "karar") can still slip through, and a few were found and fixed by hand. The list is in [docs/en/README.md](README.md). | A team without Turkish cannot read the HTML pages yet. | The 1,287-message catalog is tested: every message has English, placeholders match, no Turkish string is left outside the catalog except those skipped on purpose. | Tur 5: bilingual HTML pages; Forge and Jira screens with the live trial. |

## Links resolved from configuration (Tur 1)

| # | Limit | Impact | For now | Handled in |
|---|---|---|---|---|
| Y1 | The resolver was developed by looking at four of the five repositories. The only repository run without tuning (bank-of-anthos) gave 0% on its first run and was fixed. There is no new held-out measurement. Part of the truth lists were written by reading the code. | The 95.4% rate is optimistic; it may be lower on an unseen repository. | The measurement, first-run result and list sources are in `examples/real-repos.json`. | New repositories run without tuning. |
| Y2 | Code flow is not followed; matching is pattern-based. Addresses built at run time, queue and topic names other than C# integration events (RabbitMQ queues, Kafka topics) and Helm templates are not resolved. For ConfigMaps with the same name the first configuration folder wins. `--config-root` is not yet available in the PR and workspace modes. | Links of these kinds can be missed. | Unresolved variables and values are shown in the report, never skipped silently. | Next development round. |

## Review and repair

| # | Limit | Impact | For now | Handled in |
|---|---|---|---|---|
| R1 | Automatic repair builds patches only for Python imports. Other languages and link kinds are listed as manual steps. The six-language batch move is separate and needs a plan file. | Most violations are fixed by hand. | An unsupported operation shows the manual step. | Later evaluation. |
| R2 | `--test-command` runs only in a copy of the `--python-root` folder. Tests outside that folder cannot check the patch. | The test comparison can be incomplete. | If the tests already fail before the patch, the result is marked "not reliable". | An option that copies the repository root. |
| R3 | The code review summary (Code Insights) is limited to 7 lines. | In long reports some violations appear only in JSON and HTML. | The summary says "Other architecture findings are in the JSON report". `review.py --markdown-out` gives more detail. | PR comment rehearsal. |
| R4 | The usability test with a second person was not done. Keyboard use, narrow screens and colour-independent state markers were verified by automated tests and screenshots. | No real user feedback. | Item left open. | Second member. |

## Environment and verification

| # | Limit | Impact | For now | Handled in |
|---|---|---|---|---|
| O2 | The Go analyzer must be rebuilt when its source changes. | An old binary does not produce new fields. | An old binary is rejected with a clear error. | Pinned release package and Docker image. |
| O5 | The release package is not signed. The `.zip.sha256` file sits next to the package, so it catches corruption in transit but not someone who changes both the package and its digest. | No protection against deliberate change. | The content digest is also written to the CHANGELOG and the roadmap; whoever receives the package can compare the digest from `verify-package` with that record. | Signed Git tag or package signature (GPG or Sigstore). |
| O6 | The package is a handover package: the roadmap (`docs/Yol-Haritasi.md`, PDF) contains lab site names, the Bitbucket repository and the GitHub account name. It contains no password, token or e-mail. | Do not give this package to a customer as is. | `tools/release-allowlist.txt` is made for internal handover. | A separate allow-list for the product package. |
| O7 | The network block in the handover rehearsal covers Python and Node processes. The Go analyzer is not wrapped; it reads only local files and needs no network. The install step (Go build, `npm ci`) can reach package registries; analysis and rollback cannot. | A network call added to the Go tool later would not be caught by the rehearsal. | The Go tool imports no networking package; it only parses addresses with `net/url` (`net/http` appears only as text, to recognise imports in scanned code). Protected by code review. | Process-level network isolation (e.g. a network-less container). |
| O4 | Earlier commits were made as `ArchGuard <archguard@localhost>` because no Git user name was set on the computer. | Author data in old history does not show the real person. | 20 December: history was not rewritten (so commit ids and release records stay valid). `.mailmap` maps the old identities to Yusuf Dündar; `git log` shows it, GitHub does not. Later commits use the real identity. | Permanent; old commits show the placeholder name on GitHub. |
| O8 | The signature in the release decision is a name and time bound to the record digest, not a cryptographic signature. The record is a local file in `lab-local/`. | Someone who can write to the record can change the decision; the change is noticed only when the record is read again. | The decision is bound to the record digest; a new decision on a changed record is rejected. The tag message stores the digests a second time. | Together with the signed tag and package (O5). |

## Closed

| # | Limit | Closed |
|---|---|---|
| P1 | Policy approvers and feedback givers were named on the command line; identity was not verified. | 19 December: in an organization-bound policy repository and feedback log, person and role come from a signed session; name-based options are refused; the four-eyes rule applies to verified people. Unbound repositories keep working by name with a warning; see I1 for key separation in a local pilot. |
| K3 | An unparsable source file stopped the analysis with an error. | 18 December: in all six languages the file is skipped and reported as `unparsed`; coverage counts as partial; the default exit fails, `--allow-unparsed` turns it into a warning. |
| — | In PR mode, "unresolved" records kept a temporary folder path. | 18 December, fixed with K3; covered by a test. |
| O3 | The browser (Chromium) test had never run. | 17–18 December: passed with Chrome on Windows and google-chrome on Linux. |
| O1 | The full test suite had been verified only on Linux. | 17 December, Windows 10.0.26300, Python 3.13, JDK 21, Chrome: 207 Python + 22 Node tests passed, nothing skipped. |
| K1 | The event SDK was fixed to the pilot library in Go, Python and TypeScript; code using a company library showed no event links. | `events_config.py`, `--events-config`. Accuracy measurement: 12 misses and 3 silent cases without configuration; 0 and 0 with it. |
| — | Python, TypeScript and Go missed constant topics; dynamic topics were silent in all six languages. | 11.6 · `14716de` |
| — | Most sources were outside Git. | After 11.4 · `4f47867` |
