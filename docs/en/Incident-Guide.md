# ArchGuard AI · Incident guide

Last updated: 20 December 2026 · 13.0 · Turkish original: [docs/Olay-Kilavuzu.md](../Olay-Kilavuzu.md)

This guide covers the four most likely failures during a pilot: first response, owner, rollback and the evidence that the incident is closed. Each scenario is repeated in a controlled way in a temporary folder with `python tools/incident_drill.py`; the drill sends nothing and does not touch the real vault. The result is written to `lab-local/incident-drill.json`.

Roles come from the duty matrix of 12.1.2: the **operator** runs scans and the queue, the **administrator** manages keys, the catalog and quotas, the **auditor** reads records.

General rule: **an external write whose outcome is unknown (PR comment, Jira card, notification) is never repeated automatically.** First check whether the write happened.

## 1 · Timeout

**Symptom** · A `failure`, `repeated`, `interrupted` or `open` alert in the dashboard. A job stuck in `running` or waiting in `needs-reconcile` in `python ops_queue.py status`.

| | |
|---|---|
| First response | Do not restart any job by hand. An expired job goes back to the queue by itself with the commit and policy version it was queued with (at most 3 attempts). Three temporary errors in a row open the circuit for 60 seconds; no new scan starts in that time. |
| If there was an external write | The job moves to `needs-reconcile` and the organization's next jobs wait. Check the Bitbucket PR or Jira for the write, then: `python ops_queue.py reconcile JOB --found --by NAME` (the write exists) or `--not-found` (it does not; the job is queued again with the same commit). |
| Owner | Operator |
| Rollback | After the wait the circuit allows one attempt; on success it closes. If the root cause is a network or tool timeout, add no new jobs until it is fixed. |
| Closing evidence | `needs-reconcile` is zero in `ops_queue.py status`; the circuit is `closed` in the dashboard; one comment on the PR. |

## 2 · Corrupt cache

**Symptom** · A cache file is half-written or changed (disk full, interruption). A cache record in the vault cannot be opened (repair count in the dashboard).

| | |
|---|---|
| First response | Nothing to do: a cache record whose digest does not match or that cannot be opened is not used; the source is scanned again and the record renewed. The result is the same as without a cache. |
| Owner | Operator |
| Rollback | If the problem persists, deleting the cache folder is safe; the first scan will be cold. If the disk is full, free space first. |
| Closing evidence | The next scan has a cache hit and the result did not change (the drill compares the digests of both results). |

## 3 · Unknown quota

**Symptom** · `quota_unknown`, `quota_near` or `quota_stop` in the dashboard. "unknown" or "old reading" in `python quota.py status`.

| | |
|---|---|
| First response | Start no external operation. The tool already refuses: a live job does not start unless every source it uses (local budget, Forge, build minutes, Rovo) is known, current and below the 75% limit. Waiting jobs are not lost; they stay queued with the same commit. |
| Owner | Administrator |
| Rollback | Read the values from the provider's own page and write them to `lab-local/quota.json` with the read time (template: `examples/quota.example.json`). If the local counter cannot be read, repair `automation.json` and `automation-state.json`. Never write zero for a value you do not know; leave it empty. |
| Closing evidence | `python quota.py status --needs local,forge` exits with 0. |

## 4 · Wrong team notified

**Symptom** · A team reports an alert or Jira card for a service it does not own.

| | |
|---|---|
| First response | Suspend the service's ownership: set `"team": null` in the catalog and remove it from the local team id file (`lab-local/team-ids.json`). A service without an owner gets no notification and goes to the review list. Delete or move the card opened for the wrong team (by hand in Jira; the tool makes no workflow transitions). |
| Owner | Administrator (catalog), the team leads involved (the right owner) |
| Rollback | Once the right owner is confirmed, fix the catalog and run `python catalog.py check`. Running again for the same PR opens one card for the right team thanks to the stable record id (`ag-rec-<PR>-<team>`). |
| Closing evidence | `catalog.py check` is clean; the service is with the right team in the alert plan; no open card with the wrong team. |

## Alerts and next steps

Every alert that can appear in the dashboard has a written next step (`observability.ALERT_ACTIONS`). Adding an alert without an action fails the tests.

| Alert | Next step |
|---|---|
| `quota_near` | Postpone new live jobs; watch what is left with `quota.py status`. |
| `quota_stop` | Live jobs stopped; local scans only until the window renews. |
| `quota_unknown` | No external operation; repair the counter (§3). |
| `empty` | No scan in the last 24 hours; check the pipeline and the scheduled task. |
| `failure` | Read the reason in the audit log; a temporary error is retried automatically (§1). |
| `slow` | Compare with the targets using `tools/load_profile.py`. |
| `memory_unknown` | Install the measuring tool with `python tools/project.py perf`. |
| `memory` | Split the workspace or lower the worker count. |
| `repeated` | Add no new jobs; find the root cause (§1). |
| `interrupted` | The next scan starts with the same commit; check the queue if there was an external write. |
| `open` | One attempt is made when the wait ends (§1). |
| `half-open` | Returns to normal if the next scan succeeds. |

## Backup and restore

`python tools/restore_drill.py` rehearses with a sample organization: the backup goes to a separate folder and is verified on its own (file digests, key, audit record count, policy version in force); a wrong key and a changed file are refused; a half-finished external write is not repeated during restore. The same steps are used for a real vault backup; the key is never stored next to the backup (known limitation I1).
