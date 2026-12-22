# Stage 8.7 · Local pull request simulation

Turkish original: [examples/automation-guide.md](../../examples/automation-guide.md)

Live sending is off. The tests below create a temporary Git repository, and the Go, TypeScript and Python analysis runs on real files. The Bitbucket report service, the Forge comment client and the Jira answers are simulated. The tests need no payment, API token or running Jira site.

With the TypeScript dependencies and a current Go analyzer in place, run this in PowerShell in the project root:

```powershell
python -m unittest discover -q
$env:ARCHGUARD_LOCAL_DEMO='1'
node --test test_automation.cjs jira-graph/test/*.test.cjs forge/test/review.test.cjs
Remove-Item Env:ARCHGUARD_LOCAL_DEMO
```

Results go to `lab-local/automation-demo.json`, which stays out of Git. Record numbers and team ids in it are synthetic. `writes` counts simulated Jira actions; `externalWrites` counts real outside writes.

## Scenario

1. The `currency` field, required in the starting version, is removed in the proposed commit. The analysis ignores uncommitted changes in the working folder.
2. The target and source commit ids are added to the Code Insights report. The local worker repeats the analysis with a separate policy and a private team catalog.
3. The preview holds four teams. A pull request that is no longer current stops the run. In the simulation, a current build creates four alerts and one pull request comment.
4. Repeating the same build writes nothing. When a compatible commit arrives, the same comment and the four alerts are updated. An older result is skipped.
5. A write whose answer is lost is tested separately. If the state is unclear, no new write starts. In a real outage, compare the Jira records with the local journal before restarting.

## Limits before live use

`automation.cjs` is meant for a separate, trusted environment. Never run it from pull request code or from a pipeline step the pull request can change. Running the file directly, instead of the offline test, needs network configuration. No live configuration, credentials or scheduled task was created. Writing needs both `enableWrites` in the configuration and `--apply`. Teams are checked against a list of approved ids; this worker does not query live Teamwork Graph membership.

The local counter counts each HTTP request and each `git fetch` as one unit and stops before a request that would reach 75% of the local limit. It does not reset by itself. It does not measure Atlassian's real invoice, Rovo credits, Forge use or Bitbucket build minutes.

The current Forge event filter is limited to pilot builds 5–9. The test calls the comment function directly. Real event delivery, account permissions, live detection of new pull requests and simultaneous writes from different machines are not verified by this simulation.
