# Submission intake contract

What a pull request that adds or changes a dataset in PHYCUS must contain, who may open it, what the
checks verify, and who decides. It applies to pull requests from the `hfx-submit` GitHub App and to
pull requests from people. Tracks phycus issue #6 (parent #2).

Every rule carries a tag:

- **[source]** decided in a document that exists today (cited).
- **[proposed]** chosen here to make the contract complete. Not yet agreed. Questions for the
  maintainer are listed at the end.

The tags matter because the hfx-submit ADRs are themselves still "Proposed", although the ones cited
below were accepted by Martin Maiers on 2026-12-14.

## Sources

- hfx-submit ADR 0003 (no large datasets, no individual-level data), 0004 (state machine and human
  gate), 0011 (layered detection of individual-level data), 0012 (curator approval and researcher
  authorization, either order), 0015 (a GitHub App opens PHYCUS pull requests); `docs/state-machine.md`,
  `docs/architecture.md`.
- `releases/nmdp-us-hla-untrimmed-v1.0.0/DECISIONS.md` (D1, D7, D8, D9) and `README.md`.
- `catalog/README.md` (sidecar format `phycus-catalog-sidecar-v1`).
- `phycus/metadata_parser.py`, `phycus/catalog.py`.
- hfx-tools `docs/release-formats.md` (submission manifest, `hfx-submission-manifest` version 1).

## 1. Roles and who decides

| Step | Who | Source |
|---|---|---|
| Prepare, validate, open the pull request | `hfx-submit` GitHub App, or a person | [source] ADR 0015 |
| Authorize the license and publication | The researcher, in a human session. An agent token cannot | [source] ADR 0004, state-machine "Human authorization" |
| Approve the submission | A SIP curator, bound to the same content fingerprint | [source] ADR 0004, 0012 (both required, either order) |
| Merge into `main` | A maintainer, by hand | [source] ADR 0015 ("should not" merge); [proposed] stated here as a rule |

The `hfx-submit` state machine reaches `published` when the Zenodo record is public **and** the PHYCUS
pull request is created. So the pull request is opened after the human gate has passed. It still needs
review here, because the gate in hfx-submit does not replace the maintainers' decision about what goes
into this repository.

### What the bot may do

- **[source]** Push a branch and open a pull request against the default branch. The app is installed with
  contents write and pull requests write only (ADR 0015).
- **[proposed]** Push further commits to its own pull request branch (for example after a failed check).
- **[proposed]** Edit the title, body and labels of its own pull request.

### What the bot may not do

- **[source]** Merge, or enable anything that merges. Branch protection should stop it (ADR 0015).
- **[source]** Authorize a license or publication, or act as a curator (ADR 0004).
- **[proposed]** Approve or review pull requests, push to `main` or any branch it did not create, or modify
  anything outside the allowed paths in section 2.
- **[proposed]** Close, reopen or force-push someone else's pull request.

## 2. Allowed paths

A submission pull request changes only these paths **[proposed]**, except that the three directories
themselves are the existing layout **[source]**: `submission/` holds HFX files read by the generator,
`catalog/sidecars/` the sidecars, `releases/<release>/` the release records (`catalog/README.md`,
`releases/.../README.md`).

| Path | Content |
|---|---|
| `submission/<name>.hfx` | One lightweight HFX archive per dataset. Flat directory, name `[A-Za-z0-9][A-Za-z0-9._-]*.hfx`. Naming convention `<producer>.<release>.<population>.<loci>.hfx` is [source] (DECISIONS D9), not enforced |
| `catalog/sidecars/<name>.json` | The release's catalog sidecar. Convention `<producer>-<release id>.json` is [source] (the one existing file), checked as a warning only |
| `releases/<release>/<file>` | Release documentation and inputs: README, DECISIONS, `build.json`, `populations.csv`, `release-manifest.json`, `zenodo-state/` |

Everything else is refused: code (`phycus/`, `tests/`), workflows (`.github/`), `pyproject.toml`,
`catalog/README.md`, `docs/`, other top-level files. A change to those goes in a separate pull
request by a person. Also refused under these paths: `..` or absolute paths, symbolic links, nested
directories under `submission/`, and data archives under `releases/` (`.gz .zip .tar .tgz .bz2 .xz
.7z .parquet .hfx`) **[proposed]**.

## 3. Lightweight HFX only

**[source]** ADR 0003 and DECISIONS D1: repositories hold "code, metadata and lightweight HFX files, never
large data files". The frequency data stay on Zenodo, referenced by `metadata.frequencyLocation`.

Each added or changed `submission/*.hfx` must:

1. **[source]** be a zip archive whose `metadata.json` validates against the HFX schema with the pinned
   hfx-tools, through the existing `HFXMetadataParser` (the same path the site build uses).
2. **[proposed]** contain no member other than `metadata.json` and `MANIFEST.json`. No CSV, `.gz`,
   checksums file or identity file.
3. **[proposed]** have a `MANIFEST.json`, if present, that lists no bundled data: every entry other than
   `metadata.json` has `"remote": true` and an `https://` `url`.
4. **[source]** have a `frequencyLocation` that is a version-specific file URL (DECISIONS D1: never a DOI
   landing page, "latest" link or signed URL). **[proposed]** The check enforces what it can tell
   mechanically: an `https://` URL with no user name or password. A host other than `zenodo.org` is a
   warning for the curator. A DOI landing page or "latest" link is not detected.
5. **[proposed]** be at most 256 KiB (the existing files are 1.7 to 12 KiB) and at most 1 MiB of
   uncompressed members.
6. **[source]** (ADR 0011, layer 2, adapted) not look individual-level. The check cannot see the data. It
   warns if a `frequencyFileHeader` column name looks like a sample, subject, patient, genotype or donor
   identifier. The attestation (layer 3) and curator review (layer 4) stay with hfx-submit and the
   curator.

### Required metadata and license

- **[source]** Schema fields required by the pinned hfx-tools (cohort, populations, nomenclature,
  output resolution, `frequencyLocation`, ...). Schema 0.2.0 files are not yet validated by the pinned
  hfx-tools (`catalog/README.md`).
- **[source]** A data license chosen by the data owner; a missing license blocks authorization in
  hfx-submit. **[proposed]** The check requires `metadata.license` with an `identifier` or a `name`.
  It does not judge the license (SIP policy: the catalog gives no legal advice). Custom licenses need
  explicit curator approval **[source]** (state machine), which is a human step.
- **[proposed]** `metadata.hfxID` is required. The sidecar is keyed by it, and the parser silently
  keeps files without one.
- **[source]** `hfxID` is the submission identifier and does not depend on the host (D7):
  `urn:hfx:<producer>:<release>:<population>:<loci>`.

### hfxID uniqueness

**[source]** `HFXMetadataParser.parse_all` keeps the first file by name and drops duplicates (reported
as warnings in the site build). **[proposed]** In a pull request a duplicate `hfxID` anywhere in
`submission/` is an error, so the first-by-name rule never has to decide silently. A new version of a
dataset has a new `hfxID` (it is a new submission linked to the earlier one, state machine).

### Pre-existing files

`submission/HEGL_AFA.hfx` predates this contract. It bundles a CSV, uses `file://HEGL_AFA.csv`, and has
no `hfxID` or license. **[proposed]** The contract applies to files a pull request adds or changes.
An unchanged legacy file is not checked (`python -m phycus.intake --all` lists it as a warning). A pull
request that modifies it must bring it up to the contract. Deleting it is allowed. See question 1.

## 4. Catalog sidecar

**[source]** Format `phycus-catalog-sidecar-v1` (`catalog/README.md`): `release` and `entries` objects,
entries keyed by `hfxID`.

The check **[proposed]**:

- `format` is `phycus-catalog-sidecar-v1`; `release` and `entries` are objects.
- Every entry key is the `hfxID` of a file in `submission/` (after the pull request). A dangling key is
  an error. The site build only warns about it (`catalog.py`).
- If an entry has `hfx_file`, that file exists in `submission/` and has the entry's `hfxID`.
- `download_url` (if present) is `https://`; `sha256` (if present) is 64 lowercase hex characters.
- An added `.hfx` whose `hfxID` is in no sidecar is a warning: the site shows it in the `other`
  collection without archive details.

Because sidecars are checked against the whole `submission/` tree, deleting an HFX file that a sidecar
still names fails the check.

The check does not verify that `sha256`, `bytes` or QC values match the Zenodo files. That needs a
download, and the build never downloads frequency data. `hfx-verify-release` does it for a release
(`releases/.../README.md`); a curator runs it, or a later scheduled job.

## 5. Submission manifest

**[source]** hfx-tools defines `hfx-submission-manifest` version 1: submission id, submitter,
per-file size and checksums, validation and QC counts, Zenodo record. It holds no tokens and no data.

**[proposed]** The manifest is optional. If hfx-submit includes it, it goes in
`releases/<release>/submission-manifest.json`, the allowed place, and is only a record for
the reviewer. The check applies the generic rules to it (path, size) and does not validate its schema.
Whether hfx-submit will send it is unknown (question 3).

## 6. Pull request convention (all **[proposed]**)

hfx-submit's ADR 0015 fixes the mechanism, not the text. So that bot and human pull requests look the
same and can be filtered:

- **Branch:** `submission/<hfx-submit submission id>` for the bot; people use any name.
- **Title:** `Add <producer> <release> (<n> datasets)` or `Update ...`. Include the release id.
- **Labels:** `submission` on every submission pull request; `automated` when opened by the app. Labels
  are applied by the app if its permissions allow (question 4), otherwise by a maintainer.
- **Body**, with these lines so a reviewer does not have to look anywhere else:

  ```
  Submission: <hfx-submit submission id or URL>
  Zenodo record: https://zenodo.org/records/<id>  (DOI 10.5281/zenodo.<id>)
  Release: <release id>
  License: <identifier>  (chosen by the data owner)
  Researcher authorization: recorded <date>, curator approval: recorded <date>, fingerprint <sha256>
  Files: <list of submission/*.hfx, sidecar, release folder>
  Checks: hfx-tools validation <ok>, QC <ok>, individual-level data attestation <recorded>
  ```

  The pull request must not contain tokens, credentials or individual-level data. Nothing in the
  check reads the body; a curator does.
- **Provenance links:** the Zenodo record (data DOI, which the sidecar also holds) and the hfx-submit
  submission id. **[source]** The sidecar's `release.zenodo` holds the DOI and record URL; the HFX
  `producer.publication.doi` is the paper, not the data (D7). The submission id has no field in an HFX
  file or sidecar today; it goes in the body and, if present, the submission manifest.

## 7. What runs on a pull request

Workflow `.github/workflows/intake.yml`, on `pull_request` for changes under `submission/`,
`catalog/` or `releases/`: **[proposed]**

1. Check out with full history, `persist-credentials: false`, `permissions: contents: read`, no
   secrets. Fork pull requests run with the same read-only token.
2. `python -m phycus.intake --base <base sha>`: the checks in sections 2 to 4. Exit status 1 on any
   error, with one `ERROR <path>: <message>` line per problem. Warnings are printed and do not fail.

Existing: `pages.yml` builds the site on every pull request and uploads it as an artifact, never
deploying from a pull request **[source]**. Together they give the reviewer a schema check, the
contract check and a site preview.

The intake check runs the code of the pull request. A pull request that changes `phycus/intake.py`
or the workflow can change what is checked, so a human reads those changes. The workflow does not
start for a pull request that touches none of the three directories.

Not checked (a human or another system does it): the license choice, whether the data are what the
metadata say, the Zenodo checksums, whether a `frequencyLocation` is version-specific, whether the
researcher and curator approvals exist (hfx-submit holds them; the pull request body only reports
them), and whether the submitter is entitled to publish.

## 8. Merge

**[source]** Maintainers merge; the bot cannot (ADR 0015). **[proposed]** The `intake` check is a
required status check once it has run on a few real pull requests, and `main` requires one human
review. Branch protection settings are outside this repository's files; ADR 0015 notes they still need
confirmation.

## Limits at a glance (all **[proposed]**)

| Item | Limit |
|---|---|
| `.hfx` file | 256 KiB |
| `.hfx` members, uncompressed, total | 1 MiB |
| Any other file | 1 MiB |
| Members of an `.hfx` | `metadata.json`, `MANIFEST.json` |

## Questions for the maintainer

1. `HEGL_AFA.hfx` bundles data and has no `hfxID` or license. Keep it as an exempt legacy file, fix it, or
   move its data to Zenodo?
2. Should a submission pull request be allowed to touch code or docs as well, or stay strictly limited
   to the three directories?
3. Will hfx-submit include a submission manifest, and where?
4. May the GitHub App set labels? ADR 0015 grants contents and pull requests write only; whether that
   covers labels is not confirmed. If not, a maintainer labels the pull request.
5. Are the size limits and the `zenodo.org` host warning acceptable, or should other hosts be allowed
   or refused?
6. May `submission-identity.json` (DECISIONS D8, "contributor identity in the archive") be bundled in a
   submission `.hfx`? The check refuses it today as "extra file".
