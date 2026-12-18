"""
Static Site Generator - Generate searchable HTML table from HFX metadata.
"""

import json
import shutil
import sys
from datetime import datetime
from pathlib import Path

import markdown
from jinja2 import Environment, FileSystemLoader, select_autoescape

from phycus.catalog import build_catalog, load_sidecars
from phycus.metadata_parser import HFXMetadataParser


def filesize(n: int | None) -> str:
    """Human-readable size; ``unknown`` when the sidecar has none."""
    if n is None:
        return "unknown"
    size = float(n)
    for unit in ("B", "KB", "MB", "GB"):
        if size < 1000 or unit == "GB":
            return f"{size:.0f} {unit}" if unit == "B" else f"{size:.1f} {unit}"
        size /= 1000
    return f"{n} B"


class StaticSiteGenerator:
    """Generate static HTML site from HFX metadata."""

    def __init__(
        self,
        submission_dir: Path | str = "submission",
        output_dir: Path | str = "_site",
        catalog_dir: Path | str = "catalog",
    ):
        """Initialize site generator.

        Args:
            submission_dir: Directory containing HFX metadata files
            output_dir: Directory where HTML will be generated
            catalog_dir: Directory holding ``sidecars/`` (archive information per release)
        """
        self.catalog_dir = Path(catalog_dir)
        self.submission_dir = Path(submission_dir)
        self.output_dir = Path(output_dir)
        self.parser = HFXMetadataParser(submission_dir)
        self.urls = json.loads((Path(__file__).parent / "site_urls.json").read_text(encoding="utf-8"))

        # Set up Jinja2 environment
        template_dir = Path(__file__).parent / "templates"
        self.env = Environment(
            loader=FileSystemLoader(template_dir),
            autoescape=select_autoescape(["html", "xml"]),
        )
        self.env.filters["filesize"] = filesize

    def generate(self) -> None:
        """Generate static HTML site from all metadata files."""
        # Parse all metadata
        metadata_list = self.parser.parse_all()
        for item in self.parser.invalid:
            print(f"INVALID {item}", file=sys.stderr)
        for message in self.parser.duplicates:
            print(f"DUPLICATE {message}", file=sys.stderr)

        catalog = build_catalog(metadata_list, load_sidecars(self.catalog_dir))
        for message in catalog["warnings"]:
            print(f"WARNING {message}", file=sys.stderr)

        template = self.env.get_template("index.html")
        html_content = template.render(
            catalog=catalog,
            urls=self.urls,
            prefix="",
            page="catalog",
            now=datetime.now().strftime("%Y-%m-%d %H:%M"),
        )

        # Create output directory if needed
        self.output_dir.mkdir(parents=True, exist_ok=True)

        # Everything is linked relatively, so the site works under a Pages path prefix.
        (self.output_dir / "index.html").write_text(html_content, encoding="utf-8")
        (self.output_dir / "catalog.json").write_text(
            json.dumps(catalog, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
        )
        paper_dir = Path(__file__).parent / "static" / "white-paper"
        paper_html = markdown.markdown(
            (paper_dir / "white_paper.md").read_text(encoding="utf-8"), extensions=["tables"]
        )
        for page in ("documentation", "white-paper"):
            destination = self.output_dir / page
            destination.mkdir(exist_ok=True)
            content = self.env.get_template("information.html").render(
                urls=self.urls, prefix="../", page=page, paper_html=paper_html
            )
            (destination / "index.html").write_text(content, encoding="utf-8")
        shutil.copyfile(paper_dir / "hfx-ecosystem-architecture.png", self.output_dir / "white-paper" / "architecture.png")
        shutil.copyfile(paper_dir / "white_paper.md", self.output_dir / "white-paper" / "white_paper.md")
        # The shared SIP stylesheet ships next to index.html (linked relatively).
        shutil.copyfile(Path(__file__).parent / "static" / "sip.css", self.output_dir / "sip.css")
        hfx_dir = self.output_dir / "hfx"
        hfx_dir.mkdir(exist_ok=True)
        for dataset in catalog["datasets"]:
            shutil.copyfile(self.submission_dir / dataset["hfx_file"], hfx_dir / dataset["hfx_file"])

        print(f"Generated {self.output_dir / 'index.html'} and catalog.json ({len(catalog['datasets'])} datasets)")
