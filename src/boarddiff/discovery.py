"""Discover local JLCEDA project inputs in a directory tree."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from boarddiff.provenance import source_label

SKIP_DIRS = {
    ".git",
    ".hg",
    ".svn",
    ".venv",
    "venv",
    "node_modules",
    "__pycache__",
    ".pytest_cache",
    "dist",
    "build",
}


@dataclass(frozen=True)
class ProjectCandidate:
    index: int
    label: str
    path: Path
    format: str
    supported: bool
    note: str = ""
    source: str = ""


def discover_projects(root: Path | None = None, max_depth: int = 4) -> list[ProjectCandidate]:
    """Return .eprj3 directories, .eprj2 files and .epro2 packages under root.

    ``.eprj3`` candidates point at the containing project directory; ``.eprj2``
    and ``.epro2`` candidates point at the file.  Only ``.eprj3`` and ``.eprj2``
    are directly comparable (``.eprj2`` is converted first).
    """
    base = (root or Path.cwd()).resolve()
    found: dict[tuple[str, Path], ProjectCandidate] = {}

    for current, dirs, files in os.walk(base):
        current_path = Path(current)
        depth = len(current_path.relative_to(base).parts)
        if depth >= max_depth:
            dirs[:] = []
        dirs[:] = [
            name
            for name in dirs
            if name not in SKIP_DIRS and not name.startswith(".")
        ]

        for name in files:
            path = current_path / name
            suffix = path.suffix.lower()
            if suffix == ".eprj3":
                project_dir = path.parent
                key = ("eprj3", project_dir.resolve())
                found[key] = ProjectCandidate(
                    index=0,
                    label=project_dir.name or path.stem,
                    path=project_dir,
                    format="eprj3",
                    supported=True,
                    note="工程目录",
                    source=source_label(project_dir),
                )
            elif suffix == ".eprj2":
                key = ("eprj2", path.resolve())
                found[key] = ProjectCandidate(
                    index=0,
                    label=path.stem,
                    path=path,
                    format="eprj2",
                    supported=True,
                    note="SQLite 单文件，自动转换",
                )
            elif suffix == ".epro2":
                key = ("epro2", path.resolve())
                found[key] = ProjectCandidate(
                    index=0,
                    label=path.stem,
                    path=path,
                    format="epro2",
                    supported=False,
                    note="打包工程，需先提取 PCB",
                )

    ordered = sorted(
        found.values(),
        key=lambda item: (
            item.path.relative_to(base).as_posix().casefold(),
            item.format,
        ),
    )
    return [
        ProjectCandidate(
            index=index,
            label=item.label,
            path=item.path,
            format=item.format,
            supported=item.supported,
            note=item.note,
            source=item.source,
        )
        for index, item in enumerate(ordered, start=1)
    ]


def display_path(path: Path, root: Path | None = None) -> str:
    """Return a short path relative to root when possible."""
    base = (root or Path.cwd()).resolve()
    try:
        return path.resolve().relative_to(base).as_posix()
    except ValueError:
        return str(path)


def candidate_location(candidate: ProjectCandidate, root: Path | None = None) -> str:
    """Show a compact location; same-directory package files use 当前目录."""
    base = (root or Path.cwd()).resolve()
    if candidate.format in {"eprj2", "epro2"} and candidate.path.parent.resolve() == base:
        return "当前目录"
    return display_path(candidate.path, base)
