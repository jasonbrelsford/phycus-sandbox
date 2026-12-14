# Decisions: NMDP untrimmed US HLA release 1.0.0 and the publication model

Recorded 2026-12-14. Status: accepted unless marked otherwise. Approvals were given by the
maintainer (Martin Maiers), the only reviewer for this release.

## D1. Zenodo holds the data, HFX describes it, PHYCUS indexes it

The frequency files are published on Zenodo. HFX files only reference them through
`metadata.frequencyLocation`, the version-specific file URL
(`https://zenodo.org/api/records/<record id>/files/<name>/content`). They never use a DOI landing
page, a "latest" link or a signed URL. The repositories hold code, metadata and lightweight HFX
files, never large data files.

## D2. One separate Zenodo record for the untrimmed release

The untrimmed data are a new record (10.5281/zenodo.25205224), not a new version of the trimmed
spreadsheet record. It links to the paper (`isSupplementTo` 10.1016/j.humimm.2026.111792) and to
the trimmed record (`isSourceOf` 10.5281/zenodo.17966993), which is the record cited in the paper.
No other trimmed record is referenced. Version 1.0.0, CC BY-NC-ND 4.0, NMDP ownership statement.
Creators are the seven on 10.5281/zenodo.17966993, in the same order. SIP is the curator, not a
creator.

## D3. SIP is the one Zenodo community; the tools stay generic

All NMDP datasets go to the community `sip` (UUID `5e36a46f-682c-4a37-bef9-e8104c9be3c9`). The
tools in hfx-tools have no built-in account, community or credentials. The community slug, the
target (sandbox, production or a custom API) and the token variable are configuration. There is
no default target. Contributors use their own Zenodo accounts.

## D4. Publishing through the deposit API is immediate, so approval gates `publish`

Tested on the sandbox: the record is public and its DOI is minted as soon as the draft is
published, even when a community still has to accept it. So:

- `publish` needs `--approve <fingerprint>`, a SHA-256 over the target, metadata, community and
  every file's SHA-256. Any change after review invalidates the approval.
- Community acceptance is a separate approval.
- A release counts as complete only when the request is accepted and the record lists the
  community.
- Requests that create, publish or accept are never retried automatically. A non-secret state
  file and a same-title check prevent duplicate deposits.

## D5. The `Count` column is removed from the released files

At the maintainer's request. `Count` is a fractional estimate. In the 11 populations compared, its
total was 0.02% to 4.4% above twice the cohort size, so it is not a simple multiple of `Freq`. The released files keep `Haplo` and `Freq` exactly as written, with
the same row order and Windows line endings. Each file was re-read and compared with its source,
and checked independently against `cut -d, -f1,3` of the source (26 of 26 byte-identical).
`provenance.csv` in the record lists the source and released checksums. The source files
themselves are not published.

## D6. Nothing is trimmed, rounded or corrected

QC reports problems and changes nothing. All 42,508,890 records are published. Frequencies down to
1.4e-45 are kept as written. `DRBX*NNNN` at the DRB3/4/5 position is a declared placeholder for
"no DRB3, DRB4 or DRB5 allele", confirmed by the maintainer.

## D7. Three identifiers, kept apart

- `metadata.hfxID`: the HFX submission, one per data file.
  `urn:hfx:nmdp:us-hla-untrimmed-v1.0.0:<POP>:A-C-B-DRBX-DRB1-DQA1-DQB1-DPA1-DPB1`. It does not
  depend on the host.
- The data DOI: only in the catalog sidecar (`catalog/sidecars/`), shared by all 26 entries.
- `producer.publication.doi`: the scientific paper only.

## D8. Information the HFX schema cannot hold goes into separate files

The HFX schema forbids extra properties. So release information (DOI, checksums, counts, QC,
trimmed status) goes into the catalog sidecar, the contributor identity into
`submission-identity.json` in the archive, and QC output into `<name>.qc.json`. No schema change
was proposed.

## D9. File naming

`<producer>.<release>.<population>.<loci>.hfx`, for example
`nmdp.us-hla-untrimmed-v1.0.0.AAFA.A-C-B-DRBX-DRB1-DQA1-DQB1-DPA1-DPB1.hfx`. Archives are built
reproducibly (fixed timestamps).

## D10. Repository homes

`societyforimmunepolymorphism/phycus` is the PHYCUS home and hosts the production site. The former
NMDP-hosted repository is no longer used. Work is pushed to the `martinmaiers/<repo>` forks and
merged by pull request. Project 1 is the record of progress.

## Open

- The published record's description and README link to the former PHYCUS site
  (societyforimmunepolymorphism/hfx-tools#24). A metadata-only edit is recommended once the
  production URL exists. It needs approval.

## Resuming

`zenodo-state/.hfx-zenodo/nmdp-us-hla-9loc-untrimmed.production.json` is the `hfx-zenodo` state for
this release. It holds identifiers and checksums only, no secrets. With
`--state-dir releases/nmdp-us-hla-untrimmed-v1.0.0/zenodo-state`, `publish` reports the existing
DOI instead of publishing again, and `new-version` starts version 1.0.1 from the right deposit.
There are no unfinished drafts on production Zenodo.
