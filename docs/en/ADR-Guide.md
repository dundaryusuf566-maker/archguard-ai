# Architecture decision check

Turkish original: [examples/adr-guide.md](../../examples/adr-guide.md)

By default, pull request and file analysis use the [ADR-017](../../examples/ADR-017.md) copy in this repository. The copy does not follow Confluence by itself.

```powershell
python archguard.py examples/published.json examples/proposed.json --json-out archguard.json
python archguard.py examples/published.json examples/published.json --adr examples/ADR-017.md
```

The first command returns 1 because `currency` is missing; the second returns 0 for a compatible change. Input and access errors return 2. Do not use an old report in that case.

## Decision format

One paragraph must hold `ARCHGUARD_RULE` followed by one line of JSON. The six fields of the example are required. The pilot supports the `preserve-required-fields` check with status `pilot` or `accepted` at high risk. A finding is tied to the decision only when the contract id matches; other contracts keep the general required-field check. Free text is not interpreted. `decision.sha256` in the JSON report is the digest of the check line only.

## Optional live read

In a trusted environment, provide `CONFLUENCE_EMAIL` and `CONFLUENCE_API_TOKEN` from a secret manager. The account needs access to the page, and a scoped token needs `read:page:confluence`. Never put the token in the repository, in a chat or in an untrusted pull request job.

```powershell
python archguard.py examples/published.json examples/proposed.json --live-adr
```

This reads the published ADR-017 page (65676) of the pilot site once. On an access or verification error it does not fall back to the local copy. A live report holds the page link and version; check who will see it before you share it.

## Local sync

Run these in PowerShell in the trusted project folder. If the environment variables are not set, the first command asks for the e-mail address and the hidden token.

```powershell
python sync_adr.py
if ($LASTEXITCODE -eq 0) {
    python archguard.py examples/published.json examples/proposed.json --synced-adr
}
```

Each sync sends one read request to Confluence. `lab-local/ADR-017.json`, which stays out of Git, holds the page link, the version, the rule as canonical JSON and the SHA-256 digest of that line. The digest catches accidental changes; it is not a digital signature. An access error, an older version or a different rule in the same version does not change the existing copy. After a failed sync, do not treat the previous copy as current.

`--synced-adr` works offline in both file and pull request analysis. Analysis stops if the copy is missing or damaged. To pick up later page changes, sync again, or use `--live-adr` to read the page on every run. `python adr.py sources` shows which rule source is used and whether the last sync succeeded.
