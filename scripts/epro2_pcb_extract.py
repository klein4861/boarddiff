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


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help=".epro2 工程文件")
    parser.add_argument("--uuid", required=True, help="PCB 文档 uuid")
    parser.add_argument("--name", required=True, help="输出工程目录名")
    parser.add_argument("--out", type=Path, required=True, help="输出根目录")
    args = parser.parse_args()
    total, lines = extract(args.source, args.uuid, args.name, args.out)
    print(f"extracted {args.name}: {total} rows, {lines} LINE")


if __name__ == "__main__":
    main()