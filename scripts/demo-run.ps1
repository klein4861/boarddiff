# boarddiff 演示脚本（自动播放版）
$ErrorActionPreference = "Continue"
Set-Location "D:\嘉立创EDA工具生态赛"
$env:BOARDDIFF_AI_BASE_URL = "http://127.0.0.1:15721/v1"
$env:BOARDDIFF_AI_MODEL = "deepseek-v4-flash"
$env:BOARDDIFF_AI_API_KEY = "local"

$doneFile = "D:\嘉立创EDA工具生态赛\scripts\.demo_done"
Remove-Item $doneFile -ErrorAction SilentlyContinue

function Section($title) {
    Write-Host ""
    Write-Host ("=" * 88) -ForegroundColor DarkGray
    Write-Host "  $title" -ForegroundColor Cyan
    Write-Host ("=" * 88) -ForegroundColor DarkGray
    Start-Sleep -Milliseconds 1800
}
function Note($text) {
    Write-Host "  > $text" -ForegroundColor Gray
    Start-Sleep -Milliseconds 1800
}
function Run($cmd) {
    Write-Host ""
    Write-Host "PS> $cmd" -ForegroundColor Yellow
    Start-Sleep -Milliseconds 500
    Invoke-Expression $cmd
    Start-Sleep -Seconds 6
}

Clear-Host
Write-Host ""
Write-Host "  boarddiff  |  给嘉立创 EDA 工程做 code review" -ForegroundColor Green
Write-Host ""
Note "目标用户：用 Git 管硬件的团队、AI 改板用户、PR 评审者"
Note "三个盲区：原始 JSON diff 不可读 / AI 改板无闭环复验 / CI 缺硬件变更门禁"
Note "工具把 .eprj3 变更解析为：文件 / 元件 / 网络 / PCB 四个域"
Start-Sleep -Seconds 5

Section "0. 工具入口"
Run "boarddiff --help"

Section "1. 案例一：换器件（改值 + 换封装）"
Note "预期：元件表出现 R1 封装与 Value 变化，并给出 R2 封装风险"
Run "boarddiff diff tests/fixtures/basic tests/fixtures/basic_v2/case1 --format markdown"

Section "2. 案例二：删器件断网（去耦电容）"
Note "预期：删除 C1 与 VCC 网络，R3 高风险提示，BOM 对比显示删除项"
Run "boarddiff diff tests/fixtures/basic tests/fixtures/basic_v2/case2 --format markdown --bom"

Section "3. 案例三：PCB 改版（走线与过孔）"
Note "预期：走线/过孔增删统计，按网络汇总，坐标统一换算为 mm"
Run "boarddiff diff tests/fixtures/basic tests/fixtures/basic_v2/case3 --format markdown"

Section "4. 真实工程：两个 PCB 布线版本对比"
Note "来自真实 .epro2 工程：同一数字秒表设计的两版布线（1023 vs 1015 条走线）"
Run "boarddiff diff tmp_compare/verA tmp_compare/verB --format markdown --skip-validate"

Section "5. 异常演示：坏行容错"
Note "在工程中插入一行无法解析的内容，工具应跳过坏行并继续输出报告"
$demo = "tests/fixtures/basic_v2/_demo_bad"
if (Test-Path $demo) { Remove-Item $demo -Recurse -Force }
Copy-Item -Recurse tests/fixtures/basic $demo
Add-Content -Path "$demo/sch/SCH_1.esch2" -Value "this is a broken line"
Run "boarddiff diff tests/fixtures/basic $demo --format markdown --skip-validate"
Remove-Item $demo -Recurse -Force

Section "6. 可选增强：AI 变更摘要（DeepSeek）"
Note "同一份 diff 交给模型生成自然语言说明；默认关闭，核心逻辑不依赖模型"
Run "boarddiff diff tests/fixtures/basic tests/fixtures/basic_v2/case2 --format markdown --skip-validate --ai-summary"

Section "7. 完成情况"
Note "P0：语义 Diff / 三种报告 / git 双 commit / validate 门禁 已完成"
Note "P1：风险规则 R1-R5 / 回归检查 C1-C5 / BOM / LCSC / CI 与 PR 评论 已完成"
Note "限制：图页无 PIN 行，引脚归属为元件粒度近似；format.validate 需传工程目录"
Write-Host ""
Write-Host "  仓库：https://github.com/klein4861/boarddiff" -ForegroundColor Green
Write-Host "  话题：#嘉立创EDA AI生态热身赛" -ForegroundColor Green
Write-Host ""
Start-Sleep -Seconds 8
Set-Content -Path $doneFile -Value "done"