"""List or extract PCB documents from a JLCEDA .epro2 project."""

import argparse
import sys
from pathlib import Path

try:
    from boarddiff.epro2 import extract_pcb, list_pcbs
    from boarddiff.errors import BoarddiffError
except ModuleNotFoundError:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
    from boarddiff.epro2 import extract_pcb, list_pcbs
    from boarddiff.errors import BoarddiffError


def list_pcb_documents(source: Path) -> None:
    docs = list_pcbs(source)
    if not docs:
        print("未找到 PCB 文档")
        return
    print("PCB 列表：")
    for doc in docs:
        title = doc.title or "未命名"
        print(
            f"  {doc.uuid}  {doc.rows:5d} 行  "
            f"{doc.tracks:5d} 条走线  {title}  [{doc.status}]"
        )
    print()
    print("提取示例：")
    print(
        "  python scripts/epro2_pcb_extract.py <epro2> "
        "--uuid <uuid> --name pcbA --out tmp_compare"
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help=".epro2 工程文件")
    parser.add_argument("--list", action="store_true", help="列出工程中的 PCB")
    parser.add_argument("--uuid", help="PCB 文档 uuid")
    parser.add_argument("--name", help="输出工程目录名")
    parser.add_argument("--out", type=Path, help="输出根目录")
    parser.add_argument("--force", action="store_true", help="覆盖同名导出目录")
    args = parser.parse_args()
    try:
        if args.list:
            list_pcb_documents(args.source)
            return
        if not (args.uuid and args.name and args.out):
            parser.error(
                "提取时必须同时提供 --uuid、--name、--out；"
                "或使用 --list 查看 PCB"
            )
        rows, tracks, target = extract_pcb(
            args.source,
            args.uuid,
            args.name,
            args.out,
            force=args.force,
        )
    except BoarddiffError as exc:
        raise SystemExit(f"错误：{exc}") from exc
    print(f"extracted {args.name}: {rows} rows, {tracks} LINE")
    print(f"工程目录：{target}")
    print(f"打开命令：boarddiff open --path \"{target}\"")


if __name__ == "__main__":
    main()
