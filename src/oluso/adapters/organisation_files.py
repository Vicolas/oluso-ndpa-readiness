"""Read and write fictional organisations as files (``data/showcase``, ``data/eval_orgs``).

Each organisation is a folder with ``profile.json``, ``ground_truth.json`` and
``inventory.csv``. Output is byte-for-byte stable: sets are written sorted, so a
regenerated set can be compared with the committed one.
"""

from __future__ import annotations

import csv
import io
import json
from pathlib import Path
from typing import Any

from oluso.core.organisation import GroundTruth, InventoryRow, OrganisationProfile

PROFILE, TRUTH, INVENTORY = "profile.json", "ground_truth.json", "inventory.csv"
_SET_FIELDS = ("sectors", "listed_types", "factors")
_INVENTORY_COLUMNS = tuple(InventoryRow.model_fields)


def _stable(data: dict[str, Any]) -> dict[str, Any]:
    registration = data["registration"]
    for key in _SET_FIELDS:
        registration[key] = sorted(registration[key])
    return data


def _json(data: dict[str, Any]) -> str:
    return json.dumps(data, ensure_ascii=False, indent=2) + "\n"


def inventory_csv(rows: tuple[InventoryRow, ...]) -> str:
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\n")
    writer.writerow(_INVENTORY_COLUMNS)
    for row in rows:
        values = row.model_dump()
        values["categories"] = "; ".join(row.categories)
        values["sensitive"] = "yes" if row.sensitive else "no"
        values["approx_people"] = "" if row.approx_people is None else row.approx_people
        writer.writerow([values[c] for c in _INVENTORY_COLUMNS])
    return out.getvalue()


def write_organisation(folder: Path, profile: OrganisationProfile, truth: GroundTruth) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    profile_data = _stable(profile.model_dump(mode="json", exclude={"inventory"}))
    (folder / PROFILE).write_text(_json(profile_data), encoding="utf-8")
    (folder / TRUTH).write_text(_json(truth.model_dump(mode="json")), encoding="utf-8")
    (folder / INVENTORY).write_text(inventory_csv(profile.inventory), encoding="utf-8")


def _read_inventory(path: Path) -> tuple[InventoryRow, ...]:
    with path.open(encoding="utf-8", newline="") as handle:
        rows = []
        for row in csv.DictReader(handle):
            rows.append(
                InventoryRow(
                    **{
                        **row,
                        "categories": tuple(row["categories"].split("; ")),
                        "sensitive": row["sensitive"] == "yes",
                        "approx_people": int(row["approx_people"])
                        if row["approx_people"]
                        else None,
                    }
                )
            )
        return tuple(rows)


def read_organisation(folder: Path) -> tuple[OrganisationProfile, GroundTruth]:
    data = json.loads((folder / PROFILE).read_text(encoding="utf-8"))
    data["inventory"] = _read_inventory(folder / INVENTORY)
    profile = OrganisationProfile.model_validate(data)
    truth = GroundTruth.model_validate_json((folder / TRUTH).read_text(encoding="utf-8"))
    if truth.organisation_id != profile.id:
        raise ValueError(f"{folder}: ground truth is for {truth.organisation_id!r}")
    return profile, truth


def read_organisations(root: Path) -> list[tuple[OrganisationProfile, GroundTruth]]:
    """Every organisation folder under ``root``, in name order."""
    return [read_organisation(p) for p in sorted(root.iterdir()) if (p / PROFILE).is_file()]
