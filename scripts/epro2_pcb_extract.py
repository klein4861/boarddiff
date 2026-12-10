"""Extract a PCB document from a JLCEDA .epro2 project into an .eprj3 folder."""
import argparse
import json
import sys
import zipfile
from pathlib import Path


def iter_docs(epru_text):
    current = None
    for line in epru_text.splitlines():
        stripped = line.rstrip().rstrip("|")
        if not stripped:
            continue
        head, sep, body = stripped.partition("||")
        if not sep:
            continue
        try:
            shell = json.loads(head)
        except json.JSONDecodeError:
            continue
        if shell.get("type") == "DOCHEAD":
            if current is not None:
                yield current
            try:
                payload = json.loads(body)
            except json.JSONDecodeError:
                payload = {}
            current = {"doc": payload, "lines": []}
        elif current is not None:
            current["lines"].append(stripped)
    if current is not None:
        yield current


def find_epru(archive: zipfile.ZipFile) -> str:
    for name in archive.namelist():
        if name.lower().endswith(".epru"):
            return name
    raise SystemExit("未在 .epro2 中找到 .epru 工程数据")


def extract(source: Path, uuid: str, name: str, out_root: Path) -> tuple[int, int]:
    with zipfile.ZipFile(source) as archive:
        text = archive.read(find_epru(archive)).decode("utf-8", errors="replace")
    for doc in iter_docs(text):
        payload = doc["doc"]
        if payload.get("docType") == "PCB" and payload.get("uuid") == uuid:
            target = out_root / name
            pcb_dir = target / "pcb"
            pcb_dir.mkdir(parents=True, exist_ok=True)
            (target / f"{name}.eprj3").write_text(
                '{"type":"META","ticket":1,"id":"META"}||{"name":"%s","version":"3.0"}|' % name + "\n",
                encoding="utf-8",
            )
            (pcb_dir / "PCB.epcb2").write_text("\n".join(doc["lines"]) + "\n", encoding="utf-8")
            return len(doc["lines"]), sum(1 for line in doc["lines"] if '"type":"LINE"' in line)
    raise SystemExit(f"未找到 PCB 文档: {uuid}")


def list_pcbs(source: Path) -> None:
    with zipfile.ZipFile(source) as archive:
        text = archive.read(find_epru(archive)).decode("utf-8", errors="replace")

    rows = []
    for doc in iter_docs(text):
        payload = doc["doc"]
        if payload.get("docType") != "PCB":
            continue
        lines = doc["lines"]
        deleted = len(lines) <= 2 and any('"type":"DELETE_DOC"' in line for line in lines)
        title = payload.get("title") or payload.get("name") or "未命名"
        tracks = sum(1 for line in lines if '"type":"LINE"' in line)
        status = "已删除/空" if deleted else "可对比"
        rows.append((payload.get("uuid", ""), len(lines), tracks, title, status))

    if not rows:
        print("未找到 PCB 文档")
        return

    print("PCB 列表：")
    for uuid, total, tracks, title, status in rows:
        print(f"  {uuid}  {total:5d} 行  {tracks:5d} 条走线  {title}  [{status}]")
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
    args = parser.parse_args()
    if args.list:
        list_pcbs(args.source)
        return
    if not (args.uuid and args.name and args.out):
        parser.error("提取时必须同时提供 --uuid、--name、--out；或使用 --list 查看 PCB")
    total, lines = extract(args.source, args.uuid, args.name, args.out)
    print(f"extracted {args.name}: {total} rows, {lines} LINE")


if __name__ == "__main__":
    main()
