# boarddiff 实施计划（Implementation Plan）

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 构建 `boarddiff`——对嘉立创 EDA `.eprj3` 工程做语义级 Diff、变更审查与 CI 门禁的 Python 命令行工具。

**Architecture:** 单一 Python 包、分层管线：行式 JSON 解析 → 语义模型 → 身份匹配 → 四域 diff → 风险规则 / 回归检查 → 三格式报告。全程只读工程文件，零 LLM 依赖。

**Tech Stack:** Python 3.10+；`typer`（CLI）、`rich`（终端渲染）、`requests`（LCSC 模块，可选安装）；`pytest` 测试；官方 `lceda-pro format.validate` 合法性门禁。

**Spec:** `docs/specs/2026-12-09-boarddiff-design.md`

**阶段划分:** Phase A（Task 1–9）对应 spec P0，保证可交付；Phase B（Task 10–14）对应 spec P1，冲奖创新。

## Global Constraints

- Python 3.10+；运行时依赖仅 `typer`、`rich`，`requests` 仅在启用 LCSC 功能时要求。
- 只读源工程；报告仅写用户指定输出路径；不修改任何 `.eprj3` 内容。
- 解析容错：坏行跳过并计入统计，绝不整盘失败；未知行类型透传并在报告警告区列出。
- 单位换算：原理图坐标单位 0.01 inch、PCB 坐标单位 mil；所有报告展示统一换算为 mm（保留 3 位小数）。
- 编码 UTF-8；`.esch2` / `.epcb2` 行终止符 LF；每行格式 `{外壳}||{载荷}|`，外壳键序 `type → ticket → id`。
- 提交信息格式：`feat:` / `fix:` / `test:` / `docs:` + 中文简述；每个 Task 结束至少一次 commit。
- 所有命令在 `D:\嘉立创EDA工具生态赛` 根目录运行；测试用 `pytest` 运行。
- check 模块（Task 11）的规则以本计划“文件级可实现”版本为准：C1 单引脚网络、C2 位号缺失/重复、C3 网络名为空、C4 元件缺 LCSC 号、C5 可选 `sch_Drc.check` boolean 门禁（需 `--with-editor`）。

---

### Task 1: 项目脚手架与 CLI 骨架

**Files:**
- Create: `pyproject.toml`、`.gitignore`、`LICENSE`、`src/boarddiff/__init__.py`、`src/boarddiff/cli.py`、`src/boarddiff/errors.py`、`tests/test_cli.py`

**Interfaces:**
- Produces: `boarddiff.errors.BoarddiffError(Exception)`；`boarddiff.cli.app`（`typer.Typer`，入口命令 `diff` 占位）；`boarddiff --version` 输出 `0.1.0`。

- [ ] **Step 1: 写失败测试** `tests/test_cli.py`

```python
from typer.testing import CliRunner
from boarddiff.cli import app

runner = CliRunner()

def test_version():
    result = runner.invoke(app, ["--version"])
    assert result.exit_code == 0
    assert "0.1.0" in result.stdout

def test_help_lists_diff():
    result = runner.invoke(app, ["--help"])
    assert result.exit_code == 0
    assert "diff" in result.stdout
```

- [ ] **Step 2: 确认失败** 运行 `pytest tests/test_cli.py -v`，预期 FAIL（ModuleNotFoundError）。

- [ ] **Step 3: 实现** 写入 `pyproject.toml`：

```toml
[project]
name = "boarddiff"
version = "0.1.0"
description = "嘉立创EDA .eprj3 工程语义 Diff 与变更审查工具"
requires-python = ">=3.10"
dependencies = ["typer>=0.12", "rich>=13"]

[project.optional-dependencies]
lcsc = ["requests>=2.31"]

[project.scripts]
boarddiff = "boarddiff.cli:app"

[build-system]
requires = ["setuptools>=68"]
build-backend = "setuptools.build_meta"

[tool.setuptools.packages.find]
where = ["src"]

[tool.pytest.ini_options]
testpaths = ["tests"]
```

`src/boarddiff/errors.py`：

```python
class BoarddiffError(Exception):
    """boarddiff 面向用户的错误基类，message 直接展示。"""
```

`src/boarddiff/cli.py`：

```python
import importlib.metadata

import typer

from boarddiff.errors import BoarddiffError

app = typer.Typer(name="boarddiff", help="嘉立创EDA .eprj3 工程语义 Diff 与变更审查工具")


def _version_callback(value: bool) -> None:
    if value:
        typer.echo(importlib.metadata.version("boarddiff"))
        raise typer.Exit()


@app.callback()
def main(
    version: bool = typer.Option(False, "--version", callback=_version_callback, is_eager=True),
) -> None:
    """boarddiff 命令行入口。"""


@app.command()
def diff() -> None:
    """对比两个工程并输出变更报告（Task 8 实现）。"""
    raise BoarddiffError("diff 命令将在 Task 8 实现")
```

`.gitignore`：`__pycache__/`、`*.egg-info/`、`.pytest_cache/`、`dist/`、`.venv/`。`LICENSE` 用 MIT 全文。

- [ ] **Step 4: 验证通过** `pip install -e .` 后运行 `pytest tests/test_cli.py -v`，预期 PASS；`boarddiff --version` 输出 `0.1.0`。

- [ ] **Step 5: 提交** `git add -A && git commit -m "feat: 项目脚手架与 CLI 骨架"`

---

### Task 2: 行式 JSON 解析器

**Files:**
- Create: `src/boarddiff/parser.py`、`tests/test_parser.py`

**Interfaces:**
- Consumes: 无。
- Produces:

```python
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
    records: list[LineRecord]
    skipped: list[str]        # 无法解析的坏行原文
    warnings: list[str]

def parse_text(text: str) -> ParseResult
def parse_file(path: Path) -> ParseResult
```

- [ ] **Step 1: 写失败测试** `tests/test_parser.py`

```python
from boarddiff.parser import parse_text

def test_parse_single_line():
    line = '{"type":"ATTR","ticket":2,"id":"a1b2c3"}||{"key":"Designator","value":"R1"}|'
    result = parse_text(line + "\n")
    assert len(result.records) == 1
    rec = result.records[0]
    assert (rec.type, rec.ticket, rec.id) == ("ATTR", 2, "a1b2c3")
    assert rec.payload["key"] == "Designator"
    assert rec.line_no == 1

def test_bad_line_skipped_with_warning():
    result = parse_text("not-json-at-all\n")
    assert result.records == []
    assert len(result.skipped) == 1
    assert result.warnings == ["line 1: 跳过无法解析的行"]

def test_unknown_type_warns_but_keeps():
    line = '{"type":"MYSTERY","ticket":1,"id":"x1"}||{"a":1}|'
    result = parse_text(line + "\n")
    assert len(result.records) == 1
    assert result.warnings == ["line 1: 未知行类型 MYSTERY，透传保留"]
```

- [ ] **Step 2: 确认失败** `pytest tests/test_parser.py -v`，预期 FAIL。

- [ ] **Step 3: 实现** `src/boarddiff/parser.py` 核心：

```python
import json
from dataclasses import dataclass, field
from pathlib import Path

KNOWN_TYPES = {"META", "CANVAS", "COMPONENT", "ATTR", "LINE", "WIRE", "BUS", "NET",
               "NET_FLAG", "JUNCTION", "PIN", "TEXT", "ARC", "CIRCLE", "RECT",
               "POLY", "BEZIER", "BUSENTRY", "VIA", "PAD", "POUR", "FILL",
               "REGION", "LAYER", "TRACK", "PAD_NET", "FOOTPRINT_NET", "POURED"}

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
    except json.JSONDecodeError:
        return None
    if not isinstance(shell, dict) or not isinstance(payload, dict):
        return None
    return LineRecord(type=str(shell.get("type", "")), ticket=int(shell.get("ticket", 0)),
                      id=str(shell.get("id", "")), payload=payload, raw=raw, line_no=line_no)

def parse_file(path: Path) -> ParseResult:
    return parse_text(path.read_text(encoding="utf-8"))
```

- [ ] **Step 4: 验证通过** `pytest tests/test_parser.py -v`，预期 PASS。

- [ ] **Step 5: 提交** `git add -A && git commit -m "feat: 行式 JSON 解析器（坏行容错、未知类型透传）"`

---

### Task 3: 语义模型与工程加载

**Files:**
- Create: `src/boarddiff/model.py`、`src/boarddiff/project.py`、`tests/test_project.py`、`tests/fixtures/basic/`（最小工程）

**Interfaces:**
- Consumes: `parser.parse_file`。
- Produces:

```python
# model.py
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
    parse_warnings: list[str] = field(default_factory=list)

# project.py
def load_project(path: str | Path) -> Project
```

- [ ] **Step 1: 创建最小 fixture 工程** `tests/fixtures/basic/`，目录结构：

```
Basic.eprj3
sch/SCH_1.esch2
pcb/PCB.epcb2
```

`Basic.eprj3`（元数据）：

```
{"type":"META","ticket":1,"id":"META"}||{"name":"Basic","uuid":"0000000000000001","version":"3.0"}|
```

`sch/SCH_1.esch2`（2 元件 + 1 网络：R1 的 1 脚与 C1 的 1 脚连 VCC）：

```
{"type":"COMPONENT","ticket":1,"id":"c001"}||{"attrs":{"DeviceName":"{\"uuid\":\"d001\"}","FootprintName":"{\"uuid\":\"f001\"}"},"x":100,"y":100,"rotation":0}|
{"type":"ATTR","ticket":2,"id":"c001a1"}||{"key":"Designator","value":"R1","parentId":"c001"}|
{"type":"ATTR","ticket":3,"id":"c001a2"}||{"key":"LCSC","value":"C25804","parentId":"c001"}|
{"type":"COMPONENT","ticket":4,"id":"c002"}||{"attrs":{"DeviceName":"{\"uuid\":\"d002\"}","FootprintName":"{\"uuid\":\"f002\"}"},"x":300,"y":100,"rotation":0}|
{"type":"ATTR","ticket":5,"id":"c002a1"}||{"key":"Designator","value":"C1","parentId":"c002"}|
{"type":"ATTR","ticket":6,"id":"c002a2"}||{"key":"LCSC","value":"C14663","parentId":"c002"}|
{"type":"WIRE","ticket":7,"id":"w001"}||{"name":"VCC"}|
{"type":"LINE","ticket":8,"id":"l001"}||{"startX":120,"startY":100,"endX":280,"endY":100,"lineGroup":"w001"}|
{"type":"ATTR","ticket":9,"id":"w001a1"}||{"key":"NET","value":"VCC","parentId":"w001"}|
{"type":"NET","ticket":10,"id":"[\"NET\",\"VCC\"]"}||{"name":"VCC"}|
```

`pcb/PCB.epcb2`（1 走线 + 1 过孔，PCB 单位 mil）：

```
{"type":"COMPONENT","ticket":1,"id":"pc001"}||{"attrs":{"Designator":"R1"},"x":1000,"y":1000}|
{"type":"LINE","ticket":2,"id":"t001"}||{"netName":"VCC","layerId":1,"width":10,"startX":0,"startY":0,"endX":1000,"endY":0}|
{"type":"VIA","ticket":3,"id":"v001"}||{"netName":"VCC","x":1000,"y":0,"holeDiameter":12,"diameter":24}|
```

> 注：fixture 字段名以官方 `lceda-pro doc format --class-name TMSchComponent / TSchAttr / TSchLine / TMPcbComponent / TPcbLine / TPcbVia` 输出为准校准；创建后必须通过 Task 9 的 `format.validate` 真机校验。

- [ ] **Step 2: 写失败测试** `tests/test_project.py`

```python
from pathlib import Path

import pytest

from boarddiff.project import load_project

FIXTURE = Path(__file__).parent / "fixtures" / "basic"

def test_load_project_components():
    project = load_project(FIXTURE)
    assert project.name == "Basic"
    sch = project.schematics["SCH_1"]
    by_des = {c.designator: c for c in sch.components}
    assert set(by_des) == {"R1", "C1"}
    assert by_des["R1"].lcsc == "C25804"

def test_load_project_nets():
    project = load_project(FIXTURE)
    nets = {n.name: n for n in project.schematics["SCH_1"].nets}
    assert "VCC" in nets

def test_load_project_pcb_units_mm():
    project = load_project(FIXTURE)
    assert project.pcb is not None
    track = project.pcb.tracks[0]
    assert track.width_mm == pytest.approx(10 * 0.0254, abs=1e-6)  # 10 mil
    assert project.pcb.vias[0].dia_mm == pytest.approx(24 * 0.0254, abs=1e-6)
```

- [ ] **Step 3: 确认失败** `pytest tests/test_project.py -v`，预期 FAIL（ModuleNotFoundError）。

- [ ] **Step 4: 实现** `model.py` 按 Interfaces 定义；`project.py` 核心：

```python
import json
from pathlib import Path

from boarddiff.model import Component, Net, Pcb, Project, Schematic, Track, Via
from boarddiff.parser import parse_file

def load_project(path):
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
            _fill_pcb(pcb, result.records)
        project.pcb = pcb
    return project
```

实现细节：`_build_schematic` 按 `type` 分组——COMPONENT 的 `attrs.DeviceName`/`FootprintName` 为逐键 JSON 字符串，`json.loads` 后取 `uuid` 存 `device_name`/`footprint`；ATTR 按 `parentId` 归属到 COMPONENT（`Designator`/`LCSC` 提取到对应字段，其余入 `attrs`）；WIRE 的 ATTR `key=="NET"` 建立网络名，LINE 的 `lineGroup` 关联到 WIRE；NET 行 `name` 与 WIRE 网络名合并去重，`Net.pins` 本任务暂为空（Task 6 扩展引脚归属）。`_fill_pcb`：LINE → `Track`（单位 mil→mm，`width_mm = width * 0.0254`）；VIA → `Via`（`diameter`/`holeDiameter` 同理）。

- [ ] **Step 5: 验证通过** `pytest tests/test_project.py -v`，预期 PASS。

- [ ] **Step 6: 提交** `git add -A && git commit -m "feat: 语义模型与 .eprj3 工程加载（含最小 fixture）"`

---

### Task 4: 元件身份匹配

**Files:**
- Create: `src/boarddiff/match.py`、`tests/test_match.py`

**Interfaces:**
- Consumes: `model.Component`。
- Produces:

```python
@dataclass
class Pair:
    old: int | None   # 旧工程组件下标，None=新增
    new: int | None   # 新工程组件下标，None=删除
    method: str       # "designator" | "lcsc" | "position" | "unmatched"

def match_components(old: list[Component], new: list[Component]) -> list[Pair]
```

- [ ] **Step 1: 写失败测试** `tests/test_match.py`

```python
from boarddiff.match import match_components
from boarddiff.model import Component

def c(des="R1", lcsc="", x=0, y=0):
    return Component(designator=des, lcsc=lcsc, page="S1", attrs={"x": x, "y": y})

def test_match_by_designator():
    pairs = match_components([c("R1", "C25804", 100, 100)], [c("R1", "C25804", 100, 100)])
    assert len(pairs) == 1 and pairs[0].method == "designator"

def test_match_fallback_lcsc_when_renamed():
    pairs = match_components([c("R1", "C25804", 100, 100)], [c("R2", "C25804", 100, 100)])
    assert pairs[0].method == "lcsc" and pairs[0].old == 0 and pairs[0].new == 0

def test_match_fallback_position():
    pairs = match_components([c("R1", "", 100, 100)], [c("R9", "", 110, 105)])
    assert pairs[0].method == "position"

def test_added_and_removed():
    pairs = match_components([c("R1")], [c("R1"), c("C1")])
    methods = {p.method for p in pairs}
    assert "unmatched" in methods
```

- [ ] **Step 2: 确认失败** `pytest tests/test_match.py -v`，预期 FAIL。

- [ ] **Step 3: 实现** `match.py`：第一轮按位号双向唯一匹配；第二轮对剩余项按 LCSC 号唯一匹配；第三轮按坐标（曼哈顿距离 ≤ 500，互为唯一最近贪心匹配，距离并列时保守不配对）；剩余生成 `unmatched` 对（old-only 与 new-only）。

- [ ] **Step 4: 验证通过** `pytest tests/test_match.py -v`，预期 PASS。

- [ ] **Step 5: 提交** `git add -A && git commit -m "feat: 元件身份匹配降级链（位号→LCSC→位置）"`

---

### Task 5: 元件级 Diff

**Files:**
- Create: `src/boarddiff/diff.py`、`tests/test_diff.py`

**Interfaces:**
- Consumes: `match.match_components`、`model.Component`。
- Produces:

```python
@dataclass
class Change:
    kind: str                      # "added" | "removed" | "modified"
    designator: str
    fields: dict[str, tuple[str, str]] = field(default_factory=dict)  # field -> (old, new)

@dataclass
class ComponentDiff:
    added: list[Component] = field(default_factory=list)
    removed: list[Component] = field(default_factory=list)
    modified: list[Change] = field(default_factory=list)

def diff_components(old: list[Component], new: list[Component]) -> ComponentDiff
```

- [ ] **Step 1: 写失败测试** `tests/test_diff.py`

```python
from boarddiff.diff import diff_components
from boarddiff.model import Component

def c(des, lcsc="C1", dev="R0805", fp="R0805"):
    return Component(designator=des, lcsc=lcsc, device_name=dev, footprint=fp, page="S1")

def test_added_removed():
    d = diff_components([c("R1")], [c("R1"), c("C1", lcsc="C2", dev="CAP")])
    assert d.added[0].designator == "C1"
    d2 = diff_components([c("R1"), c("C1")], [c("R1")])
    assert d2.removed[0].designator == "C1"

def test_modified_fields():
    old = c("R1", lcsc="C25804")
    new = c("R1", lcsc="C25804", dev="R0603", fp="R0603")
    d = diff_components([old], [new])
    assert len(d.modified) == 1
    assert d.modified[0].fields["device_name"] == ("R0805", "R0603")
```

- [ ] **Step 2: 确认失败** `pytest tests/test_diff.py -v`，预期 FAIL。

- [ ] **Step 3: 实现**：`diff_components` 调用 `match_components`；`Pair.old is None` → added，`Pair.new is None` → removed；配对项比较字段 `lcsc`、`device_name`、`footprint`、`attrs`，有差异生成 `modified`，`fields` 仅记录差异键。

- [ ] **Step 4: 验证通过**
- [ ] **Step 5: 提交** `git add -A && git commit -m "feat: 元件级 diff（增删改 + 字段级差异）"`

---

### Task 6: 网络级 Diff

**Files:**
- Modify: `src/boarddiff/diff.py`；Create: `tests/test_diff_nets.py`

**Interfaces:**
- Consumes: `model.Net`。
- Produces:

```python
@dataclass
class NetDiff:
    added: list[str] = field(default_factory=list)
    removed: list[str] = field(default_factory=list)
    modified: list[dict] = field(default_factory=list)
    # modified 元素: {"name": str, "pins_added": [(designator, pin)], "pins_removed": [(designator, pin)]}

def diff_nets(old: list[Net], new: list[Net]) -> NetDiff
```

- [ ] **Step 1: 写失败测试** `tests/test_diff_nets.py`

```python
from boarddiff.diff import diff_nets
from boarddiff.model import Net

def test_net_added_and_removed():
    d = diff_nets([Net("VCC", [("R1", "1")])], [Net("VCC", [("R1", "1")]), Net("GND", [("R1", "2")])])
    assert d.added == ["GND"]
    d2 = diff_nets([Net("VCC", []), Net("GND", [])], [Net("VCC", [])])
    assert d2.removed == ["GND"]

def test_pin_changes():
    old = [Net("VCC", [("R1", "1"), ("C1", "1")])]
    new = [Net("VCC", [("C1", "1")])]
    d = diff_nets(old, new)
    assert d.modified[0]["name"] == "VCC"
    assert d.modified[0]["pins_removed"] == [("R1", "1")]
```

- [ ] **Step 2: 确认失败**
- [ ] **Step 3: 实现**：按 `name` 建立集合；同名网络比较 `pins` 集合差。

- [ ] **Step 4: 验证通过**
- [ ] **Step 5: 提交** `git add -A && git commit -m "feat: 网络级 diff（增删网、引脚变化）"`

---

### Task 7: PCB 级 Diff

**Files:**
- Modify: `src/boarddiff/diff.py`；Create: `tests/test_diff_pcb.py`

**Interfaces:**
- Consumes: `model.Pcb`。
- Produces:

```python
@dataclass
class PcbDiff:
    tracks_added: int = 0
    tracks_removed: int = 0
    vias_added: int = 0
    vias_removed: int = 0
    net_stats: dict[str, tuple[int, int]] = field(default_factory=dict)  # net -> (added, removed)

def diff_pcb(old: Pcb | None, new: Pcb | None) -> PcbDiff
```

- [ ] **Step 1: 写失败测试** `tests/test_diff_pcb.py`

```python
from boarddiff.diff import diff_pcb
from boarddiff.model import Pcb, Track, Via

def test_track_via_counts():
    old = Pcb(tracks=[Track("VCC", 1, 0.254, 0, 0, 100, 0)], vias=[Via("VCC", 100, 0, 0.6, 0.3)])
    new = Pcb(tracks=[], vias=[Via("VCC", 100, 0, 0.6, 0.3)])
    d = diff_pcb(old, new)
    assert (d.tracks_removed, d.tracks_added) == (1, 0)
    assert d.vias_added == 0
    assert d.net_stats["VCC"] == (0, 1)

def test_none_pcb():
    d = diff_pcb(None, None)
    assert d.tracks_added == 0
```

- [ ] **Step 2: 确认失败**
- [ ] **Step 3: 实现**：走线几何键 `(net, layer, round(x1,2), round(y1,2), round(x2,2), round(y2,2), round(width_mm,3))`，过孔键 `(net, round(x,2), round(y,2), round(dia_mm,3))`，集合差统计；`net_stats` 按网络汇总增删条数。

- [ ] **Step 4: 验证通过**
- [ ] **Step 5: 提交** `git add -A && git commit -m "feat: PCB 级 diff（走线/过孔几何比对与网络统计）"`
---

### Task 8: 汇总 Diff 与三格式报告、diff 命令

**Files:**
- Create: `src/boarddiff/report.py`、`tests/test_report.py`、`tests/test_cli_diff.py`；Modify: `src/boarddiff/cli.py`、`src/boarddiff/diff.py`

**Interfaces:**
- Consumes: Task 3/5/6/7 的模型与 diff 函数、`project.load_project`。
- Produces:

```python
# diff.py 追加
@dataclass
class DiffResult:
    components: ComponentDiff
    nets: NetDiff
    pcb: PcbDiff
    files_added: list[str] = field(default_factory=list)
    files_removed: list[str] = field(default_factory=list)
    parse_warnings: list[str] = field(default_factory=list)

def diff_projects(old: Project, new: Project) -> DiffResult

# report.py
def render_terminal(result: DiffResult) -> str
def render_markdown(result: DiffResult) -> str
def render_json(result: DiffResult) -> str
```

CLI 契约：`boarddiff diff OLD NEW [--format terminal|markdown|json] [--output PATH]`，默认 terminal 输出到 stdout；`--output` 写入文件（父目录不存在时报 `BoarddiffError`）。

- [ ] **Step 1: 写失败测试** `tests/test_report.py`

```python
import json

from boarddiff.diff import ComponentDiff, DiffResult, NetDiff, PcbDiff
from boarddiff.report import render_json, render_markdown, render_terminal

RESULT = DiffResult(
    components=ComponentDiff(added=[], removed=[], modified=[]),
    nets=NetDiff(added=["GND"], removed=[]),
    pcb=PcbDiff(tracks_added=0, tracks_removed=1),
    files_added=[], files_removed=[],
)

def test_render_json_roundtrip():
    data = json.loads(render_json(RESULT))
    assert data["nets"]["added"] == ["GND"]

def test_render_markdown_contains_net_section():
    md = render_markdown(RESULT)
    assert "## 网络变更" in md and "GND" in md

def test_render_terminal_contains_mm():
    text = render_terminal(RESULT)
    assert "走线" in text
```

- [ ] **Step 2: 确认失败**
- [ ] **Step 3: 实现** `diff_projects`：`files_added/removed` 为两工程 `sch`/`pcb` 文件名集合差；分别调用 `diff_components`/`diff_nets`（跨图页汇总，同名元件跨页时加页前缀 `PAGE:designator` 保证唯一）/`diff_pcb`；`parse_warnings` 合并两工程。`report.py` 用 `rich.console.Console` 渲染 terminal 版（变更分组 + 风险区占位）；markdown 固定小节顺序：`# 工程变更报告` → `## 文件变更` → `## 元件变更`（增/删/改三表，字段值展示统一 mm）→ `## 网络变更` → `## PCB 变更` → `## 解析警告`；`render_json` 返回 `json.dumps(asdict-ish, ensure_ascii=False, indent=2)` 的 dict 序列化结果。

- [ ] **Step 4: CLI 端到端测试** `tests/test_cli_diff.py`

```python
from typer.testing import CliRunner

from boarddiff.cli import app

runner = CliRunner()
BASE = Path(__file__).parent / "fixtures" / "basic"

def test_diff_command_on_same_dir():
    result = runner.invoke(app, ["diff", str(BASE), str(BASE), "--format", "markdown"])
    assert result.exit_code == 0
    assert "工程变更报告" in result.stdout
```

实现 CLI：`diff(old: str, new: str, format: str = "terminal", output: Path | None = None, skip_validate: bool = False)`；`load_project` 失败抛 `BoarddiffError`（捕获 `FileNotFoundError`/`StopIteration` 转中文提示）。

- [ ] **Step 5: 验证通过** 全部相关测试 PASS。

- [ ] **Step 6: 提交** `git add -A && git commit -m "feat: 汇总 diff 与三格式报告、diff 命令端到端"`

---

### Task 9: git 引用与 format.validate 门禁

**Files:**
- Create: `src/boarddiff/gitref.py`、`src/boarddiff/validate.py`、`tests/test_gitref.py`、`tests/test_validate.py`

**Interfaces:**
- Consumes: 无（`validate` 依赖本机 `lceda-pro`）。
- Produces:

```python
# gitref.py
def resolve_ref(ref: str) -> Path   # 目录直接返回；git 提交引用用 git archive 解到临时目录

# validate.py
def validate_project(path: Path, lceda_pro: str = "lceda-pro") -> list[str]
# 返回问题描述列表，空列表=全部通过；lceda-pro 不存在时抛出 BoarddiffError("未找到 lceda-pro，请安装嘉立创EDA专业版")
```

- [ ] **Step 1: 写失败测试** `tests/test_gitref.py`

```python
import subprocess
import tempfile
from pathlib import Path

from boarddiff.gitref import resolve_ref

def test_resolve_dir_returns_same_path(tmp_path):
    assert resolve_ref(str(tmp_path)) == tmp_path

def test_resolve_git_commit(tmp_path, monkeypatch):
    repo = tmp_path / "repo"
    repo.mkdir()
    subprocess.run(["git", "init", "-q"], cwd=repo, check=True)
    (repo / "a.txt").write_text("v1")
    subprocess.run(["git", "add", "a.txt"], cwd=repo, check=True)
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "-m", "c1"], cwd=repo, check=True)
    monkeypatch.chdir(repo)
    out = resolve_ref("HEAD")
    assert (out / "a.txt").read_text() == "v1"
```

> 注：`resolve_ref` 按"引用相对于当前工作目录"解析，测试改用 `monkeypatch.chdir(repo)` 后 `resolve_ref("HEAD")` 解出包含 `a.txt` 的临时目录；断言 `(out / "a.txt").exists()`。

`tests/test_validate.py`：`validate_project` 对不存在的 `lceda-pro` 路径抛 `BoarddiffError`；对 fixture 工程调用真实 `lceda-pro`（若无编辑器运行则以 `skip` 标记，见 Step 4 真机验证）。

- [ ] **Step 2: 确认失败**
- [ ] **Step 3: 实现** `gitref.py`：`git rev-parse --verify <ref>` 判断是否提交引用；是则 `git archive <ref> | tar -x -C tmpdir`（Windows 用 `git -C <repo> archive <ref> -o <tmp>/snap.tar` 后解压，`tar` 用 Python `tarfile` 模块）；`validate.py` 用 `subprocess.run([lceda_pro, "format.validate", str(path)], capture_output=True, text=True)`，解析 JSON 信封 `ok` 与问题列表，返回中文问题描述。

- [ ] **Step 4: 真机验证 fixture** 运行：

```
lceda-pro format.validate tests/fixtures/basic/Basic.eprj3
```

预期 `ok: true`；若报告字段问题，按提示逐条修正 fixture 后重新验证（记录修正结果到 commit message）。

- [ ] **Step 5: 验证通过**
- [ ] **Step 6: 提交** `git add -A && git commit -m "feat: git 引用解析与 lceda-pro format.validate 门禁"`

---

### Task 10: 风险规则引擎（Phase B 开始）

**Files:**
- Create: `src/boarddiff/risk.py`、`tests/test_risk.py`；Modify: `src/boarddiff/report.py`（terminal/markdown 追加“风险提示”区）

**Interfaces:**
- Consumes: `diff.DiffResult`、`model.Project`。
- Produces:

```python
@dataclass
class RiskFinding:
    rule: str        # "R1".."R5"
    severity: str    # "high" | "medium" | "low"
    message: str
    designators: list[str]

def analyze(result: DiffResult, old: Project, new: Project) -> list[RiskFinding]
```

- [ ] **Step 1: 写失败测试** `tests/test_risk.py`

```python
from boarddiff.diff import Change, ComponentDiff, DiffResult, NetDiff, PcbDiff
from boarddiff.model import Component, Project
from boarddiff.risk import analyze

def test_r1_power_cap_removed():
    old = Project("P"); new = Project("P")
    removed = Component(designator="C10", lcsc="C14663", device_name="0.1uF", footprint="C0603")
    result = DiffResult(components=ComponentDiff(removed=[removed]), nets=NetDiff(), pcb=PcbDiff())
    findings = analyze(result, old, new)
    assert any(f.rule == "R1" and "C10" in f.designators for f in findings)

def test_r2_footprint_changed():
    change = Change(kind="modified", designator="R1", fields={"footprint": ("R0805", "R0603")})
    result = DiffResult(components=ComponentDiff(modified=[change]), nets=NetDiff(), pcb=PcbDiff())
    findings = analyze(result, Project("P"), Project("P"))
    assert any(f.rule == "R2" for f in findings)

def test_no_findings_when_nothing_changed():
    result = DiffResult(components=ComponentDiff(), nets=NetDiff(), pcb=PcbDiff())
    assert analyze(result, Project("P"), Project("P")) == []
```

- [ ] **Step 2: 确认失败**
- [ ] **Step 3: 实现** 规则定义：
  - R1：`removed` 中 `device_name` 或 `attrs` 命中 `{"cap","capacitor","电容","µF","uF","nF","pF","TVS","fuse","保险"}` 且与电源网络（网络名 ∈ `{"VCC","VDD","VBAT","5V","3V3","3.3V","12V","GND","POWER"}`，或 `lcsc` 空）关联——文件级判定：删除的电容类器件一律 high 提示"电源去耦可能受影响，请人工确认"。
  - R2：`modified` 中 `fields` 含 `footprint` → medium "封装变化"。
  - R3：`nets.removed` 或 `nets.modified` 中 `pins_removed` 非空 → high "网络断开/引脚失连"。
  - R4：新工程组件位号重复（`designator` 计数 >1）→ high。
  - R5：`modified` 中 `fields` 含 `lcsc` 或 `device_name` → medium "器件参数被替换"。
- [ ] **Step 4: 报告集成测试** `render_terminal`/`render_markdown` 输出含“风险提示”区（空发现时输出“无”）。
- [ ] **Step 5: 验证通过**
- [ ] **Step 6: 提交** `git add -A && git commit -m "feat: 风险规则引擎 R1-R5 与报告集成"`

---

### Task 11: 变更回归检查（boarddiff check）

**Files:**
- Create: `src/boarddiff/check.py`、`tests/test_check.py`；Modify: `src/boarddiff/cli.py`

**Interfaces:**
- Consumes: `model.Project`、`diff.diff_projects`。
- Produces:

```python
@dataclass
class CheckFinding:
    code: str        # "C1".."C5"
    message: str
    page: str
    designators: list[str]

def run_checks(project: Project, changed: list[str]) -> list[CheckFinding]
# changed 为发生变化的位号列表（来自 diff_projects 的 added/modified 位号并集）
```

CLI 契约：`boarddiff check OLD NEW [--with-editor]`；输出 C1–C4 文件级检查结果，`--with-editor` 时追加 C5。

- [ ] **Step 1: 写失败测试** `tests/test_check.py`

```python
from boarddiff.check import run_checks
from boarddiff.model import Component, Net, Project, Schematic

def test_c1_single_pin_net():
    sch = Schematic("S1", components=[], nets=[Net("VCC", [("R1", "1")])])
    project = Project("P", schematics={"S1": sch})
    findings = run_checks(project, ["R1"])
    assert any(f.code == "C1" for f in findings)

def test_c2_duplicate_designator():
    sch = Schematic("S1", components=[Component("R1"), Component("R1")])
    project = Project("P", schematics={"S1": sch})
    findings = run_checks(project, ["R1"])
    assert any(f.code == "C2" for f in findings)
```

- [ ] **Step 2: 确认失败**
- [ ] **Step 3: 实现** 规则定义（文件级）：C1 网络 `pins` 长度 ==1 且其位号 ∈ `changed`；C2 位号为空或重复；C3 网络名为空串或含非法字符（`[ ,]`）；C4 元件 `lcsc==""`；C5 `--with-editor` 时经 `lceda-pro invoke` 调用 `sch_Drc.check`，返回 boolean 翻译为"通过/未通过"提示（无法连接编辑器时报 `BoarddiffError` 并建议去掉 `--with-editor`）。
- [ ] **Step 4: 验证通过**
- [ ] **Step 5: 提交** `git add -A && git commit -m "feat: 变更回归检查 check（C1-C5）"`

---

### Task 12: BOM 对比与 LCSC 器件信息

**Files:**
- Create: `src/boarddiff/bom.py`、`src/boarddiff/lcsc.py`、`tests/test_bom.py`、`tests/test_lcsc.py`；Modify: `src/boarddiff/cli.py`

**Interfaces:**
- Consumes: `model.Project`。
- Produces:

```python
# bom.py
def build_bom(project: Project) -> dict[str, dict]
# designator -> {"lcsc": str, "device_name": str, "footprint": str, "page": str}

def diff_bom(old: dict[str, dict], new: dict[str, dict]) -> list[dict]
# 元素: {"designator": str, "change": "added|removed|modified", "fields": {key: (old, new)}}

# lcsc.py
@dataclass
class PartInfo:
    lcsc: str
    name: str
    package: str
    in_stock: bool
    price: float | None

def fetch_part(lcsc: str, cache_dir: Path) -> PartInfo | None
```

CLI 契约：boarddiff diff ... --bom 追加 BOM 对比表；--lcsc 追加器件商城信息（需 `pip install -e ".[lcsc]"`，未装依赖时报 `BoarddiffError` 提示安装；网络失败/无库存时输出“离线降级，无法获取商城信息”）。

- [ ] **Step 1: 写失败测试** `tests/test_bom.py`

```python
from boarddiff.bom import build_bom, diff_bom
from boarddiff.model import Component, Project, Schematic

def test_diff_bom_modified():
    old = {"R1": {"lcsc": "C25804", "device_name": "10k", "footprint": "R0805"}}
    new = {"R1": {"lcsc": "C25804", "device_name": "10k", "footprint": "R0603"}}
    rows = diff_bom(old, new)
    assert rows[0]["change"] == "modified"
    assert rows[0]["fields"]["footprint"] == ("R0805", "R0603")
```

`tests/test_lcsc.py`：

```python
from unittest.mock import patch

from boarddiff.lcsc import fetch_part

def test_fetch_offline_returns_none(tmp_path):
    with patch("boarddiff.lcsc.requests.get", side_effect=ConnectionError):
        assert fetch_part("C25804", tmp_path) is None
```

- [ ] **Step 2: 确认失败**
- [ ] **Step 3: 实现** `bom.py` 直接遍历 `project.schematics[].components`；`lcsc.py` 使用 `requests.get(f"https://wmsc.lcsc.com/ftps/wm/product/detail?productCode={lcsc}", timeout=10, headers={"User-Agent": UA, "Referer": "https://www.lcsc.com/"})`，成功时解析 JSON 顶层 `result` 的 `productNameEn/encapStandard/stockNumber/productPriceList` 字段（无价格字段时 `price=None`），写入缓存 `cache_dir/<lcsc>.json`（含 `fetched_at`，24 小时内命中缓存不重复请求）；任何异常/超时返回 `None`。
- [ ] **Step 4: 验证通过**
- [ ] **Step 5: 提交** `git add -A && git commit -m "feat: BOM 对比视图与 LCSC 器件信息（缓存+离线降级）"`

---

### Task 13: GitHub Actions 与 PR 集成

**Files:**
- Create: `.github/workflows/ci.yml`、`.github/workflows/pr-diff.yml`、`scripts/pr_report.py`

**Interfaces:**
- Consumes: `boarddiff` CLI、`git`、GitHub Actions 环境变量 `GITHUB_BASE_REF`/`GITHUB_HEAD_REF`/`GITHUB_EVENT_PATH`。

- [ ] **Step 1: 实现** `.github/workflows/ci.yml`：

```yaml
name: CI
on:
  push:
    branches: [main]
  pull_request:
jobs:
  test:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: "3.11"
      - run: pip install -e .
      - run: pytest tests -q
```

`.github/workflows/pr-diff.yml`：

```yaml
name: PR 变更报告
on:
  pull_request:
jobs:
  report:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
        with:
          fetch-depth: 0
      - uses: actions/setup-python@v5
        with:
          python-version: "3.11"
      - run: pip install -e .
      - name: 生成变更报告并评论
        env:
          GH_TOKEN: ${{ secrets.GITHUB_TOKEN }}
        run: |
          git checkout "$GITHUB_HEAD_REF" --quiet || git checkout "$GITHUB_HEAD_REF" --quiet 2>/dev/null || true
          python scripts/pr_report.py
```

`scripts/pr_report.py`：读环境变量 `GITHUB_BASE_REF`/`GITHUB_HEAD_REF`，执行 `boarddiff diff <base> <head> --format markdown --output /tmp/boarddiff-report.md --skip-validate`，再用 `gh pr comment "$GITHUB_HEAD_REF" --body-file /tmp/boarddiff-report.md` 发布评论；任一命令失败打印诊断信息并以非零码退出。

- [ ] **Step 2: 本地验证** `python -c "import yaml,sys; yaml.safe_load(open('.github/workflows/ci.yml', encoding='utf-8')); print('yaml ok')"` 与同命令校验 `pr-diff.yml`；`pytest tests -q` 全量通过。
- [ ] **Step 3: 提交** `git add -A && git commit -m "feat: GitHub Actions CI 与 PR 变更报告集成"`
- [ ] **Step 4: 推送后验证**（仓库 push 到 GitHub 后执行）：开启一个测试 PR，观察 Actions 日志与 PR 评论是否正常，异常则修复并重复本任务提交。

---

### Task 14: 验收案例、README 与演示材料

**Files:**
- Create: `README.md`、`docs/acceptance.md`（中文验收表）、`docs/demo-script.md`、`examples/README.md`、`examples/case1-change-part/`、`examples/case2-remove-cap/`、`examples/case3-pcb-routing/`、`examples/case4-git-mode/`、`tests/fixtures/basic_v2/`（案例二/三基于此构造）

**Interfaces:**
- Consumes: `boarddiff` CLI、fixtures。

- [ ] **Step 1: 构造案例工程**：`basic_v2` 为 `basic` 的三个变体目录，分别对应——case1：`R1` 值改 + 封装改（`basic_v2/case1/`）；case2：删除 `C1` 且删除 VCC 网络到 C1 的连线（`basic_v2/case2/`）；case3：`pcb/PCB.epcb2` 增删走线与过孔（`basic_v2/case3/`）；case4 在 `examples/case4-git-mode/` 建 git 仓库提交 `basic` 与 `basic_v2/case1` 两个 commit。
- [ ] **Step 2: 固化预期输出**：对每个案例运行命令并把输出存 `examples/<case>/expected.md`：

```
boarddiff diff tests/fixtures/basic tests/fixtures/basic_v2/case1 --format markdown > examples/case1-change-part/expected.md
boarddiff diff tests/fixtures/basic tests/fixtures/basic_v2/case2 --format markdown --bom > examples/case2-remove-cap/expected.md
boarddiff diff tests/fixtures/basic tests/fixtures/basic_v2/case3 --format markdown > examples/case3-pcb-routing/expected.md
cd examples/case4-git-mode && boarddiff diff HEAD~1 HEAD --format markdown > expected.md
```

- [ ] **Step 3: 写 README.md**：项目简介与盲区叙事、安装（`pip install -e .` 与可选 `[lcsc]`）、四个案例的安装步骤/运行命令/预期结果、CLI 全参数表、限制作说明、参赛话题 `#嘉立创EDA AI生态热身赛`、LICENSE 指向。
- [ ] **Step 4: 写 docs/acceptance.md**：逐项对照 spec §1.1 交付要求的自查表（公开仓库/README/验收表/连续记录/≥3 案例/演示视频/参赛话题），每项标记状态与证据链接。
- [ ] **Step 5: 写 docs/demo-script.md**：演示视频分镜（0:00 目标用户与盲区说明 → 案例1-3 实机操作与输出讲解 → 异常演示：坏行文件与离线 LCSC 降级 → 对照立项目标说明完成情况），并附录制建议（OBS、分辨率、时长 ≤10 分钟）。
- [ ] **Step 6: 全量验证**：`pytest tests -q` 全绿；重跑 Step 2 四条命令并 diff 与 `expected.md` 一致。
- [ ] **Step 7: 提交** `git add -A && git commit -m "docs: README、验收表、案例与演示脚本"`

---

## Self-Review 记录（计划作者已自查）

- Spec 覆盖：spec §3 组件表 ↔ Task 1/2/3/8（cli/parser/model/report/gitref）；§4 数据流与身份匹配 ↔ Task 4/5/6/7/8/9；§5 功能矩阵 P0 ↔ Task 1–9，P1 ↔ Task 10–13，验收 ↔ Task 14；§6 错误处理 ↔ Task 2（容错）、Task 9（validate）、Task 12（离线降级）；§7 测试 ↔ 各任务测试步骤 + Task 14 案例固化。
- 类型一致性：`Component`/`Net`/`Track`/`Via`/`Pcb`/`Project` 定义于 Task 3，Task 4–14 引用一致；`DiffResult`/`ComponentDiff`/`NetDiff`/`PcbDiff` 定义于 Task 5–8，Task 10 引用一致。
- 与 spec 的偏差声明：check 规则 C1–C5 采用文件级可实现版本（见 Global Constraints 末条）；原理图 `Net.pins` 的引脚归属（几何触点判定）在 P0 简化为空列表，由 PCB `PAD_NET` 与网表数据在 P1 增强。
