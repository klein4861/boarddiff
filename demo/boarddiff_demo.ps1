$ErrorActionPreference = "Stop"
Set-Location (Join-Path $PSScriptRoot "workspace_final")
$Host.UI.RawUI.WindowTitle = "boarddiff 项目演示"

Add-Type @"
using System;
using System.Runtime.InteropServices;
public static class DemoWindow {
    [DllImport("kernel32.dll")]
    public static extern IntPtr GetConsoleWindow();
    [DllImport("user32.dll")]
    public static extern bool ShowWindow(IntPtr hWnd, int nCmdShow);
    [DllImport("user32.dll")]
    public static extern bool SetForegroundWindow(IntPtr hWnd);
}
"@

$handle = [DemoWindow]::GetConsoleWindow()
if ($handle -ne [IntPtr]::Zero) {
    [DemoWindow]::ShowWindow($handle, 3) | Out-Null
    [DemoWindow]::SetForegroundWindow($handle) | Out-Null
}

function Run-DemoCommand {
    param([string]$Command)
    Write-Host ""
    Write-Host ("PS> " + $Command) -ForegroundColor Green
    Start-Sleep -Milliseconds 700
    Invoke-Expression $Command
    Start-Sleep -Milliseconds 1500
}

Clear-Host

Write-Host "============================================================" -ForegroundColor DarkCyan
Write-Host "  boarddiff · 嘉立创EDA 工程变更审查" -ForegroundColor Cyan
Write-Host "  示例工程：数字秒表 TYPE-C" -ForegroundColor Cyan
Write-Host "============================================================" -ForegroundColor DarkCyan
Write-Host ""
Write-Host "目标：对比同一 .epro2 工程中的两块 PCB，检查走线与元件变化。" -ForegroundColor Gray
Start-Sleep -Milliseconds 1800

Run-DemoCommand 'boarddiff projects'
Run-DemoCommand 'boarddiff extract 1 --list'
Run-DemoCommand 'boarddiff extract 1 --uuid c910f0828196201c --name stopwatch_orig --out tmp_compare --force'
Run-DemoCommand 'boarddiff extract 1 --uuid 1d2468fa027b4c18 --name stopwatch_mod --out tmp_compare --force'
Run-DemoCommand 'boarddiff diff tmp_compare\stopwatch_orig tmp_compare\stopwatch_mod'
Start-Sleep -Seconds 6

Write-Host ""
Write-Host "============================================================" -ForegroundColor DarkCyan
Write-Host "  演示结论" -ForegroundColor Cyan
Write-Host "============================================================" -ForegroundColor DarkCyan
Write-Host "  ✓ 元件变化：删除 C7、C8" -ForegroundColor Yellow
Write-Host "  ✓ PCB 变化：+5V 网络删除 8 条走线" -ForegroundColor Yellow
Write-Host "  ✓ 风险提示：电源去耦可能受影响（HIGH）" -ForegroundColor Red
Write-Host ""
Write-Host "  后续可用 boarddiff open 在嘉立创EDA中继续检查。" -ForegroundColor Gray
Write-Host "============================================================" -ForegroundColor DarkCyan
Set-Content -LiteralPath (Join-Path $PSScriptRoot "demo_done.txt") -Value (Get-Date -Format o)
Start-Sleep -Seconds 10
