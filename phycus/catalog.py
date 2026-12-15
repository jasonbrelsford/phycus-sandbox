"""
Catalog model: join parsed HFX metadata with catalog sidecars into ``catalog.json``.

Sources, and what each one is trusted for:

* HFX metadata (``submission/*.hfx``): the scientific description, the data license
  (``metadata.license``), the paper DOI (``producer.publication.doi``) and, with HFX schema 0.2.0,
  ``metadataLicense``, ``accessRights``, ``attribution`` and ``derivedFrom``.
* Sidecars (``catalog/sidecars/*.json``, format ``phycus-catalog-sidecar-v1``): where the data
  are archived (data DOI, Zenodo record, file URL, size, checksums), the release, and QC.

The three identifiers stay apart: ``hfx_id`` (submission), ``data_doi`` (archive) and
``publication_doi`` (paper). The build never downloads frequency data.

License handling follows the SIP Open Science and Licensing Policy (proposed, not yet approved):
the data license, the metadata license and access rights are separate fields (policy 5.4, 7);
license text is shown as recorded and never turned into a legal conclusion (5.3).
"""

import json
from collections import defaultdict
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from hfx_tools.licensing import NO_LICENSE, LicenseInfo, same_license

from phycus.metadata_parser import HFXMetadata

CATALOG_FORMAT = "phycus-catalog-v1"
SIDECAR_FORMAT = "phycus-catalog-sidecar-v1"
COMMUNITY_URL = "https://zenodo.org/communities/{}"
OTHER_COLLECTION = "other"

_LICENSE_URLS = {
    "CC0-1.0": "https://creativecommons.org/publicdomain/zero/1.0/",
    "CC-BY-4.0": "https://creativecommons.org/licenses/by/4.0/",
    "CC-BY-SA-4.0": "https://creativecommons.org/licenses/by-sa/4.0/",
    "CC-BY-NC-4.0": "https://creativecommons.org/licenses/by-nc/4.0/",
    "CC-BY-ND-4.0": "https://creativecommons.org/licenses/by-nd/4.0/",
    "CC-BY-NC-ND-4.0": "https://creativecommons.org/licenses/by-nc-nd/4.0/",
}

# One plain-language line per listed license (what the identifier itself implies; not legal advice).
_LICENSE_SUMMARIES = {
    "CC0-1.0": "No rights reserved: reuse for any purpose, including commercial use and adaptations, without conditions.",
    "CC-BY-4.0": "Reuse for any purpose, including commercial use and adaptations, with attribution.",
    "CC-BY-SA-4.0": "Reuse for any purpose, including commercial use, with attribution. Adaptations must carry the same license.",
    "CC-BY-NC-4.0": "Non-commercial use only, with attribution. Adaptations are allowed for non-commercial use.",
    "CC-BY-ND-4.0": "Use with attribution. Do not share modified versions.",
    "CC-BY-NC-ND-4.0": "Non-commercial use with attribution. Do not share modified versions.",
}

# Category of a data license, derived only from the license identifier (NC/ND flags from hfx_tools):
#   open       listed license with neither NonCommercial nor NoDerivatives (CC0, CC-BY, CC-BY-SA)
#   restricted listed license with NonCommercial and/or NoDerivatives
#   other      a license or rights statement that is not a listed SPDX id; not interpreted
#   unknown    no license declared
LICENSE_CATEGORIES = ("open", "restricted", "other", "unknown")

LICENSE_NOTICE = (
    "Each entry carries the license its rights holder chose for the data. The catalog does not relicense "
    "any dataset, and a public download is not unrestricted open data. Metadata license, data license "
    "and access rights are recorded separately. No catalog-wide license is declared. Read the license "
    "text, or ask the rights holder, before reuse; this catalog gives no legal advice."
)


class SidecarError(ValueError):
    """A sidecar file is not usable."""


def load_sidecars(catalog_dir: Path | str) -> list[dict[str, Any]]:
    """Read ``<catalog_dir>/sidecars/*.json``. Unknown fields are ignored; a wrong format is an error."""
    sidecars = []
    for path in sorted((Path(catalog_dir) / "sidecars").glob("*.json")):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as e:
            raise SidecarError(f"{path.name}: cannot read: {e}") from e
        if not isinstance(data, dict) or data.get("format") != SIDECAR_FORMAT:
            raise SidecarError(f"{path.name}: format is not {SIDECAR_FORMAT!r}")
        if not isinstance(data.get("release"), dict) or not isinstance(data.get("entries"), dict):
            raise SidecarError(f"{path.name}: needs 'release' and 'entries' objects")
        data["_file"] = path.name
        sidecars.append(data)
    return sidecars


def license_view(identifier: str | None, name: str | None = None, description: str | None = None) -> dict[str, Any]:
    """Describe one license for display. ``restrictions`` lists only what the identifier itself implies."""
    info = LicenseInfo(identifier, name, description)
    canonical = info.canonical
    restrictions = [
        text
        for flag, text in (
            (info.non_commercial, "NonCommercial: commercial use is restricted"),
            (info.no_derivatives, "NoDerivatives: adapted versions may not be shared"),
            (info.share_alike, "ShareAlike: adaptations must carry the same license"),
        )
        if flag
    ]
    if canonical == NO_LICENSE:
        category, summary = "unknown", "No license is declared. Ask the rights holder before reuse."
    elif canonical == "custom":
        category, summary = "other", "Not a license this catalog recognises. Read the terms or ask the rights holder."
    else:
        category = "restricted" if info.non_commercial or info.no_derivatives else "open"
        summary = _LICENSE_SUMMARIES[canonical]
    return {
        "identifier": canonical if canonical not in ("custom", NO_LICENSE) else identifier,
        "category": category,
        "summary": summary,
        "spdx_url": f"https://spdx.org/licenses/{canonical}.html" if canonical in _LICENSE_URLS else None,
        "status": "none" if canonical == NO_LICENSE else ("custom" if canonical == "custom" else "listed"),
        "name": name,
        "description": description,
        "url": _LICENSE_URLS.get(canonical),
        "non_commercial": info.non_commercial,
        "no_derivatives": info.no_derivatives,
        "share_alike": info.share_alike,
        "restrictions": restrictions,
    }


def citation(entry: dict[str, Any], release: dict[str, Any], who: str | None) -> str | None:
    """A data citation built only from recorded facts. ``None`` when there is no data DOI."""
    doi = (release.get("zenodo") or {}).get("doi")
    if not doi:
        return None
    pop = entry.get("population_name") or entry.get("population")
    code = entry.get("population")
    label = f"{release.get('title', 'Dataset')} [{pop} ({code})]" if code and pop != code else release.get("title")
    year = str(release.get("publication_date", ""))[:4]
    parts = [
        who or "",
        f"({year})." if year else "",
        f"{label}.",
        f"Version {release['version']}." if release.get("version") else "",
        "[Data set]. Zenodo.",
        f"https://doi.org/{doi}",
    ]
    return " ".join(p for p in parts if p)


def _attribution_text(attribution: Any, producer: dict | None) -> str | None:
    """Attribution as the HFX file states it (schema 0.2.0), else the producer organisation."""
    if isinstance(attribution, str) and attribution.strip():
        return attribution.strip()
    if isinstance(attribution, dict | list) and attribution:
        return json.dumps(attribution, ensure_ascii=False)
    return (producer or {}).get("organisation")


def _dataset(
    meta: HFXMetadata,
    entry: dict[str, Any] | None,
    release: dict[str, Any] | None,
    collection: str,
    warnings: list[str],
) -> dict[str, Any]:
    d = meta.to_dict()
    lic = d["license"] or {}
    data_license = license_view(lic.get("identifier"), lic.get("name"), lic.get("licenseDescription"))
    zenodo = (release or {}).get("zenodo") or {}
    name = meta.filename

    if release and entry:
        if release.get("license") and not same_license(release["license"], lic.get("identifier")):
            warnings.append(
                f"{name}: license differs, HFX says {lic.get('identifier')!r}, sidecar says {release['license']!r}"
            )
        if entry.get("download_url") and meta.frequency_location and entry["download_url"] != meta.frequency_location:
            warnings.append(f"{name}: frequencyLocation differs from the sidecar download_url")

    producer = d["producer"]
    attribution = _attribution_text(d["attribution"], producer)
    freq_url = (entry or {}).get("download_url") or (
        meta.frequency_location if (meta.frequency_location or "").startswith(("http://", "https://")) else None
    )
    return {
        "hfx_id": meta.hfx_id,
        "collection": collection,
        "hfx_file": meta.filename,
        "population": (entry or {}).get("population") or meta.populations[0].name,
        "population_name": (entry or {}).get("population_name"),
        "populations": [p["name"] for p in d["populations"]],
        "population_level": (entry or {}).get("population_level"),
        "broad_group": (entry or {}).get("broad_group"),
        "cohort_size": meta.cohort_size,
        "species": meta.species,
        "loci": (entry or {}).get("loci") or [x.strip() for x in d["loci"].split(",")],
        "method": meta.method,
        "data_source": meta.data_source,
        "nomenclature": d["nomenclature_version"],
        "schema_version": meta.schema_version,
        "trimmed": (entry or {}).get("trimmed", (release or {}).get("trimmed")),
        "haplotypes": (entry or {}).get("haplotypes"),
        "identifiers": {
            "hfx_id": meta.hfx_id,
            "data_doi": zenodo.get("doi") if entry else None,
            "concept_doi": zenodo.get("concept_doi") if entry else None,
            "publication_doi": (producer or {}).get("doi"),
        },
        "producer": producer,
        "license": {
            "data": data_license,
            "metadata": d["metadata_license"],
            "access_rights": d["access_rights"],
            "attribution": attribution,
            "derived_from": d["derived_from"],
        },
        "downloads": {
            "frequency_data": {
                "url": freq_url,
                "file": (entry or {}).get("data_file"),
                "bytes": (entry or {}).get("bytes"),
                "sha256": (entry or {}).get("sha256"),
                "md5": (entry or {}).get("md5"),
            },
            "hfx_url": f"hfx/{meta.filename}",
            "zenodo_record": zenodo.get("record_url") if entry else None,
        },
        "citation": citation(entry, release, attribution) if entry and release else None,
        "qc": (entry or {}).get("qc"),
    }


def build_catalog(
    metadata: list[HFXMetadata], sidecars: list[dict[str, Any]], now: datetime | None = None
) -> dict[str, Any]:
    """Join metadata and sidecars. Problems that do not stop the build go to ``warnings``."""
    warnings: list[str] = []
    by_id = {m.hfx_id: m for m in metadata if m.hfx_id}
    claimed: set[str] = set()
    collections: list[dict[str, Any]] = []
    datasets: list[dict[str, Any]] = []

    for sc in sidecars:
        rel = sc["release"]
        cid = rel.get("id") or sc["_file"]
        zenodo = rel.get("zenodo") or {}
        members = []
        for hfx_id, entry in sorted(sc["entries"].items()):
            meta = by_id.get(hfx_id)
            if meta is None:
                warnings.append(f"{sc['_file']}: entry {hfx_id} has no matching HFX file in the submission directory")
                continue
            if hfx_id in claimed:
                warnings.append(f"{sc['_file']}: {hfx_id} is already in another collection")
                continue
            claimed.add(hfx_id)
            members.append(_dataset(meta, entry, rel, cid, warnings))
        licenses = sorted({m["license"]["data"]["identifier"] or NO_LICENSE for m in members})
        # Broad groups overlap the detailed populations, so only detailed cohorts are summed.
        detailed = [m for m in members if m["population_level"] == "detailed"]
        collections.append(
            {
                "id": cid,
                "title": rel.get("title"),
                "version": rel.get("version"),
                "producer": rel.get("producer"),
                "publication_date": rel.get("publication_date"),
                "trimmed": rel.get("trimmed"),
                "licenses": licenses,
                "data_doi": zenodo.get("doi"),
                "concept_doi": zenodo.get("concept_doi"),
                "record_url": zenodo.get("record_url"),
                "community": zenodo.get("community"),
                "community_url": COMMUNITY_URL.format(zenodo["community"]) if zenodo.get("community") else None,
                "datasets": len(members),
                "detailed_datasets": len(detailed),
                "overlapping_datasets": len(members) - len(detailed),
                "detailed_cohort_total": sum(m["cohort_size"] or 0 for m in detailed) if detailed else None,
                "detailed_cohort_note": "Sum over detailed populations only; broad groups overlap them and are not added.",
            }
        )
        datasets.extend(members)

    others = [m for m in metadata if not m.hfx_id or m.hfx_id not in claimed]
    if others:
        for m in others:
            datasets.append(_dataset(m, None, None, OTHER_COLLECTION, warnings))
        collections.append(
            {
                "id": OTHER_COLLECTION,
                "title": "Other submissions",
                "version": None,
                "licenses": sorted(
                    {
                        d["license"]["data"]["identifier"] or NO_LICENSE
                        for d in datasets
                        if d["collection"] == OTHER_COLLECTION
                    }
                ),
                "data_doi": None,
                "record_url": None,
                "community": None,
                "community_url": None,
                "datasets": len(others),
                "detailed_datasets": 0,
                "overlapping_datasets": 0,
                "detailed_cohort_total": None,
                "detailed_cohort_note": "No archive sidecar: cohort overlap is not known.",
            }
        )

    communities = sorted({c["community_url"] for c in collections if c["community_url"]})
    by_license: dict[str, int] = defaultdict(int)
    for d in datasets:
        by_license[d["license"]["data"]["identifier"] or NO_LICENSE] += 1
    by_category = {c: 0 for c in LICENSE_CATEGORIES}
    for d in datasets:
        by_category[d["license"]["data"]["category"]] += 1
    return {
        "format": CATALOG_FORMAT,
        "generated": (now or datetime.now(UTC)).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "license_notice": LICENSE_NOTICE,
        "communities": communities,
        "collections": collections,
        "datasets": datasets,
        "statistics": {
            "datasets": len(datasets),
            "collections": len(collections),
            "datasets_by_license": dict(by_license),
            "datasets_by_license_category": by_category,
        },
        "warnings": warnings,
    }
