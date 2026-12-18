from pathlib import Path

from phycus.site_generator import StaticSiteGenerator


def test_generated_navigation_and_pages(tmp_path):
    generator = StaticSiteGenerator(
        submission_dir=Path("tests/fixtures/submission"),
        catalog_dir=tmp_path / "catalog",
        output_dir=tmp_path / "site",
    )
    generator.urls["submit"] = "https://example.org/contribute?from=phycus&test=1"
    generator.generate()
    root = tmp_path / "site"
    home = (root / "index.html").read_text()
    docs = (root / "documentation/index.html").read_text()
    paper = (root / "white-paper/index.html").read_text()
    for page in (home, docs, paper):
        assert 'aria-label="SIP ecosystem"' in page
        assert "https://example.org/contribute?from=phycus&amp;test=1" in page
    assert 'href="documentation/"' in home
    assert 'href="../sip.css"' in docs
    assert 'href="../white-paper/"' in docs
    assert 'aria-current="page">Documentation' in docs
    assert "<h1>The HFX Ecosystem</h1>" in paper
    assert "Discussion Draft" in paper
    assert "<h2>9. Conclusion</h2>" in paper
    assert "<table>" in paper
    assert 'src="architecture.png"' in paper
    assert (root / "white-paper/architecture.png").read_bytes() == Path("phycus/static/white-paper/hfx-ecosystem-architecture.png").read_bytes()
    assert (root / "white-paper/white_paper.md").read_text() == Path("phycus/static/white-paper/white_paper.md").read_text()
    assert (root / "sip.css").exists()
    assert (root / "catalog.json").exists()


def test_ecosystem_navigation_and_documentation_links(tmp_path):
    from html.parser import HTMLParser

    class Links(HTMLParser):
        def __init__(self):
            super().__init__()
            self.ecosystem = False
            self.links = []
            self.current = None

        def handle_starttag(self, tag, attrs):
            attrs = dict(attrs)
            if tag == "nav" and attrs.get("aria-label") == "SIP ecosystem":
                self.ecosystem = True
            if tag == "a" and self.ecosystem:
                self.current = [attrs, ""]

        def handle_data(self, data):
            if self.current is not None:
                self.current[1] += data

        def handle_endtag(self, tag):
            if tag == "a" and self.current is not None:
                self.links.append(self.current)
                self.current = None
            if tag == "nav":
                self.ecosystem = False

    generator = StaticSiteGenerator(
        submission_dir=Path("tests/fixtures/submission"), catalog_dir=tmp_path / "catalog", output_dir=tmp_path / "site"
    )
    generator.generate()
    expected = ["Explore Data", "Submit Data", "White Paper", "Governance", "Documentation", "GitHub", "SIP"]
    for filename, current in [
        ("index.html", "Explore Data"),
        ("white-paper/index.html", "White Paper"),
        ("documentation/index.html", "Documentation"),
    ]:
        parser = Links()
        parser.feed((tmp_path / "site" / filename).read_text())
        assert [label for _, label in parser.links] == expected
        assert [label for attrs, label in parser.links if attrs.get("aria-current") == "page"] == [current]
        assert parser.links[1][0]["href"] == "https://submit.immunepolymorphismsociety.org/"
    docs = (tmp_path / "site/documentation/index.html").read_text()
    for key in ("hfx", "hfx_tools", "source", "submit_repo", "governance_repo"):
        assert f'href="{generator.urls[key]}"' in docs
