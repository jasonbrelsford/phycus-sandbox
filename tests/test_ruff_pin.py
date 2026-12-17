"""Ruff is pinned to one exact version everywhere, so local runs, pre-commit and CI agree."""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def pins() -> dict[str, str]:
    found = {}
    pyproject = (ROOT / "pyproject.toml").read_text()
    found["pyproject.toml"] = re.search(r'"ruff==([0-9][^"]*)"', pyproject).group(1)
    precommit = (ROOT / ".pre-commit-config.yaml").read_text()
    found[".pre-commit-config.yaml"] = re.search(
        r"ruff-pre-commit\s*(?:#[^\n]*\n\s*)*rev:\s*v([0-9][^\s]*)", precommit
    ).group(1)
    makefile = (ROOT / "Makefile").read_text()
    found["Makefile"] = re.search(r'ruff==([0-9][^"\s]*)', makefile).group(1)
    pages = (ROOT / ".github/workflows/pages.yml").read_text()
    found[".github/workflows/pages.yml"] = re.search(r'ruff==([0-9][^"\s]*)', pages).group(1)
    return found


def test_ruff_is_pinned_to_the_same_exact_version_everywhere():
    found = pins()
    assert len(set(found.values())) == 1, found
    assert re.fullmatch(r"\d+\.\d+\.\d+", next(iter(found.values())))


def test_no_workflow_or_make_target_uses_an_unpinned_ruff():
    for path in [ROOT / "Makefile", *(ROOT / ".github/workflows").glob("*.yml")]:
        for line in path.read_text().splitlines():
            if "ruff" in line and ("uv tool run" in line or "uvx" in line):
                assert "ruff==" in line, f"{path.name}: {line.strip()}"
