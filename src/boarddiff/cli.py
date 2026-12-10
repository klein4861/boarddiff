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
