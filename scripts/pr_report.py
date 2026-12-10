import os
import subprocess
import sys
import tempfile
from pathlib import Path


def run_command(command: list[str]) -> subprocess.CompletedProcess[str]:
    print(f"+ {' '.join(command)}", file=sys.stderr)
    try:
        process = subprocess.run(command, capture_output=True, text=True)
    except FileNotFoundError as exc:
        print(f"pr_report 失败: 命令不存在: {command[0]} ({exc})", file=sys.stderr)
        raise SystemExit(1) from exc
    if process.stdout:
        print(process.stdout, file=sys.stderr)
    if process.stderr:
        print(process.stderr, file=sys.stderr)
    return process


def fail(message: str) -> int:
    print(f"pr_report 失败: {message}", file=sys.stderr)
    return 1


def main() -> int:
    base_ref = os.environ.get("GITHUB_BASE_REF")
    head_ref = os.environ.get("GITHUB_HEAD_REF")

    missing = [name for name, value in (("GITHUB_BASE_REF", base_ref), ("GITHUB_HEAD_REF", head_ref)) if not value]
    if missing:
        return fail("缺少环境变量: " + ", ".join(missing))

    report_path = Path(tempfile.mkstemp(prefix="boarddiff-report-", suffix=".md")[1])
    try:
        diff_command = [
            "boarddiff",
            "diff",
            base_ref,
            head_ref,
            "--format",
            "markdown",
            "--output",
            str(report_path),
            "--skip-validate",
        ]
        diff_result = run_command(diff_command)
        if diff_result.returncode != 0:
            return fail(f"boarddiff 执行失败（退出码 {diff_result.returncode}）")

        comment_command = [
            "gh",
            "pr",
            "comment",
            head_ref,
            "--body-file",
            str(report_path),
        ]
        comment_result = run_command(comment_command)
        if comment_result.returncode != 0:
            return fail(f"gh pr comment 执行失败（退出码 {comment_result.returncode}）")
    finally:
        report_path.unlink(missing_ok=True)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
