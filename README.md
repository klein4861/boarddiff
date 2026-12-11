# boarddiff

**给嘉立创 EDA 工程做 code review。** 语义级 diff `.eprj3`，让改板“看得见、审得了、可门禁”。

[![CI](https://github.com/klein4861/boarddiff/actions/workflows/ci.yml/badge.svg)](https://github.com/klein4861/boarddiff/actions/workflows/ci.yml)
[![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-blue)](https://www.python.org/)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](./LICENSE)
[![参赛话题](https://img.shields.io/badge/%23嘉立创EDA%20AI生态热身赛-参赛项目-orange)](https://oshwhub.com/activities/ai-hardware-tool-ecosystem)

![boarddiff 终端演示](docs/assets/demo.png)

[项目介绍](docs/PROJECT_INTRO.md) · [完整演示视频](demo/boarddiff_demo.mp4)

## 30 秒上手

```bash
git clone https://github.com/klein4861/boarddiff.git && cd boarddiff
pip install -e .
boarddiff diff <旧工程目录> <新工程目录> --format markdown
```

- 对比两个 `.eprj3` 目录，或直接对比 git 引用：`boarddiff diff HEAD~1 HEAD`
- 只看变更回归检查：`boarddiff check <旧> <新>`
- 未安装 `lceda-pro` 时加 `--skip-validate`
- 4 个可运行验收案例见「快速上手」与「验收案例」

> 参赛话题：`#嘉立创EDA AI生态热身赛`

## 解决的盲区

`.eprj3` 工程对 Git 友好（文本行式 JSON），但对人不友好：直接 `git diff` 得到的
原始 JSON 几乎不可读。由此产生三个真实盲区：

- 硬件工程师无法像 code review 一样审查每一次设计变更；
- AI Agent 增量改板后，缺乏“到底改了什么、改得对不对”的闭环复验工具；
- CI / PR 场景没有硬件设计变更门禁。

`boarddiff` 将变更解析为“文件 / 元件 / 网络 / PCB”四个域，并叠加风险规则、
BOM 对比、LCSC 商城信息与变更回归检查，让改板“看得见、审得了、可门禁”。

## 特性

- 语义级四域 Diff：文件、元件、网络、PCB（走线 / 过孔）。
- 三种报告格式：`terminal` / `markdown` / `json`。
- git 双 commit 模式：直接对比 `HEAD~1 HEAD` 或任意两个 git 引用。
- 官方合法性门禁：默认经 `lceda-pro format validate` 校验，可 `--skip-validate`。
- 风险规则 R1–R5：去耦器件删除、封装变化、网络断开、位号重复、参数替换。
- 变更回归检查 C1–C5：单引脚网络、位号缺失/重复、网络名非法、缺 LCSC、编辑器 DRC。
- LCSC 器件信息（可选，离线自动降级）与 BOM 对比。
- 只读源工程；解析容错，坏行跳过并计入“解析警告”，绝不整盘失败。

## 兼容性

| 对象 | 支持方式 | 状态 |
| --- | --- | --- |
| `.eprj3` | 直接 diff/check/open，按官方 sch/pcb/panel 布局读取 | 本机实测 |
| `.epro2` | 扫描、列 PCB、`--uuid` 单板提取、`--full` 整工程提取、直接打开 | 本机实测 |
| 旧式 `.eprj2` | SQLite 文档直接转换 | 自动化测试 |
| 新版加密 `.eprj2` | 调用嘉立创客户端导出 `.epro2` 后再转换 | 官方示例实测 |
| `lceda-pro` | PATH/默认路径/`LCEDA_PRO`，可选自动启动服务 | 4.1.128 实测 |
| `easyeda-pro` | 同一桥接入口 | 代码支持，未在本机实测 |
| CRLF/LF | 兼容读取，写出统一 LF | 已验证 |
| Git 输入 | 支持 `HEAD~1`、commit、branch | 案例/CI 覆盖 |

不在当前范围：`.eprj` V2、`.elib` 自动扫描、Linux/macOS 客户端桥接；加密 `.eprj2` 转换需要本机安装嘉立创桌面客户端。

## 安装

要求 Python 3.10+。核心运行时依赖为 `typer`、`rich` 与 `prompt_toolkit`。

```bash
git clone https://github.com/klein4861/boarddiff.git
cd boarddiff
python -m pip install -e .
```

`-e .` 是开发模式，修改源码后立即生效；普通用户也可以使用
`python -m pip install .` 做普通安装。

如需 LCSC 商城信息查询，安装可选依赖：

```bash
python -m pip install -e ".[lcsc]"
```

安装后验证：

```bash
boarddiff --version
boarddiff --help
boarddiff
```

最后一条会进入交互式会话（REPL）。如果提示 `boarddiff` 不是可识别命令，
请重新打开终端，或确认 Python 的 `Scripts` 目录已加入 `PATH`。

> 目前尚未发布到 PyPI，不能直接 `pip install boarddiff`；请从 GitHub 源码安装。

`boarddiff diff` 默认调用本机 `lceda-pro`（嘉立创 EDA 专业版 CLI）做合法性校验；
未安装 `lceda-pro` 时可加 `--skip-validate` 跳过。

## 快速上手

```bash
# 对比两个工程目录
boarddiff diff tests/fixtures/basic tests/fixtures/basic_v2/case1

# 输出 Markdown 报告并追加 BOM 对比
boarddiff diff tests/fixtures/basic tests/fixtures/basic_v2/case2 --format markdown --bom

# 对变更范围执行 C1–C4 回归检查
boarddiff check tests/fixtures/basic tests/fixtures/basic_v2/case2
```

## 交互式会话（REPL）

直接运行 `boarddiff` 会进入交互式会话：

启动页会自动扫描当前目录中的工程，并逐行列出 `boarddiff projects`、
`boarddiff extract`、`boarddiff compare` 等选择命令。

```text
boarddiff
❯ /help
❯ /diff 2 3
❯ /diff tests/fixtures/basic tests/fixtures/basic_v2/case2 --skip-validate
❯ /show risks
❯ /ai 这次改板最大的风险是什么？
❯ /exit
```

- `/help` 会列出每条命令的用途、使用条件和示例。
- `/diff 2 3`、`/check 2 3` 中的编号来自 `boarddiff projects`，也可以直接传路径。
- `/show` 必须基于上一次 `/diff` 的结果。
- `/ai` 需要先 `/diff` 并配置模型；核心 diff/check 不需要模型。
- 没有安装 `lceda-pro` 时，`/diff` 加 `--skip-validate`。

## 用编号选择本地工程

不需要反复输入路径，可以直接扫描当前目录：

```bash
# 列出当前目录（最多向下 4 层）中的 .eprj3 / .eprj2 / .epro2
boarddiff projects

# 读取/导出指定编号的工程；.eprj2 会自动转换
boarddiff extract 3

# 查看 .epro2 包里的 PCB 和 uuid
boarddiff extract 3 --list

# 按 uuid 导出 .epro2 中的 PCB
boarddiff extract 3 --uuid <uuid> --name pcbA --out tmp_compare

# 提取整个 .epro2（原理图 + PCB + 面板）
boarddiff extract 3 --full --out tmp_compare

# --name 可省略，会自动分配 pcbA / pcbB ...
boarddiff extract 3 --uuid <uuid> --out tmp_compare

# 同名目录已存在且来源不同时，明确覆盖
boarddiff extract 3 --uuid <uuid> --name pcbA --out tmp_compare --force

# 直接从一个 .eprj2 文件提取 .eprj3
boarddiff extract-eprj2 "D:\path\to\Demo.eprj2" --out tmp_compare/demo

# 在嘉立创 EDA 中打开工程（编号或路径均可）
boarddiff open 3
boarddiff open "tmp_compare\pcbA"

# 交互选择旧/新工程
boarddiff compare --pick

# 或直接用编号
boarddiff compare --old 1 --new 2 --skip-validate

# 继续生成 Markdown 报告
boarddiff compare --old 1 --new 2 --format markdown --output report.md
```

- `boarddiff projects` 会给每个工程分配编号。
- `boarddiff extract <编号>` 会读取指定工程；`.eprj2` 会转换成
  `.eprj3`，`.eprj3` 会直接显示工程目录。
- `boarddiff extract-eprj2 <文件>` 可以直接从 `.eprj2` 提取 `.eprj3`，
  不需要先扫描编号。
- `.eprj2` 是 SQLite 单文件工程；旧格式会直接转换，新版加密格式会自动调用
  嘉立创客户端导出 `.epro2` 后再转换到 `~/.boarddiff/eprj2-cache/`。
- `.epro2` 用 `boarddiff extract <编号> --list` 查看 PCB 和 uuid，再用
  `--uuid ... --out ...` 导出单块 PCB；用 `--full` 提取整个工程。
- `boarddiff open <编号>` 或 `boarddiff open "<路径>"` 会直接打开嘉立创 EDA；
  `.eprj3` 在编辑器中保存后会自动同步回磁盘。
- 导出的工程会写入 `boarddiff.json`，记录来源文件、来源 uuid 和提取时间；
  `boarddiff projects` 的“来源 / 位置”列会显示这些信息。
- 同来源重复提取会复用已有目录；来源不同且名称冲突时会提示换名或加
  `--force`，不会静默覆盖。
- `compare` 复用 `diff` 的全部选项：`--bom`、`--lcsc`、`--verbose`、
  `--no-color`、`--output` 等。

## 对比 `.epro2` 中的两个 PCB

`boarddiff` 对比的是包含 `.eprj3` 的工程目录，不能直接读取单个 `.epro2`。
如果工程里有多个 PCB，先列出并导出：

```bash
# 1. 扫描工程，记下 .epro2 的编号（示例为 1）
boarddiff projects

# 2. 列出工程中的 PCB（uuid、行数、走线条数、状态）
boarddiff extract 1 --list

# 3. 按 uuid 导出两块 PCB
boarddiff extract 1 --uuid <uuidA> --name pcbA --out tmp_compare
boarddiff extract 1 --uuid <uuidB> --name pcbB --out tmp_compare

# 4. 对比
boarddiff diff tmp_compare/pcbA tmp_compare/pcbB

# 如需完整工程（原理图 + PCB + 面板）
boarddiff extract 1 --full --out tmp_compare
```

直接运行 `boarddiff diff "<工程.epro2>" ...` 时，CLI 也会给出提取提示。
未安装 `lceda-pro` / `easyeda-pro` 时，对比命令追加 `--skip-validate`。
`tmp_compare/` 已加入 `.gitignore`，不会污染提交。

## 验收案例

四个案例的基线均为 `tests/fixtures/basic`，变体在 `tests/fixtures/basic_v2`；
案例四在 `examples/case4-git-mode`（独立 git 仓库，含两个 commit）。
每个案例的固化预期输出位于 `examples/<case>/expected.md`。

### 案例一：换器件（改值 + 换封装）

变更内容：`R1` 补充 `Value=1k`，并将封装由 `f001` 改为 `f003`。

```bash
boarddiff diff tests/fixtures/basic tests/fixtures/basic_v2/case1 --format markdown > examples/case1-change-part/expected.md
```

预期结果：修改元件表出现 `R1` 两行（`footprint: f001 → f003`、
`attrs.Value: （空） → 1k`），风险提示出现 `[R2] medium 封装变化（R1）`。

### 案例二：删器件断网（删去耦电容）

变更内容：删除去耦电容 `C1` 并断开其 VCC 网络。

```bash
boarddiff diff tests/fixtures/basic tests/fixtures/basic_v2/case2 --format markdown --bom > examples/case2-remove-cap/expected.md
```

预期结果：删除元件表出现 `C1`，删除网络出现 `VCC`，风险提示出现
`[R3] high 网络断开/引脚失连（VCC）`，BOM 对比出现 `C1 | 删除`。

### 案例三：PCB 改版（走线与过孔）

变更内容：VCC 走线缩短并加宽，新增一条 GND 走线，VCC 过孔移位并放大。

```bash
boarddiff diff tests/fixtures/basic tests/fixtures/basic_v2/case3 --format markdown > examples/case3-pcb-routing/expected.md
```

预期结果：PCB 变更区显示“新增走线: 2、删除走线: 1、新增过孔: 1、删除过孔: 1”，
并按网络给出 VCC / GND 的增删统计。

### 案例四：git 双 commit 模式（加分项）

`examples/case4-git-mode` 内含基线 `basic` 与变体 `case1` 两个 commit。
该目录的 `.git` 未随主仓库提交，clone 后需先按
[`examples/README.md`](examples/README.md) 重建内部仓库的两个 commit，
再直接用 git 引用作为输入：

```bash
cd examples/case4-git-mode
boarddiff diff HEAD~1 HEAD --format markdown > expected.md
```

预期结果：与案例一一致（`R1` 封装变化 + 新增 `Value=1k`），证明工具可
自动解析 git 引用并定位基线 / 目标工程。

## CLI 参数

### `boarddiff diff OLD NEW`

| 参数 | 类型 | 默认值 | 说明 |
| --- | --- | --- | --- |
| `OLD` / `NEW` | 位置参数 | 必填 | 工程目录或 git 引用（如 `HEAD~1`、`HEAD`） |
| `--format` | 文本 | `terminal` | 输出格式：`terminal` / `markdown` / `json` |
| `--output` | 路径 | 无（stdout） | 报告输出文件路径（UTF-8） |
| `--skip-validate` | 开关 | 关闭 | 跳过 `lceda-pro format validate` 合法性门禁 |
| `--bom` | 开关 | 关闭 | 追加 BOM 对比表 |
| `--lcsc` | 开关 | 关闭 | 追加 LCSC 商城信息（需安装 `[lcsc]` 依赖） |
| `--ai-summary` | 开关 | 关闭 | 追加 AI 变更摘要（需设置 `BOARDDIFF_AI_*` 环境变量） |
| `--help` | 开关 | — | 显示帮助 |

### `boarddiff check OLD NEW`

| 参数 | 类型 | 默认值 | 说明 |
| --- | --- | --- | --- |
| `OLD` / `NEW` | 位置参数 | 必填 | 工程目录或 git 引用 |
| `--with-editor` | 开关 | 关闭 | 追加 C5：经 `lceda-pro invoke` 调用 `sch_Drc.check` |
| `--help` | 开关 | — | 显示帮助 |

### 全局参数

| 参数 | 说明 |
| --- | --- |
| `--version` | 打印版本号 |
| `--help` | 显示帮助 |

## 可选：AI 变更摘要

在报告末尾追加一段自然语言变更说明。默认关闭，核心 diff、风险规则与检查不依赖任何模型。

推荐先用交互式配置（支持 DeepSeek、OpenAI、通义千问、Kimi、GLM、
Ollama、LM Studio 等）：

```bash
boarddiff config init
boarddiff config show
boarddiff config test
```

也可以在 REPL 内用 `/model` 查看或临时切换模型。若使用环境变量：

```bash
export BOARDDIFF_AI_BASE_URL="https://api.deepseek.com/v1"
export BOARDDIFF_AI_MODEL="deepseek-chat"
export BOARDDIFF_AI_API_KEY="<your-key>"

boarddiff diff OLD NEW --format markdown --ai-summary
```

- 支持任意 OpenAI 兼容接口（DeepSeek、Qwen、Kimi、GLM 等）；
- 模型服务不可达时自动跳过并给出警告，本地报告照常输出；
- 验证记录见 [docs/ai-validation.md](docs/ai-validation.md)。

## 已知限制

- 仅解析 `.esch2` / `.epcb2` 中已建模的行类型；未知行类型透传保留并在
  “解析警告”区列出，不会导致解析失败。
- 坐标统一换算为 mm 展示：原理图坐标按 0.01 inch、PCB 坐标按 mil 换算。
- `diff` 默认校验要求本机已安装 `lceda-pro`；环境缺失时请使用 `--skip-validate`。
- `--lcsc` 需要网络与本机安装 `requests`（`pip install -e ".[lcsc]"`），
  离线或请求失败时自动降级为本地报告并标注“离线降级”。
- 元件身份匹配按“位号 → LCSC/uuid → 位置近似”降级链执行；无法确认对应关系时
  需结合报告人工复核。

## 开发与测试

```bash
pip install -e .
python -m pytest tests -q
```

## 许可证

本项目采用 [MIT License](./LICENSE)。版权归作者所有，转载请注明出处。
