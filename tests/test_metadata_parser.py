import copy
import json
from pathlib import Path
from zipfile import ZipFile

import pytest

from phycus.metadata_parser import HFXMetadataParser
from phycus.site_generator import StaticSiteGenerator

REPO = Path(__file__).resolve().parent.parent
NMDP_DIR = REPO / "submission"

DOC = {
    "version": "0.1.1",
    "metadata": {
        "outputResolution": [{"locus": "A", "resolution": "g"}],
        "hfeMethod": {"method": "EM", "parameters": [{"parameter": "iterations", "value": "100"}]},
        "cohortDescription": {
            "species": "Homo sapiens",
            "population": [{"name": "TEST", "geoLocation": {"ISO3166": "US"}}],
            "cohortSize": 100,
        },
        "nomenclatureUsed": {"database": "IPD-IMGT/HLA", "version": "3.57.0"},
        "frequencyLocation": "https://example.org/test.csv",
    },
}


def doc(**meta):
    d = copy.deepcopy(DOC)
    d["metadata"].update(meta)
    return d


def write_hfx(path: Path, document: dict, manifest: dict | None = None) -> Path:
    with ZipFile(path, "w") as z:
        z.writestr("metadata.json", json.dumps(document))
        if manifest is not None:
            z.writestr("MANIFEST.json", json.dumps(manifest))
    return path


def test_subdivision_objects_are_joined(tmp_path):
    geo = {"ISO3166": "US", "subdivision": [{"name": "Minnesota"}, {"name": "Iowa"}]}
    d = doc(
        cohortDescription={**DOC["metadata"]["cohortDescription"], "population": [{"name": "P", "geoLocation": geo}]}
    )
    write_hfx(tmp_path / "a.hfx", d)
    [m] = HFXMetadataParser(tmp_path).parse_all()
    assert m.populations[0].subdivision == "Minnesota, Iowa"


def test_missing_optional_fields_stay_unknown(tmp_path):
    write_hfx(tmp_path / "a.hfx", doc())
    [m] = HFXMetadataParser(tmp_path).parse_all()
    assert m.populations[0].population_size is None
    assert m.data_source is None
    assert m.cohort_size == 100
    assert m.to_dict()["populations"][0]["population_size"] is None


def test_invalid_documents_are_reported_with_paths(tmp_path):
    bad = doc()
    del bad["metadata"]["cohortDescription"]["cohortSize"]
    write_hfx(tmp_path / "bad.hfx", bad)
    write_hfx(tmp_path / "nover.hfx", {"metadata": DOC["metadata"]})
    # A file named invalid-* is no longer skipped by name.
    (tmp_path / "invalid-x.hfx-metadata.json").write_text(json.dumps(DOC))
    (tmp_path / "broken.hfx").write_bytes(b"not a zip")
    parser = HFXMetadataParser(tmp_path)
    result = parser.parse_all()
    assert [m.filename for m in result] == ["invalid-x.hfx-metadata.json"]
    by_name = {i.path: i.issues for i in parser.invalid}
    assert set(by_name) == {"bad.hfx", "nover.hfx", "broken.hfx"}
    assert any("cohortDescription" in i for i in by_name["bad.hfx"])
    assert any("version" in i for i in by_name["nover.hfx"])


def test_dedupe_on_hfx_id(tmp_path):
    write_hfx(tmp_path / "b.hfx", doc(hfxID="urn:hfx:t:1"))
    write_hfx(tmp_path / "a.hfx", doc(hfxID="urn:hfx:t:1"))
    write_hfx(tmp_path / "c.hfx", doc(hfxID="urn:hfx:t:2"))
    write_hfx(tmp_path / "d.hfx", doc())
    write_hfx(tmp_path / "e.hfx", doc())  # no hfxID: never a duplicate
    parser = HFXMetadataParser(tmp_path)
    names = [m.filename for m in parser.parse_all()]
    assert names == ["a.hfx", "c.hfx", "d.hfx", "e.hfx"]
    assert len(parser.duplicates) == 1
    assert "b.hfx" in parser.duplicates[0]


def test_remote_archive_without_data_file(tmp_path):
    manifest = {"format": "hfx-bundle-manifest-v1", "files": [{"path": "x.gz", "url": "https://e/x", "remote": True}]}
    write_hfx(tmp_path / "r.hfx", doc(), manifest)
    [m] = HFXMetadataParser(tmp_path).parse_all()
    assert m.remote is True
    assert m.frequency_location == "https://example.org/test.csv"


def test_bundled_archive_is_not_remote(tmp_path):
    manifest = {"format": "hfx-bundle-manifest-v1", "files": [{"path": "x.csv", "bytes": 1}]}
    write_hfx(tmp_path / "b.hfx", doc(), manifest)
    [m] = HFXMetadataParser(tmp_path).parse_all()
    assert m.remote is False


@pytest.mark.skipif(not NMDP_DIR.exists(), reason="submission/ fixtures missing")
def test_real_nmdp_submissions():
    parser = HFXMetadataParser(NMDP_DIR)
    result = parser.parse_all()
    nmdp = [m for m in result if m.filename.startswith("nmdp.")]
    assert len(nmdp) == 26
    assert parser.invalid == [] and parser.duplicates == []
    assert len({m.hfx_id for m in nmdp}) == 26
    assert all(m.remote and m.frequency_location.startswith("https://zenodo.org/") for m in nmdp)
    assert all(m.populations[0].population_size and m.cohort_size for m in nmdp)


def test_site_generation_with_unknowns(tmp_path, capsys):
    sub = tmp_path / "sub"
    sub.mkdir()
    write_hfx(sub / "a.hfx", doc(hfxID="urn:hfx:t:1"))
    write_hfx(sub / "bad.hfx", {"version": "0.1.1", "metadata": {}})
    out = tmp_path / "out"
    StaticSiteGenerator(sub, out).generate()
    html = (out / "index.html").read_text()
    assert "unknown" in html
    assert "INVALID bad.hfx" in capsys.readouterr().err
