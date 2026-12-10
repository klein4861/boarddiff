# boarddiff 目标验收表

本文档逐项对照设计文档（Spec）§1.1 的比赛硬性交付要求，标注当前状态与证据链接。

| # | 交付要求 | 状态 | 证据链接 |
| --- | --- | --- | --- |
| 1 | GitHub 公开仓库 | ✅ 已具备 | 远程仓库 `https://github.com/klein4861/boarddiff.git`（本地已配置 `origin`）；需在 GitHub 上将仓库设为 Public |
| 2 | 中文 README | ✅ 已交付 | [`README.md`](../README.md) |
| 3 | 目标验收表 | ✅ 已交付 | 本文档 `docs/acceptance.md` |
| 4 | 项目启动起的真实、连续 Commit/PR 记录 | ✅ 已具备 | `git log --oneline` 累计 30+ 个 commit（修复后重核），提交信息符合 `feat:/fix:/test:/docs:` + 中文简述约定 |
| 5 | 至少 3 个可运行测试案例 | ✅ 已交付（4 个） | [`examples/README.md`](../examples/README.md)、`tests/fixtures/basic_v2/`、[`examples/case4-git-mode/`](../examples/case4-git-mode/) |
| 6 | README 写明安装步骤、运行命令、预期结果 | ✅ 已交付 | [`README.md`](../README.md) 的“安装”“验收案例”两节 |
| 7 | 演示视频（目标用户、场景、真实输入输出、异常处理、完成情况） | 🔶 脚本已就绪，视频待录制 | [`docs/demo-script.md`](demo-script.md) |
| 8 | README 与视频话题均保留 `#嘉立创EDA AI生态热身赛` | ✅ 已交付 | [`README.md`](../README.md) 首部、[`docs/demo-script.md`](demo-script.md) |

## 逐项说明

### 1. GitHub 公开仓库

- 状态：✅ 已具备
- 说明：本地仓库已配置远程 `origin`（`https://github.com/klein4861/boarddiff.git`），
  发布前需在 GitHub 仓库设置中将可见性改为 Public，并推送全部提交。
- 证据：`git remote -v`

### 2. 中文 README

- 状态：✅ 已交付
- 说明：根目录 [`README.md`](../README.md) 使用中文撰写，包含项目简介、盲区叙事、
  安装、案例、CLI 参数表、已知限制与许可证说明。
- 证据：[`README.md`](../README.md)

### 3. 目标验收表

- 状态：✅ 已交付
- 说明：本文档即验收表，逐项对照 Spec §1.1 的交付要求。
- 证据：`docs/acceptance.md`

### 4. 连续 Commit / PR 记录

- 状态：✅ 已具备
- 说明：从项目启动至今按任务拆分提交，共 30+ 个 commit（修复后重核），覆盖解析层、diff 引擎、
  报告与 CLI、风险规则、回归检查、LCSC、CI/PR 集成与收官文档。
- 证据：`git log --oneline`

### 5. 至少 3 个可运行测试案例

- 状态：✅ 已交付（4 个）
- 说明：
  - 案例一“换器件”：改值 + 换封装；
  - 案例二“删器件断网”：删去耦电容并断网；
  - 案例三“PCB 改版”：走线与过孔变更；
  - 案例四（加分）：git 双 commit 模式。
- 证据：`examples/case1-change-part/`、`examples/case2-remove-cap/`、
  `examples/case3-pcb-routing/`、`examples/case4-git-mode/`

### 6. README 安装步骤 / 运行命令 / 预期结果

- 状态：✅ 已交付
- 说明：[`README.md`](../README.md) 提供 `pip install -e .` 与可选 `[lcsc]` 安装步骤，
  四个案例的运行命令，以及各自的预期结果描述。
- 证据：[`README.md`](../README.md)

### 7. 演示视频

- 状态：🔶 脚本已就绪，视频待录制
- 说明：分镜脚本 [`docs/demo-script.md`](demo-script.md) 已交付，覆盖目标用户与盲区、
  案例 1–3 实机操作、异常演示（坏行文件 + 离线 LCSC 降级）与完成情况对照；
  总时长控制在 10 分钟以内，并附 OBS 录制建议。视频录制与上传由用户执行。
- 证据：[`docs/demo-script.md`](demo-script.md)

### 8. 参赛话题

- 状态：✅ 已交付
- 说明：README 与演示脚本均保留话题 `#嘉立创EDA AI生态热身赛`。
- 证据：[`README.md`](../README.md)、[`docs/demo-script.md`](demo-script.md)
