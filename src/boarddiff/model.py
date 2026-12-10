from dataclasses import dataclass, field


@dataclass
class Component:
    designator: str
    lcsc: str = ""
    device_name: str = ""
    footprint: str = ""
    page: str = ""
    attrs: dict = field(default_factory=dict)
    uuid: str = ""


@dataclass
class Net:
    name: str
    pins: list[tuple[str, str]] = field(default_factory=list)  # (designator, pinName)


@dataclass
class Schematic:
    name: str
    components: list[Component] = field(default_factory=list)
    nets: list[Net] = field(default_factory=list)


@dataclass
class Track:
    net: str
    layer: int
    width_mm: float
    x1: float; y1: float; x2: float; y2: float


@dataclass
class Via:
    net: str
    x: float; y: float
    dia_mm: float; hole_mm: float


@dataclass
class Pcb:
    tracks: list[Track] = field(default_factory=list)
    vias: list[Via] = field(default_factory=list)
    components: list[Component] = field(default_factory=list)


@dataclass
class Project:
    name: str
    schematics: dict[str, Schematic] = field(default_factory=dict)
    pcb: Pcb | None = None
    pcb_files: list[str] = field(default_factory=list)
    parse_warnings: list[str] = field(default_factory=list)
