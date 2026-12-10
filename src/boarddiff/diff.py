from dataclasses import dataclass, field

from boarddiff.match import match_components
from boarddiff.model import Component, Net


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


def _net_pins(nets: list[Net]) -> dict[str, set[tuple[str, str]]]:
    result: dict[str, set[tuple[str, str]]] = {}
    for net in nets:
        result.setdefault(net.name, set()).update(net.pins)
    return result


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
