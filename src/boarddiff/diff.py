from collections import Counter, defaultdict
from dataclasses import dataclass, field

from boarddiff.match import match_components
from boarddiff.model import Component, Net, Pcb, Project, Track, Via


@dataclass
class Change:
    kind: str
    designator: str
    fields: dict[str, tuple[str, str]] = field(default_factory=dict)


@dataclass
class ComponentDiff:
    added: list[Component] = field(default_factory=list)
    removed: list[Component] = field(default_factory=list)
    modified: list[Change] = field(default_factory=list)


@dataclass
class NetDiff:
    added: list[str] = field(default_factory=list)
    removed: list[str] = field(default_factory=list)
    modified: list[dict] = field(default_factory=list)


@dataclass
class PcbDiff:
    tracks_added: int = 0
    tracks_removed: int = 0
    vias_added: int = 0
    vias_removed: int = 0
    net_stats: dict[str, tuple[int, int]] = field(default_factory=dict)  # net -> (added, removed)


@dataclass
class DiffResult:
    components: ComponentDiff
    nets: NetDiff
    pcb: PcbDiff
    files_added: list[str] = field(default_factory=list)
    files_removed: list[str] = field(default_factory=list)
    parse_warnings: list[str] = field(default_factory=list)


def diff_projects(old: Project, new: Project) -> DiffResult:
    old_files = _project_files(old)
    new_files = _project_files(new)
    return DiffResult(
        components=diff_components(
            _collect_components(old),
            _collect_components(new),
        ),
        nets=diff_nets(_collect_nets(old), _collect_nets(new)),
        pcb=diff_pcb(old.pcb, new.pcb),
        files_added=sorted(new_files - old_files),
        files_removed=sorted(old_files - new_files),
        parse_warnings=list(old.parse_warnings) + list(new.parse_warnings),
    )


def _project_files(project: Project) -> set[str]:
    files = {f"sch/{name}.esch2" for name in project.schematics}
    files.update(project.pcb_files)
    return files


def _collect_components(project: Project) -> list[Component]:
    designator_counts = Counter(
        component.designator.strip()
        for schematic in project.schematics.values()
        for component in schematic.components
        if component.designator.strip()
    )
    duplicated = {
        designator
        for designator, count in designator_counts.items()
        if count > 1
    }

    components: list[Component] = []
    for page in sorted(project.schematics):
        for component in project.schematics[page].components:
            clone = Component(
                designator=component.designator,
                lcsc=component.lcsc,
                device_name=component.device_name,
                footprint=component.footprint,
                page=page,
                attrs=dict(component.attrs),
                uuid=component.uuid,
            )
            if component.designator.strip() in duplicated:
                clone.designator = f"{page}:{component.designator}"
            components.append(clone)
    if not components and project.pcb is not None:
        for component in project.pcb.components:
            components.append(
                Component(
                    designator=component.designator,
                    lcsc=component.lcsc,
                    device_name=component.device_name,
                    footprint=component.footprint,
                    page="PCB",
                    attrs=dict(component.attrs),
                    uuid=component.uuid,
                )
            )
    return components


def _collect_nets(project: Project) -> list[Net]:
    nets: list[Net] = []
    for page in sorted(project.schematics):
        nets.extend(project.schematics[page].nets)
    return nets


def diff_components(old: list[Component], new: list[Component]) -> ComponentDiff:
    result = ComponentDiff()

    for pair in match_components(old, new):
        if pair.old is None:
            result.added.append(new[pair.new])
        elif pair.new is None:
            result.removed.append(old[pair.old])
        else:
            old_component = old[pair.old]
            new_component = new[pair.new]
            fields = _changed_fields(old_component, new_component)
            if fields:
                result.modified.append(
                    Change(
                        kind="modified",
                        designator=new_component.designator
                        or old_component.designator,
                        fields=fields,
                    )
                )

    return result


def diff_nets(old: list[Net], new: list[Net]) -> NetDiff:
    result = NetDiff()
    old_nets = _net_pins(old)
    new_nets = _net_pins(new)

    result.added = sorted(new_nets.keys() - old_nets.keys())
    result.removed = sorted(old_nets.keys() - new_nets.keys())

    for name in sorted(old_nets.keys() & new_nets.keys()):
        pins_added = new_nets[name] - old_nets[name]
        pins_removed = old_nets[name] - new_nets[name]
        if pins_added or pins_removed:
            result.modified.append(
                {
                    "name": name,
                    "pins_added": sorted(pins_added),
                    "pins_removed": sorted(pins_removed),
                }
            )

    return result


def diff_pcb(old: Pcb | None, new: Pcb | None) -> PcbDiff:
    result = PcbDiff()
    old_tracks = {_track_key(track) for track in (old.tracks if old else [])}
    new_tracks = {_track_key(track) for track in (new.tracks if new else [])}
    old_vias = {_via_key(via) for via in (old.vias if old else [])}
    new_vias = {_via_key(via) for via in (new.vias if new else [])}

    tracks_added = new_tracks - old_tracks
    tracks_removed = old_tracks - new_tracks
    vias_added = new_vias - old_vias
    vias_removed = old_vias - new_vias

    result.tracks_added = len(tracks_added)
    result.tracks_removed = len(tracks_removed)
    result.vias_added = len(vias_added)
    result.vias_removed = len(vias_removed)

    stats: dict[str, list[int]] = defaultdict(lambda: [0, 0])
    for key in tracks_removed | vias_removed:
        stats[key[0]][1] += 1
    for key in tracks_added | vias_added:
        stats[key[0]][0] += 1
    result.net_stats = {
        net: (added, removed)
        for net, (added, removed) in sorted(stats.items())
    }

    return result


def _net_pins(nets: list[Net]) -> dict[str, set[tuple[str, str]]]:
    result: dict[str, set[tuple[str, str]]] = {}
    for net in nets:
        result.setdefault(net.name, set()).update(net.pins)
    return result


def _track_key(track: Track) -> tuple:
    return (
        track.net,
        track.layer,
        round(track.x1, 2),
        round(track.y1, 2),
        round(track.x2, 2),
        round(track.y2, 2),
        round(track.width_mm, 3),
    )


def _via_key(via: Via) -> tuple:
    return (via.net, round(via.x, 2), round(via.y, 2), round(via.dia_mm, 3))


def _changed_fields(
    old: Component, new: Component
) -> dict[str, tuple[str, str]]:
    fields: dict[str, tuple[str, str]] = {}

    for name in ("lcsc", "device_name", "footprint"):
        old_value = getattr(old, name)
        new_value = getattr(new, name)
        if old_value != new_value:
            fields[name] = (str(old_value), str(new_value))

    old_attrs = old.attrs or {}
    new_attrs = new.attrs or {}
    for key in sorted(old_attrs.keys() | new_attrs.keys(), key=str):
        old_value = old_attrs.get(key)
        new_value = new_attrs.get(key)
        if old_value != new_value:
            fields[f"attrs.{key}"] = (
                _attr_text(old_attrs, key),
                _attr_text(new_attrs, key),
            )

    return fields


def _attr_text(attrs: dict, key) -> str:
    return str(attrs[key]) if key in attrs else ""
