import json
from dataclasses import dataclass, field
from pathlib import Path

KNOWN_TYPES = {"DOCHEAD", "META", "CANVAS", "COMPONENT", "ATTR", "LINE", "WIRE", "BUS", "NET",
               "NET_FLAG", "JUNCTION", "PIN", "TEXT", "ARC", "CIRCLE", "RECT",
               "POLY", "BEZIER", "BUSENTRY", "VIA", "PAD", "POUR", "FILL",
               "REGION", "LAYER", "TRACK", "PAD_NET", "FOOTPRINT_NET", "POURED",
               "TEARDROP", "RULE", "RULE_TEMPLATE", "RULE_SELECTOR",
               "PRIMITIVE", "LAYER_PHYS", "LAYER_FILL", "ACTIVE_LAYER",
               "SILK_OPTS", "PANELIZE", "STRING", "FONT", "ELE_PLACEHOLDER",
               "META_MODIFY", "DELETE_DOC", "PART", "OBJ", "TABLE", "IMAGE",
               "BLOB", "SCH", "SCH_PAGE", "PCB", "BOARD", "CONFIG", "DEVICE",
               "SYMBOL", "FOOTPRINT", "SIMULATION", "PREFERENCE"}


@dataclass
class LineRecord:
    type: str
    ticket: int
    id: str
    payload: dict
    raw: str
    line_no: int


@dataclass
class ParseResult:
    records: list[LineRecord] = field(default_factory=list)
    skipped: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


def parse_text(text: str) -> ParseResult:
    result = ParseResult()
    for line_no, raw in enumerate(text.splitlines(), 1):
        if not raw.strip():
            continue
        record = _parse_line(raw, line_no)
        if record is None:
            result.skipped.append(raw)
            result.warnings.append(f"line {line_no}: 跳过无法解析的行")
        else:
            result.records.append(record)
            if record.type not in KNOWN_TYPES:
                result.warnings.append(f"line {line_no}: 未知行类型 {record.type}，透传保留")
    return result


def _parse_line(raw: str, line_no: int) -> LineRecord | None:
    content = raw.rstrip("\n").rstrip("|")
    head, sep, body = content.partition("||")
    if not sep:
        return None
    try:
        shell = json.loads(head)
        payload = json.loads(body)
        if not isinstance(shell, dict) or not isinstance(payload, dict):
            return None
        ticket = int(shell.get("ticket", 0))
    except (json.JSONDecodeError, TypeError, ValueError, OverflowError):
        return None
    return LineRecord(type=str(shell.get("type", "")), ticket=ticket,
                      id=str(shell.get("id", "")), payload=payload, raw=raw, line_no=line_no)


def parse_file(path: Path) -> ParseResult:
    return parse_text(path.read_text(encoding="utf-8"))
