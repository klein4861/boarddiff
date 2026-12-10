# AI 变更摘要验证记录

## 验证环境

- 宿主：Codex CLI（Windows）
- 接入方式：CC Switch 本地代理，OpenAI 兼容接口 `POST /v1/chat/completions`
- 厂商：DeepSeek
- 模型：`deepseek-v4-flash`（代理侧映射 `deepseek-flash`）
- 日期：2026-12-10

## 测试样例

案例二（删去耦电容断网）：`tests/fixtures/basic` → `tests/fixtures/basic_v2/case2`

## 运行命令

```bash
export BOARDDIFF_AI_BASE_URL="http://127.0.0.1:15721/v1"
export BOARDDIFF_AI_MODEL="deepseek-v4-flash"
export BOARDDIFF_AI_API_KEY="local"

boarddiff diff tests/fixtures/basic tests/fixtures/basic_v2/case2 \
  --format markdown --skip-validate --ai-summary
```

## 预期结果

- 报告末尾出现 `## AI 变更摘要`；
- 摘要提到被删除的 `C1` 与 `VCC` 网络，并提示人工确认供电/滤波功能；
- 主报告的文件、元件、网络、PCB 与风险部分不受影响。

## 实测输出（摘录）

```text
## AI 变更摘要

本次变更未新增或删除文件，PCB 走线与过孔数量均无变化。元件方面删除了 C1（d002），
网络方面删除了 VCC。主要风险在于 C1 及 VCC 网络删除可能影响相关电路功能或供电连接，
需结合原理图确认其作用及删除原因。还需人工确认 VCC 网络删除后相关连接是否已妥善处理，
以及原理图与 PCB 是否存在不一致。
```

## 说明与限制

- 该功能为可选增强，默认关闭；核心 diff、风险规则与检查不依赖任何模型。
- 模型服务不可达时，CLI 打印警告并跳过 AI 摘要，本地报告照常输出。
- 不同模型/温度下文字表述不保证逐字一致；结构化行为由 `tests/test_ai.py` 的 mock 测试锁定。