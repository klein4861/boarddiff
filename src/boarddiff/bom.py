"""BOM 构建与对比。"""

from boarddiff.model import Project

BOM_FIELDS = ("lcsc", "device_name", "footprint", "page")


def build_bom(project: Project) -> dict[str, dict]:
    """遍历工程原理图元件，返回 designator -> 元件信息。"""
    bom: dict[str, dict] = {}
    for page, schematic in project.schematics.items():
        for component in schematic.components:
            designator = component.designator.strip()
            if not designator:
                continue
            bom[designator] = {
                "lcsc": component.lcsc,
                "device_name": component.device_name,
                "footprint": component.footprint,
                "page": page,
            }
    if not bom and project.pcb is not None:
        for component in project.pcb.components:
            designator = component.designator.strip()
            if not designator:
                continue
            bom[designator] = {
                "lcsc": component.lcsc,
                "device_name": component.device_name,
                "footprint": component.footprint,
                "page": "PCB",
            }
    return bom


def diff_bom(old: dict[str, dict], new: dict[str, dict]) -> list[dict]:
    """对比两个 BOM，返回 added/removed/modified 行。"""
    rows: list[dict] = []
    for designator in sorted(set(old) | set(new)):
        in_old = designator in old
        in_new = designator in new
        if in_new and not in_old:
            rows.append(
                {"designator": designator, "change": "added", "fields": {}}
            )
        elif in_old and not in_new:
            rows.append(
                {"designator": designator, "change": "removed", "fields": {}}
            )
        else:
            fields = _changed_fields(old[designator], new[designator])
            if fields:
                rows.append(
                    {
                        "designator": designator,
                        "change": "modified",
                        "fields": fields,
                    }
                )
    return rows


def _changed_fields(old: dict, new: dict) -> dict[str, tuple[str, str]]:
    fields: dict[str, tuple[str, str]] = {}
    for key in BOM_FIELDS:
        old_value = old.get(key, "")
        new_value = new.get(key, "")
        if old_value != new_value:
            fields[key] = (old_value, new_value)
    return fields
