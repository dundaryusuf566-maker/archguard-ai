# ArchGuard AI · Jira project page

Türkçe: [README.tr.md](README.tr.md)

This separate Forge app shows an ArchGuard report on a Jira project page, without changing the permissions of the Bitbucket pilot. It is registered as `ArchGuard AI Graph`; the id in the manifest belongs to this Jira app.

| Forge module | Use |
|---|---|
| `jira:projectPage` | Impact report by team and service, team link check, Jira alert preview |
| `rovo:agent` · `archguard-adr` | Drafts an architecture rule from a decision the user provides |
| `action` · `draft-adr` | Read-only action the agent calls; returns a draft with an exact quote |
| `function` | Handler of the action |

## Try it

1. Install the app on a Jira Cloud site and open **ArchGuard AI** in a project.
2. Under **Impact report**, choose an ArchGuard JSON report. A sample: [storefront.json](../android/app/src/main/assets/samples/storefront.json).
3. The page lists the affected services with team, review priority and impact path. The file is processed in the browser.

Writing Jira issues is limited to the pilot project (KAN) and the pilot repository; elsewhere the alerts are a local preview.

## Local check

In this folder run `npm ci`, `npm test` and `npm run build`. The built `static/app.js` is not in Git. Forge Bridge works only inside Jira; opening `static/index.html` in a browser gives no Graph connection.

## Checking the team links

1. Link the contributing teams to the Jira project. The app needs `read:graph:project:jira` and `read:graph:team:atlassian`; an organization admin should review them.
2. In the [service catalog](../examples/services.json), add the optional `teamAri` next to `team` and `criticality`: the full `ari:cloud:identity::team/<uuid>` id. Teams with the same name are never merged by name. The sample catalog holds no real team id.
3. Run the [analysis](../docs/en/Ownership.md) again with that catalog, choose the report on the page and press **Verify the catalog teams**. A match shows **Linked to the project**. This does not prove service ownership, and a missing match does not mean the team does not exist.

## Data boundary

Services, file paths and impact chains come from the report, and the report stays in the browser. The catalog check sends one `spacesByAtlassianTeam` query per team id: at most five teams and 25 spaces per team. The optional `atlassianTeamsBySpace` query sends the project id and a page cursor (at most five pages); on the test site it returned a teamsV2 403 error. Incomplete results are not used. The app writes nothing to the Graph.

## Jira impact alerts

Local reports include an alert preview. For a pilot pull request, use only the JSON file from the trusted Bitbucket build and compare its source commit with the pull request. To add team ids without writing them to the public catalog:

```powershell
python prepare_alerts.py archguard.json lab-local/services.json lab-local/jira-report.json
```

The highest service score of a team sets its priority: 80 and above P1, 50–79 P2, otherwise P3. The score appears in the title and a label; the Jira priority field and the workflow status do not change. Teams without an id stay in the preview.

In the KAN project, open the report and preview the changes. After approval, the team, service and evidence summary is written to Jira with the user's own permissions. Matching uses the pilot repository, the pull request number and the team id. An older analysis is refused, and the same analysis is not applied twice. A fully passing analysis updates the title and labels of earlier alerts; a partial improvement closes nothing. Use comments for team notes. Do not send the same pull request from several tabs at once.

**Tried on 15 December 2026** (development version 3.0.0, KAN-1, Billing sample): the first report created one record, previewing it again proposed nothing, and the second analysis marked it resolved with the `ag-resolved` label. The workflow status did not change. This did not cover a real Bitbucket trigger or simultaneous sending.

## Catalog, impact drafts and repeated records

**Catalog.** Every service has a unique `id`, `repository`, `team` and `criticality`. A service without an owner has `"team": null`; it goes on the review list and no team is alerted. Real team ids live in a local file:

```powershell
# lab-local/team-ids.json → {"services": {"billing": "ari:cloud:identity::team/<uuid>"}}
python catalog.py check --team-ids lab-local/team-ids.json
python prepare_alerts.py archguard.json examples/services.json lab-local/jira-report.json --team-ids lab-local/team-ids.json
```

`catalog.py check` fails if it finds a team id in the shared sample catalog.

**Graph.** Pages are followed in order. A repeated cursor, the page limit and a permission error (`teamsV2 403`) stop with a clear error. A test checks that the code holds no `mutation`.

**Impact drafts.** `python impact_draft.py archguard.json --team-ids lab-local/team-ids.json` writes one draft per team. Each service falls into one of three classes:
- **direct:** the code of the service reads the changed field, or makes the forbidden dependency itself.
- **chained:** the service is reached through events, and every link of the chain was found in code.
- **hypothetical:** one link has no code evidence. It is listed only, not sent to a team.

A cycle found from several services counts once. A draft is sendable only for a team with a linked id and proven impact.

**Repeated records.** Every Jira record carries a stable label from the repository, pull request and team: `ag-rec-<PR>-<team>`. Workers for the same pull request share a ledger: only one writes at a time, created record ids are kept so a lagging search index cannot hide them, and a create whose answer was lost is not repeated until the record is found by its label.

**Approvals.** Creating a card sends notifications by the project's scheme, so it needs its own approval (`create` and `notify`). Updating a card (`update`) is a separate one. In automation they come from `approvals` in `automation.json`; on the Jira page, pressing the apply button after the preview is the approval. The client has no workflow transition call.

`node jira-graph/test/kan-rehearsal.cjs` repeats the Billing trial locally, sends nothing, and writes `lab-local/kan-rehearsal.json`.

Atlassian documentation: [curated queries](https://developer.atlassian.com/platform/teamwork-graph/curated-queries/), [permissions](https://developer.atlassian.com/platform/teamwork-graph/scopes/), [limitations](https://developer.atlassian.com/platform/teamwork-graph/limitations-and-considerations/).
