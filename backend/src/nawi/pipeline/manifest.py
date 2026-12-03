"""Fingerprints of the raw inputs, so a team can check it is building from the same data.

The pipeline gives the same figures on any computer only if its inputs are the same: OSM is
pinned to a date and the SBS to a month, but SUNAT's taxpayer list changes daily and keeps no
old versions, so the team shares one copy. `uv run nawi data check` compares `data/raw` with
`data_manifest.json` (committed); `uv run nawi data snapshot` rewrites it after a deliberate
data update.
"""

import hashlib
import json
from pathlib import Path

MANIFEST = Path(__file__).with_name("data_manifest.json")


def fingerprint(path: Path) -> str:
    """SHA-256 of the file. For Overpass answers, of the elements only: the header carries the
    time of the query, which differs on every download of the same data."""
    if path.parent.name == "osm" and path.suffix == ".json":
        elements = json.loads(path.read_text(encoding="utf-8"))["elements"]
        elements.sort(key=lambda e: (e["type"], e["id"]))
        data = json.dumps(elements, sort_keys=True).encode()
        return hashlib.sha256(data).hexdigest()
    digest = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def raw_files(raw_dir: Path) -> list[Path]:
    return sorted(p for p in raw_dir.rglob("*") if p.is_file() and not p.name.startswith("."))


def snapshot(raw_dir: Path) -> dict[str, str]:
    return {p.relative_to(raw_dir).as_posix(): fingerprint(p) for p in raw_files(raw_dir)}


def compare(raw_dir: Path, expected: dict[str, str]) -> dict[str, list[str]]:
    """Files that match, differ, are missing here, or are here but not in the manifest."""
    out: dict[str, list[str]] = {"ok": [], "different": [], "missing": [], "extra": []}
    present = {p.relative_to(raw_dir).as_posix(): p for p in raw_files(raw_dir)}
    for name, digest in expected.items():
        if name not in present:
            out["missing"].append(name)
        elif fingerprint(present[name]) == digest:
            out["ok"].append(name)
        else:
            out["different"].append(name)
    out["extra"] = sorted(set(present) - set(expected))
    return out


def load() -> dict[str, str]:
    return json.loads(MANIFEST.read_text(encoding="utf-8"))


def save(manifest: dict[str, str]) -> None:
    MANIFEST.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
