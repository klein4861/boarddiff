# boarddiff 验收案例

本目录包含四个可运行的验收案例，均基于 `tests/fixtures/basic` 基线工程与
`tests/fixtures/basic_v2` 变体工程构造，用于演示 `boarddiff` 的语义 Diff 与
变更审查能力。

| 案例 | 场景 | 输入 | 关键命令 |
| --- | --- | --- | --- |
| case1-change-part | 换器件：改值 + 换封装 | `basic` → `basic_v2/case1` | `boarddiff diff ... --format markdown` |
| case2-remove-cap | 删器件断网：删去耦电容 | `basic` → `basic_v2/case2` | `boarddiff diff ... --format markdown --bom` |
| case3-pcb-routing | PCB 改版：走线与过孔 | `basic` → `basic_v2/case3` | `boarddiff diff ... --format markdown` |
| case4-git-mode | git 双 commit 模式 | `case4-git-mode` 内两个 commit | `boarddiff diff HEAD~1 HEAD --format markdown` |

每个案例目录内的 `expected.md` 为固化后的预期输出，可直接用于回归比对。
运行命令与预期结果说明见仓库根目录 `README.md`。

> 说明：`case4-git-mode` 是一个独立的 git 演示仓库（两个 commit：
> 基线 `basic` 与变体 `case1`）。其 `.git` 未随主仓库提交，clone 后需按以下
> 命令重建内部仓库的两个 commit：

```bash
cd examples/case4-git-mode
git init -b master
git config user.name boarddiff
git config user.email boarddiff@example.com

cp ../../tests/fixtures/basic/Basic.eprj3 .
cp -r ../../tests/fixtures/basic/sch .
cp -r ../../tests/fixtures/basic/pcb .
git add -A
git commit -m "baseline"

rm -rf sch pcb Basic.eprj3
cp ../../tests/fixtures/basic_v2/case1/Basic.eprj3 .
cp -r ../../tests/fixtures/basic_v2/case1/sch .
cp -r ../../tests/fixtures/basic_v2/case1/pcb .
git add -A
git commit -m "variant"
```
