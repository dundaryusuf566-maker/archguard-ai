# Service ownership and review order

Turkish original: [examples/ownership.md](../../examples/ownership.md)

`examples/services.json` holds sample teams. Each key is the name of a service folder under a language root; the same name in two roots is the same service. Every service needs a `team` and a `criticality`.

For a local trial run this in the project root:

```sh
python archguard.py examples/published.json examples/proposed.json --go-root examples/producers --consumers examples/consumers --catalog examples/services.json --json-out review.json
```

Exit code 1 is expected because `currency` is removed. 0 means a clean analysis, 2 an input or run error. The catalog is optional.

Add `--html-out ArchGuard.html` to build the interactive map; it works in `pr` mode too. Open the HTML file offline in a browser. Selecting a finding or a service shows the shortest impact path of the selected finding and its score. The JSON download button gives the whole report. The file contains service names, teams and source paths, so check its content before sharing.

## Pilot scoring policy

| Criterion | Points |
|---|---:|
| Direct field read | 60 |
| Possible second-degree impact | 35 |
| Possible third-degree impact | 25 |
| Possible fourth-degree or farther impact | 15 |
| critical | +40 |
| important | +20 |
| standard | +0 |
| Service not found in the catalog | +40 |

We use the shortest path for each service and the highest service score for each team. Source services are listed separately. Missing services appear under `review.uncatalogued`. Contracts of findings whose consumer cannot be determined go to `review.unassessed`.

The score only sets the review order. It does not measure failure probability and does not change the outcome of an ADR violation. The catalog on a PR branch can change, so do not use this report for access rights or automatic approval.

Real team ids (for Jira) live in a local file that is never shared (`--team-ids`); the shared catalog keeps only names.
