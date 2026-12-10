# boarddiff CLI 视觉与交互升级设计（Spec）

- 日期：2026-12-10
- 状态：待用户审阅
- 范围：终端视觉语言、交互式会话（REPL）、可选模型接入通道
- 关联文档：[boarddiff 设计文档](2026-12-09-boarddiff-design.md)

## 1. 背景与目标

`boarddiff` 已具备完整的语义 Diff（差异对比）、风险规则、回归检查、
物料清单（BOM）、立创商城（LCSC）与
`terminal / markdown / json` 三种报告。当前 `--format terminal` 实际输出仍是
“Markdown 标题 + 纯文本”，与 README 中展示的终端效果不一致，也不利于在
演示视频和日常审查中快速定位重点。

本次升级目标：

1. 建立一套清晰、整洁、可复用的终端视觉语言，参考 Claude Code CLI 的
   行内（inline）排版与信息层级。
2. 增加交互式会话入口，让用户可以连续执行 `diff / check`、追问风险、
   查看分域详情，而不必反复输入完整命令。
3. 提供统一的 OpenAI 兼容模型接入通道，使自然语言问答可选、可配置、
   可降级；核心审查能力保持零模型依赖。
4. 所有面向用户的提示以中文为主，常见技术内容中英结合，专业术语附中文释义。

## 2. 非目标

- 不改变 Diff、风险规则、回归检查、BOM、LCSC 的判定逻辑。
- 不驱动编辑器改板，不写入源工程。
- 不让模型执行命令、修改文件或参与确定性判定。
- 不做全屏终端界面（TUI）；保持行内（inline）会话，保留终端滚动与复制能力。
- 不改动 `markdown` / `json` 报告格式。
- 本次不主动更新 README、演示脚本或 `demo.svg`；文档同步另行确认。

## 3. 总体架构

```text
输入（子命令或 REPL）
        ↓
CLI 入口（typer）
        ↓
本地审查引擎（diff / check / bom / lcsc）
        ↓
结构化结果
   ├─→ ui 渲染层（Rich / 纯文本降级）
   └─→ 可选 AI 问答（仅发送结构化摘要 + 用户问题）
```

新增与调整的模块：

| 模块 | 职责 |
| --- | --- |
| `ui/theme.py` | 颜色、符号、风险等级样式、终端能力检测、中文文案常量 |
| `ui/components.py` | 摘要卡、分区标题、表格、风险条、变更行、状态栏等可复用组件 |
| `ui/renderer.py` | 将 `DiffResult` / `CheckFinding` 渲染为 Rich 或纯文本 |
| `repl.py` | 会话循环、命令解析、上下文状态、历史与补全 |
| `config.py` | 用户级 / 项目级配置读取、合并、保存、Key 打码 |
| `ai.py` | 扩展为统一模型客户端：预设、流式、连接测试、降级 |
| `cli.py` | 保留 `diff` / `check`，新增无参数 REPL 入口、`config` 子命令 |
| `report.py` | `terminal` 渲染委托给 `ui/renderer.py`；`markdown` / `json` 保持不变 |

## 4. 视觉语言

### 4.1 配色

沿用 README 的 Claude 暖色主题，尊重终端底色，不强制铺满背景：

| 语义 | 颜色 | 用途 |
| --- | --- | --- |
| 品牌主色 | `#D97757` | 标题、边框、当前操作 |
| 新增 / 成功 | `#3FB950` | `+`、`✓`、新增元件、通过校验 |
| 删除 / 高风险 | `#F85149` | `-`、`✗`、删除项、HIGH 风险 |
| 修改 / 中风险 | `#D29922` | `~`、`⚠`、修改项、MED 风险 |
| 弱化 | `#8B949E` | 路径、耗时、辅助说明 |
| 正文 | 终端默认色 | 报告正文，避免低对比度 |

支持 `NO_COLOR` 环境变量。非 TTY、`--output` 写文件、`--no-color` 时
自动输出无 ANSI 的纯文本。

### 4.2 符号与中文释义

| 符号 | 含义 | 中文释义 |
| --- | --- | --- |
| `⏺` | 工具 / 检查项开始 | 执行项 |
| `⎿` | 工具结果 | 结果 |
| `✻` | AI 回答 | AI 生成内容 |
| `❯` | 用户输入 | 你输入的内容 |
| `+` | 新增 | 新增 |
| `-` | 删除 | 删除 |
| `~` | 修改 | 修改 |
| `✓` | 成功 | 通过 |
| `✗` | 失败 / 删除 | 未通过 |
| `⚠` | 警告 | 需要注意 |

风险等级同时显示中文与英文缩写，例如 `高风险（HIGH）`、`中风险（MED）`、
`低风险（LOW）`，避免只显示英文缩写。

旧版 Windows 控制台或缺少字形时，自动降级为 ASCII：
`*`（执行项）、`|`（结果）、`!`（警告）、`+` / `-` / `~`。

### 4.3 单次命令输出结构

`boarddiff diff ... --format terminal` 的默认结构：

```text
╭─ boarddiff ─ 工程变更审查 ───────────────────────────╮
│ basic  →  basic_v2/case2                            │
│ 2 文件 · 元件 -1 · 网络 -1 · 风险 2                  │
╰──────────────────────────────────────────────────────╯

⏺ 文件变更                                    +1  -1
  ⎿ + sch/SCH_1.esch2
    - pcb/PCB.epcb2

⏺ 元件变更                              新增 0 · 删除 1
  ⎿ ✗ C1  10uF  0603

⏺ 网络变更                              新增 0 · 删除 1
  ⎿ ✗ VCC

⏺ PCB 变更                        走线 +2/-1 · 过孔 +1/-1

⚠ 风险提示
  高风险（HIGH）  [R3] 网络断开/引脚失连            VCC
  中风险（MED）   [R1] 电源去耦器件可能受影响       C1

耗时 0.42s   ✓ 合法性校验通过   ⚠ 1 条解析警告
```

规则：

- 顶部摘要卡先给结论：工程、文件数、各域变更数、风险数。
- 每个域一个 `⏺` 分区，默认只列关键项；单次命令可用新增的
  `--verbose` 展开全部条目，REPL 中改用 `/show all`。
- 风险区按严重度排序：HIGH → MED → LOW。
- 底部状态栏显示耗时、校验结果、解析警告数；缺失信息不占位。
- 终端宽度自适应：`<80` 列单列布局，`80–119` 列标准布局，
  `>=120` 列可并排显示统计。
- 表格使用 Rich `Table`，窄屏自动换行，不截断位号、网络名。
- 本节中的 PCB 指印制电路板。

### 4.4 文案规范

1. 以中文为主；常见技术内容采用中文与英文结合，既保留可读性，也保留术语准确性。
2. 专业术语首次出现使用“中文（English）”形式，后续可直接使用英文缩写，例如：
   - 服务商（provider）
   - 接口地址（base_url）
   - 模型名称（model）
   - 流式输出（stream）
   - 超时（timeout）
   - 接口密钥（API Key）
   - 交互式终端（TTY）
   - 标准输入/输出（stdin/stdout）
   - 终端转义序列（ANSI）
   - 服务器推送事件（SSE）
   - 交互式会话（REPL）
   - 物料清单（BOM）
   - 立创商城（LCSC）
   - 印制电路板（PCB）
   - 差异对比（Diff）
   - 人工智能（AI）
   - 会话（session）
3. 命令名、参数名、配置键、位号、网络名、文件路径保持原样，不翻译。
4. 品牌名保留原文，例如 Claude Code、DeepSeek、OpenAI、Ollama、Kimi、GLM。
5. 中文与英文、数字之间保留一个空格，例如“执行 diff 命令”“1 个元件”。
6. 错误提示统一为三段式：
   - 发生了什么：无法加载新工程。
   - 为什么：目录中未找到 `.eprj3` 文件。
   - 怎么办：请确认路径，或使用 `--help` 查看示例。
7. 原始异常信息可作为附注保留，但不作为唯一提示。
8. AI 回答以中文为主，常见术语可中英结合；代码、位号、网络名、路径不翻译。
9. 帮助文本按中英结合分组：常用命令（Commands）/ 审查选项（Options）/
   模型配置（Model）/ 退出（Exit）。

## 5. 交互式会话（REPL）

### 5.1 入口

- `boarddiff` 无参数，且 stdin/stdout 均为 TTY → 进入 REPL。
- `boarddiff repl` → 显式进入。
- 非 TTY（CI、管道、重定向）→ 打印中文帮助并以退出码 0 退出，不阻塞流水线。
- 原有 `boarddiff diff ...` / `boarddiff check ...` 完全保留。

### 5.2 欢迎屏

```text
✻ boarddiff v0.1.0
  嘉立创 EDA 工程变更审查工具
  当前目录：D:\嘉立创EDA工具生态赛
  AI（人工智能）问答：未配置（核心功能可用） · 输入 /model 配置
  输入 /diff <旧工程> <新工程> 开始，/help 查看全部命令
```

### 5.3 命令集

| 命令 | 说明 |
| --- | --- |
| `/diff <旧> <新> [--bom] [--lcsc] [--skip-validate]` | 执行 diff 并渲染摘要 |
| `/check <旧> <新> [--with-editor]` | 执行变更回归检查 |
| `/show files` | 查看上次文件变更 |
| `/show components` | 查看上次元件变更 |
| `/show nets` | 查看上次网络变更 |
| `/show pcb` | 查看上次 PCB 变更 |
| `/show risks` | 查看上次风险提示 |
| `/show warnings` | 查看上次解析警告 |
| `/show` | 查看上次结果概览 |
| `/show all` | 输出上次完整报告 |
| `/ai <问题>` | 基于上次 diff 提问 |
| `/model` | 查看模型配置状态 |
| `/model use <预设>` | 切换模型预设（仅当前会话） |
| `/model set <键> <值>` | 修改配置项（仅当前会话） |
| `/model test` | 测试当前模型连接 |
| `/status` | 查看当前目录、工程、模型、缓存状态 |
| `/help` | 查看命令与中文说明 |
| `/clear` | 清屏并保留会话结果 |
| `/exit` | 退出 |

命令可省略 `/` 前缀，例如 `diff HEAD~1 HEAD`。参数使用 `shlex` 解析，
支持含空格的引号路径。

### 5.4 会话状态

REPL 保存：

- `last_old` / `last_new`：上次输入的工程或 git 引用。
- `last_result`：上次 `DiffResult`。
- `last_findings`：上次风险结果。
- `last_bom_rows` / `last_lcsc`：上次 BOM / LCSC 结果。
- `last_check_findings`：上次回归检查结果。
- `ai_config`：当前生效的模型配置（Key 打码）。

`/show` 直接复用已计算结果，不重复解析。切换工程后旧结果失效，并提示
“请先执行 `/diff`”。

### 5.5 输入体验

使用 `prompt_toolkit`：

- `↑ / ↓` 浏览历史，历史写入 `~/.boarddiff/history`。
- `Tab` 补全命令、选项与文件路径。
- 支持多行粘贴；`Enter` 提交，`Alt+Enter` 换行。
- `Ctrl+C` 取消当前输入；空输入时连按两次退出。
- `Ctrl+D` 退出；`Ctrl+L` 清屏。
- 输入框提示符与边框使用品牌橙，帮助行使用弱化灰。

输出与输入交错时使用 `patch_stdout`，避免 Rich 输出破坏输入框。

### 5.6 REPL 中的报告呈现

- 执行 `/diff` 后先显示一行工具状态：

```text
⏺ diff  basic → basic_v2/case2
  ⎿ 完成 · 1 个元件删除 · 1 个网络断开 · 2 条风险（耗时 0.42s）
```

- 然后显示摘要卡、风险区和各域概览，不默认刷出整份长报告。
- `/show <域>` 展开详情；`/show all` 输出与单次命令相同的完整报告。
- 执行中显示转圈动画；失败显示中文错误与修复建议，不退出 REPL。

## 6. 可选模型接入通道

### 6.1 设计原则

- 核心功能不依赖模型；未配置时全部本地能力可用。
- 统一使用 OpenAI 兼容协议（`/chat/completions`），覆盖主流服务与本地模型。
- 模型只接收结构化摘要与用户问题，不接收完整工程内容。
- 模型不能执行命令、写文件或改变审查结论。
- 所有失败只影响当前回答，不中断会话。

### 6.2 配置优先级

从高到低：

1. REPL 内 `/model use` / `/model set` 的会话级覆盖。
2. 环境变量（兼容现有 `BOARDDIFF_AI_BASE_URL` / `_MODEL` / `_API_KEY`）。
3. 项目配置 `.boarddiff.json`。
4. 用户配置 `~/.boarddiff/config.json`。

项目配置加入 `.gitignore`，不保存 API Key。

### 6.3 配置结构

```json
{
  "ai": {
    "provider": "deepseek",
    "base_url": "https://api.deepseek.com/v1",
    "model": "deepseek-chat",
    "api_key_env": "DEEPSEEK_API_KEY",
    "stream": true,
    "timeout": 60
  }
}
```

- `provider`：服务商预设。
- `base_url`：接口地址，必须以 `/v1` 或兼容路径结尾。
- `model`：模型名称。
- `api_key_env`：推荐方式，从环境变量读取 Key。
- `api_key`：可选，直接保存 Key；界面明确提示风险。
- `stream`：是否流式输出。
- `timeout`：请求超时秒数。
- `headers`：可选自定义请求头，用于代理或特殊网关。

### 6.4 内置预设

| 预设 | 服务商 | 默认接口地址 | Key 环境变量 |
| --- | --- | --- | --- |
| `deepseek` | DeepSeek（深度求索） | `https://api.deepseek.com/v1` | `DEEPSEEK_API_KEY` |
| `openai` | OpenAI | `https://api.openai.com/v1` | `OPENAI_API_KEY` |
| `qwen` | 通义千问（DashScope 兼容模式） | `https://dashscope.aliyuncs.com/compatible-mode/v1` | `DASHSCOPE_API_KEY` |
| `kimi` | Kimi（月之暗面） | `https://api.moonshot.cn/v1` | `MOONSHOT_API_KEY` |
| `glm` | 智谱 GLM | `https://open.bigmodel.cn/api/paas/v4` | `ZHIPU_API_KEY` |
| `ollama` | Ollama（本地） | `http://localhost:11434/v1` | 无需 |
| `lmstudio` | LM Studio（本地） | `http://localhost:1234/v1` | 无需 |
| `custom` | 自定义（OpenAI 兼容） | 用户输入 | 用户指定 |

模型名称允许覆盖；预设只提供常用默认值，不作为硬编码限制。

### 6.5 配置命令

```text
boarddiff config init     引导式配置：选预设 → 填地址/模型/Key → 测试连接 → 保存
boarddiff config show     查看当前生效配置（Key 打码）
boarddiff config test     发送最小请求测试连通性
boarddiff config path     显示用户配置与项目配置路径
```

`config init` 使用简单的中文问答（Typer Prompt，Key 输入隐藏显示），
不要求先进入 REPL；它是唯一会把配置写入磁盘的入口。

引导示例：

```text
选择模型服务商（provider）：
  1. DeepSeek（深度求索）
  2. OpenAI
  3. 通义千问（DashScope 兼容模式）
  4. Kimi（月之暗面）
  5. 智谱 GLM
  6. Ollama（本地模型，无需 API Key）
  7. 自定义（OpenAI 兼容接口）
请输入序号 [1]: 1

接口地址（base_url）[https://api.deepseek.com/v1]:
模型名称（model）[deepseek-chat]:
API Key 来源：
  1. 从环境变量读取（推荐，DEEPSEEK_API_KEY）
  2. 直接输入（将保存到本机配置文件）
请选择 [1]: 1

正在测试连接…… ✓ 连接成功（耗时 0.8s）
配置已保存到 C:\Users\<用户>\.boarddiff\config.json
```

### 6.6 REPL 内配置

- `/model` 显示当前服务商、模型、接口地址、Key 状态、流式开关。
- `/model use deepseek` 切换预设；缺 Key 时引导设置。
- `/model set model deepseek-chat` 修改配置；`/model set stream false` 关闭流式。
- 以上修改只影响当前会话；需要持久化时运行 `boarddiff config init`。
- `/model set` 不接受 `api_key`，避免密钥进入命令历史；Key 只能通过
  `config init` 的隐藏输入或环境变量设置。
- `/model test` 测试连接。
- Key 显示为 `sk-****1234`；不打印完整值。

### 6.7 问答流程

1. 用户输入自由文本（非 `/` 开头）。
2. 若没有上次 `diff` 结果 → 提示“请先执行 `/diff <旧> <新>`”。
3. 若未配置模型 → 提示“AI 问答未配置；核心功能可用，输入 `/model` 配置”。
4. 若已配置 → 组装消息：
   - 系统提示：只解释已有审查结果；不编造；以中文为主、常见术语中英
     结合；不执行命令。
   - 上下文：`build_prompt(result)`、风险列表、检查结果、BOM 摘要。
   - 用户问题。
5. 优先流式输出；SSE 解析失败或连接中断 → 自动降级为一次性请求。
6. 回答以 `✻` 开头，末尾附“AI 生成内容，请结合报告人工确认”。

### 6.8 安全与隐私

- 默认只发送结构化摘要，不发送 `.esch2` / `.epcb2` 原文。
- 不发送本机绝对路径；工程名可保留，路径替换为 `<工程>`。
- 不在日志、异常、界面中输出完整 Key。
- REPL 历史不记录含 Key 的命令；检测到疑似 Key 时拒绝写入并提示改用
  `config init` 或环境变量。
- 推荐 `api_key_env`，避免明文保存。
- 用户配置目录权限尽量限制为当前用户；Windows 下提示用户保护配置文件。
- 网络请求遵循系统代理环境变量。

## 7. 错误处理

| 场景 | 行为 |
| --- | --- |
| 工程路径不存在 | 中文三段式错误，退出码 1 |
| 未安装 `lceda-pro` | 提示 `--skip-validate` 或安装说明 |
| 终端不支持颜色 | 自动降级纯文本 |
| 终端字形缺失 | 自动降级 ASCII 符号 |
| REPL 输入为空 | 忽略，不报错 |
| REPL 命令未知 | 提示最接近的命令与 `/help` |
| 无上次结果执行 `/show` | 提示先执行 `/diff` |
| 模型未配置 | 提示 `/model`，核心功能继续 |
| 模型超时 / 断网 | 显示中文警告，保留报告与会话 |
| 流式解析失败 | 降级为非流式，再失败则提示 |
| 配置文件损坏 | 提示路径与修复方法，使用环境变量或默认值 |

## 8. 兼容性

- Python 3.10+。
- 新增运行时依赖：`prompt_toolkit`；配置使用 JSON，不新增 TOML 依赖。
- 保留现有 `diff` / `check` 子命令与所有参数。
- 新增 `--verbose`（仅 `--format terminal`），用于展开全部变更条目。
- 保留 `--format markdown|json` 的输出内容与测试。
- `--format terminal` 的文本内容会升级，但保留关键中文关键词
  （文件变更、元件变更、网络变更、PCB 变更、风险提示、解析警告）。
- `--output` 写文件时自动去除 ANSI。
- `NO_COLOR` 与 `--no-color` 生效。
- 不修改源工程文件。

## 9. 测试策略

新增测试：

- `test_ui_renderer.py`：摘要卡、分区、风险排序、窄屏降级、无 ANSI 文本。
- `test_repl.py`：命令解析、省略 `/`、引号路径、`/show` 复用、
  未知命令提示、`/exit`、非 TTY 不进入 REPL。
- `test_config.py`：优先级合并、项目配置不读 Key、Key 打码、
  配置损坏回退、`config show` 中文文案。
- `test_ai_stream.py`：SSE 解析、流式失败降级、未配置提示、
  只发送摘要不发送工程原文。
- `test_cli_ux.py`：`--no-color`、`--output` 纯文本、`NO_COLOR`。

回归要求：

- 现有 67 个测试全部通过。
- `examples/*/expected.md` 的 Markdown 内容不变。
- CI 在无 `lceda-pro`、无网络、无模型配置时通过。

## 10. 分阶段实施

| 阶段 | 内容 | 验收 |
| --- | --- | --- |
| 1. 视觉层 | `ui/` 主题、组件、渲染器；`terminal` 接入；降级与文案规范 | 单次 `diff` 输出清晰美观，非 TTY 纯文本，现有测试通过 |
| 2. REPL | 入口、命令解析、会话状态、历史/补全、`/show`、错误处理 | `boarddiff` 可连续操作，非 TTY 不阻塞 |
| 3. 模型接入 | `config.py`、预设、`config` 子命令、`/model`、流式问答、降级 | 无配置可用核心功能；配置后可问答；断网不影响会话 |
| 4. 演示适配 | 用真实 `tmp_compare` 工程验证；同步演示脚本与截图（需确认） | 演示效果与 README 展示一致 |

## 11. 验收标准

- `boarddiff diff tests/fixtures/basic tests/fixtures/basic_v2/case2`
  输出包含中文摘要卡、分区、风险等级与中文释义。
- `boarddiff` 进入 REPL；`/diff`、`/show`、`/help`、`/exit` 可用。
- 未配置模型时，全部核心功能与 REPL 命令可用，AI 提示为中文。
- `boarddiff config init` 可完成 DeepSeek 或 Ollama 配置并测试连接。
- 模型不可达时，REPL 继续运行，报告不丢失。
- `--format markdown` / `--format json` 输出不变。
- 非 TTY 环境不进入 REPL，CI 不挂起。
- 无 ANSI 泄漏到 `--output` 文件。
- 现有测试与新增测试全部通过。

## 12. 风险与对策

| 风险 | 对策 |
| --- | --- |
| Windows 终端字形/颜色差异 | Rich 能力检测 + ASCII 降级 + 纯文本模式 |
| prompt_toolkit 与 Rich 输出交错 | `patch_stdout`，输入结束后再渲染 |
| ANSI 写入文件 | `--output` 强制纯文本 |
| 模型幻觉 | 只发送摘要；系统提示强约束；界面标注 AI 生成 |
| Key 泄露 | 环境变量优先；界面打码；项目配置不入库 |
| 模型服务差异 | 统一 OpenAI 兼容协议；自定义 base_url/headers |
| 报告变长刷屏 | REPL 默认摘要，`/show` 展开 |
| 改动影响现有测试 | 保留关键词；Markdown/JSON 不动；先跑全量回归 |

