# Policy guide

`--architecture` accepts the original format and the versioned schema `archguard.policy/v1`. The original file keeps working unchanged.

## Layers and rules

- `layers` maps each service to a layer.
- `allows` lists, for each layer, the layers it may depend on. A layer needs an explicit permission even for itself.
- `rules` (v1) replaces the old `forbidden` list. Each rule has an `id`, `type` (`forbidden`), `from`, `to`, `severity` (`info`, `warning`, `error`, `critical`), `enforcement` (`mandatory`, `advisory`), `rationale`, `owner` and optionally `adr`.
- `checks` describes the built-in layer, cycle and unmapped-service checks with the same fields.

Every violation in the report carries its rule id; `architecture.after.policy` records the policy's id, version and content digest. SARIF output takes the rule id, severity and rationale from these fields.

```bash
python policy.py upgrade examples/architecture.json --id acme-architecture --name Acme --out org.json
python policy.py validate org.json
```

## Score and verdict

The score is the share of matching links that comply, times 100. In PR mode a violation is identified by its rule and directed link, so moving a line does not create a new one; only new violations fail the PR. In file mode every violation counts. A contract violation fails the check in both modes.

## Scopes

Organization, team and repository policies are merged in that order, whatever their order on the command line.

```bash
python policy.py merge examples/policies/organization.json examples/policies/team-iletisim.json \
  examples/policies/repository-notifications.json --out effective.json --explain rules.IL-NOTIFY-LEDGER
```

- Two files of the same level giving different values to the same key stop the merge.
- A mandatory rule cannot be disabled, made advisory, lowered in severity or redirected by a lower scope; its severity may be raised.
- If the layer check is mandatory, a lower scope cannot move a service to another layer or widen `allows`; adding services and narrowing permissions is allowed.
- Sections listed in `locked` only accept new keys from lower scopes.
- `origin.sources` in the merged file lists the files behind every decision.

## Approval and history

```bash
python policy.py store lab-local/policy-store bind acme platform     # once, by an administrator
python policy.py store lab-local/policy-store draft org.json         # author, signed session
python policy.py store lab-local/policy-store approve 1              # a different person
python policy.py store lab-local/policy-store activate 1
python policy.py store lab-local/policy-store history
```

A store bound to an organization takes every actor from the signed session in `ARCHGUARD_SESSION`. The author cannot approve their own draft, only approved versions become active, and a draft based on a version that is no longer active is refused. Version files are protected by their content digest; every action is appended to `audit.jsonl`.

## Impact preview

```bash
python policy.py preview --current examples/policies/organization.json --candidate candidate.json \
  --revision HEAD --python-root src --catalog examples/services.json --json-out preview.json
```

The sources are scanned once and judged under both policies: new, closed, waived and unchanged violations, severity changes and the effect per team.

## Time-limited exceptions

```json
"exceptions": [{"id": "EX-1", "rule": "AG-LAYER", "consumer": "payments", "provider": "invoice",
                "owner": "Payments", "expires": "2027-03-31", "reason": "Invoice API migration", "ticket": "KAN-42"}]
```

An exception applies up to and including its expiry day; the next day the violation fails again and is marked `expiredException`. Waived violations move to `waived`. An exception that matches nothing appears in `unusedExceptions`. A lower scope cannot waive a mandatory rule of a higher scope.

## Rollback

```bash
python policy.py store lab-local/policy-store rollback --reason "False alarm spike"
```

Rollback returns to the version that was active before the current one and reproduces that version's findings exactly.
