# PHYCUS sandbox replica

This repository is a **rehearsal copy** of [societyforimmunepolymorphism/phycus](https://github.com/societyforimmunepolymorphism/phycus).
It exists so the whole submission process (researcher, Zenodo, curator, pull request, review, deploy,
audit) can be tried end to end with throw-away data before it is done for real.
Nothing here is authoritative. The site is at https://jasonbrelsford.github.io/phycus-sandbox/.

## What is real and what is not

| Step | In the real project | In the replica |
|---|---|---|
| Data host | Zenodo (`sip` community) | Zenodo **sandbox**, community `hfx-process-test`. DOIs are `10.5072/...` and do not resolve |
| Tools | `hfx-tools` | Same commands; unreleased changes can be tried from `jbrelsf2-nmdp/hfx-tools` |
| This repository | `societyforimmunepolymorphism/phycus` | A fork, owned by the **curator** account |
| Workflows | `pages.yml`, `intake.yml`, `verify-remote.yml` | The same files, unchanged |
| Test releases | Real data | Synthetic data, producer `sandbox` |

## Roles (Martin's separation rule)

The researcher who publishes a release and the curator who accepts it **must be different people**.
In the replica the two GitHub accounts stand in for two people:

- **Researcher** `jbrelsf2-nmdp`: prepares and publishes the release, opens the submission pull request
  from their own fork (`jbrelsf2-nmdp/phycus-1`), exactly as an outside contributor would.
- **Curator** `jasonbrelsford`: owns this repository, reviews and merges.

The researcher account also has write access so it can review pull requests the curator opens
(for example the sync pull requests below). Submissions still come from the researcher's own fork.

`main` is protected: changes need a pull request with one approval from someone other than the author.
Zenodo sandbox has only one account so far, so the Zenodo side of the split is not yet enforced.

## Keeping the replica close to upstream

- Replica-only files are listed in `replica-allowlist.txt`. **Everything else must match upstream.**
  `scripts/replica/drift.sh` checks this; the `Replica status` workflow runs it nightly and fails on drift.
- Sandbox test releases use the producer name `sandbox`, so their files are
  `submission/sandbox.*`, `catalog/sidecars/sandbox-*` and `releases/sandbox-*`.
- When upstream moves ahead, the workflow opens an issue. To catch up, run from a clone of this repository:

  ```bash
  scripts/replica/sync.sh      # merges upstream main into a branch and opens a pull request
  ```

  Review and merge that pull request like any other. If upstream and the replica changed the same
  file, the script stops and lists the conflicting files.

## Sending changes back upstream

Make changes on a branch started from **upstream** `main` (not from this repository's `main`), so
sandbox data and replica files can never ride along. Open the pull request from that branch.
Never propose anything under the allowlisted sandbox paths.

## Rules that carry over from the real project

- Nobody merges their own pull request into `main`; a human decides.
- Publishing a Zenodo record needs the approval fingerprint printed by `hfx-zenodo review`.
- Tokens stay out of files, URLs and command lines.
