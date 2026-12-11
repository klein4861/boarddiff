"""Convert a legacy SQLite .eprj2 project into an .eprj3 folder."""

from __future__ import annotations

import base64
import gzip
import hashlib
import json
import re
import shutil
import sqlite3
import tempfile
from pathlib import Path

from boarddiff.errors import BoarddiffError
from boarddiff.epro2 import extract_project
from boarddiff.lceda import close_session, export_project_epro2, find_lceda_pro
from boarddiff.lceda import open_project
from boarddiff.manifest import write_manifest
from boarddiff.provenance import read_provenance, write_provenance

_DOC_TYPES = {
    1: ("sch", ".esch2"),
    3: ("pcb", ".epcb2"),
    26: ("panel", ".epan2"),
}
_BAD_NAME = re.compile(r'[<>:"/\\|?*\x00-\x1f]')


def _safe_name(value: str, fallback: str) -> str:
    name = _BAD_NAME.sub("_", value).strip().strip(".")
    name = re.sub(r"\s+", " ", name)
    return (name or fallback)[:80]


def _decode_data_str(value: object) -> str:
    if not isinstance(value, str) or not value:
        return ""
    if value.startswith("base64"):
        try:
            raw = base64.b64decode(value[6:])
            try:
                return gzip.decompress(raw).decode("utf-8")
            except OSError:
                return raw.decode("utf-8", errors="replace")
        except (ValueError, TypeError):
            return ""
    return value


def _project_info(con: sqlite3.Connection, source: Path) -> tuple[str, str]:
    try:
        row = con.execute(
            'SELECT "name", "uuid" FROM "projects" LIMIT 1'
        ).fetchone()
        if row and row[0]:
            return str(row[0]), str(row[1] or "")
    except sqlite3.Error:
        pass
    return source.stem, ""


def extract_eprj2(source: Path | str, out_root: Path | str | None = None) -> Path:
    """Extract PCB/SCH/PANEL documents from a SQLite .eprj2 into .eprj3.

    The result is a folder containing ``<name>.eprj3`` and the usual
    ``sch/`` / ``pcb/`` subdirectories.  It is intentionally a best-effort
    conversion for diffing; the source database is opened read-only.
    """
    source_path = Path(source).resolve()
    if not source_path.is_file():
        raise BoarddiffError(f"找不到 .eprj2 文件：{source_path}")

    try:
        con = sqlite3.connect(str(source_path))
        con.row_factory = sqlite3.Row
        columns = {
            row["name"]
            for row in con.execute('PRAGMA table_info("documents")').fetchall()
        }
        if not columns:
            raise BoarddiffError(
                f"不是有效的 .eprj2 工程（缺少 documents 表）：{source_path}"
            )
        rows = con.execute('SELECT * FROM "documents"').fetchall()
        project_name, project_uuid = _project_info(con, source_path)
    except sqlite3.DatabaseError as exc:
        raise BoarddiffError(f"无法读取 .eprj2 工程：{source_path}") from exc

    name = _safe_name(project_name, source_path.stem)
    if out_root is None:
        digest = hashlib.sha1(
            f"{source_path}:{source_path.stat().st_mtime_ns}:{source_path.stat().st_size}".encode()
        ).hexdigest()[:8]
        target = Path.home() / ".boarddiff" / "eprj2-cache" / f"{name}-{digest}"
    else:
        target = Path(out_root).resolve()

    if target.exists():
        existing = read_provenance(target)
        same_source = existing.get("source") == str(source_path)
        if (
            same_source
            and (target / f"{name}.eprj3").is_file()
            and any((target / "pcb").glob("*.epcb2"))
        ):
            return target
        if out_root is not None:
            raise BoarddiffError(
                f"输出目录已存在且不是同一个 .eprj2：{target}。请换一个 --out 目录。"
            )
    if out_root is None and target.exists():
        shutil.rmtree(target)
    target.mkdir(parents=True, exist_ok=True)
    written = 0
    pcb_count = 0
    for row in rows:
        try:
            doc_type = int(row["docType"])
        except (KeyError, TypeError, ValueError):
            continue
        if doc_type not in _DOC_TYPES:
            continue
        data = _decode_data_str(row["dataStr"])
        if not data.strip():
            continue
        folder, suffix = _DOC_TYPES[doc_type]
        title = str(row["display_title"] or row["title"] or row["uuid"] or "untitled")
        filename = _safe_name(title, f"doc_{row['uuid']}") + suffix
        destination = target / folder
        destination.mkdir(parents=True, exist_ok=True)
        path = destination / filename
        if path.exists():
            path = destination / (
                _safe_name(title, f"doc_{row['uuid']}")[:70]
                + "_"
                + str(row["uuid"] or "")[:8]
                + suffix
            )
        path.write_text(data, encoding="utf-8")
        written += 1
        if doc_type == 3:
            pcb_count += 1

    con.close()
    if not written:
        written, pcb_count = _extract_with_editor(
            source_path,
            target,
            name,
            project_uuid,
        )
    else:
        write_manifest(target, name, uuid=project_uuid, pcb_count=pcb_count)
    write_provenance(target, source_path, "eprj2", project_uuid, name)
    return target


def _extract_with_editor(
    source: Path,
    target: Path,
    name: str,
    project_uuid: str,
) -> tuple[int, int]:
    """Use JLCEDA Pro to export newer encrypted .eprj2 data to .epro2."""
    if find_lceda_pro() is None:
        raise BoarddiffError(
            f".eprj2 中没有可直接读取的文档：{source}。"
            "该工程可能由新版嘉立创EDA 加密保存；"
            "请安装嘉立创EDA专业版（lceda-pro / easyeda-pro），"
            "或手动另存为 .eprj3。"
        )
    session = open_project(source, headless=True)
    session_id = str(session.get("sessionId") or "")
    if not session_id:
        raise BoarddiffError("嘉立创EDA 未返回会话信息，无法转换 .eprj2")
    try:
        with tempfile.TemporaryDirectory(prefix="boarddiff-eprj2-") as temp:
            package = Path(temp) / f"{name}.epro2"
            export_project_epro2(
                session_id,
                package,
                name=name,
                project_uuid=project_uuid,
            )
            sch_count, pcb_count, _ = extract_project(
                package,
                target,
                name=name,
                uuid=project_uuid,
                force=True,
            )
    finally:
        close_session(session_id)
    return sch_count + pcb_count, pcb_count
