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
