# PHYCUS - Public Haplotype Frequency Curation Service

PHYCUS is a searchable catalog of published haplotype frequency datasets. The frequency data are
archived on Zenodo, each described by an [HFX](https://github.com/societyforimmunepolymorphism/hfx-tools)
(Haplotype Frequency Exchange) file. This repository holds the HFX files and the generator that turns them into a
static website. It is run by the Society for Immune Polymorphism (SIP), whose Zenodo community is
<https://zenodo.org/communities/sip>.

- Site: <https://societyforimmunepolymorphism.github.io/phycus/>
- Machine-readable catalog: <https://societyforimmunepolymorphism.github.io/phycus/catalog.json>

The site lets you search the datasets and filter them by collection, population level and licence.
It lists each dataset's licence, citation, downloads and quality-control summary.

## Quick start

Requires Python 3.13 or newer and [uv](https://docs.astral.sh/uv/).

```bash
git clone https://github.com/societyforimmunepolymorphism/phycus.git
cd phycus
uv sync --dev
uv run python -m phycus.cli --submission-dir submission --output-dir _site
```

This writes `_site/index.html` and `_site/catalog.json`. The build reads only the metadata in
`submission/` and `catalog/`. It does not download any frequency data.

To view the result, serve it locally and open <http://localhost:8000/>:

```bash
python -m http.server --directory _site 8000
```

The `phycus` command is installed as an entry point and takes the same options, so
`uv run phycus --submission-dir submission --output-dir _site` is equivalent.

Options (defaults in brackets): `--submission-dir` [`submission`], `--output-dir` [`_site`],
`--catalog-dir` [`catalog`]. `_site/` is ignored by git. `docs/` holds documentation only, never
generated output.

`make install` is not used in this guide because it also installs the pre-commit hooks.

## Adding a dataset

[Contribute a dataset with HFX Submit](https://submit.immunepolymorphismsociety.org/).

A dataset is added by publishing its frequency data on Zenodo, describing it with an HFX file, and
adding that file to `submission/`. The tools and instructions for creating and publishing HFX files
are in hfx-tools: <https://github.com/societyforimmunepolymorphism/hfx-tools/tree/main/docs>.
Please read them first. For where the archive information for a release goes, see
[`catalog/README.md`](catalog/README.md). For a worked example, see
[`releases/nmdp-us-hla-untrimmed-v1.0.0/README.md`](releases/nmdp-us-hla-untrimmed-v1.0.0/README.md).

If you are unsure how to contribute a dataset, open an issue.

## Repository layout

| Path | Contents |
|---|---|
| `submission/` | HFX files, one per frequency dataset. These are the catalog's input. |
| `catalog/sidecars/` | One JSON sidecar per release with archive details (Zenodo record, files, checksums, QC). Format in [`catalog/README.md`](catalog/README.md). |
| `releases/<id>/` | Record of how a release's HFX files and sidecar were made. |
| `docs/` | Documentation, for example the [intake contract](docs/intake-contract.md). |
| `phycus/` | The site generator (`cli.py`, `site_generator.py`) and the page template `templates/index.html`. |
| `tests/` | Test suite. |
| `.github/workflows/pages.yml` | Build and deployment workflow. |
| `.github/workflows/verify-remote.yml` | Weekly audit of the Zenodo data the catalog links to. |

Site URLs are configured in `phycus/site_urls.json`. Update them when service domains change;
internal links remain relative for GitHub Pages and custom domains.

## How deployment works

This repository, under the Society for Immune Polymorphism, is the production host of PHYCUS. The
site is published with GitHub Pages from the GitHub Actions workflow
[`.github/workflows/pages.yml`](.github/workflows/pages.yml). The repository's Pages source is
"GitHub Actions"; nothing is committed to a `docs/` folder or a Pages branch.

- **Pull requests to `main`**: the `build` job builds the site and uploads it as an artifact for
  preview. Nothing is deployed.
- **Pushes to `main` and manual runs**: the `build` job runs, then the `deploy` job publishes the
  uploaded artifact to GitHub Pages.
- The build pins `hfx-tools` (used for schema validation) to a specific commit and never
  downloads frequency data, so a Zenodo outage cannot block a build.
- `main` requires the `test` and `build` checks to pass before a pull request can merge.

## Remote data audit

[`.github/workflows/verify-remote.yml`](.github/workflows/verify-remote.yml) checks that the
frequency data the catalog links to is still on Zenodo and unchanged. It is separate from the site
build, never runs on pull requests, and holds no secrets.

| When | What |
|---|---|
| Every Monday 06:17 UTC | Checksums: size, SHA-256 and MD5 of every data file against the HFX files |
| After a push to `main` that changes `catalog/sidecars/` or `releases/` (a new release) | The same, plus `--deep`: every record is parsed and counted against the sidecar |
| On demand (Actions, "Verify remote data", tick *deep*) | Either of the above |

A failed **weekly** run opens one issue labelled `remote-audit`, or adds a comment to the one that
is already open. It never opens a second. When a later weekly run passes, it comments and closes
that issue. Only that last job has write access (`issues: write`).

## Development

```bash
uv run python -m pytest -q   # tests
uv run ruff check            # lint
uv run pre-commit install    # optional: run ruff on commit
```

`make test` and `make lint` run the same checks. Ruff is configured in `pyproject.toml`
(line length 120). Its version is pinned exactly, to the same value in `pyproject.toml`,
`.pre-commit-config.yaml`, the `Makefile` and `pages.yml`; `tests/test_ruff_pin.py` fails if they
differ. To upgrade, change all four together.

## Licence

PHYCUS software is licensed under the [Apache License 2.0](LICENSE). The datasets listed in the
catalog keep the licence stated in their own record.
