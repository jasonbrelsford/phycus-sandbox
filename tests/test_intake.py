import json
import shutil
import subprocess
from pathlib import Path
from zipfile import ZipFile

import pytest
from test_metadata_parser import doc, write_hfx

from phycus import intake

REPO = Path(__file__).resolve().parent.parent
LIC = {"name": "CC BY 4.0", "identifier": "CC-BY-4.0"}
URL = "https://zenodo.org/api/records/1/files/T.freqs.gz/content"
MANIFEST_REMOTE = {
    "format": "hfx-bundle-manifest-v1",
    "files": [{"path": "metadata.json"}, {"path": "T.freqs.gz", "url": URL, "remote": True}],
}


def hid(name):
    return f"urn:hfx:test:r1:{name}"


def add_hfx(repo: Path, name: str, hfx_id: str | None = None, manifest="remote", **meta):
    fields = {"frequencyLocation": URL, "license": LIC, "hfxID": hid(name)}
    fields.update(meta)
    if hfx_id is not None:
        fields["hfxID"] = hfx_id
    fields = {k: v for k, v in fields.items() if v is not None}
    (repo / "submission").mkdir(exist_ok=True)
    return write_hfx(
        repo / "submission" / f"{name}.hfx", doc(**fields), MANIFEST_REMOTE if manifest == "remote" else manifest
    )


def add_sidecar(repo: Path, entries: dict, name="test-r1.json"):
    (repo / "catalog" / "sidecars").mkdir(parents=True, exist_ok=True)
    data = {"format": "phycus-catalog-sidecar-v1", "release": {"id": "r1", "producer": "test"}, "entries": entries}
    path = repo / "catalog" / "sidecars" / name
    path.write_text(json.dumps(data))
    return path


def check(repo: Path, *paths: str, **kw):
    return intake.run_checks(intake.path_changes(list(paths), repo), repo, **kw)


def messages(report):
    return "\n".join(report.errors)


def test_good_submission_passes(tmp_path):
    add_hfx(tmp_path, "a")
    add_sidecar(tmp_path, {hid("a"): {"hfx_file": "a.hfx", "download_url": URL, "sha256": "ab" * 32}})
    (tmp_path / "releases" / "test-r1").mkdir(parents=True)
    (tmp_path / "releases" / "test-r1" / "README.md").write_text("notes")
    report = check(tmp_path, "submission/a.hfx", "catalog/sidecars/test-r1.json", "releases/test-r1/README.md")
    assert report.errors == []
    assert report.warnings == []


def test_hfx_without_manifest_passes(tmp_path):
    add_hfx(tmp_path, "a", manifest=None)
    assert check(tmp_path, "submission/a.hfx").errors == []


def test_disallowed_paths_fail(tmp_path):
    for rel in (
        "phycus/evil.py",
        ".github/workflows/x.yml",
        "submission/sub/a.hfx",
        "submission/notes.txt",
        "catalog/README.md",
    ):
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / rel).write_text("x")
        report = check(tmp_path, rel)
        assert len(report.errors) == 1, rel
        assert rel in report.errors[0]
    assert "not allowed" in messages(check(tmp_path, "phycus/evil.py"))
    assert "plain relative path" in messages(check(tmp_path, "submission/../phycus/evil.py"))


def test_data_archive_under_releases_fails(tmp_path):
    f = tmp_path / "releases" / "r1" / "AAFA.freqs.gz"
    f.parent.mkdir(parents=True)
    f.write_bytes(b"x")
    assert "no bundled data" in messages(check(tmp_path, "releases/r1/AAFA.freqs.gz"))


def test_oversized_file_fails(tmp_path):
    f = tmp_path / "releases" / "r1" / "big.csv"
    f.parent.mkdir(parents=True)
    f.write_bytes(b"0" * (intake.MAX_FILE_BYTES + 1))
    assert "the limit is" in messages(check(tmp_path, "releases/r1/big.csv"))


def test_symlink_fails(tmp_path):
    target = tmp_path / "t.txt"
    target.write_text("x")
    link = tmp_path / "releases" / "r1" / "link.txt"
    link.parent.mkdir(parents=True)
    link.symlink_to(target)
    assert "symbolic links" in messages(check(tmp_path, "releases/r1/link.txt"))


def test_bundled_data_hfx_fails(tmp_path):
    path = add_hfx(tmp_path, "a")
    with ZipFile(path, "a") as z:
        z.writestr("T.csv", "Haplo,Freq\nA*01:01~B*07:02,0.5\n")
    report = check(tmp_path, "submission/a.hfx")
    assert "bundles data or extra files ['T.csv']" in messages(report)


def test_manifest_with_bundled_entry_fails(tmp_path):
    manifest = {"files": [{"path": "metadata.json"}, {"path": "T.csv", "bytes": 5}]}
    add_hfx(tmp_path, "a", manifest=manifest)
    assert "lists 'T.csv' as bundled data" in messages(check(tmp_path, "submission/a.hfx"))


@pytest.mark.parametrize("bad", ["http://zenodo.org/f", "file://T.csv", "ftp://x/y", "https://user:pw@zenodo.org/f"])
def test_non_https_location_fails(tmp_path, bad):
    add_hfx(tmp_path, "a", frequencyLocation=bad, manifest=None)
    assert "must be an https:// URL" in messages(check(tmp_path, "submission/a.hfx"))


def test_missing_location_fails(tmp_path):
    add_hfx(tmp_path, "a")
    d = doc(license=LIC, hfxID=hid("a"))
    del d["metadata"]["frequencyLocation"]
    write_hfx(tmp_path / "submission" / "a.hfx", d)
    assert "'frequencyLocation' is a required property" in messages(check(tmp_path, "submission/a.hfx"))


def test_non_zenodo_host_is_a_warning(tmp_path):
    add_hfx(tmp_path, "a", frequencyLocation="https://example.org/T.csv", manifest=None)
    report = check(tmp_path, "submission/a.hfx")
    assert report.errors == []
    assert "not on zenodo.org" in "\n".join(report.warnings)


def test_missing_hfxid_and_license_fail(tmp_path):
    add_hfx(tmp_path, "a", hfx_id=None, license=None)
    path = tmp_path / "submission" / "a.hfx"
    write_hfx(path, doc(frequencyLocation=URL), MANIFEST_REMOTE)
    text = messages(check(tmp_path, "submission/a.hfx"))
    assert "hfxID is missing" in text
    assert "metadata.license is missing" in text


def test_schema_invalid_hfx_fails(tmp_path):
    path = add_hfx(tmp_path, "a")
    bad = doc(frequencyLocation=URL, license=LIC, hfxID=hid("a"))
    del bad["metadata"]["cohortDescription"]
    write_hfx(path, bad, MANIFEST_REMOTE)
    assert "does not parse as HFX" in messages(check(tmp_path, "submission/a.hfx"))


def test_not_a_zip_fails(tmp_path):
    (tmp_path / "submission").mkdir()
    (tmp_path / "submission" / "a.hfx").write_text("not a zip")
    assert "not a readable HFX" in messages(check(tmp_path, "submission/a.hfx"))


def test_duplicate_hfxid_fails(tmp_path):
    add_hfx(tmp_path, "a")
    add_hfx(tmp_path, "b", hfx_id=hid("a"))
    report = check(tmp_path, "submission/b.hfx")
    assert any("duplicate hfxID" in e and "submission/a.hfx" in e and "submission/b.hfx" in e for e in report.errors)


def test_dangling_sidecar_reference_fails(tmp_path):
    add_hfx(tmp_path, "a")
    add_sidecar(tmp_path, {hid("a"): {}, hid("missing"): {}})
    report = check(tmp_path, "catalog/sidecars/test-r1.json")
    assert len(report.errors) == 1
    assert hid("missing") in report.errors[0]
    assert "dangling" in report.errors[0]


def test_sidecar_hfx_file_must_match_key(tmp_path):
    add_hfx(tmp_path, "a")
    add_hfx(tmp_path, "b")
    add_sidecar(tmp_path, {hid("a"): {"hfx_file": "b.hfx"}, hid("b"): {"hfx_file": "nope.hfx"}})
    text = messages(check(tmp_path, "catalog/sidecars/test-r1.json"))
    assert "has hfxID" in text
    assert "does not exist in submission/" in text


def test_sidecar_bad_format_url_and_sha_fail(tmp_path):
    add_hfx(tmp_path, "a")
    add_sidecar(tmp_path, {hid("a"): {"download_url": "http://x/y", "sha256": "zz"}})
    text = messages(check(tmp_path, "catalog/sidecars/test-r1.json"))
    assert "download_url must be an https://" in text
    assert "sha256 must be 64" in text
    path = tmp_path / "catalog" / "sidecars" / "test-r1.json"
    path.write_text(json.dumps({"format": "other", "release": {}, "entries": {}}))
    assert "format must be" in messages(check(tmp_path, "catalog/sidecars/test-r1.json"))


def test_deleting_a_referenced_hfx_dangles_the_sidecar(tmp_path):
    add_hfx(tmp_path, "a")
    add_sidecar(tmp_path, {hid("a"): {}})
    (tmp_path / "submission" / "a.hfx").unlink()
    report = check(tmp_path, "submission/a.hfx")
    assert any("dangling" in e for e in report.errors)


def test_unclaimed_hfx_is_only_a_warning(tmp_path):
    add_hfx(tmp_path, "a")
    report = check(tmp_path, "submission/a.hfx")
    assert report.errors == []
    assert "no catalog sidecar" in "\n".join(report.warnings)


def test_individual_level_header_warns(tmp_path):
    add_hfx(tmp_path, "a", frequencyFileHeader={"Sample_ID": "sample", "Freq": "frequency"})
    assert "looks individual-level" in "\n".join(check(tmp_path, "submission/a.hfx").warnings)


def test_real_repo_passes_the_contract():
    report = intake.run_checks(intake.all_changes(REPO), REPO, exempt_legacy=True)
    assert report.errors == []
    assert not any("HEGL_AFA" in w for w in report.warnings)


def test_test_data_is_not_in_submission():
    # HEGL is test data and must never be published in the catalog.
    assert not list((REPO / "submission").glob("HEGL*"))


def test_bundled_legacy_archive_is_held_to_the_contract(tmp_path):
    (tmp_path / "submission").mkdir()
    shutil.copy(REPO / "tests/fixtures/legacy/HEGL_AFA.hfx", tmp_path / "submission/HEGL_AFA.hfx")
    report = intake.run_checks(intake.path_changes(["submission/HEGL_AFA.hfx"], tmp_path), tmp_path)
    assert "bundles data" in messages(report)
    assert "https://" in messages(report)


def git(repo, *args):
    subprocess.run(["git", *args], cwd=repo, check=True, capture_output=True)


def test_cli_with_base_ref(tmp_path, capsys):
    git(tmp_path, "init", "-q", "-b", "main")
    git(tmp_path, "config", "user.email", "t@example.org")
    git(tmp_path, "config", "user.name", "t")
    (tmp_path / "README.md").write_text("x")
    git(tmp_path, "add", ".")
    git(tmp_path, "commit", "-q", "-m", "base")
    add_hfx(tmp_path, "a")
    git(tmp_path, "add", ".")
    git(tmp_path, "commit", "-q", "-m", "good")
    assert intake.main(["--base", "HEAD~1", "--repo", str(tmp_path)]) == 0
    (tmp_path / "evil.py").write_text("x")
    git(tmp_path, "add", ".")
    git(tmp_path, "commit", "-q", "-m", "bad")
    assert intake.main(["--base", "HEAD~2", "--repo", str(tmp_path)]) == 1
    out = capsys.readouterr().out
    assert "ERROR   evil.py: path is not allowed" in out
    with pytest.raises(SystemExit):
        intake.main(["--base", "no-such-ref", "--repo", str(tmp_path)])
