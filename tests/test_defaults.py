"""The generator writes to _site by default; docs/ is for documentation only (issue #9)."""

import inspect
import subprocess
import sys
from pathlib import Path

from phycus.site_generator import StaticSiteGenerator

ROOT = Path(__file__).resolve().parent.parent


def test_generator_default_output_directory_is_site():
    default = inspect.signature(StaticSiteGenerator.__init__).parameters["output_dir"].default
    assert default == "_site"


def test_cli_default_output_directory_is_site(tmp_path):
    # Run the real CLI from a scratch directory so its default lands in tmp_path/_site.
    sub = tmp_path / "submission"
    sub.mkdir()
    (tmp_path / "catalog" / "sidecars").mkdir(parents=True)
    result = subprocess.run(  # noqa: S603 - fixed interpreter and module
        [sys.executable, "-m", "phycus.cli"],
        cwd=tmp_path,
        env={"PYTHONPATH": str(ROOT), "PATH": "/usr/bin:/bin"},
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stderr
    assert (tmp_path / "_site" / "index.html").exists()
    assert not (tmp_path / "docs").exists()


def test_docs_directory_is_not_git_ignored():
    ignored = (ROOT / ".gitignore").read_text().splitlines()
    assert "docs/" not in ignored and "docs" not in ignored
    assert "_site/" in ignored
