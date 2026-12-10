import json
from pathlib import Path

from boarddiff.model import Component, Net, Pcb, Project, Schematic, Track, Via
from boarddiff.parser import parse_file

MM_PER_MIL = 0.0254


def load_project(path: str | Path) -> Project:
    root = Path(path)
    proj_file = next(root.glob("*.eprj3"))
    project = Project(name=proj_file.stem)

    sch_dir = root / "sch"
    if sch_dir.exists():
        for sch_file in sorted(sch_dir.glob("*.esch2")):
            result = parse_file(sch_file)
            project.parse_warnings += result.warnings
            project.schematics[sch_file.stem] = _build_schematic(sch_file.stem, result.records)

    pcb_dir = root / "pcb"
    if pcb_dir.exists():
        pcb = Pcb()
        for pcb_file in sorted(pcb_dir.glob("*.epcb2")):
            result = parse_file(pcb_file)
            project.parse_warnings += result.warnings
            project.pcb_files.append(f"pcb/{pcb_file.name}")
            _fill_pcb(pcb, result.records)
        project.pcb = pcb

    return project


def _build_schematic(name: str, records: list) -> Schematic:
    schematic = Schematic(name=name)
    component_by_id: dict[str, Component] = {}
    wire_names: dict[str, str] = {}
    wire_lines: dict[str, list] = {}

    for record in records:
        if record.type == "COMPONENT":
            payload = record.payload
            component = Component(designator="")
            attrs = payload.get("attrs") or {}
            component.device_name = _json_uuid(attrs.get("DeviceName"))
            component.footprint = _json_uuid(attrs.get("FootprintName"))
            if "x" in payload:
                component.attrs["x"] = payload["x"]
            if "y" in payload:
                component.attrs["y"] = payload["y"]
            component_by_id[record.id] = component
            schematic.components.append(component)
        elif record.type == "WIRE":
            wire_names[record.id] = str(record.payload.get("name", ""))
            wire_lines.setdefault(record.id, [])
        elif record.type == "LINE":
            line_group = str(record.payload.get("lineGroup", ""))
            wire_lines.setdefault(line_group, []).append(record)

    for record in records:
        if record.type != "ATTR":
            continue
        payload = record.payload
        parent_id = str(payload.get("parentId", ""))
        key = str(payload.get("key", ""))
        value = payload.get("value")
        if parent_id in component_by_id:
            component = component_by_id[parent_id]
            if key == "Designator":
                component.designator = str(value)
            elif key == "LCSC":
                component.lcsc = str(value)
            else:
                component.attrs[key] = value
        elif parent_id in wire_names:
            if key == "NET":
                wire_names[parent_id] = str(value)

    net_names: set[str] = set()
    for wire_name in wire_names.values():
        if wire_name:
            net_names.add(wire_name)
    for record in records:
        if record.type == "NET":
            net_name = record.payload.get("name")
            if net_name:
                net_names.add(str(net_name))

    schematic.nets = [Net(name=net_name) for net_name in sorted(net_names)]
    schematic._lines_by_wire = wire_lines
    return schematic


def _json_uuid(value) -> str:
    if not isinstance(value, str):
        return ""
    try:
        data = json.loads(value)
    except (json.JSONDecodeError, TypeError):
        return ""
    if not isinstance(data, dict):
        return ""
    uuid = data.get("uuid", "")
    return str(uuid) if uuid else ""


def _fill_pcb(pcb: Pcb, records: list) -> None:
    for record in records:
        payload = record.payload
        if record.type == "LINE":
            pcb.tracks.append(Track(
                net=str(payload.get("netName", "")),
                layer=int(payload.get("layerId", 0)),
                width_mm=float(payload.get("width", 0)) * MM_PER_MIL,
                x1=float(payload.get("startX", 0)) * MM_PER_MIL,
                y1=float(payload.get("startY", 0)) * MM_PER_MIL,
                x2=float(payload.get("endX", 0)) * MM_PER_MIL,
                y2=float(payload.get("endY", 0)) * MM_PER_MIL,
            ))
        elif record.type == "VIA":
            pcb.vias.append(Via(
                net=str(payload.get("netName", "")),
                x=float(payload.get("x", 0)) * MM_PER_MIL,
                y=float(payload.get("y", 0)) * MM_PER_MIL,
                dia_mm=float(payload.get("diameter", 0)) * MM_PER_MIL,
                hole_mm=float(payload.get("holeDiameter", 0)) * MM_PER_MIL,
            ))
