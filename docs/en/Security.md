# ArchGuard AI · Security guide: per-organization vault, identity, keys, retention

Turkish original: [examples/security.md](../../examples/security.md)

## Verify with the sample first

Run in the project root after the basic setup:

```powershell
python tools/project.py security
python tools/security_demo.py
python -m unittest test_secure_store -v
```

The demo creates three temporary Git repositories for each of two organizations and scans the same contract change. The sample finding in the first scan is the expected result. The second organization cannot read the first one's report. The read attempt after deletion shows as `failed` in the audit log. When the demo ends the temporary vaults and identities are removed; only counts and outcomes stay in `lab-local/security.json`.

## Trust boundary and setup

This mode is for a local pilot running in a single trusted operating-system account. Only the host administrator should control the vault key and the access file. Users given shell access or the master key can bypass role checks. Do not expose it directly to several untrusted users.

1. The administrator creates the `lab-local/private/acme/platform/` folder. The first name is the customer, the second the organization. Names start with a lowercase English letter and may contain lowercase letters, digits and hyphens, up to 48 characters. Restrict access to the folder and its backups at the operating-system level.
2. Put administrator-approved files shaped like [workspace.json](../../examples/workspace.json), [architecture.json](../../examples/architecture.json) and [services.json](../../examples/services.json) in this folder. Each repository must be an independent clone with its own .git folder directly under it. Linked worktrees, shared object stores and outside paths are not supported. Repository configuration and the local file system are trusted.
3. Give the trusted runner two separate random 32-byte values from a secret manager, each encoded as 64 lowercase hex characters. `ARCHGUARD_VAULT_KEY` is the permanent vault key; losing it makes old records unreadable. `ARCHGUARD_ACCESS_TOKEN` is a personal local access value. Do not use Atlassian credentials. Never write the values on the command line or into the repository.
4. For each identity map `hashlib.sha256(bytes.fromhex(token)).hexdigest()` to a role in `access.json` in the same folder. Replace the placeholder below with the real digest. Update the file to change a role or remove access; the change is read on the next operation.

```json
{"<64-character digest>": "operator"}
```

| Role | Operations |
|---|---|
| reviewer | summary |
| operator | scan, summary, health, panel |
| auditor | audit, health, panel |
| admin | all operations |

```powershell
python archguard.py secure acme platform scan
python archguard.py secure acme platform summary REPORT_ID
python archguard.py secure acme platform audit
```

Keep the `report` value from the scan output. Exit codes: 0 success, 1 a scan with architecture findings, 2 an access or operation error. The CLI removes both secrets from its own process environment before analysis starts; the parent shell keeps them.

<a id="sessions"></a>

## Signed sessions and the user directory (12.1.1)

The `access.json` method above is for a single trusted computer: the access value matches a digest in a shared file, anyone who can write the file can give themselves a role, and the audit log does not name the person. Signed sessions replace it:

- **Identity comes from the session.** The administrator holding the issuer key (later a server) signs the session. A session holds the customer, organization, user and a validity of at most 12 hours. Customer and organization names typed on the command line are no proof of authority; if they differ from the session's, the operation is refused, even when the same user is registered in the other organization.
- **The role comes from the directory.** `directory.json` in the organization folder holds users, roles and revocations. The issuer signs it; a hand edit breaks the signature and is refused. The vault keeps the newest directory version it has seen, so putting back an old copy is refused too. The role is read from the directory on every request, so role changes and revoked access take effect on the next request.
- **The vault is bound to an issuer.** The `enroll` step stores the issuer's public key in the encrypted vault. From then on the vault accepts only this issuer's sessions and never falls back to `access.json` values.
- **The audit log names the person.** For every operation `actor` is the user id (`ayse`) and `auth` is `session`. Refused operations keep their reason in `reason` (`wrong-organization`, `revoked-user`, `directory-rollback`…). The session value is never logged.

Setup (administrator). `ARCHGUARD_ISSUER_KEY` is a random 64-character value like the vault key. It stays with the administrator or the session-issuing server only; users never get it.

```powershell
python identity.py init acme platform
python identity.py user add acme platform ayse --role operator --name "Ayse Yilmaz"
python archguard.py secure acme platform enroll
python identity.py session issue acme platform ayse --hours 8
```

The last command prints the session value. Hand it to the user through the secret manager. The user keeps it in the `ARCHGUARD_SESSION` environment variable and does not use `ARCHGUARD_ACCESS_TOKEN`.

```powershell
python identity.py user role acme platform ayse --role reviewer   # takes effect on the next request
python identity.py user revoke acme platform ayse                  # also closes open sessions
python identity.py session revoke acme platform SESSION_ID         # closes a single session
python identity.py show acme platform
```

A user whose access is restored needs a new session; sessions opened before the revocation stay closed. `python tools/security_demo.py` runs this flow in two organizations and writes the result to the `sessions` field of `lab-local/security.json`.

**What this pilot does not protect:** if the issuer key and the vault key are on the same computer, someone with access to both can issue themselves a session. Real separation needs the issuing side to run on a server users cannot reach. Verification needs only the public key, so the design is ready for that. See item I1 in [Known limitations](Known-Limitations.md).

<a id="roles-and-duties"></a>

## Roles and duties (12.1.2)

The single answer to "who can do what" is the `TASKS` table in `identity.py`. The vault, the policy repository and review feedback all use it. The table below is compared with the code by a test; if they drift apart the test fails. `python identity.py roles` prints the same table.

| Job | Reviewer (`reviewer`) | Operator (`operator`) | Auditor (`auditor`) | Administrator (`admin`) |
|---|---|---|---|---|
| Read a report summary | ✓ | ✓ | · | ✓ |
| Scan repositories | · | ✓ | · | ✓ |
| See health | · | ✓ | ✓ | ✓ |
| Build the monitoring dashboard | · | ✓ | ✓ | ✓ |
| Read the audit log | · | · | ✓ | ✓ |
| Delete a report | · | · | · | ✓ |
| Purge expired records | · | · | · | ✓ |
| Clear the cache | · | · | · | ✓ |
| Draft a policy | · | ✓ | · | ✓ |
| Approve a policy draft | · | · | · | ✓ |
| Put a policy in force | · | · | · | ✓ |
| Roll back to the previous policy | · | · | · | ✓ |
| Give feedback on a finding | ✓ | ✓ | · | ✓ |

Why:

- **The auditor only reads.** Whoever audits the log cannot change it: no scanning, deleting, policy or feedback rights.
- **The reviewer sees report summaries and gives feedback**, but cannot start scans or do administration.
- **Policy changes follow the four-eyes rule.** An operator or administrator drafts, an administrator approves and publishes. The author of a draft cannot approve it, even as an administrator. The rule applies to the person in the signed session, not to typed names.

### Binding the policy repository and the feedback log to an organization

```powershell
python policy.py store lab-local/policy-store bind acme platform
python review.py feedback bind --store lab-local/feedback.jsonl acme platform
```

These two commands need the issuer key (`ARCHGUARD_ISSUER_KEY`) and are run once by the administrator. In a bound repository:

- Person and role come from the `ARCHGUARD_SESSION` session. `--author`, `--actor`, `--approvers` and `--reviewer` are refused; authority cannot be granted by name.
- Every record carries the acting user's id, role and session id (`auth: session`), in the audit lines and in the `authorAuth` / `approverAuth` fields of the version record.
- Role changes and revoked access apply on the next command. Another organization's session is refused, and so is an old copy of the directory put back.
- The binding cannot be changed: rebinding to another organization or issuer is refused.

Unbound repositories keep working by name, with a warning on every command that the name is not verified.

### Second person and revocation scenario

This has not been done with a real second person yet (known limitation R4). Tests cover the same steps with two separate sessions. In the real trial:

1. The administrator adds the second person with their own identity: `python identity.py user add acme platform second --role operator --name "..."`. No shared account or session.
2. The administrator issues a session (`session issue`) and hands the value over through the secret manager, never in chat or e-mail.
3. The second person drafts a policy on their own computer. The administrator reviews and approves it. The auditor sees two different identities and sessions in `audit.jsonl`.
4. The second person tries to approve their own draft. It must be refused: both the role (`operator`) and the four-eyes rule block it.
5. The administrator revokes access (`user revoke`). The second person's next command must be refused (`revoked-user`), and their earlier session must not work either.
6. Results and timings go into item R4 of the roadmap; places where the second person got stuck in the guide are noted separately.

<a id="keys"></a>

## Key rotation and recovery (12.1.3)

There are two kinds of keys and both can be rotated:

- **Vault key** (`ARCHGUARD_VAULT_KEY`): encrypts reports, cache and audit log in the vault. The vault stores every key version and the key's fingerprint. It does not open with a wrong key and says which version it expects.
- **Issuer key** (`ARCHGUARD_ISSUER_KEY`): signs sessions and the user directory.

**Secrets never sit in files.** Keys, access values and sessions live only in a secret manager or environment variables. `python tools/project.py doctor` scans every file in the working folder for the shape of these values, prints the name of any file it finds (never the value) and fails. A value written to a file counts as leaked and must be rotated.

### Rotating the vault key

1. Generate the new key and save it in the secret manager **first**. Once the rotation finishes the old key no longer opens the vault.
2. Make sure no other process uses the vault. The rotation locks it briefly.
3. Run the rotation:

```powershell
$env:ARCHGUARD_VAULT_KEY = "<old key>"; $env:ARCHGUARD_NEW_VAULT_KEY = "<new key>"
python archguard.py secure acme platform rekey
```

4. Do a read with the new key (for example `health`). Then delete the old copy:

```powershell
$env:ARCHGUARD_VAULT_KEY = "<new key>"
python archguard.py secure acme platform retire-key
```

The rotation runs in this order. Every unexpired record is decrypted with the old key and written with the new key to a separate file, `vault.rotating.sqlite`. Every record in that copy is read back with the new key and compared with the original. If verification passes, the old file is set aside as `vault-key1.retired.sqlite` and the copy takes its place. Expired records are not carried over. The rotation is logged as `rekey`.

Until `retire-key` runs, the old key opens only the set-aside copy, not the vault. `retire-key` deletes that copy; after that the old key opens nothing in this folder. Opening with the old key is refused with "This key was revoked" or "the vault expects key version N".

Report and cache records written before 12.1.3 cannot be re-encrypted without knowing the record name. They stay readable. If such records exist, the rotation stops and says when the last of them expires. Either wait until then or rotate with `--drop-legacy`, dropping them. Cache records live 1 day and reports 30 days; reports are rebuilt by a new scan.

### Interrupted rotation

On every open, without needing a key, the vault checks for an unfinished rotation and reports it on a `Note:` line:

| Interrupted | What the vault does | Valid key |
|---|---|---|
| While the copy is written or verified | Deletes the copy | Old |
| After verification, before the old file is set aside | Deletes the copy | Old |
| Between the two renames | Puts the verified copy in place | New |
| After finishing | Clears the marker file | New |

The copy goes live only after it is fully written and verified, so every interruption leaves exactly one vault that opens completely. Tests create all four interruptions on purpose.

**If the new key is lost** (after the rotation, before `retire-key`):

1. Rename `vault.sqlite` to `vault-key2.abandoned.sqlite`.
2. Rename `vault-key1.retired.sqlite` to `vault.sqlite`.

The vault opens with the old key; records written after the rotation are lost. If the old key was rotated because it leaked, rotate again with a fresh key at once. After `retire-key` this way back is gone, which is why the new key must be saved before that step.

### Rotating the issuer key

```powershell
$env:ARCHGUARD_ISSUER_KEY = "<old>"; $env:ARCHGUARD_NEW_ISSUER_KEY = "<new>"
python identity.py rotate-issuer acme platform              # the directory is signed with the new key
$env:ARCHGUARD_ISSUER_KEY = "<new>"
python archguard.py secure acme platform enroll --replace   # the vault switches to the new key
$env:ARCHGUARD_PREVIOUS_ISSUER_KEY = "<old>"
python policy.py store lab-local/policy-store bind acme platform --replace
python review.py feedback bind --store lab-local/feedback.jsonl acme platform --replace
```

The vault switches to the new key only if the directory is signed with it, so nobody is locked out. From that moment every session signed with the old key is refused, so users need new sessions. A bound policy repository and feedback log can only be moved by the holder of the old key.

<a id="retention"></a>

## Retention and deletion (12.1.4)

Every kind of file ArchGuard leaves behind has an owner and a retention period. The rules are in [retention.json](../../examples/retention.json) and are tried top to bottom; the first rule that matches a file applies.

| Kind | Owner | Period |
|---|---|---|
| Encrypted vault | admin | Inside the vault: cache 1, reports 30, audit 90 days (`purge`) |
| Old vault copies set aside | admin | 7 days (preferably `retire-key`) |
| User directories, policy history, feedback, deletion log, backups | admin / auditor | No limit; audit evidence |
| Test browser profiles (may hold cookies) and transfer copies | operator | 1 day |
| Clean install, handover and package verification folders (system temp folder) | operator | 2 days |
| Patch and migration previews (contain source code), logs, preview images | operator | 14 days |
| Plain HTML and JSON reports | operator | 30 days |
| Real repository clones (`lab-local/real-repos/`) | operator | 30 days |
| Release packages | admin | 90 days |
| CI outputs (artifacts) | operator | External: the CI service deletes them on its own schedule |

Cleanup has two steps:

```powershell
python retention.py plan                                   # lists, deletes nothing
python retention.py apply --plan lab-local/retention-plan.json
```

- **`plan`:** writes every file to delete with its kind, owner, age and size to `lab-local/retention-plan.json`. Files that match no rule are listed separately and never deleted; add a rule for them first.
- **`apply`:** accepts only a plan made in the last 24 hours. It deletes only files in the plan, and only if their size and modification time have not changed since. Anything changed, locked or outside `lab-local` and the temporary `archguard-*` folders is skipped and reported with the reason. Emptied folders are removed. Every run appends a line to `lab-local/retention-log.jsonl`.

<a id="isolation"></a>

## Isolation check (12.1.5)

```powershell
python tools/isolation_check.py        # result: lab-local/isolation.json
```

The check builds three vaults: `acme/alpha`, `acme/beta` and `globex/alpha`; the last has the same organization name but a different customer. All three hold the same three repositories. With signed sessions it tests:

- **Wrong organization:** one organization's session opens neither the sibling organization nor the organization with the same name.
- **Same report id:** if two vaults hold a report with the same id, each returns its own.
- **Revoked user:** the next request is refused; other organizations are unaffected.
- **Key rotation:** after one vault's key is rotated, the old key is refused there; other vaults are unaffected.
- **Deleted report:** the report with the same name stays in the other vault. A report restored from backup is readable again.
- **Old backup:** a backup taken before a key rotation opens only with the old key (known limitation I3).

Finally a random marker planted in the repositories' source code is searched for, together with every vault key, the issuer key and the session values, in every file the run produced (including the raw bytes of the database), every command output and the decrypted audit logs. None may be found. One test adds a deliberate leak and checks that the search catches it.

<a id="health"></a>

## System health (11.3)

Run `python tools/project.py perf` for memory sampling. After the vault setup, the commands below summarise the authorised organization's newest 100 measured scans of the last 24 hours. The output is a snapshot; run the command again to refresh.

```powershell
python archguard.py secure acme platform health
cmd /c "python archguard.py secure acme platform panel > lab-local/acme-platform.html"
```

Scan measurements are kept for 90 days in the encrypted audit event. Exported HTML and JSON are plain text; restrict access with operating-system permissions. The report contains no source, user, report id or error text. Unauthorised attempts are not counted as scans. Jobs that end before the vault opens or the operation is recorded are not shown.

P95 is chosen by sorting completed durations and rounding the 95% position up. Duration and main-process CPU time cover the scan. RSS is sampled from the main process and its children about every 100 ms; short peaks can be missed. The cache rate is persistent hits divided by hits plus misses.

When the panel is built it checks: the last operation failed; two failures among the last five when there are at least three scans; at least 1 GiB RSS in the last scan; and slowdown. Slowdown means the last completed scan took at least one second and at least twice the median of the previous 3–10 completed scans. There is no background task and no external notification.

The quota view uses only the `requestLimit` field of the optional `automation.json` in the organization folder and the `requests` field of `automation-state.json`. These are not synced automatically; the counter file's modification time is used. A counter that is missing, invalid, dated in the future or older than 24 hours shows as unknown. 70% is a warning. If the next request would reach 75%, local protection shows as closed. The panel reserves no requests, does not query real Atlassian usage and changes no automation settings.

<a id="recovery"></a>

## Local scan recovery (11.4)

`secure scan` checks the scan permission and writes the start record encrypted into the organization's vault. Scan, report and cache complete in the same SQLite transaction; if the process dies, partial writes are rolled back. The start record is valid for 24 hours. The next authorised `scan` reads the current Git references, catalog and policy again; use pinned commit ids in the manifest to scan exactly the earlier revision. No background job is started. Run one scan at a time per organization.

| Event | Behaviour |
|---|---|
| Temporary connection loss, cut, resource wait or timeout | The attempt's writes are rolled back. At most three attempts in total, waiting 150 and 450 ms. |
| Temporary errors exhaust all attempts in three scans in a row | The organization's scans pause for 60 seconds; the CLI returns 3. Health and history reads stay open. |
| The wait is over | The next authorised scan makes a single attempt; another temporary error renews the wait. |
| Bad configuration, permission problem, invalid source | No automatic retry. Check access or input. |
| An encrypted cache record cannot be verified | Only that result is rebuilt from the sources. Report, audit and key verification errors are never skipped. |

In secure scans every Git, Go and Node subprocess command is limited to 120 seconds. The Java analyzer keeps its own timeout. Total scan time is not limited separately. Retries do not cover external API calls, Jira writes, opening the vault or SQLite lock errors.

In `health` output `recovery.circuit` is `closed` normally, `open` while waiting and `half-open` during the single attempt. The `rows` array holds each scan's retry count, renewed record count, whether it started after an interruption and the single-attempt flag. Paused calls are logged as `paused`. Past failure warnings can still show after the circuit is back to normal, based on the last five scans.

`python tools/recovery_demo.py` kills a separate temporary subprocess half-way, corrupts a sample cache record and creates controlled timeouts. It tests the 60-second wait with a virtual clock. The demo organization has no quota counter, so usage shows as unknown.

## Retention inside the vault

| Data | Readable for | Administrator action |
|---|---|---|
| Scan cache | 24 hours | `clear-cache` clears the whole cache |
| Recovery state | 24 hours | Removed on success; `purge` clears expired rows |
| Report | 30 days | `delete REPORT_ID` deletes one report |
| Audit events | 90 days | `purge` clears every expired kind |

For example `python archguard.py secure acme platform purge` removes only this organization's expired rows. Reading stops when the period ends; physical cleanup needs the administrator command. There is no automatic scheduler. When a report is deleted, the cache and audit records follow their own periods. Deletion does not cover source repositories or backups.

Every organization has its own SQLite file and a key derived from the master key with HMAC-SHA256. Report, cache and audit contents are encrypted with AES-256-GCM; kind, id and expiry are part of the authentication. Row kind, size and expiry are visible. Audit events hold a pseudonymous id, Unix time, action, report id and outcome. Errors before the vault opens are not logged. There is no tamper-proof guarantee against an administrator who can delete the file or go back to an old backup.

Protection belongs to the `secure` flow only. Git clones, configuration files, temporary files used during analysis, earlier HTML/JSON outputs and other commands' caches are not moved into the vault.
