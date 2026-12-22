# Demo · The story of a PR

Turkish original: [docs/Demo-PR.md](../Demo-PR.md) · For a five-minute demo. Every step runs on local samples without network access.

**1. The change.** A developer from the Payments team opens a PR that removes the `currency` field from the `PaymentCompleted v1` event. The code compiles and the team's own tests pass.

```powershell
$env:ARCHGUARD_LANG="en"
python archguard.py examples/published.json examples/proposed.json --consumers examples/consumers --producers examples/producers --architecture examples/architecture.json --catalog examples/services.json --json-out lab-local/demo.json
```

**2. What ArchGuard says.** The result fails: under ADR-017 §3 a required field of a published version cannot be removed within the same version. The `billing` service reads `currency` directly (`examples/consumers/billing/invoice-handler.ts:4`). Down the chain `invoice`, `reporting`, `ledger` and `notifications` may be affected.

**3. Who is told.** Priority follows proximity and criticality: first Billing (billing is direct and critical), then Accounting, Data and Communication. A service whose owner is not in the catalog is sent to no team; it goes to the review list.

**4. What is suggested.** Add the field back, or publish a new version as `v2`. The fix preview and evidence lines are on the review page: `python tools/project.py demo`.

**5. What it does not do.** Nothing is sent in this demo. On GitHub the same result becomes a PR comment and code-scanning alerts, on Bitbucket a Code Insights report, in Jira a single draft card per team; each needs separate approval. The GitHub flow was tried live on 22 December 2026 (below); Bitbucket and Jira were not tried live again.

## In English, on a real Git repository (Tur 7)

`archguard demo --storefront` builds `lab-local/storefront`, a Git repository with four services in four languages (Go, Python, TypeScript, Kotlin) on one Kafka topic described by AsyncAPI 3, and one pull request. `archguard scan --base main` then fails with three findings, each with the reading line and the team to tell: `totalAmount` number → string (`billing`, `loyalty`), `currency` without `TRY` (`billing`), `shippingAddress.postalCode` optional (`shipping`). The data and every text are English; see [examples/storefront](../../examples/storefront/README.md). The demo video follows this story.

## Live trial on GitHub (22 December 2026)

[PR #1](https://github.com/dundaryusuf566-maker/archguard-ai/pull/1) ran the storefront demo in GitHub Actions. On the breaking commit the check failed, one comment listed the three findings with the lines that read each field, and code scanning opened three alerts. Re-running the same run added no second comment. On the fix commit the check passed, the same comment became "Resolved" and the three alerts closed. This is one pull request from the same repository; a fork's pull request, GitLab, Bitbucket, Jira and Rovo were not tried live.

The pilot's five scenarios (`python pilot.py run`) complete the same story with a clean PR, a layer violation, a missing team and an outage.
