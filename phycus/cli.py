"""
CLI for phycus - generate static HFX index site.
"""

import argparse
from pathlib import Path

from phycus.site_generator import StaticSiteGenerator


def main():
    """Main CLI entry point."""
    parser = argparse.ArgumentParser(
        description="Generate searchable static HFX index site",
    )
    parser.add_argument(
        "--submission-dir",
        type=Path,
        default="submission",
        help="Directory containing HFX metadata files (default: submission)",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default="_site",
        help="Output directory for generated HTML (default: _site)",
    )

    parser.add_argument(
        "--catalog-dir",
        type=Path,
        default="catalog",
        help="Directory with sidecars/ (archive information per release) (default: catalog)",
    )

    args = parser.parse_args()

    generator = StaticSiteGenerator(
        submission_dir=args.submission_dir,
        output_dir=args.output_dir,
        catalog_dir=args.catalog_dir,
    )
    generator.generate()


if __name__ == "__main__":
    main()
