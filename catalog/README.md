# Catalog sidecars

An HFX file describes the scientific content of one frequency dataset. Information about where
the data are archived and how the release is organised does not belong in the HFX document, because
the HFX schema allows no extra properties. It lives in a sidecar instead, one JSON file per release
in `sidecars/`.

## Format `phycus-catalog-sidecar-v1`

```json
{
  "format": "phycus-catalog-sidecar-v1",
  "release": {
    "id": "us-hla-untrimmed-v1.0.0", "producer": "nmdp", "version": "1.0.0",
    "title": "...", "license": "cc-by-nc-nd-4.0", "publication_date": "2026-12-14",
    "trimmed": false,
    "zenodo": {"record_id": 25205224, "doi": "10.5281/zenodo.25205224",
               "concept_doi": "10.5281/zenodo.25205223",
               "record_url": "https://zenodo.org/records/25205224", "community": "sip"}
  },
  "entries": {
    "<hfxID>": {
      "hfx_file": "....hfx", "data_file": "AAFA.freqs.gz", "download_url": "https://...",
      "bytes": 0, "sha256": "...", "md5": "...",
      "population": "AAFA", "population_name": "...", "population_level": "detailed",
      "broad_group": "AFA", "cohort_size": 675301, "loci": ["A", "C", "..."],
      "trimmed": false, "haplotypes": 2995175,
      "qc": {"records": 0, "distinct_haplotypes": 0, "frequency_sum": 1.0,
             "max_frequency": 0.0, "min_positive_frequency": 0.0,
             "shannon_entropy_nats": 0.0, "effective_number_of_haplotypes": 0.0,
             "top_k_cumulative_frequency": {"10": 0.0}}
    }
  }
}
```

- Entries are keyed by `hfxID`, the identifier inside each HFX file (`metadata.hfxID`).
- Several entries share one data DOI. The scientific paper's DOI is in the HFX file
  (`producer.publication.doi`) and is not repeated here.
- `trimmed` says whether the frequency distribution was trimmed. `null` means unknown.
- Fields may be added in later versions of the format. Readers must ignore fields they do not know.

## `catalog.json`

`phycus` joins the HFX files in `submission/` with these sidecars and writes `catalog.json`
(format `phycus-catalog-v1`) next to `index.html`, plus copies of the HFX files in `hfx/`.
The build never downloads frequency data. All links are relative, so the site works under a Pages path prefix.

- `datasets[]` keeps three identifiers apart: `identifiers.hfx_id`, `identifiers.data_doi` (sidecar),
  `identifiers.publication_doi` (`producer.publication.doi`).
- `datasets[].license` holds `data` (from `metadata.license`), and `metadata` (`metadataLicense`),
  `access_rights` (`accessRights`), `attribution`, `derived_from` (`derivedFrom`) from HFX schema 0.2.0
  files. The pinned hfx-tools validates schemas 0.1.0 and 0.1.1 only, so these four are `null` (not
  stated) until it supports 0.2.0. Absent never means open or public.
- The data license is shown as recorded with its NC/ND/SA flags. A mismatch between the HFX license and
  the sidecar license, or a sidecar entry with no HFX file, is reported in `warnings`.
- `collections[]` gives one entry per sidecar. `detailed_cohort_total` sums detailed populations only,
  because broad groups overlap them. Submissions without a sidecar entry go to the `other` collection.
- `datasets[].license.data` also carries `category`, `summary`, `spdx_url` (added for #13; additive, the
  format stays `phycus-catalog-v1` because readers must ignore unknown fields). `category` is derived from the
  identifier only: `open` (listed license without NC/ND: CC0-1.0, CC-BY-4.0, CC-BY-SA-4.0), `restricted`
  (listed license with NonCommercial and/or NoDerivatives), `other` (identifier or statement that is not a listed
  SPDX id; not interpreted, raw id kept), `unknown` (no license declared). `statistics.datasets_by_license_category`
  counts them. `summary` is a one-line plain-language reading of the identifier, not legal advice.
- No catalog-wide license is declared: the SIP licensing policy is a proposal, and contributor terms apply.
- The citation uses the data DOI and the attribution (HFX `attribution`, else the producer organisation).
  It does not list the Zenodo creators; use the record's own citation for those.
