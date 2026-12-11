"""Read and extract PCB documents from a JLCEDA .epro2 package."""

from __future__ import annotations

import hashlib
import json
import re
import shutil
import zipfile
from dataclasses import dataclass
from pathlib import Path

from boarddiff.errors import BoarddiffError
from boarddiff.manifest import write_manifest
from boarddiff.provenance import read_provenance, write_provenance

_BAD_NAME = re.compile(r'[<>:"/\\|?*\x00-\x1f]')


@dataclass(frozen=True)
class PcbDoc:
    uuid: str
    title: str
    rows: int
    tracks: int
    deleted: bool

    @property
    def status(self) -> str:
        return "已删除/空" if self.deleted else "可对比"


def _iter_docs(epru_text: str):
    current = None
    for line in epru_text.splitlines():
        stripped = line.rstrip().rstrip("|")
        if not stripped:
            continue
        head, sep, body = stripped.partition("||")
        if not sep:
            continue
        try:
            shell = json.loads(head)
        except json.JSONDecodeError:
            continue
        if shell.get("type") == "DOCHEAD":
            if current is not None:
                yield current
            try:
                payload = json.loads(body)
            except json.JSONDecodeError:
                payload = {}
            current = {"header": stripped, "doc": payload, "lines": []}
        elif current is not None:
            current["lines"].append(stripped)
    if current is not None:
        yield current


def _final_docs(epru_text: str, *, include_deleted: bool = False):
    """Keep the richest non-deleted snapshot for each document uuid."""
    best: dict[tuple[str, str], dict] = {}
    for item in _iter_docs(epru_text):
        payload = item["doc"]
        uuid = str(payload.get("uuid", ""))
        doc_type = str(payload.get("docType", ""))
        if not uuid:
            continue
        key = (doc_type, uuid)
        current = best.get(key)
        if current is None or len(item["lines"]) > len(current["lines"]):
            best[key] = item
    for item in best.values():
        if include_deleted or not _is_deleted(item):
            yield item


def _is_deleted(item: dict) -> bool:
    lines = item["lines"]
    if not lines:
        return True
    return any('"type":"DELETE_DOC"' in line for line in lines[:2])


def _find_epru(archive: zipfile.ZipFile) -> str:
    for name in archive.namelist():
        if name.lower().endswith(".epru"):
            return name
    raise BoarddiffError("未在 .epro2 中找到 .epru 工程数据")


def list_pcbs(source: Path | str) -> list[PcbDoc]:
    """List PCB documents in a .epro2 package."""
    path = Path(source)
    try:
        with zipfile.ZipFile(path) as archive:
            text = archive.read(_find_epru(archive)).decode("utf-8", errors="replace")
    except (OSError, zipfile.BadZipFile) as exc:
        raise BoarddiffError(f"无法读取 .epro2 工程：{path}") from exc

    docs: list[PcbDoc] = []
    for item in _final_docs(text, include_deleted=True):
        payload = item["doc"]
        if payload.get("docType") != "PCB":
            continue
        lines = item["lines"]
        docs.append(
            PcbDoc(
                uuid=str(payload.get("uuid", "")),
                title=str(
                    payload.get("title")
                    or _doc_meta(item).get("title")
                    or payload.get("name")
                    or ""
                ),
                rows=len(lines),
                tracks=sum(1 for line in lines if '"type":"LINE"' in line),
                deleted=_is_deleted(item),
            )
        )
    # Some packages contain duplicate/empty document headers for the same PCB.
    # Keep the richest record for each uuid so the CLI does not offer duplicates.
    unique: dict[str, PcbDoc] = {}
    for doc in docs:
        current = unique.get(doc.uuid)
        if current is None or doc.rows > current.rows:
            unique[doc.uuid] = doc
    return list(unique.values())


def extract_pcb(
    source: Path | str,
    uuid: str,
    name: str,
    out_root: Path | str,
    force: bool = False,
) -> tuple[int, int, Path]:
    """Extract one PCB document as an .eprj3 folder."""
    path = Path(source)
    try:
        with zipfile.ZipFile(path) as archive:
            text = archive.read(_find_epru(archive)).decode("utf-8", errors="replace")
    except (OSError, zipfile.BadZipFile) as exc:
        raise BoarddiffError(f"无法读取 .epro2 工程：{path}") from exc

    safe_name = Path(name).name
    if not safe_name:
        raise BoarddiffError("导出名称不能为空")
    for item in _final_docs(text):
        payload = item["doc"]
        if payload.get("docType") == "PCB" and payload.get("uuid") == uuid:
            pcb_text = "\n".join([item["header"], *item["lines"]]) + "\n"
            root = Path(out_root)
            root.mkdir(parents=True, exist_ok=True)
            target = root / safe_name
            if target.exists():
                existing = read_provenance(target)
                if (
                    existing.get("source") == str(path.resolve())
                    and existing.get("source_uuid") == uuid
                ):
                    _ensure_pcb_filename(target, safe_name)
                    write_manifest(
                        target,
                        safe_name,
                        uuid=uuid,
                        profile=_pcb_profile(safe_name, uuid),
                    )
                    pcb_path = target / "pcb" / f"{safe_name}.epcb2"
                    if pcb_path.is_file() and not _has_dochead(pcb_path):
                        pcb_path.write_text(
                            pcb_text,
                            encoding="utf-8",
                            newline="\n",
                        )
                    return (
                        len(item["lines"]),
                        sum(1 for line in item["lines"] if '"type":"LINE"' in line),
                        target,
                    )
                existing_pcb = target / "pcb" / "PCB.epcb2"
                if existing_pcb.is_file() and (
                    existing_pcb.read_text(
                    encoding="utf-8", errors="replace"
                    )
                    .replace("\r\n", "\n")
                    .rstrip("\n")
                    + "\n"
                ) == pcb_text:
                    _ensure_pcb_filename(target, safe_name)
                    write_manifest(
                        target,
                        safe_name,
                        uuid=uuid,
                        profile=_pcb_profile(safe_name, uuid),
                    )
                    write_provenance(target, path, "epro2", uuid, safe_name)
                    return (
                        len(item["lines"]),
                        sum(1 for line in item["lines"] if '"type":"LINE"' in line),
                        target,
                    )
                if not force:
                    raise BoarddiffError(
                        f"导出目录已存在且内容不同：{target}。"
                        "请换一个 --name，或加 --force 覆盖。"
                    )
                shutil.rmtree(target)
            pcb_dir = target / "pcb"
            pcb_dir.mkdir(parents=True, exist_ok=True)
            write_manifest(
                target,
                safe_name,
                uuid=uuid,
                profile=_pcb_profile(safe_name, uuid),
            )
            (pcb_dir / f"{safe_name}.epcb2").write_text(
                pcb_text,
                encoding="utf-8",
                newline="\n",
            )
            write_provenance(target, path, "epro2", uuid, safe_name)
            return (
                len(item["lines"]),
                sum(1 for line in item["lines"] if '"type":"LINE"' in line),
                target,
            )
    raise BoarddiffError(f"未找到 PCB 文档：{uuid}")


def extract_project(
    source: Path | str,
    target: Path | str,
    *,
    name: str = "",
    uuid: str = "",
    force: bool = False,
) -> tuple[int, int, Path]:
    """Extract schematic/PCB/panel documents into an .eprj3 folder."""
    path = Path(source)
    try:
        with zipfile.ZipFile(path) as archive:
            text = archive.read(_find_epru(archive)).decode("utf-8", errors="replace")
    except (OSError, zipfile.BadZipFile) as exc:
        raise BoarddiffError(f"无法读取 .epro2 工程：{path}") from exc

    root = Path(target)
    manifest = sorted(root.glob("*.eprj3")) if root.exists() else []
    existing = read_provenance(root) if root.exists() else {}
    same_source = existing.get("source") == str(path.resolve())
    if root.exists() and manifest and same_source and not force:
        sch_count = len(list((root / "sch").rglob("*.esch2")))
        pcb_count = len(list((root / "pcb").glob("*.epcb2")))
        return sch_count, pcb_count, root
    if root.exists() and any(root.iterdir()) and not manifest and not force:
        raise BoarddiffError(f"导出目录已存在且不为空：{root}。请换目录或加 --force。")
    if root.exists() and manifest and not force:
        raise BoarddiffError(f"导出目录已存在：{root}。如需覆盖请加 --force。")
    if force and root.exists():
        shutil.rmtree(root)
    root.mkdir(parents=True, exist_ok=True)

    project_name = _safe_name(name or root.name, root.name or "project")
    items = list(_final_docs(text))
    schematic_titles: dict[str, str] = {}
    for item in items:
        if item["doc"].get("docType") != "SCH":
            continue
        meta = _doc_meta(item)
        doc_uuid = str(item["doc"].get("uuid", ""))
        title = str(meta.get("title") or doc_uuid or "schematic")
        if doc_uuid:
            schematic_titles[doc_uuid] = _safe_name(title, "schematic")

    written = 0
    sch_count = 0
    pcb_count = 0
    used: set[Path] = set()
    for item in items:
        payload = item["doc"]
        doc_type = str(payload.get("docType", ""))
        meta = _doc_meta(item)
        doc_uuid = str(payload.get("uuid", ""))
        if doc_type == "SCH":
            folder_name = schematic_titles.get(uuid) or _safe_name(
                str(meta.get("title") or uuid or "schematic"),
                "schematic",
            )
            destination = root / "sch" / folder_name
            suffix = ".ecfg"
        elif doc_type == "SCH_PAGE":
            schematic_uuid = str(meta.get("schematic", ""))
            folder_name = schematic_titles.get(schematic_uuid, "schematic")
            destination = root / "sch" / folder_name
            suffix = ".esch2"
            sch_count += 1
        elif doc_type == "PCB":
            destination = root / "pcb"
            suffix = ".epcb2"
            pcb_count += 1
        elif doc_type == "PANEL":
            destination = root / "panel"
            suffix = ".epan2"
        else:
            continue
        title = str(meta.get("title") or doc_uuid or doc_type.lower())
        stem = _safe_name(title, doc_type.lower())
        output = _write_unique(
            destination,
            stem,
            suffix,
            doc_uuid,
            "\n".join([item["header"], *item["lines"]]) + "\n",
            used,
        )
        written += 1

    if written == 0:
        raise BoarddiffError(f".epro2 中没有可导出的原理图/PCB/面板：{path}")
    write_manifest(
        root,
        project_name,
        uuid=uuid,
        pcb_count=pcb_count,
        profile=_profile_from_items(items),
    )
    write_provenance(root, path, "epro2", name=project_name)
    return sch_count, pcb_count, root


def _safe_name(value: str, fallback: str) -> str:
    name = _BAD_NAME.sub("_", value).strip().strip(".")
    name = re.sub(r"\s+", " ", name)
    return (name or fallback)[:80]


def _pcb_profile(name: str, pcb_uuid: str) -> dict:
    board_uuid = hashlib.sha1(
        f"{pcb_uuid}:board".encode("utf-8")
    ).hexdigest()[:16]
    return {
        "boards": {
            board_uuid: {
                "uuid": board_uuid,
                "title": "Board1",
                "zIndex": 1,
            }
        },
        "schematics": {},
        "sheets": {},
        "pcbs": {
            pcb_uuid: {
                "uuid": pcb_uuid,
                "title": name,
                "board": board_uuid,
                "parent_uuid": "",
                "source": "",
                "version": "",
                "updateTime": 0,
            }
        },
        "panels": {},
        "blockSymbols": {},
        "owner": {"uuid": ""},
        "simSchematics": {},
        "simulations": {},
    }


def _doc_meta(item: dict) -> dict:
    for line in item["lines"]:
        head, sep, body = line.partition("||")
        if not sep:
            continue
        try:
            shell = json.loads(head)
        except json.JSONDecodeError:
            continue
        if shell.get("type") != "META":
            continue
        try:
            payload = json.loads(body.rstrip("|"))
        except json.JSONDecodeError:
            return {}
        return payload if isinstance(payload, dict) else {}
    return {}


def _profile_from_items(items: list[dict]) -> dict:
    profile = {
        "boards": {},
        "schematics": {},
        "sheets": {},
        "pcbs": {},
        "panels": {},
        "blockSymbols": {},
        "owner": {"uuid": ""},
        "simSchematics": {},
        "simulations": {},
    }
    for item in items:
        payload = item["doc"]
        doc_type = str(payload.get("docType", ""))
        uuid = str(payload.get("uuid", ""))
        if not uuid:
            continue
        meta = _doc_meta(item)
        title = str(meta.get("title") or uuid)
        version = str(payload.get("version") or "")
        update_time = payload.get("updateTime") or 0
        user = payload.get("user") or {}
        if not profile["owner"]["uuid"] and user.get("uuid"):
            profile["owner"]["uuid"] = str(user["uuid"])
        if doc_type == "BOARD":
            profile["boards"][uuid] = {
                "uuid": uuid,
                "title": title,
                "zIndex": meta.get("zIndex"),
            }
        elif doc_type == "SCH":
            profile["schematics"][uuid] = {
                "uuid": uuid,
                "name": title,
                "board": str(meta.get("board") or ""),
                "source": str(meta.get("source") or ""),
                "version": version,
                "updateTime": update_time,
            }
        elif doc_type == "SCH_PAGE":
            profile["sheets"][uuid] = {
                "uuid": uuid,
                "title": title,
                "schematic_uuid": str(meta.get("schematic") or ""),
                "zIndex": meta.get("zIndex"),
                "source": str(meta.get("source") or ""),
                "version": version,
                "updateTime": update_time,
            }
        elif doc_type == "PCB":
            profile["pcbs"][uuid] = {
                "uuid": uuid,
                "title": title,
                "board": str(meta.get("board") or ""),
                "parent_uuid": str(meta.get("parent") or ""),
                "source": str(meta.get("source") or ""),
                "version": version,
                "updateTime": update_time,
            }
        elif doc_type == "PANEL":
            profile["panels"][uuid] = {
                "uuid": uuid,
                "title": title,
                "zIndex": meta.get("zIndex"),
            }
    return profile


def _write_unique(
    directory: Path,
    stem: str,
    suffix: str,
    uuid: str,
    text: str,
    used: set[Path],
) -> Path:
    directory.mkdir(parents=True, exist_ok=True)
    output = directory / f"{stem}{suffix}"
    if output in used or output.exists():
        output = directory / f"{stem}_{uuid[:8]}{suffix}"
    used.add(output)
    output.write_text(text, encoding="utf-8", newline="\n")
    return output


def _ensure_pcb_filename(target: Path, safe_name: str) -> None:
    pcb_dir = target / "pcb"
    old = pcb_dir / "PCB.epcb2"
    new = pcb_dir / f"{safe_name}.epcb2"
    if old.is_file() and not new.exists():
        old.replace(new)


def _has_dochead(path: Path) -> bool:
    try:
        with path.open(encoding="utf-8", errors="replace") as stream:
            first = stream.readline()
    except OSError:
        return False
    return '"type":"DOCHEAD"' in first
