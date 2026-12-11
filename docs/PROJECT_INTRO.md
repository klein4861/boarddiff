# boarddiff 项目介绍

演示视频：[demo/boarddiff_demo.mp4](../demo/boarddiff_demo.mp4)

## 一、场景与痛点：已实现

针对嘉立创 EDA `.eprj3` 工程采用行式 JSON、人工难以直接阅读和 review 的问题，交付了语义级差异审查工具。工具覆盖文件、元件、网络、PCB 四个领域，能把“改了什么”转换成可读的变更报告。

同时支持 `.epro2`、`.eprj2` 的读取和转换：嘉立创导出的工程可以先提取为 `.eprj3`，再进入语义 diff；提取结果按官方目录规范生成，可重新交给嘉立创 EDA 打开。

## 二、核心功能：已实现

1. 三种报告格式：`terminal`、`markdown`、`json`，包含变更概览和风险提示区。
2. 元件身份匹配降级链：位号 → LCSC/uuid → 位置近似。
3. 风险规则 R1–R5：电源去耦器件删除、封装变化、网络断连、位号重复、参数替换。
4. 变更回归检查 C1–C5：单引脚网络、位号缺失/重复、网络名非法、缺 LCSC、可选 `sch_Drc` 门禁。
5. BOM 对比与 LCSC 器件信息：本地缓存，离线时自动降级。
6. GitHub Actions CI 与 PR 自动变更报告评论。
7. 工程接入：`projects` 自动扫描、`.epro2 --list/--full/--uuid` 提取、`.eprj2` 自动转换。
8. PCB 元件解析：从 PCB 的 `COMPONENT + ATTR` 还原位号、器件和封装；即使只提取单块 PCB，也能检测 C7/C8 这类元件增删。
9. 嘉立创双向互通：`boarddiff open` 支持 `.eprj3`、`.eprj2`、`.epro2`，`.eprj3` 在编辑器中保存后会同步回磁盘。
10. 编号引用：CLI 的 `compare --old/--new` 与 REPL 的 `/diff`、`/check` 都支持直接传 `projects` 编号。

## 三、EDA 接入方案：已实现

直接解析 `.esch2`/`.epcb2` 行式 JSON，只读工程，不修改原始设计。集成官方 `lceda-pro format.validate` 合法性门禁与 `doc format` 字段核对，可选调用 `sch_Drc.check`；同时兼容 `lceda-pro` 和 `easyeda-pro` 两种发行版可执行文件。

输入支持“两个工程目录”和“两个 git commit”两种模式。对于新版加密 `.eprj2`，不直接破解数据库，而是调用嘉立创客户端导出 `.epro2`，再按官方 `.eprj3` 目录布局转换，保证互通性。

### 兼容性矩阵

兼容性按“已实测 / 已支持 / 限制”分开说明，避免把“代码里存在路径”误写成“所有环境都验证过”。

| 对象 | 支持方式 | 状态 |
| --- | --- | --- |
| `.eprj3` 目录 | 直接 `diff` / `check` / `open`；读取官方 `sch/<原理图>/<图页>.esch2`、`pcb/*.epcb2` 布局 | 本机实测 |
| `.epro2` 归档 | `projects` 扫描；`--list` 查看 PCB；`--uuid` 提取单板；`--full` 提取整工程；`open` 直接打开 | 本机实测 |
| 旧式 `.eprj2` / SQLite 文档表 | 直接解压 `dataStr` 并生成 `.eprj3` | 自动化测试覆盖 |
| 新版加密 `.eprj2` | 调用嘉立创客户端导出 `.epro2`，再转换为 `.eprj3` | 真实官方示例实测 |
| `lceda-pro` | PATH / 默认安装路径 / `LCEDA_PRO`；可选自动启动服务 | 本机 4.1.128 实测 |
| `easyeda-pro` | 与 `lceda-pro` 相同的桥接入口 | 代码支持，未在本机实测 |
| CRLF / LF 行尾 | 校验器兼容读取；boarddiff 写出统一使用 LF | 已验证 |
| Git 引用 | `HEAD~1`、commit、branch 作为 diff 输入 | 案例与 CI 覆盖 |
| Python | Python 3.10+ | 项目声明与 CI 覆盖 |

明确不包含：`.eprj` V2、`.elib` 库工程的自动扫描；Linux/macOS 客户端桥接；没有安装嘉立创桌面客户端时的加密 `.eprj2` 转换。

## 四、交付与验证：已实现

交付可运行的 Python CLI：`pip install -e .` 后使用 `boarddiff diff`、`boarddiff check`、`boarddiff open`。当前自动化测试为 **169 passed**。

提供 4 个可复现验收案例（换器件、删去耦电容断网、PCB 走线/过孔改版、git 双 commit 模式），每例附运行命令与预期输出。CI 包含单元测试与案例回归两个 job，PR 工作流会自动生成变更报告评论。

演示材料包括：

- 终端演示视频：`demo/boarddiff_demo.mp4`
- OBS 录制脚本：`demo/record_welcome_demo.py`
- 演示工作区与脚本：`demo/boarddiff_demo.ps1`

## 五、现有限制

1. 图页 `.esch2` 不包含 `PIN` 行（官方格式决定），引脚归属采用“导线端点 → 最近元件”的元件粒度近似；精确引脚归属计划在后续版本通过官方网表导出增强。
2. `format.validate` 不支持顶层 `.eprj3` 文件，需传入工程目录或单文件。
3. 位置匹配是近似兜底，不确定的对应关系需要人工复核。
4. CI 环境没有 `lceda-pro`，validate 门禁在 CI 中按条件执行。
5. 新版加密 `.eprj2` 的转换依赖本机安装嘉立创 EDA 专业版；未安装时会给出明确提示。

## 六、复现方法

```bash
git clone https://github.com/klein4861/boarddiff.git
cd boarddiff
pip install -e ".[dev,lcsc]"
pytest tests -q
```

预期结果：`169 passed`。

按 README 的四个案例命令执行，实际输出与 `examples/*/expected.md` 一致；PR 流程见 `.github/workflows/`。

终端演示可以直接运行：

```powershell
boarddiff
```

从欢迎页开始，按页面中的流程依次执行 `projects`、`extract --list`、`extract --uuid`、`diff`，最后用 `open` 回到嘉立创 EDA 检查。
