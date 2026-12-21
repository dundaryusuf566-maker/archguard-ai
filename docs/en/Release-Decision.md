# ArchGuard AI · Release decision (12.0.5, updated in 14.0)

Turkish original: [docs/Yayin-Karari.md](../Yayin-Karari.md)

This document prepares the decision to push to a remote repository and to tag. The project owner makes the decision. The work that prepared this document pushed nothing and created no tag.

## Current state

- Release candidate: `0.13.0-rc.1` (previous candidate `0.12.0-rc.1`, `8a28aec`). Pre-release verification, the release record and the decision are made with `python tools/release_candidate.py preflight | record | decide`; the record is written to `lab-local/release/0.13.0-rc.1/record.md`. The previous package for the handover rehearsal is in `lab-local/release/previous/`; the older `de33328` package was moved to `lab-local/release/archive/` and does not belong to this candidate.
- The handover rehearsal (`python tools/release.py handover`) installs two packages side by side, runs the sample PR analysis with network and cloud access blocked, switches to the new version and rolls back to the previous one. The result is written to "Rehearsal log" below.
- `python tools/release.py history-check` scans the whole history to be pushed. The only finding was a fake value in an old test; it was reviewed and recorded with its reason in [tools/history-exemptions.txt](../../tools/history-exemptions.txt). No real secret was found.

## Decisions made (20 December 2026)

- **Target:** GitHub, **public** repository (`dundaryusuf566-maker/archguard-ai`); the project owner creates the repository and pushes from their own computer. Accepted knowingly: lab Atlassian site names appear in the documents (O6; not secrets, and already in the history). The history scan (`history-check`) found no secret-like content. Licence: Apache-2.0 (15.0).
- **Commit author:** history was left as it is, so commit ids and the release record stay valid. Old placeholder identities are mapped to Yusuf Dündar with `.mailmap`. Later commits in this repository use `Yusuf Dündar <237301549+dundaryusuf566-maker@users.noreply.github.com>` (GitHub's private e-mail address).
- **Tag:** the annotated tag `v0.13.0-rc.1` was put on the packaged commit (`cf900a7`). Its message holds the content digest, the ZIP SHA-256, the release record digest and the decision. The tag is not signed (O5).
- **Branch:** `release/11.4-sources` → GitHub `main`.
- **Push (20 December 18:48):** the project owner made the repository public and pushed from their own computer. On GitHub `main` = `6462e34`, tag `v0.13.0-rc.1` (`c2ec2b9`) → `cf900a7`. The remote was verified with `git ls-remote`. No force push.
- **Local release decision:** local tool publish · cloud integrations wait · GitHub support wait (release record digest `ec3484ab…`).

## Options (prepared in 12.0.5)

### 1. Where to push?

| Option | What happens | Note |
| --- | --- | --- |
| A · GitHub, private repository | `dundaryusuf566-maker/archguard-ai` is created as private; branch and tag are pushed there. | Precondition for the GitHub adaptation in 15.0. Code visible only to people you invite. |
| **B · GitHub, public repository (chosen)** | The same, visible to everyone. | The roadmap contains lab site names (known limitation O6). |
| C · The existing Bitbucket repository | `release/11.4-sources` is pushed to the existing `origin`. | Bitbucket Pipelines could run the PR step; quota and permissions must be checked separately. No new site is opened. |

### 2. Commit author (known limitation O4)

All earlier commits used placeholder identities. GitHub links them to no account.

- **Chosen:** leave the history as it is. Set your identity with `git config user.name` and `git config user.email` before pushing; GitHub's private address (`...@users.noreply.github.com`) works and is shown under GitHub → Settings → Emails. A `.mailmap` maps the old identities to your name; `git log` shows the mapping, GitHub does not.
- **Alternative:** rewrite the author of unpushed commits. Commit ids change; ids quoted in documents, the release record and the package manifest become invalid and the package and record must be rebuilt.

### 3. Tag

- **Chosen:** an annotated tag `v0.13.0-rc.1` on the packaged commit (the `commit` in the release record), with the package content digest and ZIP SHA-256 in its message, so the digests are recorded in the repository too (second record for O5).
- A signed tag (GPG or SSH key) needs a signing key first.

## Before pushing (checklist)

All of these run on this computer without network:

```
python tools/release.py inventory
python tools/release.py history-check
python tools/release.py version
python tools/release_candidate.py preflight   # builds the package itself
python tools/release_candidate.py record
```

Also: `git status` must be clean, the [known limitations](Known-Limitations.md) should be read again, and `lab-local/` and `.ci-bin/` must not be in Git (the inventory checks this).

## Commands once the decision is made (example)

```
git config user.name "First Last"
git config user.email "GITHUB_PRIVATE_EMAIL"
git remote add github https://github.com/dundaryusuf566-maker/archguard-ai.git
git tag -a v0.13.0-rc.1 PACKAGED_COMMIT -m "ArchGuard AI 0.13.0-rc.1 · content digest DIGEST · ZIP SHA-256 DIGEST"
git push github release/11.4-sources:main
git push github v0.13.0-rc.1
```

Pushing writes nothing to the Atlassian site, Code Insights or Jira. GitHub does not run the Bitbucket Pipelines file.

## Rollback

- **Installed version:** each version stays apart under `releases/<version>-<commit>/`; `current.json` points to the active one. Rolling back means activating the previous folder again; no reinstall and no network. The handover rehearsal tests this.
- **Repository:** a pushed commit is undone with `git revert`. No force push, and no deleting and rewriting of a tag. A faulty candidate gets a new number (`0.13.0-rc.2`).

## Rehearsal log

| Date | Environment | Result |
| --- | --- | --- |
| 19 December | Linux (cloud environment, two test packages) | Every handover step passed. The network block was tested: Atlassian and Bitbucket requests were blocked and recorded. No network attempt during analysis. The report after rollback was identical to the first report. |
| 19 December | Windows 10.0.26300, Python 3.13, Go 1.27.5, Node 24 | All 17 steps passed (24.8 s). Previous package `de33328`, new package `8a28aec`; content digests identical to Linux. Network block tested, 0 network attempts during analysis. After rollback the old install was intact and the report identical. The packages differed only in release tooling, so the rehearsal did not test rolling back from a version with changed behaviour. |
