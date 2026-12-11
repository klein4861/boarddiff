"""Read/write provenance metadata for projects created by boarddiff."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

SIDECAR = "boarddiff.json"


def read_provenance(project_dir: Path | str) -> dict:
    path = Path(project_dir) / SIDECAR
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return payload if isinstance(payload, dict) else {}


def write_provenance(
    project_dir: Path | str,
    source: Path | str,
    source_format: str,
    source_uuid: str = "",
    name: str = "",
) -> None:
    payload = {
        "source": str(Path(source).resolve()),
        "source_format": source_format,
        "source_uuid": source_uuid,
        "name": name,
        "extracted_at": datetime.now(timezone.utc).isoformat(),
    }
    (Path(project_dir) / SIDECAR).write_text(
        json.dumps(payload, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def source_label(project_dir: Path | str) -> str:
    data = read_provenance(project_dir)
    source = data.get("source")
    if not source:
        return ""
    return Path(str(source)).stem
