import json
from pathlib import Path

import pytest
from test_metadata_parser import doc, write_hfx

from phycus.catalog import SidecarError, build_catalog, citation, license_view, load_sidecars
from phycus.metadata_parser import HFXMetadataParser
from phycus.site_generator import StaticSiteGenerator

REPO = Path(__file__).resolve().parent.parent
LIC = {"name": "CC BY-NC-ND", "identifier": "CC-BY-NC-ND-4.0"}


def entry(**kw):
    e = {
        "population": "T1",
        "population_name": "Test one",
        "population_level": "detailed",
        "broad_group": "TB",
        "download_url": "https://example.org/test.csv",
        "bytes": 10,
        "sha256": "ab",
        "md5": "cd",
        "haplotypes": 5,
    }
    return e | kw


def sidecar(entries, lic="cc-by-nc-nd-4.0"):
    release = {
        "id": "r1",
        "title": "Release one",
        "version": "1.0.0",
        "publication_date": "2026-12-14",
        "license": lic,
        "producer": "t",
        "trimmed": False,
        "zenodo": {
            "doi": "10.5281/zenodo.2",
            "concept_doi": "10.5281/zenodo.1",
            "community": "sip",
            "record_url": "https://zenodo.org/records/2",
        },
    }
    return {"format": "phycus-catalog-sidecar-v1", "release": release, "entries": entries, "_file": "s.json"}


def parse(tmp_path, *docs):
    for i, d in enumerate(docs):
        write_hfx(tmp_path / f"f{i}.hfx", d)
    return HFXMetadataParser(tmp_path).parse_all()


def test_identifiers_license_and_overlap(tmp_path):
    pub = {
        "name": "A",
        "organisation": "Org",
        "email": "a@example.org",
        "publication": {"doi": "10.1/paper", "year": "2026"},
    }
    metas = parse(
        tmp_path,
        doc(hfxID="urn:hfx:t:1", license=LIC, producer=pub),
        doc(hfxID="urn:hfx:t:2", license=LIC, producer=pub),
        doc(),  # no hfxID, no license: lands in "other"
    )
    sc = sidecar({"urn:hfx:t:1": entry(), "urn:hfx:t:2": entry(population="TB", population_level="broad")})
    cat = build_catalog(metas, [sc])
    assert cat["warnings"] == []
    d = next(x for x in cat["datasets"] if x["hfx_id"] == "urn:hfx:t:1")
    assert d["identifiers"] == {
        "hfx_id": "urn:hfx:t:1",
        "data_doi": "10.5281/zenodo.2",
        "concept_doi": "10.5281/zenodo.1",
        "publication_doi": "10.1/paper",
    }
    assert d["license"]["data"]["identifier"] == "CC-BY-NC-ND-4.0"
    assert d["license"]["data"]["non_commercial"] and d["license"]["data"]["no_derivatives"]
    assert d["license"]["metadata"] is None and d["license"]["access_rights"] is None  # unknown stays unknown
    assert "https://doi.org/10.5281/zenodo.2" in d["citation"]
    coll = cat["collections"][0]
    assert coll["datasets"] == 2 and coll["detailed_cohort_total"] == 100  # broad group not added
    other = next(x for x in cat["datasets"] if x["collection"] == "other")
    assert other["license"]["data"]["status"] == "none" and other["identifiers"]["data_doi"] is None
    assert other["citation"] is None


def test_license_mismatch_and_orphan_entry_warn(tmp_path):
    metas = parse(tmp_path, doc(hfxID="urn:hfx:t:1", license={"name": "x", "identifier": "CC-BY-4.0"}))
    sc = sidecar({"urn:hfx:t:1": entry(), "urn:hfx:t:9": entry()})
    warnings = build_catalog(metas, [sc])["warnings"]
    assert any("license differs" in w for w in warnings)
    assert any("urn:hfx:t:9" in w for w in warnings)


def test_schema_020_fields_pass_through():
    meta = HFXMetadataParser()._parse_metadata_dict(doc(hfxID="urn:hfx:t:1"), "a.hfx")
    meta.metadata_license, meta.access_rights, meta.attribution = "CC0-1.0", "public", "Credit X"
    meta.derived_from = ["10.1/src"]
    d = build_catalog([meta], [])["datasets"][0]["license"]
    assert (d["metadata"], d["access_rights"], d["attribution"], d["derived_from"]) == (
        "CC0-1.0",
        "public",
        "Credit X",
        ["10.1/src"],
    )


def test_license_view_custom_and_none():
    assert license_view(None)["status"] == "none"
    assert license_view("Acme-1")["status"] == "custom" and license_view("Acme-1")["url"] is None
    assert license_view("cc-by-4.0")["identifier"] == "CC-BY-4.0"


def test_citation_needs_doi():
    assert citation({"population": "X"}, {"title": "T", "zenodo": {}}, "Org") is None


def test_load_sidecars_rejects_wrong_format(tmp_path):
    (tmp_path / "sidecars").mkdir()
    (tmp_path / "sidecars" / "x.json").write_text(json.dumps({"format": "other"}))
    with pytest.raises(SidecarError):
        load_sidecars(tmp_path)


def test_site_has_relative_links_and_catalog_json(tmp_path):
    sub = tmp_path / "sub"
    sub.mkdir()
    write_hfx(sub / "a.hfx", doc(hfxID="urn:hfx:t:1", license=LIC))
    cdir = tmp_path / "cat" / "sidecars"
    cdir.mkdir(parents=True)
    (cdir / "s.json").write_text(json.dumps(sidecar({"urn:hfx:t:1": entry()})))
    out = tmp_path / "out"
    StaticSiteGenerator(sub, out, tmp_path / "cat").generate()
    html = (out / "index.html").read_text()
    assert 'href="hfx/a.hfx"' in html and 'href="catalog.json"' in html
    assert "https://zenodo.org/communities/sip" in html and "CC-BY-NC-ND-4.0" in html
    assert 'href="/' not in html  # nothing root-relative: works under a Pages prefix
    assert (out / "hfx" / "a.hfx").exists()
    assert json.loads((out / "catalog.json").read_text())["format"] == "phycus-catalog-v1"


@pytest.mark.skipif(not (REPO / "catalog" / "sidecars").exists(), reason="sidecars missing")
def test_real_release_matches_sidecar():
    cat = build_catalog(HFXMetadataParser(REPO / "submission").parse_all(), load_sidecars(REPO / "catalog"))
    assert cat["warnings"] == []
    coll = cat["collections"][0]
    assert (coll["datasets"], coll["detailed_datasets"], coll["overlapping_datasets"]) == (26, 21, 5)
    assert coll["licenses"] == ["CC-BY-NC-ND-4.0"]


@pytest.mark.parametrize(
    ("ident", "category"),
    [
        ("CC0-1.0", "open"),
        ("cc-by-4.0", "open"),
        ("CC-BY-SA-4.0", "open"),
        ("CC-BY-NC-4.0", "restricted"),
        ("CC-BY-ND-4.0", "restricted"),
        ("cc-by-nc-nd-4.0", "restricted"),
        ("MIT", "other"),
        ("CC-BY-4.0-ish", "other"),
        (None, "unknown"),
    ],
)
def test_license_category(ident, category):
    v = license_view(ident)
    assert v["category"] == category
    assert v["summary"]
    if category == "other":
        assert v["identifier"] == ident  # raw id preserved, never guessed
        assert v["url"] is None and v["spdx_url"] is None


def test_license_summary_and_links():
    v = license_view("CC-BY-NC-ND-4.0")
    assert v["summary"] == "Non-commercial use with attribution. Do not share modified versions."
    assert v["url"].startswith("https://creativecommons.org/")
    assert v["spdx_url"] == "https://spdx.org/licenses/CC-BY-NC-ND-4.0.html"


def test_catalog_json_category_and_rendered_filter(tmp_path):
    sub = tmp_path / "sub"
    sub.mkdir()
    write_hfx(sub / "a.hfx", doc(hfxID="urn:hfx:t:1", license=LIC))
    cdir = tmp_path / "cat" / "sidecars"
    cdir.mkdir(parents=True)
    (cdir / "s.json").write_text(json.dumps(sidecar({"urn:hfx:t:1": entry()})))
    out = tmp_path / "out"
    StaticSiteGenerator(sub, out, tmp_path / "cat").generate()
    cat = json.loads((out / "catalog.json").read_text())
    lic = cat["datasets"][0]["license"]["data"]
    for key in (
        "identifier",
        "status",
        "name",
        "description",
        "url",
        "non_commercial",
        "no_derivatives",
        "share_alike",
        "restrictions",
    ):
        assert key in lic  # existing fields kept
    assert lic["category"] == "restricted"
    assert cat["format"] == "phycus-catalog-v1"  # additive change: no version bump
    assert cat["statistics"]["datasets_by_license_category"] == {"open": 0, "restricted": 1, "other": 0, "unknown": 0}
    html = (out / "index.html").read_text()
    assert 'id="fCategory"' in html and 'data-category="restricted"' in html
    assert "Non-commercial use with attribution. Do not share modified versions." in html
    assert "https://spdx.org/licenses/CC-BY-NC-ND-4.0.html" in html
    assert "this catalog gives no legal advice" in html
