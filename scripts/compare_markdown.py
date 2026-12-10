"""按行归一化比较两个 Markdown 文件（忽略行尾空白）。"""

import sys
from pathlib import Path


def _normalized_lines(path: str) -> list[str]:
    return [
        line.rstrip()
        for line in Path(path).read_text(encoding="utf-8").splitlines()
    ]


def main() -> None:
    if len(sys.argv) != 3:
        raise SystemExit("用法: compare_markdown.py ACTUAL EXPECTED")
    actual = _normalized_lines(sys.argv[1])
    expected = _normalized_lines(sys.argv[2])
    if actual != expected:
        print("输出与预期不一致")
        raise SystemExit(1)
    print("输出与预期一致")


if __name__ == "__main__":
    main()
