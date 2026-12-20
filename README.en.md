# ArchGuard AI

**Catch breaking architecture and contract changes in Go, TypeScript, Python, Java, C# and Rust services before a pull request is merged.**

ArchGuard reads the sources of six languages through their syntax trees, finds event, HTTP and module dependencies between services, and matches them with a service catalog. It reports layer violations, forbidden links and cycles, and treats changes to required contract fields separately. Running the local examples needs no cloud account.

**Version** · `0.13.0-rc.1` · local release candidate · [Changes (Turkish)](CHANGELOG.md) · [Türkçe](README.md)

> Turkish is the default language of the tool and of most documentation. Set `ARCHGUARD_LANG=en` for English output where it is available (see [Language support](#language-support)).

## What it does

- **Contract check** · A required field removed from a published event version, or made optional, fails the check. The report names every consumer line that reads the field and the services affected directly and through a chain.
- **Architecture policy** · Services are mapped to layers; the policy says which layers may depend on which. Forbidden links and cycles are reported with the calling line. Policies are versioned (`archguard.policy/v1`), merged across organization, team and repository scopes, approved by a second person and can be rolled back.
- **Pull requests** · In PR mode only *new* violations fail the check. The analyzer, the policy and the catalog are taken from the target branch, so the PR under review cannot change the verdict.
- **Where results go** · JSON and HTML reports, SARIF 2.1.0 for GitHub code scanning, GitLab Code Quality, one PR comment on GitHub or GitLab, Bitbucket Code Insights.

## Quick start

Requirements: Git, Python 3.10+, Node.js 20+ with npm, Go 1.22+; JDK 17+ for the Java examples. Full steps: [Installation](docs/en/Installation.md).

```bash
python tools/project.py setup     # builds the Go analyzer, installs Node packages from the lock file
python tools/project.py doctor    # checks tool versions and parsers
pip install -e .                  # adds the single "archguard" command
archguard check examples/published.json examples/proposed.json \
  --consumers examples/consumers --producers examples/producers \
  --architecture examples/policies/organization.json --catalog examples/services.json \
  --json-out report.json --sarif-out report.sarif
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

## Policies

See the [policy guide](docs/en/Policy-Guide.md): layers, rules, severities, scopes, approval, impact preview, time-limited exceptions and rollback.

## Language support

| Part | Turkish | English |
|---|---|---|
| SARIF messages and rules, PR/MR comment frame, `archguard` command help | ✓ | ✓ (`ARCHGUARD_LANG=en`) |
| This README, installation, policy guide | ✓ | ✓ |
| Other command output, HTML reports, dashboard, Forge and Jira apps, remaining guides | ✓ | not yet |

Report lines inside a PR comment are still Turkish. The catalogs are in `locales/`; a key missing in either language fails the tests.

## Status and limits

The project is a release candidate verified on a local Windows machine and in a Linux cloud environment (323 Python and 32 Node tests, no skipped test; packaged install and rollback rehearsed). The GitHub, GitLab, Bitbucket, Jira and Confluence integrations were tested locally against recorded or simulated events; the live flows of this version have not been run yet. What ArchGuard cannot do today is listed, in Turkish, in [docs/Bilinen-Sinirlar.md](docs/Bilinen-Sinirlar.md).

## License

Apache License 2.0 · see [LICENSE](LICENSE) and [NOTICE](NOTICE).
