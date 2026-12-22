# ArchGuard AI

**Catch breaking architecture and contract changes in Go, TypeScript/JavaScript, Python, Java/Kotlin, C# and Rust services before a pull request is merged.**

ArchGuard reads the sources of seven languages through their syntax trees, finds event, HTTP and module dependencies between services, and matches them with a service catalog. It reports layer violations, forbidden links and cycles, and judges every change to an event contract (JSON Schema, Avro, AsyncAPI, Protobuf) the way a schema registry does. Running the local examples needs no cloud account.

**Version** · `0.13.0-rc.1` · local release candidate · [Changes (Turkish)](CHANGELOG.md) · [Türkçe](README.tr.md)

> Every command, error message, `--help` text, PR comment and SARIF result is in English. For Turkish, set `ARCHGUARD_LANG=tr` (PowerShell: `$env:ARCHGUARD_LANG="tr"`; see [Language support](#language-support)).

**See it work** · [a real pull request it stopped](https://github.com/dundaryusuf566-maker/archguard-ai/pull/1) · [the sample repository behind it](examples/storefront/README.md) · [known limitations](docs/en/Known-Limitations.md)

## What it does

- **Contract check** · Every change between two versions of an event contract is judged in both directions: does it break the consumers already running (FORWARD), and can readers of the new version still read old, stored or replayed events (BACKWARD)? Types, nested objects, arrays, allowed values, constraints, new required fields, closed schemas, Avro aliases and defaults, Protobuf field numbers. The mode is FULL by default, per contract (`x-archguard-compatibility`) or with `--compatibility`. The report names every consumer line that reads the changed field, the services affected directly and through a chain, and what to do. A change in a construct ArchGuard cannot verify (`oneOf`, …) is never passed silently.
- **Message brokers** · Kafka, RabbitMQ, AWS SQS, SNS and Kinesis, Google Pub/Sub, NATS, Azure Event Hubs and Service Bus client calls in every language, with topic names resolved from constants, environment variables, deployment configuration and Spring properties, and subscriptions read from Terraform, CloudFormation/SAM/Serverless, CDK, Pulumi and `aws`/`gcloud` commands in shell scripts. For a contract change the consumer lines that read the nested field (`address.city`) are shown in all seven languages.
- **Architecture policy** · Services are mapped to layers; the policy says which layers may depend on which. Forbidden links and cycles are reported with the calling line. Policies are versioned (`archguard.policy/v1`), merged across organization, team and repository scopes, approved by a second person and can be rolled back.
- **Pull requests** · In PR mode only *new* violations fail the check. The analyzer, the policy and the catalog are taken from the target branch, so the PR under review cannot change the verdict.
- **Where results go** · JSON and HTML reports, SARIF 2.1.0 for GitHub code scanning, GitLab Code Quality, one PR comment on GitHub or GitLab, Bitbucket Code Insights.

## Quick start

On your own repository, two commands:

```bash
archguard init            # finds services, deployment configuration and contracts; writes archguard.json
archguard scan            # every check; reports in archguard-report/ (JSON, SARIF, impact map, dashboard)
archguard scan --base main   # only what this branch changes, as in a pull request
```

`init` reads the repository only (nothing is run or installed) and prints what it found: the root folder of each language and its services, folders it could not name, configuration and contract folders. It writes a draft architecture policy that puts every service in one layer, so the first report shows links, cycles and coverage without invented violations; write your layers into it with your team. On nine public repositories `init` chose the same roots as the hand-written measurement configuration.

The bundled example:

```bash
git clone https://github.com/dundaryusuf566-maker/archguard-ai.git && cd archguard-ai
./install.sh            # macOS, Linux, WSL      ·  Windows: .\install.ps1
archguard check examples/published.json examples/proposed.json \
  --consumers examples/consumers --producers examples/producers \
  --architecture examples/policies/organization.json --catalog examples/services.json \
  --json-out report.json --sarif-out report.sarif
```

The installer checks Git, Python 3.10+, Node.js 20+ and Go 1.22+ and prints the exact install command for anything missing; it installs only inside the folder and proves the result with a sample analysis. Other ways (GitHub Action, Docker, release package) and the supported platforms: [Installation](docs/en/Installation.md). On GitHub, one step is enough:

```yaml
- uses: dundaryusuf566-maker/archguard-ai@v0.14.0   # from the v0.14.0 release on; until then pin a commit
  with:
    args: contracts/published.json contracts/proposed.json --consumers services --producers services --sarif-out archguard.sarif
```

The example removes `currency` from `PaymentCompleted v1`. The expected result is a failed check: `billing` reads the field directly (`examples/consumers/billing/invoice-handler.ts:4`), and `invoice`, `reporting`, `ledger` and `notifications` may be affected through it. Exit codes: 0 passed, 1 violation, 2 input or analysis error.

With Docker (every parser included):

```bash
docker build -t archguard-ai .
docker run --rm --user "$(id -u):$(id -g)" -v "$PWD:/work" archguard-ai check old.json new.json --consumers src
```

## Continuous integration

| Platform | File | Writes |
|---|---|---|
| GitHub Actions | [.github/workflows/archguard.yml](.github/workflows/archguard.yml) | One PR comment (`ARCHGUARD_COMMENT=1`), code scanning (`ARCHGUARD_SARIF=1`); both off by default |
| GitLab CI | [examples/gitlab-ci.yml](examples/gitlab-ci.yml) | Code Quality report; one MR note with a project token |
| Bitbucket Pipelines | [bitbucket-pipelines.yml](bitbucket-pipelines.yml) | Code Insights report (`ARCHGUARD_PUBLISH_REPORT=1`) |

The PR comment is created once and updated by later runs. Duplicate deliveries, runs that arrive out of order, results for an outdated head or base, PRs from forks and other repositories change nothing. `python tools/pr_rehearsal.py` replays these cases without sending anything.

## Links found in deployment configuration

Real microservices rarely write each other's addresses in code: the address comes from an environment variable, a Kubernetes ConfigMap, Docker Compose or a service-discovery name. Pass the deployment folders with `--config-root` (repeatable) and ArchGuard resolves these links with evidence on both sides, the code line and the configuration line:

```bash
archguard check old.json new.json --producers src --consumers src --architecture policy.json \
  --config-root kubernetes-manifests --config-root docker-compose.yml
```

Measured on five public microservice repositories (Google microservices-demo, dotnet/eShop, spring-petclinic-microservices, robot-shop, bank-of-anthos): 62 of 65 documented links found (95.4%), 0 wrong links; syntax alone found 0%. Repeat it with `python tools/real_repo_eval.py`. The rate is optimistic because the resolver was tuned on these repositories; see [Real repository measurement](docs/en/Real-Repository-Measurement.md) for the honest details.

## Software bill of materials

`python tools/project.py sbom` writes a CycloneDX 1.6 SBOM of every dependency to `lab-local/sbom/`. It covers the Python pins, the three npm lock files, the analyzers, the Docker image and the optional compilers, with licences and hashes. It validates the file against the official schema and checks every licence against `tools/license-policy.json`. The same commit gives the same file on every machine; CI keeps it as an artifact. Licences outside the allow-list are listed there with their reason. What is processed, and where it goes: [Data processing](docs/en/Data-Processing.md).

## Policies

See the [policy guide](docs/en/Policy-Guide.md): layers, rules, severities, scopes, approval, impact preview, time-limited exceptions and rollback.

## Language support

| Part | Turkish | English |
|---|---|---|
| Command output, errors, `--help`, JSON report descriptions | ✓ | ✓ |
| PR/MR comment, SARIF, GitLab Code Quality | ✓ | ✓ |
| Guides in [docs/en/](docs/en/) | ✓ | ✓ |
| Browser dashboard and HTML impact map (language list and light/dark theme in the header) | ✓ | ✓ |
| HTML pages of the review, accuracy, health, scale and readiness reports | ✓ | ✓ |
| Forge comment, Jira page and Rovo agent | no | ✓ |
| Atlassian guides, roadmap and change history | ✓ | not yet |

Messages live in `locales/en.messages.json` (2,054 messages, Python and browser pages together). The tests fail if a message in the code has no English, if placeholders differ, or if Turkish text in Python, in the browser scripts or in HTML written by Python is left outside the catalog (regular expressions and stored values are skipped on purpose and marked in the code). A browser test opens every dashboard page and the impact map in English and fails on Turkish text. A page shows the language it was built in (`ARCHGUARD_LANG`); the header list switches the dashboard and impact map between Turkish and English in the browser. Texts that came from the analysis itself (finding descriptions inside the report) stay in the language of the run. Your own data (service, team and contract names, labels in your examples) is never translated.

## Status and limits

The project is a release candidate verified on a local Windows machine, in a Linux cloud environment and in GitHub Actions on Ubuntu, Windows and macOS (449 Python and 32 Node tests, no skipped test; packaged install and rollback rehearsed). The GitHub flow (PR check, comment and code scanning) was tried live on [one pull request](https://github.com/dundaryusuf566-maker/archguard-ai/pull/1). The GitLab, Bitbucket, Jira and Confluence integrations were tested locally against recorded or simulated events; their live flows have not been run for this version. What ArchGuard cannot do today: [Known limitations](docs/en/Known-Limitations.md).

## Guides (English)

| Guide | Contents |
|---|---|
| [Installation](docs/en/Installation.md) | One-step installer, GitHub Action, Docker, release package, platforms, troubleshooting |
| [Android viewer](docs/en/Android-Viewer.md) | Read-only Android app for JSON reports: screens, installing, data protection, limits |
| [Policy guide](docs/en/Policy-Guide.md) | Layers, rules, scopes, approval, exceptions, rollback |
| [Known limitations](docs/en/Known-Limitations.md) | What it cannot do yet, and the safe behaviour for now |
| [Real repository measurement](docs/en/Real-Repository-Measurement.md) | Five public repositories, method and honesty notes |
| [PR validation](docs/en/PR-Validation.md) | Triggers, event checks, comment rehearsal, live test plan |
| [Incident guide](docs/en/Incident-Guide.md) | Timeout, corrupt cache, unknown quota, wrong team |
| [Support](docs/en/Support.md) | Data flow, removing access, deleting records, troubleshooting |
| [Architecture guide](docs/en/Architecture-Guide.md) | Graph, rules and score, event SDKs, accuracy, six languages, APIs, several repositories, digital twin, patches, batch moves |
| [Data processing](docs/en/Data-Processing.md) | What is read, produced and sent, network connections, retention, SBOM |
| [Security](docs/en/Security.md) | Encrypted vault, signed sessions, roles, key rotation, retention, isolation, health, recovery |
| [Ownership](docs/en/Ownership.md) · [Contract repair](docs/en/Contract-Repair.md) | Review order and scoring; restoring required fields |
| [Production readiness](docs/en/Production-Readiness.md) · [Scale testing](docs/en/Scale-Testing.md) · [Pilot](docs/en/Pilot-Guide.md) | Local readiness, performance thresholds, pilot steps |
| [Release decision](docs/en/Release-Decision.md) · [Staged rollout](docs/en/Staged-Rollout.md) · [Demo](docs/en/Demo-PR.md) · [Demo video](docs/en/Demo-Video.md) | Release and demo |

## License

Apache License 2.0 · see [LICENSE](LICENSE) and [NOTICE](NOTICE).
