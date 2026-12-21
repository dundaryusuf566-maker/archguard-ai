# ArchGuard AI · Bitbucket and Forge PR validation (12.2)

Turkish original: [docs/PR-Dogrulama.md](../PR-Dogrulama.md) · GitHub and GitLab: [README](../../README.en.md)

This document explains which events trigger the PR check, under which conditions an event is accepted, and how the live trial will be run. Everything here was verified locally. It has not been tried again on live Bitbucket and Forge: the state is **local verification only**.

## 1. Triggers (12.2.1)

| Part | Listens to | Condition | Does |
|---|---|---|---|
| `archguard-pilot-push` (Forge trigger) | `avi:bitbucket:push:repository` | Branch `pilot/currency-contract`, repository id on the allow-list | Queues the commit with a 60-second delay. Tries at most 4 times if the build status is not ready. |
| `archguard-build` (Forge trigger) | Build status created or updated | State `FAILED` or `SUCCESSFUL`, builds 5–9 of the allow-listed repository | Queues the job. |
| `archguard-review` (queue consumer) | `archguard-reviews` queue | One job at a time (`reviews` key, limit 1), 25-second timeout, 75% budget reservation before each job | Reads the report, validates the event, creates or updates the PR comment. |
| Code Insights report (pipeline) | PR pipeline | Off unless `ARCHGUARD_PUBLISH_REPORT=1` | Writes a report keyed `archguard-<build>` to the commit. Line one is `AG87 <target> <source>`, line two is the policy that decided. |

Forge permissions: `read:repository:bitbucket`, `read:pullrequest:bitbucket`, `write:pullrequest:bitbucket`, `storage:app`.

The **allow-list** is in `forge/src/allowlist.js`: repository name and id, pilot branch, build range (5–9) and pipeline file. These values used to be embedded in the handlers. The manifest filter repeats them; `forge/test/events.test.cjs` checks that the two do not drift apart and that no pilot value is left in a handler. The 5–9 range does not grow by itself for new PRs: a build outside it is ignored. Changing the range means editing the allow-list and the manifest together and deploying to Forge again, which is part of the live trial approval below.

## 2. Event validation (12.2.2)

For each queued job the following are checked in order. Processing stops at the first failing condition and the reason is recorded. When it stops, no write request is made.

| Reason | Condition |
|---|---|
| `filtered` / `repository` | Repository id or build number not on the allow-list; a workspace with a similar name is refused too |
| `report-invalid` | No report; result not `PASSED` or `FAILED`; no PR number in the title; line one does not pin two commits |
| `closed` | The PR is not open (merged or declined) |
| `other-repository` | The PR comes from another repository (fork) |
| `stale-head` | The event's commit, the report's source commit and the PR's current source commit differ |
| `stale-base` | The report's target commit is not the PR's current target commit |
| `duplicate` / `out-of-order` | The same or a newer build for this PR was already processed |

A missing or broken report never counts as "passed". If a comment already exists for the same commit, it is updated to "⚪ Result could not be verified".

## 3. Binding the report (12.2.3)

- **Pinned commits:** the analysis runs on two pinned commits, the PR's target and source. The report carries both on its first line.
- **Policy id:** every PR result carries the id of the architecture policy that decided it (`policy`: id, version and digest for a versioned policy; file name and SHA-256 for an old-format file). Line two of the Code Insights report is this information. `publish_report.py` refuses to publish (exit code 2) a report without a policy id, with an unclear result, a broken commit id, or one that says "passed" while it has findings.
- **Trusted code:** the PR's own copies never decide. The pipeline's check step takes these from the target branch's commit: the analysis tool, the Go analyzer, npm dependencies, the architecture policy and the service catalog. The only thing taken from the PR is the reviewed sources, read through the two pinned commits. `tools/pipeline_sim.py` tests this with a malicious PR that removes a required field, changes `archguard.py` to always pass, empties the policy and edits the Go analyzer. The result is still `FAILED` and the PR's copy never runs. This test passed 5/5 in the cloud environment.
- **Pipeline changes:** `bitbucket-pipelines.yml` is read from the PR's own branch; this cannot be prevented from inside the code (known limitation B1). So the Forge comment compares the PR's pipeline file with the target branch. If it differs or cannot be read, the result is not accepted automatically and the comment says "⚠️ Pipeline changed".
- **The cost of a change:** a change to ArchGuard itself is not used in PR decisions until it is merged into the main branch. It is tested by the quality step.

## 4. Comment rehearsal (12.2.4)

```powershell
node forge/test/rehearsal.cjs      # result: lab-local/pr-rehearsal.json
```

The rehearsal plays 13 events in order against a fake Bitbucket client. No real notification is sent. It records the method and target of every request.

| Event | Result |
|---|---|
| PR #12 opened (build 6, has a problem) | Comment created |
| Same event a second time | Skipped: `duplicate` |
| New commit, problem remains (build 7) | Same comment updated |
| Old build arrives late (build 5) | Skipped: `out-of-order` |
| Late event for an old commit | Skipped: `stale-head` |
| Target branch moved, report is for the old target | Skipped: `stale-base` |
| Fix verified (build 9) | Comment closed as "🟢 Resolved" |
| Build outside the allow-list / another repository | Skipped: `filtered` |
| Event after the PR was merged | Skipped: `closed` |
| PR #13 changes the pipeline file | Comment "⚠️ Pipeline changed" |
| PR #14 first build, then a missing report | Comment created, then "⚪ Result could not be verified" |

39 requests were recorded in total: 33 reads, 3 comment creations, 3 comment updates. Requests sent: 0. Each PR has one comment. None of the skipped events produced a write request.

GitHub and GitLab have a separate rehearsal of 18 events: `python tools/pr_rehearsal.py`.

## 5. Limited live test plan (12.2.5)

The live test has not been done. It needs **all** of the following. If anything is missing, the state stays "local verification only".

**Preconditions**

1. Only the existing site and the existing `archguard-ai-pilot/archguard-ai` repository are used. No new site, workspace or paid trial is opened.
2. A single test PR is chosen for this trial; its number and branch are written into this document.
3. The project owner gives explicit approval covering: the change of the build range on the allow-list, redeploying to Forge (`forge deploy`) and writing one PR comment.

**Evidence to collect before the trial**

- `forge install list`: the app is actively installed on this site, and its installation id.
- The app's permissions are limited to the four above.
- Pipeline minutes and Forge usage: the current budget reservation counter and its distance to the 75% limit.
- The value of the repository variable `ARCHGUARD_PUBLISH_REPORT`. It is set to 1 only for the trial.

**Who stops it and how**

The project owner is responsible for stopping. If an unexpected write is seen, in order:

1. Set the repository variable `ARCHGUARD_PUBLISH_REPORT` to 0.
2. Remove the app from the site with `forge uninstall`. This stops both triggers and the queue consumer together.
3. Delete the written comment by hand and record the event in this document.

**Success criteria**

One comment appears on the test PR. A new commit updates the same comment. A duplicate event creates no new comment. After the fix the comment becomes "Resolved". No other write happens. Results are added to this section with request counts and event ids.

**Important:** the 12.2 changes under `forge/src` exist only on this computer. The Forge app installed on the site still runs the earlier code. Redeploying also depends on this plan's approval.
