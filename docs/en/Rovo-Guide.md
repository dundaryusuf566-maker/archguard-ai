# ArchGuard ADR agent

Turkish original: [examples/rovo-guide.md](../../examples/rovo-guide.md)

No Confluence permission was added to the Jira app. The GET action writes no data. The Bitbucket pilot counter does not measure Rovo use. Before a live trial, check Rovo access, credits and the deployed version.

On the Jira project page, open **ArchGuard AI → ArchGuard ADR** and press **Check Rovo access and open the agent**. The button follows the result of `rovo.isEnabled()`. If access is off or cannot be verified, no chat opens. If it is on, the `archguard-adr` agent opens and no text is sent. An open chat does not prove that a rule can be produced; check the agent's name and its answer yourself.

Credits and chat access are checked separately. The button does not measure credits and does not stop at 75%.

1. In the project root, run `python sync_adr.py --window` and prepare the Rovo text there to get the numbered sections of ADR-017. Ready-made rule lines are left out. Review the file for sensitive content before you share it.
2. In the **ArchGuard ADR** chat, paste the source package and ask "Propose the required-field rule in this decision". Save the one-line answer as `lab-local/draft.txt`.
3. Use the version you received instead of v1 below. The first command writes no pilot file; it assesses the draft and records the result with its digest in `lab-local/rovo-log.jsonl`. The output shows the verdict (can be proposed / human review / rejected), the evidence paragraph, the proposed effect, uncertainties, a comparison with the explicit `ARCHGUARD_RULE` line, and what both rules find in the sample change. Only a draft that can be proposed may be approved. If the draft differs from the explicit rule, add `--owner-approved-by "Full Name"` to the second command; the decision owner's name goes into the header of the pilot file. The third command tries the pilot file.

```powershell
python rovo_adr.py review lab-local/rovo-v1.json lab-local/draft.txt
python rovo_adr.py review lab-local/rovo-v1.json lab-local/draft.txt --approve lab-local/pilot-v1.md
python archguard.py examples/published.json examples/proposed.json --adr lab-local/pilot-v1.md
```

The check compares the version of the local package and the quote. It does not guarantee that the source is still current or that the text was understood correctly. It covers ADR-017, a decision written in Turkish about keeping required fields, and PaymentCompleted v1 (known limitation C1). An approved file does not change the default pull request policy.

## Before a live trial

A live trial with Rovo happens only after the details below are verified and the project owner approves it. No new site or paid trial is opened.

```powershell
copy examples\rovo-readiness.example.json lab-local\rovo-readiness.json
python rovo_adr.py readiness
```

The command lists every missing detail and holds the live stage (exit code 1). The flow can also be tried without the agent: `python rovo_adr.py evaluate` assesses 10 sample drafts that are clear, uncertain, contradictory or contain instructions.
