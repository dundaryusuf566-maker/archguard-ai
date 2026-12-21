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

**5. What it does not do.** Nothing is sent in this demo. On GitHub the same result becomes a PR comment and code-scanning alerts, on Bitbucket a Code Insights report, in Jira a single draft card per team; each needs separate approval and none was tried live again in 0.13.0-rc.1.

The pilot's five scenarios (`python pilot.py run`) complete the same story with a clean PR, a layer violation, a missing team and an outage.
