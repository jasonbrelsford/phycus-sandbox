# NMDP untrimmed US HLA frequencies, release 1.0.0

How the HFX files in `submission/` and the sidecar in `catalog/sidecars/` for this release were made.

- Data: https://doi.org/10.5281/zenodo.25205224 (Zenodo record 25205224, community `sip`).
- `release-manifest.json`: written by `hfx-zenodo manifest` from the published record.
- `build.json` and `populations.csv`: the inputs to `hfx-build-release`.
- QC results for the published files came from `hfx-prepare-release` (`qc.json`, not stored here).
- `DECISIONS.md`: the decisions behind this release and the publication model.
- `zenodo-state/`: the non-secret `hfx-zenodo` state, for resuming without creating a duplicate deposit.

To rebuild and check (needs `hfx-tools` and the release QC output):

```bash
hfx-build-release build.json --manifest release-manifest.json --qc qc.json -o out/
hfx-verify-release submission/ --sidecar catalog/sidecars/nmdp-us-hla-untrimmed-v1.0.0.json
```

The second command downloads every data file from Zenodo and checks it against the checksum stored
in its HFX file.
