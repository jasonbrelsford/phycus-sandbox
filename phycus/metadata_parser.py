"""
HFX Metadata Parser - Extract and normalize HFX metadata for indexing.
Handles raw JSON metadata files and HFX archives, both bundled-data and remote-data
(``metadata.json`` plus ``MANIFEST.json``, frequency data referenced by URL).

Every document is validated against the HFX schema (``hfx_tools.schema.validate_document``)
before it is indexed. Invalid files are collected in ``HFXMetadataParser.invalid`` with their
schema paths instead of being skipped silently. Optional fields that are absent stay ``None``
(unknown); they are never replaced by 0. Submissions are de-duplicated on ``metadata.hfxID``.
"""

import json
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any
from zipfile import ZipFile

from hfx_tools.schema import validate_document


@dataclass
class InvalidSubmission:
    """A file that could not be indexed, with the reasons."""

    path: str
    issues: list[str]

    def __str__(self) -> str:
        return f"{self.path}: " + "; ".join(self.issues)


@dataclass
class Population:
    """Represents a population in HFX metadata."""

    name: str
    population_size: int | None = None
    iso3166: str | None = None
    subdivision: str | None = None


@dataclass
class Producer:
    """Represents the producer of HFX metadata."""

    name: str
    organisation: str
    email: str | None = None
    doi: str | None = None
    publication_year: str | None = None


@dataclass
class HFXMetadata:
    """Represents parsed HFX metadata. ``None`` means the file does not say."""

    filename: str
    cohort_size: int | None
    species: str | None
    populations: list[Population]
    loci: list[str]
    method: str | None
    data_source: str | None
    nomenclature_database: str | None = None
    nomenclature_version: str | None = None
    producer: Producer | None = None
    hfx_id: str | None = None
    schema_version: str | None = None
    frequency_location: str | None = None
    remote: bool = False
    # Data license (``metadata.license``). Schema 0.2.0 adds the next four fields; they are read
    # as written when present and stay None otherwise (None means the file does not say).
    license: dict[str, Any] | None = None
    metadata_license: Any = None
    access_rights: Any = None
    attribution: Any = None
    derived_from: Any = None

    def to_dict(self) -> dict[str, Any]:
        """Convert to dictionary for templating."""
        nomenclature = self.nomenclature_database or "N/A"
        if self.nomenclature_version:
            nomenclature = f"{nomenclature} {self.nomenclature_version}"
        return {
            "filename": self.filename,
            "cohort_size": self.cohort_size,
            "species": self.species,
            "populations": [asdict(p) for p in self.populations],
            "loci": ", ".join(self.loci),
            "method": self.method,
            "data_source": self.data_source,
            "nomenclature_version": nomenclature,
            "producer": asdict(self.producer) if self.producer else None,
            "hfx_id": self.hfx_id,
            "schema_version": self.schema_version,
            "frequency_location": self.frequency_location,
            "remote": self.remote,
            "license": self.license,
            "metadata_license": self.metadata_license,
            "access_rights": self.access_rights,
            "attribution": self.attribution,
            "derived_from": self.derived_from,
        }


def _subdivision_names(geo: dict) -> str | None:
    """Join schema 0.1.1 subdivision objects (``{"name": ...}``) into one string."""
    names = [s["name"] for s in geo.get("subdivision") or [] if isinstance(s, dict) and s.get("name")]
    return ", ".join(names) if names else None


class HFXMetadataParser:
    """Parse HFX metadata from JSON files and HFX archives."""

    def __init__(self, submission_dir: Path | str = "submission"):
        """Initialize parser with submission directory path."""
        self.submission_dir = Path(submission_dir)
        self.invalid: list[InvalidSubmission] = []
        self.duplicates: list[str] = []

    def _reject(self, filename: str, issues: list[str]) -> None:
        self.invalid.append(InvalidSubmission(filename, issues))

    def _parse_metadata_dict(self, data: dict, filename: str, remote: bool | None = None) -> HFXMetadata | None:
        """Validate and parse a full HFX document (``version`` plus ``metadata``).

        Args:
            data: HFX document dictionary
            filename: Original filename for reference
            remote: True/False when the archive manifest says whether data is remote;
                None to infer from ``frequencyLocation``

        Returns:
            HFXMetadata object, or None if the document is invalid (recorded in ``self.invalid``)
        """
        issues = [str(i) for i in validate_document(data)]
        if issues:
            self._reject(filename, issues)
            return None

        metadata_obj = data["metadata"]
        cohort_desc = metadata_obj["cohortDescription"]
        nomenclature = metadata_obj["nomenclatureUsed"]
        location = metadata_obj.get("frequencyLocation")

        populations = []
        for pop in cohort_desc["population"]:
            geo = pop["geoLocation"]
            populations.append(
                Population(
                    name=pop["name"],
                    population_size=pop.get("populationSize"),
                    iso3166=geo.get("ISO3166"),
                    subdivision=_subdivision_names(geo),
                )
            )

        producer_data = metadata_obj.get("producer")
        producer = None
        if producer_data:
            pub = producer_data.get("publication") or {}
            producer = Producer(
                name=producer_data["name"],
                organisation=producer_data["organisation"],
                email=producer_data.get("email"),
                doi=pub.get("doi"),
                publication_year=pub.get("year"),
            )

        return HFXMetadata(
            filename=filename,
            cohort_size=cohort_desc["cohortSize"],
            species=cohort_desc["species"],
            populations=populations,
            loci=[item["locus"] for item in metadata_obj["outputResolution"]],
            method=metadata_obj["hfeMethod"]["method"],
            data_source=cohort_desc.get("dataSource"),
            nomenclature_database=nomenclature["database"],
            nomenclature_version=nomenclature.get("version"),
            producer=producer,
            hfx_id=metadata_obj.get("hfxID"),
            schema_version=data["version"],
            frequency_location=location,
            remote=bool(location) if remote is None else remote,
            license=metadata_obj.get("license"),
            metadata_license=metadata_obj.get("metadataLicense"),
            access_rights=metadata_obj.get("accessRights"),
            attribution=metadata_obj.get("attribution"),
            derived_from=metadata_obj.get("derivedFrom"),
        )

    def parse_hfx_file(self, filepath: Path | str) -> HFXMetadata | None:
        """Parse an HFX archive (.hfx zip), with or without bundled frequency data.

        Returns:
            HFXMetadata object, or None on failure (recorded in ``self.invalid``)
        """
        filepath = Path(filepath)

        try:
            with ZipFile(filepath, "r") as hfx_archive:
                names = hfx_archive.namelist()
                metadata_name = next((n for n in ("metadata.json", "METADATA.json") if n in names), None)
                if metadata_name is None:
                    self._reject(filepath.name, [f"no metadata.json in archive (contents: {names})"])
                    return None
                with hfx_archive.open(metadata_name) as f:
                    data = json.load(f)
                remote = None
                if "MANIFEST.json" in names:
                    with hfx_archive.open("MANIFEST.json") as f:
                        files = json.load(f).get("files", [])
                    remote = any(isinstance(e, dict) and e.get("remote") for e in files)
        except Exception as e:
            self._reject(filepath.name, [f"cannot read archive: {e}"])
            return None

        return self._parse_metadata_dict(data, filepath.name, remote)

    def parse_json_file(self, filepath: Path | str) -> HFXMetadata | None:
        """Parse raw HFX JSON file (``version`` plus ``metadata``).

        Returns:
            HFXMetadata object, or None on failure (recorded in ``self.invalid``)
        """
        filepath = Path(filepath)

        try:
            with open(filepath) as f:
                data = json.load(f)
        except Exception as e:
            self._reject(filepath.name, [f"cannot read JSON: {e}"])
            return None

        return self._parse_metadata_dict(data, filepath.name)

    def parse_file(self, filepath: Path | str) -> HFXMetadata | None:
        """Parse HFX metadata from file (auto-detects format).

        Returns:
            HFXMetadata object, or None on failure (recorded in ``self.invalid``)
        """
        filepath = Path(filepath)

        if filepath.suffix == ".hfx":
            return self.parse_hfx_file(filepath)
        elif filepath.suffix == ".json":
            return self.parse_json_file(filepath)
        else:
            self._reject(filepath.name, ["unknown file format"])
            return None

    def parse_all(self) -> list[HFXMetadata]:
        """Parse all valid submissions in the submission directory, sorted by filename.

        Resets ``self.invalid`` and ``self.duplicates``. Files that fail schema validation are
        listed in ``self.invalid``. When several files share a ``hfxID``, the first by filename
        is kept and the others are listed in ``self.duplicates``. Files without an ``hfxID``
        are never treated as duplicates.
        """
        self.invalid = []
        self.duplicates = []
        metadata_list: list[HFXMetadata] = []

        if not self.submission_dir.exists():
            return metadata_list

        paths = sorted([*self.submission_dir.glob("*.hfx"), *self.submission_dir.glob("*.hfx-metadata.json")])
        seen: dict[str, str] = {}
        for filepath in paths:
            metadata = self.parse_file(filepath)
            if metadata is None:
                continue
            if metadata.hfx_id:
                if metadata.hfx_id in seen:
                    self.duplicates.append(
                        f"{filepath.name}: duplicate hfxID {metadata.hfx_id} (kept {seen[metadata.hfx_id]})"
                    )
                    continue
                seen[metadata.hfx_id] = filepath.name
            metadata_list.append(metadata)

        return metadata_list
