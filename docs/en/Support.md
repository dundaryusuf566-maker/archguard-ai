# ArchGuard AI · Support guide

Version `0.13.0-rc.1` · 20 December 2026 · Turkish original: [docs/Destek.md](../Destek.md)

This guide puts installation, where data goes, how access is removed, how records are deleted and common errors in one place. Details are in the linked documents.

## Contact and responsibility

| Topic | Owner |
|---|---|
| Product, release decision and publishing approvals | Project owner · Yusuf Dundar |
| Vault keys, user directory, catalog and quotas | Person in the administrator role (the project owner in the pilot) |
| Scans, queue and first response to incidents | Person in the operator role (the project owner in the pilot) |
| Reading records and audit | Person in the auditor role (not assigned yet) |

When reporting a bug, attach: the output of `python tools/project.py doctor`, `lab-local/check.json` and the last lines of the failing command, if any. Do not share reports, the vault or the contents of `lab-local/`; they can hold customer code and findings.

## Installation

Requirements and details: [Installation](Installation.md) and the [full setup guide (Turkish)](../../examples/readiness.md).

```powershell
python tools/project.py setup
python tools/project.py security
python tools/project.py doctor
python tools/project.py check --strict
```

To install from a release package, verify the package first, then install it in a clean folder:

```powershell
python tools/release.py verify-package lab-local/release/ArchGuard-AI-0.13.0-rc.1.zip
python tools/release.py clean-check --package lab-local/release/ArchGuard-AI-0.13.0-rc.1.zip
```

Going back to the previous version needs no reinstall: each version sits apart under `releases/<version>-<commit>/` and `current.json` points to the active one. `python tools/release.py handover` rehearses this rollback.

## Data flow

| Data | Where it stays | Does it leave? |
|---|---|---|
| Scanned source code | The customer's repository | No. It is read locally only; the analysis code makes no network connection (tested with a network block in the handover and pilot rehearsals). |
| Analysis reports, cache, audit log | `lab-local/private/<customer>/<organization>/vault.sqlite` (encrypted) | No. |
| PR summary | Bitbucket Code Insights / GitHub PR comment | Only inside the pipeline and only when publishing is switched on. The report summary and lines; source code is not sent. |
| Team alerts | Jira card | Only after a preview and explicit approval; continuous writing is off. |
| Decision text | The Confluence ADR page is read | Only the numbered section text goes to Rovo; no code and no ready rule line. |
| Quota and readiness data | `lab-local/quota.json`, `rovo-readiness.json` | No; values entered by hand. |

Retention periods and owners: `examples/retention.json`; summary in the [security guide](Security.md#retention). Every network connection and every output that may hold personal data: [Data processing](Data-Processing.md).

## Removing access

```powershell
python identity.py user revoke acme platform ayse                  # also closes the user's open sessions
python identity.py session revoke acme platform SESSION_ID         # a single session
python identity.py show acme platform
```

The revoked user's next request is refused and written to the audit log with the reason "revoked-user" (`python tools/security_demo.py` tests this). If a key is suspect: `python archguard.py secure acme platform rekey`, then `retire-key`.

## Deleting records

- Records in the vault expire on their own schedule (cache 1, reports 30, audit 90 days). To delete expired ones: `python archguard.py secure acme platform purge`.
- Local files outside the vault: `python retention.py plan` lists what would be deleted and deletes nothing. After reviewing the list: `python retention.py apply --plan lab-local/retention-plan.json`. Audit logs, pilot evidence, the queue and settings entered by hand are never deleted automatically.
- All data of one customer: first remove access as above, then delete the `lab-local/private/<customer>/` folder. Deleted content can survive for a while on SSDs and in backups (known limitation I3).

## Troubleshooting

| Symptom | What to do |
|---|---|
| `doctor` reports a missing tool | Run the install command it suggests (e.g. `python tools/project.py api`, `rust`, `csharp`). |
| "SKIPPED (counted as failed)" in the strict test | The skip reason is a missing tool; install it with the help of `doctor`. |
| "The policy repository is used by another process" | If no other process runs, delete the `.lock` file (known limitation P2). |
| "This key does not open the vault" | Wrong `ARCHGUARD_VAULT_KEY`. The message shows the key version the vault expects. |
| Alarm in the dashboard | The [incident guide](Incident-Guide.md) gives the next step for each alarm. |
| `needs-reconcile` in the queue | Check whether the external write happened and record it with `python ops_queue.py reconcile`. |
| Live job does not start, "quota unknown" | `python quota.py status` shows which source is missing. |
| ADR "last sync failed" | `python adr.py sources` shows the sources; once the connection works, `python sync_adr.py` syncs again. |
| Output is in Turkish, or should be | English is the default. `ARCHGUARD_LANG=tr` switches to Turkish; remove the variable to go back (PowerShell: `Remove-Item Env:ARCHGUARD_LANG`). |

## Screenshots

Documents and demos use only the synthetic services under `examples/` (payments, billing, invoice, ledger, reporting, notifications). Never share a screenshot that contains customer code or a real team name.
