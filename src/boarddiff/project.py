import json
import math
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
        for sch_file in sorted(sch_dir.rglob("*.esch2")):
            result = parse_file(sch_file)
            project.parse_warnings += result.warnings
            name = sch_file.stem
            if name in project.schematics:
                name = f"{sch_file.parent.name}:{name}"
            project.schematics[name] = _build_schematic(name, result.records)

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
            component.uuid = _json_uuid(attrs.get("DeviceName"))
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
    _assign_net_pins(schematic, wire_names, wire_lines)
    schematic._lines_by_wire = wire_lines
    return schematic


def _assign_net_pins(
    schematic: Schematic,
    wire_names: dict[str, str],
    wire_lines: dict[str, list],
) -> None:
    components = [
        component for component in schematic.components if component.designator.strip()
    ]
    net_pins: dict[str, set[tuple[str, str]]] = {}

    for wire_id, lines in wire_lines.items():
        net_name = wire_names.get(wire_id, "")
        if not net_name:
            continue
        for line in lines:
            payload = line.payload
            points = (
                (payload.get("startX"), payload.get("startY")),
                (payload.get("endX"), payload.get("endY")),
            )
            for point in points:
                designator = _nearest_component(point, components)
                if designator:
                    net_pins.setdefault(net_name, set()).add((designator, "?"))

    for net in schematic.nets:
        net.pins = sorted(net_pins.get(net.name, set()))


def _nearest_component(
    point: tuple[object, object],
    components: list[Component],
) -> str | None:
    point_x = _as_float(point[0])
    point_y = _as_float(point[1])
    if point_x is None or point_y is None:
        return None

    best_designator: str | None = None
    best_distance: float | None = None
    for component in components:
        component_x = _as_float(component.attrs.get("x"))
        component_y = _as_float(component.attrs.get("y"))
        if component_x is None or component_y is None:
            continue
        distance = math.hypot(component_x - point_x, component_y - point_y)
        if distance <= 300 and (best_distance is None or distance < best_distance):
            best_distance = distance
            best_designator = component.designator.strip()
    return best_designator


def _as_float(value) -> float | None:
    try:
        result = float(value)
    except (TypeError, ValueError, OverflowError):
        return None
    if not math.isfinite(result):
        return None
    return result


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


def _first_float(payload: dict, *keys: str) -> float:
    for key in keys:
        value = payload.get(key)
        if value is not None:
            try:
                return float(value)
            except (TypeError, ValueError):
                continue
    return 0.0


def _fill_pcb(pcb: Pcb, records: list) -> None:
    pcb.components.extend(_pcb_components(records))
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
                x=_first_float(payload, "x", "centerX") * MM_PER_MIL,
                y=_first_float(payload, "y", "centerY") * MM_PER_MIL,
                dia_mm=_first_float(payload, "diameter", "viaDiameter") * MM_PER_MIL,
                hole_mm=_first_float(payload, "holeDiameter") * MM_PER_MIL,
            ))


def _pcb_components(records: list) -> list[Component]:
    attributes: dict[str, dict[str, object]] = {}
    for record in records:
        if record.type != "ATTR":
            continue
        parent_id = str(record.payload.get("parentId", ""))
        key = record.payload.get("key")
        if parent_id and key:
            attributes.setdefault(parent_id, {})[str(key)] = record.payload.get(
                "value"
            )

    components: list[Component] = []
    for record in records:
        if record.type != "COMPONENT":
            continue
        payload = record.payload
        attrs = attributes.get(record.id, {})
        component = Component(
            designator=str(attrs.get("Designator") or ""),
            lcsc=str(attrs.get("LCSC") or ""),
            device_name=str(attrs.get("Device") or attrs.get("DeviceName") or ""),
            footprint=str(attrs.get("Footprint") or ""),
            page="PCB",
            attrs=dict(attrs),
            uuid=str(attrs.get("Unique ID") or record.id),
        )
        if "x" in payload:
            component.attrs["x"] = payload["x"]
        if "y" in payload:
            component.attrs["y"] = payload["y"]
        components.append(component)
    return components
