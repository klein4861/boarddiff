from collections import Counter
from dataclasses import dataclass, field

from boarddiff.diff import DiffResult
from boarddiff.model import Component, Project

CAP_KEYWORDS = (
    "cap",
    "capacitor",
    "电容",
    "µf",
    "uf",
    "nf",
    "pf",
    "tvs",
    "fuse",
    "保险",
)


@dataclass
class RiskFinding:
    rule: str
    severity: str
    message: str
    designators: list[str] = field(default_factory=list)


def analyze(
    result: DiffResult,
    old: Project | None = None,
    new: Project | None = None,
) -> list[RiskFinding]:
    findings: list[RiskFinding] = []

    removed_caps = [
        component
        for component in result.components.removed
        if _is_capacitor_like(component)
    ]
    if removed_caps:
        findings.append(
            RiskFinding(
                rule="R1",
                severity="high",
                message="电源去耦可能受影响，请人工确认",
                designators=[component.designator for component in removed_caps],
            )
        )

    footprint_changed = [
        change.designator
        for change in result.components.modified
        if "footprint" in change.fields
    ]
    if footprint_changed:
        findings.append(
            RiskFinding(
                rule="R2",
                severity="medium",
                message="封装变化",
                designators=footprint_changed,
            )
        )

    disconnected_nets = list(result.nets.removed)
    for item in result.nets.modified:
        if item.get("pins_removed"):
            disconnected_nets.append(item.get("name", ""))
    if disconnected_nets:
        findings.append(
            RiskFinding(
                rule="R3",
                severity="high",
                message="网络断开/引脚失连",
                designators=disconnected_nets,
            )
        )

    duplicated = _duplicated_designators(new)
    if duplicated:
        findings.append(
            RiskFinding(
                rule="R4",
                severity="high",
                message="位号重复",
                designators=duplicated,
            )
        )

    param_replaced = [
        change.designator
        for change in result.components.modified
        if "lcsc" in change.fields or "device_name" in change.fields
    ]
    if param_replaced:
        findings.append(
            RiskFinding(
                rule="R5",
                severity="medium",
                message="器件参数被替换",
                designators=param_replaced,
            )
        )

    return findings


def _is_capacitor_like(component: Component) -> bool:
    candidates = [component.device_name]
    candidates.extend(str(value) for value in (component.attrs or {}).values())
    return any(_hits_cap_keywords(text) for text in candidates)


def _hits_cap_keywords(text: str) -> bool:
    lowered = (text or "").lower()
    return any(keyword in lowered for keyword in CAP_KEYWORDS)


def _duplicated_designators(project: Project | None) -> list[str]:
    if project is None:
        return []
    counts = Counter(
        component.designator.strip()
        for schematic in project.schematics.values()
        for component in schematic.components
        if component.designator.strip()
    )
    return sorted(
        designator for designator, count in counts.items() if count > 1
    )
