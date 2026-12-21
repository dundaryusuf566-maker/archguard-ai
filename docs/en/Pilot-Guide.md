# ArchGuard pilot · first round (local)

Turkish original: [examples/pilot-guide.md](../../examples/pilot-guide.md)

This round uses only local samples. No PR comment, Jira card, notification, Rovo or Confluence is used; the scenarios run with network access blocked.

## Order matters

Take the manual measurement and answer it **before** the tool; run `run` only afterwards. If tool output is produced after the measurement starts, the measurement is marked "seen beforehand".

```powershell
python pilot.py scope init
python pilot.py scope owner "First Last"

python pilot.py baseline start currency
# Review the files by hand: which services are affected, which team must be told first?
python pilot.py baseline answer currency --services billing,invoice --team Faturalama --note "..."

python pilot.py run
python pilot.py compare
```

`baseline start layer` takes a measurement for the layer-violation scenario too. (`Faturalama` is the sample team name for Billing in `examples/services.json`.)

## Second member (when available)

```powershell
python pilot.py member add "First Last"
# The person repeats the README setup on their own computer and explains an alert in their own words.
python pilot.py member done "First Last" --setup ok --explained "billing is affected directly because it reads the currency field"
```

## Decision

```powershell
python pilot.py issue add "Remaining issue" --owner "Owner" [--critical]
python pilot.py decide accept --by "Owner" --note "..."
python pilot.py report
```

The report is written to `lab-local/pilot/report.md`. Local acceptance, the read-only trial and write permission are evaluated separately. Without a second member and a live test, the read-only trial shows "waiting" and write permission "not granted". No other result is expected in this round.
