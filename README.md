# Phycus - Public Haplotype Frequency Curation Service

Publish and index HFX (Haplotype Frequency Exchange) files with a searchable static table.
 
## Quick Start

1. Clone the repository
    ```bash
    git clone https://github.com/societyforimmunepolymorphism/phycus.git
    cd phycus
    ```

2. Set up virtual environment and install
    ```bash
    make venv
    source .venv/bin/activate
    make install
    ```

3. Generate the static site
    ```bash
    uv run phycus --submission-dir submission --output-dir _site
    # or
    make run
    ```

4. View the generated site
    ```bash
    open _site/index.html
    ```

## Usage

### Add HFX Files

Place HFX files in the `submission/` directory:
- `.hfx` - HFX wheel/archive files (ZIP with metadata.json inside)
- `.hfx-metadata.json` - Raw HFX metadata JSON files

### Generate Site

```bash
# Default directories
uv run phycus

# Custom directories
uv run phycus --submission-dir my-submissions --output-dir public
```

### Features

- **Search** - Full-text search across all fields
- **Filters** - Filter by species, data source
- **Sort** - Click column headers to sort
- **Responsive** - Works on mobile and desktop

## GitHub Integration

Two workflows in `.github/workflows/`:

- `pages.yml` runs on pull requests, on pushes to `main` and by hand. It runs `ruff check` and
  `pytest` first, then builds the site. Pull requests upload the site as an artifact for preview
  and never deploy. Pushes to `main` deploy to GitHub Pages, only if tests, lint and build passed.
- `verify-remote.yml` runs weekly and by hand, never on pull requests. It runs `hfx-verify-release`
  for each release sidecar in `catalog/sidecars/` and checks that the data files on Zenodo are
  reachable and match their archived checksums. It is separate from the build, so a Zenodo outage
  cannot block a deployment.

The site is built from `submission/` and is not committed. The CLI writes to `docs/` by default;
that directory is git-ignored, so use `--output-dir _site` or any other path you prefer.

## GitHub Pages

The production site is https://societyforimmunepolymorphism.github.io/phycus/. In
**Settings > Pages**, the build and deployment source is **GitHub Actions**. Pull request previews
are in the "Artifacts" section of the workflow run.

## Development

```bash
# Run linter
make lint

# Run pre-commit hooks
pre-commit run --all-files

# Clean build artifacts
make clean
```


## Make Commands

```bash
make help        # Show all targets
make venv        # Create virtual environment
make install     # Install dependencies
make run         # Generate site
make lint        # Check code style
make clean       # Remove artifacts
```

## License

PHYCUS software is licensed under the [Apache License 2.0](LICENSE). Datasets listed in the catalog keep the license stated in their own record.
