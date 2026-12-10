# boarddiff 演示视频分镜脚本

- 参赛话题：`#嘉立创EDA AI生态热身赛`
- 目标时长：≤ 10 分钟
- 录制工具：OBS（建议 1920×1080，30fps）
- 演示环境：Windows + PowerShell 7，已安装 `pip install -e .` 与 `lceda-pro`

## 分镜总览

| 时间段 | 章节 | 时长 | 内容 |
| --- | --- | --- | --- |
| 0:00–1:30 | 开场：目标用户与盲区 | 1.5 分钟 | 一句话定位 + 三个真实盲区 |
| 1:30–4:00 | 案例一：换器件 | 2.5 分钟 | 改值 + 换封装，讲解元件 / 风险输出 |
| 4:00–5:30 | 案例二：删器件断网 | 1.5 分钟 | 删去耦电容，讲解网络 / BOM / R3 |
| 5:30–7:00 | 案例三：PCB 改版 | 1.5 分钟 | 走线过孔统计，讲解 PCB 域 diff |
| 7:00–8:30 | 异常演示：坏行 + 离线 LCSC | 1.5 分钟 | 解析容错与离线降级 |
| 8:30–9:30 | 对照立项目标总结 | 1 分钟 | 完成情况与已知限制 |
| 9:30–10:00 | 收尾 | 0.5 分钟 | 仓库地址与话题 |

## 0:00–1:30 开场：目标用户与盲区

- 口头要点：
  - “boarddiff 把软件工程的 code review 范式带入硬件设计。”
  - 目标用户：用 Git 管理硬件工程的团队与个人、使用 AI 改板的用户、PR 评审者。
  - 三个盲区：原始 `.esch2` / `.epcb2` 行式 JSON diff 不可读；AI 改板后无闭环复验；
    CI / PR 缺硬件变更门禁。
- 画面：终端展示 `boarddiff --help`；切换到 README 盲区段落。

## 1:30–4:00 案例一：换器件（改值 + 换封装）

- 命令：

```bash
boarddiff diff tests/fixtures/basic tests/fixtures/basic_v2/case1 --format markdown
```

- 讲解要点：
  - 修改元件表出现 `R1`：`footprint: f001 → f003`、`attrs.Value: （空） → 1k`；
  - 风险提示出现 `[R2] medium 封装变化（R1）`；
  - 对应 `examples/case1-change-part/expected.md`。

## 4:00–5:30 案例二：删器件断网（删去耦电容）

- 命令：

```bash
boarddiff diff tests/fixtures/basic tests/fixtures/basic_v2/case2 --format markdown --bom
```

- 讲解要点：
  - 删除元件 `C1`，删除网络 `VCC`；
  - 风险提示 `[R3] high 网络断开/引脚失连（VCC）`；
  - `--bom` 追加 BOM 对比表，显示 `C1 | 删除`；
  - 对应 `examples/case2-remove-cap/expected.md`。

## 5:30–7:00 案例三：PCB 改版（走线与过孔）

- 命令：

```bash
boarddiff diff tests/fixtures/basic tests/fixtures/basic_v2/case3 --format markdown
```

- 讲解要点：
  - PCB 变更区显示“新增走线: 2、删除走线: 1、新增过孔: 1、删除过孔: 1”；
  - 按网络给出 VCC / GND 的增删统计；
  - 坐标统一换算为 mm 展示（mil → mm）；
  - 对应 `examples/case3-pcb-routing/expected.md`。

## 7:00–8:30 异常演示：坏行文件与离线 LCSC 降级

### 坏行文件（解析容错）

```bash
Copy-Item -Recurse tests/fixtures/basic tests/fixtures/basic_v2/_demo_bad
Add-Content tests/fixtures/basic_v2/_demo_bad/sch/SCH_1.esch2 "this is a broken line"
boarddiff diff tests/fixtures/basic tests/fixtures/basic_v2/_demo_bad --format markdown --skip-validate
```

- 讲解要点：
  - 坏行不会导致整盘失败，而是计入“解析警告：line N: 跳过无法解析的行”；
  - 其余变更照常输出；
  - 演示结束后清理 `_demo_bad` 目录。

### 离线 LCSC 降级

```bash
boarddiff diff tests/fixtures/basic tests/fixtures/basic_v2/case1 --format markdown --lcsc
```

- 讲解要点（二选一，按现场网络状态）：
  - 未安装 `requests`：提示先执行 `pip install -e ".[lcsc]"`；
  - 已安装但断网 / 请求失败：报告显示“离线降级，无法获取商城信息：C25804”。
- 强调：LCSC 为可选增强，核心 diff 不依赖网络。

## 8:30–9:30 对照立项目标总结

- 对照 Spec 的 P0 / P1 完成情况：
  - P0：语义 Diff、三种报告、git 双 commit、validate 门禁——全部完成；
  - P1：风险规则 R1–R5、回归检查 C1–C5、LCSC、BOM、GitHub Actions + PR 评论——完成；
  - 已知限制：仅覆盖已建模行类型、坐标换算约定、`lceda-pro` 环境依赖。

## 9:30–10:00 收尾

- 仓库地址：`https://github.com/klein4861/boarddiff`
- 参赛话题：`#嘉立创EDA AI生态热身赛`

## 录制建议

- 工具：OBS Studio；分辨率 1920×1080，帧率 30fps。
- 终端：PowerShell 7，字号调大（≥ 16pt），关闭终端换行干扰。
- 每段命令先粘贴、再回车执行，停留 2–3 秒展示输出，避免过快。
- 讲解口播与画面同步；异常演示段可提前准备好坏行变体与断网开关。
- 成片压缩至 10 分钟以内；导出 H.264，码率约 8–12 Mbps。
