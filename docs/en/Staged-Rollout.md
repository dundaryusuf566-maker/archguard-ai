# Staged rollout plan · 0.13.0-rc.1

Turkish original: [docs/Kademeli-Dagitim.md](../Kademeli-Dagitim.md)

This plan runs nothing. Each step starts only when the previous one succeeded and the project owner explicitly approves that step. On failure, stop at that step and go back to the previous state.

| Step | Target | Permissions | Cost | Success criteria | Rollback | Approval |
|---|---|---|---|---|---|---|
| 0 · Local | The project owner's computer | None | None | Pre-release verification complete; local pilot acceptance | Previous version via `current.json` | Given (13.1 local acceptance) |
| 1 · Repository | GitHub public repository | Repository write (project owner) | None | Branch and tag visible; history scan clean | New number (`rc.2`); no force push | Given (20 December) |
| 2 · Read-only | One test PR (GitHub, or the existing Bitbucket repository with the existing Forge app) | PR and pipeline read | Build minutes (read first with `quota.py`) | A report is produced and nothing is written; network targets limited to the provider | Turn the pipeline off (`ARCHGUARD_PUBLISH_REPORT=0`) | Waiting (B2, G1) |
| 3 · Single-target write | One comment / Code Insights report on the same test PR; one card in KAN | Comment or Code Insights write; Jira card creation (with notification) | Forge calls, build minutes | One report, one card; no repeats; no wrong team | Delete the report, close the card; queue `reconcile` | Waiting (J2) |
| 4 · Rovo | One ADR draft on the existing site | Confluence read | Rovo credits (`rovo_adr.py readiness`) | Draft evaluation recorded; the rule does not activate by itself | Do not use the pilot file | Waiting (C2) |
| 5 · Second team | A second member with their own account | Reviewer role | None | Repeats the setup, explains an alert | Remove the user's access | Waiting (13.1.4) |

**Rules**

- No new Atlassian site, paid trial or payment method is added.
- Before every live step `python quota.py status --needs ...` must exit with 0.
- A live step runs through the queue as a single job; a write with an unknown outcome is never repeated.
- The result of each step is written to `docs/Yol-Haritasi.md` and `CHANGELOG.md` with its evidence; only then is it called "verified live".
