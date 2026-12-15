"""
Intake check for submission pull requests (bot or human). See ``docs/intake-contract.md``.

Validates the files a pull request changes against the intake contract:

* only allowed paths: ``submission/<name>.hfx``, ``catalog/sidecars/<name>.json``,
  ``releases/<release>/...``;
* every added or changed ``.hfx`` is a lightweight HFX archive (``metadata.json`` and optionally
  ``MANIFEST.json`` only, ``https://`` ``frequencyLocation``, no bundled data), parses with the
  existing parser, has an ``hfxID`` and a license;
* ``hfxID`` is unique across ``submission/``;
* sidecar entries point at ``hfxID`` values that exist in ``submission/``;
* no file is over its size limit; no symbolic links.

The check reads files from the working tree and never downloads frequency data. Standard library
plus the dependencies the project already has (the parser needs ``hfx-tools``).

Usage::

    python -m phycus.intake --base origin/main          # files changed between the base and HEAD
    python -m phycus.intake --paths submission/x.hfx    # an explicit list (missing file = deleted)
    python -m phycus.intake --all                       # the whole tree, legacy files exempt

Exit status: 0 no errors (warnings allowed), 1 contract violations, 2 usage or git failure.
"""

from __future__ import annotations

import argparse
import contextlib
import json
import re
import subprocess
import sys
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath
from urllib.parse import urlsplit
from zipfile import BadZipFile, ZipFile

from phycus.catalog import SIDECAR_FORMAT
from phycus.metadata_parser import HFXMetadataParser

# --- limits and rules (proposed values, see docs/intake-contract.md) -----------------------------
MAX_HFX_BYTES = 256 * 1024  # size of the .hfx archive itself
MAX_HFX_UNCOMPRESSED_BYTES = 1024 * 1024  # sum of the members, guards against zip bombs
MAX_FILE_BYTES = 1024 * 1024  # any other file
HFX_MEMBERS = {"metadata.json", "MANIFEST.json"}
# Archive extensions that signal bundled data under releases/.
DATA_SUFFIXES = {".gz", ".zip", ".tar", ".tgz", ".bz2", ".xz", ".7z", ".parquet", ".hfx"}

# Files that predate the contract and bundle data. Exempt only in ``--all`` mode (an unmodified
# file). A pull request that changes one of them is held to the full contract. Empty since the
# HEGL test archive moved to tests/fixtures/legacy/ (test data, not published).
LEGACY_BUNDLED: frozenset[str] = frozenset()

SUBMISSION_RE = re.compile(r"^submission/[A-Za-z0-9][A-Za-z0-9._-]*\.hfx$")
SIDECAR_RE = re.compile(r"^catalog/sidecars/[A-Za-z0-9][A-Za-z0-9._-]*\.json$")
RELEASE_RE = re.compile(r"^releases/[A-Za-z0-9][A-Za-z0-9._-]*/.+$")
SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
INDIVIDUAL_LEVEL_RE = re.compile(r"sample|subject|patient|individual|genotype|donor[_ -]?id|person", re.I)


@dataclass
class Change:
    """One changed path. ``deleted`` paths have no file to inspect."""

    path: str
    deleted: bool = False
    symlink: bool = False


@dataclass
class Report:
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    checked: list[str] = field(default_factory=list)

    def error(self, path: str, message: str) -> None:
        self.errors.append(f"{path}: {message}")

    def warn(self, path: str, message: str) -> None:
        self.warnings.append(f"{path}: {message}")


# --- changed files --------------------------------------------------------------------------------
def git_changes(base: str, repo: Path) -> list[Change]:
    """Files that differ between ``base`` and HEAD, with deletions and symbolic links marked."""
    try:
        out = subprocess.run(
            ["git", "diff", "--raw", "--no-abbrev", "--no-renames", "-z", base, "HEAD"],
            cwd=repo,
            check=True,
            capture_output=True,
            text=True,
        ).stdout
    except (OSError, subprocess.CalledProcessError) as e:
        detail = getattr(e, "stderr", "") or str(e)
        raise SystemExit(f"intake: cannot diff against {base!r}: {detail.strip()}") from e
    parts = out.split("\0")
    changes = []
    for meta, path in zip(parts[0::2], parts[1::2], strict=False):
        # ":<old mode> <new mode> <old sha> <new sha> <status>"
        fields = meta.lstrip(":").split()
        new_mode, status = fields[1], fields[4]
        changes.append(Change(path, deleted=status == "D", symlink=new_mode == "120000"))
    return changes


def path_changes(paths: list[str], repo: Path) -> list[Change]:
    out = []
    for p in paths:
        f = repo / p
        out.append(Change(p, deleted=not (f.exists() or f.is_symlink()), symlink=f.is_symlink()))
    return out


def all_changes(repo: Path) -> list[Change]:
    out = []
    for d in ("submission", "catalog/sidecars", "releases"):  # not catalog/README.md, which is maintained by hand
        root = repo / d
        if root.is_dir():
            for f in sorted(root.rglob("*")):
                if f.is_file() or f.is_symlink():
                    out.append(Change(f.relative_to(repo).as_posix(), symlink=f.is_symlink()))
    return out


# --- path rules -----------------------------------------------------------------------------------
def path_problem(path: str) -> str | None:
    """Why ``path`` is not allowed, or None."""
    pure = PurePosixPath(path)
    if pure.is_absolute() or ".." in pure.parts or "\\" in path:
        return "path is not a plain relative path"
    if SUBMISSION_RE.match(path) or SIDECAR_RE.match(path):
        return None
    if path.startswith("releases/"):
        if RELEASE_RE.match(path) and all(part not in ("", ".", "..") for part in pure.parts):
            if pure.suffix.lower() in DATA_SUFFIXES:
                return f"{pure.suffix} files are not allowed under releases/ (no bundled data; HFX goes in submission/)"
            return None
        return "releases/ files must be at releases/<release>/<file>"
    if path.startswith("submission/"):
        return "submission/ accepts only flat <name>.hfx files (letters, digits, '.', '_', '-')"
    if path.startswith("catalog/"):
        return "catalog/ accepts only catalog/sidecars/<name>.json"
    return "path is not allowed in a submission pull request (allowed: submission/*.hfx, catalog/sidecars/*.json, releases/<release>/...)"


# --- HFX ------------------------------------------------------------------------------------------
def _read_hfx_id(path: Path) -> str | None:
    """hfxID of an .hfx file, without schema validation. None if unreadable or absent."""
    try:
        with ZipFile(path) as z:
            name = next((n for n in ("metadata.json", "METADATA.json") if n in z.namelist()), None)
            if name is None:
                return None
            value = json.loads(z.read(name)).get("metadata", {}).get("hfxID")
    except (OSError, ValueError, BadZipFile, AttributeError):
        return None
    return value if isinstance(value, str) and value else None


def _is_https(url: object) -> bool:
    if not isinstance(url, str):
        return False
    parts = urlsplit(url)
    return parts.scheme == "https" and bool(parts.hostname) and not parts.username and not parts.password


def check_hfx(rel: str, file: Path, report: Report, legacy: bool) -> None:
    """Contract checks for one added or changed .hfx file."""
    size = file.stat().st_size
    if size > MAX_HFX_BYTES and not legacy:
        report.error(rel, f"file is {size} bytes; the limit for an .hfx is {MAX_HFX_BYTES}")
    try:
        z = ZipFile(file)
    except (BadZipFile, OSError) as e:
        report.error(rel, f"not a readable HFX (zip) archive: {e}")
        return
    with z:
        infos = z.infolist()
        names = [i.filename for i in infos]
        if not legacy:
            extra = sorted(set(names) - HFX_MEMBERS)
            if extra:
                report.error(
                    rel,
                    f"bundles data or extra files {extra}; a submission HFX holds only metadata.json "
                    "and MANIFEST.json and points to the data with an https frequencyLocation",
                )
            total = sum(i.file_size for i in infos)
            if total > MAX_HFX_UNCOMPRESSED_BYTES:
                report.error(
                    rel, f"archive members total {total} bytes uncompressed; the limit is {MAX_HFX_UNCOMPRESSED_BYTES}"
                )
            if len(names) != len(set(names)):
                report.error(rel, "archive has duplicate member names")
        if "metadata.json" not in names:
            report.error(rel, f"no metadata.json in the archive (contents: {names})")
            return
        if "MANIFEST.json" in names and not legacy:
            _check_manifest(rel, z, report)

    parser = HFXMetadataParser(file.parent)
    meta = parser.parse_hfx_file(file)
    if meta is None:
        for bad in parser.invalid:
            for issue in bad.issues:
                report.error(rel, f"does not parse as HFX: {issue}")
        return
    if legacy:
        report.warn(rel, "legacy file that bundles data; exempt from the lightweight rules because it is unchanged")
        return
    if not meta.frequency_location:
        report.error(rel, "metadata.frequencyLocation is missing; it must be an https:// URL of the frequency data")
    elif not _is_https(meta.frequency_location):
        report.error(
            rel, f"frequencyLocation must be an https:// URL without credentials, got {meta.frequency_location!r}"
        )
    elif (urlsplit(meta.frequency_location).hostname or "") not in ("zenodo.org", "www.zenodo.org"):
        report.warn(
            rel, f"frequencyLocation is not on zenodo.org ({meta.frequency_location}); a curator must confirm the host"
        )
    if not meta.hfx_id:
        report.error(rel, "metadata.hfxID is missing; every submission needs a unique hfxID")
    if not isinstance(meta.license, dict) or not (meta.license.get("identifier") or meta.license.get("name")):
        report.error(rel, "metadata.license is missing; give the data license (identifier or name)")
    header = _frequency_header(file)
    for key, value in header.items():
        if INDIVIDUAL_LEVEL_RE.search(str(key)) or INDIVIDUAL_LEVEL_RE.search(str(value)):
            report.warn(
                rel, f"frequencyFileHeader column {key!r}: {value!r} looks individual-level; a curator must check"
            )


def _frequency_header(file: Path) -> dict:
    try:
        with ZipFile(file) as z:
            header = json.loads(z.read("metadata.json")).get("metadata", {}).get("frequencyFileHeader")
    except (OSError, ValueError, KeyError, BadZipFile):
        return {}
    return header if isinstance(header, dict) else {}


def _check_manifest(rel: str, z: ZipFile, report: Report) -> None:
    try:
        manifest = json.loads(z.read("MANIFEST.json"))
        files = manifest.get("files", [])
        if not isinstance(files, list):
            raise ValueError("'files' is not a list")
    except (ValueError, AttributeError) as e:
        report.error(rel, f"MANIFEST.json is not valid: {e}")
        return
    for entry in files:
        if not isinstance(entry, dict):
            report.error(rel, "MANIFEST.json files[] entry is not an object")
            continue
        path = entry.get("path")
        if path == "metadata.json":
            continue
        if not entry.get("remote"):
            report.error(
                rel, f"MANIFEST.json lists {path!r} as bundled data; only remote (https url) entries are allowed"
            )
        elif not _is_https(entry.get("url")):
            report.error(rel, f"MANIFEST.json entry {path!r} has a non-https url {entry.get('url')!r}")


# --- sidecars -------------------------------------------------------------------------------------
def check_sidecar(rel: str, file: Path, report: Report, ids_by_file: dict[str, str]) -> None:
    try:
        data = json.loads(file.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        report.error(rel, f"not readable JSON: {e}")
        return
    if not isinstance(data, dict) or data.get("format") != SIDECAR_FORMAT:
        report.error(rel, f"format must be {SIDECAR_FORMAT!r}")
        return
    release, entries = data.get("release"), data.get("entries")
    if not isinstance(release, dict) or not isinstance(entries, dict):
        report.error(rel, "needs 'release' and 'entries' objects")
        return
    expected = f"{release.get('producer')}-{release.get('id')}.json"
    if release.get("id") and release.get("producer") and PurePosixPath(rel).name != expected:
        report.warn(
            rel, f"file name is not <producer>-<release id>.json ({expected}), the convention of the existing sidecar"
        )
    known = set(ids_by_file.values())
    for hfx_id, entry in entries.items():
        where = f"entry {hfx_id}"
        if hfx_id not in known:
            report.error(rel, f"{where} references an hfxID that no file in submission/ has (dangling reference)")
        if not isinstance(entry, dict):
            report.error(rel, f"{where} is not an object")
            continue
        hfx_file = entry.get("hfx_file")
        if hfx_file is not None:
            actual = ids_by_file.get(f"submission/{hfx_file}")
            if actual is None:
                report.error(rel, f"{where}: hfx_file {hfx_file!r} does not exist in submission/")
            elif actual != hfx_id:
                report.error(rel, f"{where}: hfx_file {hfx_file!r} has hfxID {actual!r}, not the entry key")
        url = entry.get("download_url")
        if url is not None and not _is_https(url):
            report.error(rel, f"{where}: download_url must be an https:// URL, got {url!r}")
        sha = entry.get("sha256")
        if sha is not None and not (isinstance(sha, str) and SHA256_RE.match(sha)):
            report.error(rel, f"{where}: sha256 must be 64 lowercase hex characters")


# --- driver ---------------------------------------------------------------------------------------
def run_checks(changes: list[Change], repo: Path, exempt_legacy: bool = False) -> Report:
    report = Report()
    repo = Path(repo)

    for ch in changes:
        problem = path_problem(ch.path)
        if problem:
            report.error(ch.path, f"{problem}")
            continue
        if ch.deleted:
            report.checked.append(f"{ch.path} (deleted)")
            continue
        if ch.symlink:
            report.error(ch.path, "symbolic links are not allowed")
            continue
        f = repo / ch.path
        if not ch.path.endswith(".hfx") and f.stat().st_size > MAX_FILE_BYTES:
            report.error(ch.path, f"file is {f.stat().st_size} bytes; the limit is {MAX_FILE_BYTES}")
        report.checked.append(ch.path)

    live = [c for c in changes if not c.deleted and not c.symlink and not path_problem(c.path)]
    for ch in live:
        if ch.path.startswith("submission/"):
            check_hfx(ch.path, repo / ch.path, report, legacy=exempt_legacy and ch.path in LEGACY_BUNDLED)

    # hfxID uniqueness and sidecar references use the whole submission/ tree after the change.
    ids_by_file: dict[str, str] = {}
    sub = repo / "submission"
    if sub.is_dir():
        for f in sorted(sub.glob("*.hfx")):
            hid = _read_hfx_id(f)
            if hid:
                ids_by_file[f"submission/{f.name}"] = hid
    scoped_change = any(c.path.startswith(("submission/", "catalog/")) for c in changes)
    if scoped_change:
        by_id = defaultdict(list)
        for p, hid in ids_by_file.items():
            by_id[hid].append(p)
        changed_paths = {c.path for c in live}
        for hid, paths in sorted(by_id.items()):
            if len(paths) > 1 and (changed_paths & set(paths) or not changed_paths):
                report.error(", ".join(paths), f"duplicate hfxID {hid}; each submission needs its own")
        sidecars = (
            sorted((repo / "catalog" / "sidecars").glob("*.json")) if (repo / "catalog" / "sidecars").is_dir() else []
        )
        for f in sidecars:
            check_sidecar(f"catalog/sidecars/{f.name}", f, report, ids_by_file)
        claimed = set()
        for f in sidecars:
            with contextlib.suppress(OSError, ValueError, AttributeError):
                claimed |= set(json.loads(f.read_text(encoding="utf-8")).get("entries", {}))
        for c in live:
            hid = ids_by_file.get(c.path)
            if c.path.startswith("submission/") and hid and hid not in claimed:
                report.warn(
                    c.path,
                    f"hfxID {hid} is in no catalog sidecar; the site lists it under 'other' without archive details",
                )
    return report


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m phycus.intake", description=__doc__.split("\n\n")[0])
    src = ap.add_mutually_exclusive_group(required=True)
    src.add_argument("--base", help="git ref to compare HEAD against (for example origin/main or a commit SHA)")
    src.add_argument("--paths", nargs="+", metavar="PATH", help="explicit changed paths, relative to --repo")
    src.add_argument("--all", action="store_true", help="check the whole tree; legacy bundled files are exempt")
    ap.add_argument("--repo", default=".", help="repository root (default: current directory)")
    args = ap.parse_args(argv)

    repo = Path(args.repo).resolve()
    if args.base:
        changes = git_changes(args.base, repo)
    elif args.paths:
        changes = path_changes(args.paths, repo)
    else:
        changes = all_changes(repo)
    report = run_checks(changes, repo, exempt_legacy=args.all)

    for w in report.warnings:
        print(f"WARNING {w}")
    for e in report.errors:
        print(f"ERROR   {e}")
    print(
        f"intake: {len(report.checked)} path(s) checked, {len(report.errors)} error(s), {len(report.warnings)} warning(s)"
    )
    return 1 if report.errors else 0


if __name__ == "__main__":
    sys.exit(main())
