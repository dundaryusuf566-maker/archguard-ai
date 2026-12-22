# The local dashboard

Turkish original: [examples/dashboard-guide.md](../../examples/dashboard-guide.md)

Run it from the project root. For the dependency and team views, analyze with both `--architecture` and `--catalog`.

```powershell
python archguard.py examples/published.json examples/proposed.json --consumers examples/consumers --producers examples/producers --architecture examples/architecture.json --catalog examples/services.json --json-out lab-local/payment.json
python archguard.py examples/published.json examples/published.json --producers examples/multilang/go --consumers examples/multilang/ts --architecture examples/architecture.json --catalog examples/services.json --json-out lab-local/mixed.json
python dashboard.py lab-local/payment.json lab-local/mixed.json --architecture examples/architecture.json --catalog examples/services.json --demo
```

Both analyses end with exit code 1 because they find problems; go on once the JSON file exists. Open `lab-local/Dashboard.html` in a browser; no server is needed. The `dashboard.html` in the project root is a template and does not work alone.

For real reports, leave out `--demo`. You can pass several v1 reports or add them with **Import JSON**. Use `--out lab-local/Review.html` for another output file. The HTML holds the reports with their file paths and team details; keep it as private as the reports themselves.

- **Overview** shows the dependency compliance score and the analysis result separately. In the payment sample the score is 100, but the check fails because a required field was removed. Topics that could not be resolved are not part of the score.
- **Dependencies:** arrows go from consumer to provider. Click a service for its evidence. In large graphs, or where arrows overlap, use the list below the map. Shared databases are in the list too.
- **Team impact** shows the priority scores of the analysis. Click a team for the reasons per service.
- **Erosion** needs a pull request report made by `archguard.py pr` with `--architecture` and `--json-out`. Single analyses are not joined together.
- **Risk and violations:** filter, then click a finding for its suggestion. In **Fixes**, download the decisions as JSON. A page reload clears decisions and imports that were not saved to history. The file is a review record; it is no permission for `repair.py`. The dashboard changes no source code and sends nothing to Jira.

## Service search and impact paths

In **Dependencies**, search by service name. Matching services have a purple frame, with their neighbours beside them for context. The kind and violation filters narrow both the map and the evidence list. Clicking a service opens all its links in the report. The team filter covers only services whose owner is in the report.

In the payment sample, open **Impact paths** and follow `invoice → ledger → notifications` from the direct subscriber `billing`. The view shows the direction the event travels. Possible impact is not an error proven at run time.

## Interactive map

Drag the map from an empty area. The wheel zooms at the pointer, the plus and minus buttons at the centre. With the map focused, use the arrow keys. The fit button or Home restores the first view. Without full-screen permission the map fills the browser window.

When you select a service, a solid green frame marks direct dependents and a dashed purple frame indirect ones. Each service is counted once, at its shortest distance. Shared databases are not part of this count. Filters limit the picture only; the side panel uses the whole graph and states how many services are hidden. This count can be wider than the event evidence of one contract.

The **risk density** view counts the different findings tied to each service. An architecture violation counts for the consumer; a contract finding counts for the producers and direct consumers in the report. Colours stand for 0, 1, 2 and 3 or more; the badge is the exact number. Zero means no finding in this report is tied to the service. The number does not measure severity.

## Simulation

**Simulation** computes one change at a time from the end state of the selected report. Choices are not written to source code, history or other systems. Reset returns to the start.

| Action in the payment sample | Expected result |
|---|---|
| Remove `billing` | The 2 remaining links comply; score 100. `invoice` and `reporting` lose their provider; `ledger` and `notifications` may be affected indirectly. |
| Add an HTTP link `notifications → billing` | The policy forbids it, so one violation is added. Five of six links comply; score 83.33. |

A second link of the same kind between the same pair, or a link from a service to itself, cannot be added. These results are no run-time test and no ADR check.

The score is the share of compliant links among all resolved links. A link counts once even with several violations. Every link in a cycle is assessed separately. An empty graph has no score. Violations that disappear with a removed service do not prove that the code was fixed.

Build the dashboard with the same architecture policy and service catalog as the reports; make separate files for projects with different policies. Imported JSON files do not inherit the sample policy. Without a policy, or with one that contradicts the existing links, only cycles are checked for new links.

## Suggestions

Contract findings are shown with their own fix and evidence. For architecture suggestions, use the same policy as the analysis; if the report and the policy give different violations, the score estimate stops. The engine uses local rules and the graph simulation only.

Each candidate replaces one link and is assessed on the whole graph. A candidate that creates a new violation or does not reduce noncompliant links is dropped. Choosing several candidates together shows their joint effect; two candidates that break the same cycle do not add up. Services without a layer are left for a person.

These are design assumptions. The score leaves out new dependencies of an added component, data migration cost and delivery guarantees. The dashboard applies no change.

## Executive summary

Open it from **Overview** or its own tab. In the sample `drift.json`, compliance falls from 100 to 28.57: five noncompliant links make seven architecture violations.

- The architecture health trend shows the state before and after one pull request, and goes further back only when the full commit id and the snapshot of a saved report match.
- Technical debt counts findings, noncompliant links and areas needing review separately. A shared database alone is not a violation.
- The critical service ranking uses criticality, then direct and indirect dependents, then findings.
- The team risk distribution uses the priority classes of the report. They are not failure probabilities.

The executive report downloads as an HTML file without scripts that opens offline; print it to PDF from the browser. The JSON download holds the same figures. Raw code evidence and file paths are left out of the summary.

## History and privacy

**History** saves the full report in this browser profile, tied to the file path of the dashboard. A report with the same name and content is not added twice. Removing an entry deletes only the saved copy. Browser settings can block this storage, and it can disappear with a private window or cleared browser data; download the JSON before you move the file. Do not save sensitive reports on shared devices.

## Verification

```powershell
# Chrome, Chromium or Edge is found in its standard folder; for another path:
# $env:ARCHGUARD_BROWSER = 'D:\Tools\chrome.exe'
python -m unittest test_dashboard -v
```

Without a browser the browser test is skipped. The engine comparison needs Node.js.
