"""Write a JLCEDA-compatible .eprj3 JSON project manifest."""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path


def write_manifest(
    project_dir: Path | str,
    name: str,
    *,
    uuid: str = "",
    pcb_count: int = 1,
    profile: dict | None = None,
) -> Path:
    project_path = Path(project_dir)
    project_path.mkdir(parents=True, exist_ok=True)
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
    project_uuid = uuid or hashlib.sha1(
        f"{project_path.resolve()}:{name}".encode("utf-8")
    ).hexdigest()[:16]
    board_uuid = hashlib.sha1(
        f"{project_uuid}:board".encode("utf-8")
    ).hexdigest()[:16]
    default_profile = {
        "boards": {
            board_uuid: {
                "uuid": board_uuid,
                "title": name,
                "zIndex": 1,
            }
        }
    }
    payload = {
        "name": name,
        "uuid": project_uuid,
        "owner_uuid": "",
        "creator_uuid": "",
        "modifier_uuid": "",
        "format": "folder",
        "content": "",
        "archive": False,
        "cbb_project": 0,
        "thumb": "",
        "ticket": 1,
        "g_ticket": 1,
        "boards": [],
        "block_symbol_attrs_groups": {},
        "default_sheet": "",
        "branch_uuid": "",
        "pcb_count": pcb_count,
        "created_at": now,
        "updated_at": now,
        "profile": profile or default_profile,
        "config": {"defaultSheet": "", "settings": {}},
    }
    path = project_path / f"{name}.eprj3"
    path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2),
        encoding="utf-8",
        newline="\n",
    )
    return path
