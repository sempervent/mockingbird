"""Dataset manifest helpers. Audio files stay outside Git."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def load_manifest(path: Path) -> list[dict[str, Any]]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    items = payload["items"] if isinstance(payload, dict) and "items" in payload else payload
    if not isinstance(items, list):
        raise ValueError("manifest must be a list or an object with an items list")
    records: list[dict[str, Any]] = []
    for item in items:
        if not isinstance(item, dict):
            raise ValueError("manifest items must be objects")
        records.append(item)
    return records


def write_manifest(path: Path, items: list[dict[str, Any]], *, metadata: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {"metadata": metadata, "items": items}
    path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def assert_split_integrity(items: list[dict[str, Any]]) -> None:
    hashes: dict[str, str] = {}
    sources: dict[str, str] = {}
    for item in items:
        split = str(item.get("split", ""))
        checksum = str(item.get("sha256", ""))
        source = str(item.get("source_id", ""))
        if checksum:
            previous = hashes.get(checksum)
            if previous is not None and previous != split:
                raise ValueError(f"duplicate audio hash across splits: {checksum}")
            hashes[checksum] = split
        if source:
            previous_source = sources.get(source)
            if previous_source is not None and previous_source != split:
                raise ValueError(f"source leakage across splits: {source}")
            sources[source] = split
