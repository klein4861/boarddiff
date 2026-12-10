# -*- coding: utf-8 -*-
"""将本项目的 Markdown 文档转换为排版规范的 .docx。"""
import re
from pathlib import Path

from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor

EAST = "微软雅黑"
ASCII = "Calibri"
MONO = "Consolas"
BLACK = RGBColor(0, 0, 0)
GRAY = RGBColor(0x59, 0x59, 0x59)
TABLE_BORDER = "D9D9D9"
HEADER_FILL = "1F3864"
ROW_ALT_FILL = "EEF3FA"
CODE_FILL = "F2F2F2"
CODE_MAX = 88

def set_font(run, ascii_font=ASCII, east=EAST, size=10.5, bold=False, color=BLACK, italic=False):
    run.font.name = ascii_font
    run._element.rPr.rFonts.set(qn("w:ascii"), ascii_font)
    run._element.rPr.rFonts.set(qn("w:hAnsi"), ascii_font)
    run._element.rPr.rFonts.set(qn("w:eastAsia"), east)
    run.font.size = Pt(size)
    run.font.bold = bold
    run.font.italic = italic
    run.font.color.rgb = color

def set_shading(paragraph, fill):
    pPr = paragraph._p.get_or_add_pPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:fill"), fill)
    pPr.append(shd)

def set_cell_borders(cell):
    tcPr = cell._tc.get_or_add_tcPr()
    borders = OxmlElement("w:tcBorders")
    for edge in ("top", "left", "bottom", "right"):
        el = OxmlElement("w:" + edge)
        el.set(qn("w:val"), "single")
        el.set(qn("w:sz"), "4")
        el.set(qn("w:color"), TABLE_BORDER)
        borders.append(el)
    tcPr.append(borders)

def set_cell_fill(cell, fill):
    tcPr = cell._tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:fill"), fill)
    tcPr.append(shd)

INLINE = re.compile(r"(\*\*.+?\*\*|`[^`]+`)")

def add_inline_runs(paragraph, text, size=10.5, color=BLACK):
    for part in INLINE.split(text):
        if not part:
            continue
        if part.startswith("**") and part.endswith("**"):
            run = paragraph.add_run(part[2:-2])
            set_font(run, size=size, bold=True, color=color)
        elif part.startswith("`") and part.endswith("`"):
            run = paragraph.add_run(part[1:-1])
            set_font(run, ascii_font=MONO, east=MONO, size=max(size - 1, 8), color=color)
        else:
            run = paragraph.add_run(part)
            set_font(run, size=size, color=color)

def style_heading(doc, level, text):
    p = doc.add_heading("", level=level)
    p.paragraph_format.keep_with_next = True
    run = p.add_run(text)
    sizes = {1: 15, 2: 12.5, 3: 11}
    set_font(run, size=sizes[level], bold=True)
    p.paragraph_format.space_before = Pt(14 if level == 1 else 10)
    p.paragraph_format.space_after = Pt(6)
    return p

def split_long_code_line(line):
    if len(line) <= CODE_MAX:
        return [line]
    parts = []
    current = line
    while len(current) > CODE_MAX:
        cut = max(current.rfind(",", 0, CODE_MAX), current.rfind(" ", 0, CODE_MAX))
        if cut <= 8:
            parts.append(current[:CODE_MAX - 1] + "-")
            current = current[CODE_MAX - 1:]
        else:
            parts.append(current[:cut + 1])
            current = "    " + current[cut + 1:].lstrip()
    parts.append(current)
    return parts

def add_code_block(doc, lines):
    keep_block = len(lines) <= 14
    count = 0
    for line in lines:
        for sub in split_long_code_line(line):
            p = doc.add_paragraph()
            p.paragraph_format.space_after = Pt(0)
            p.paragraph_format.left_indent = Inches(0.15)
            p.paragraph_format.right_indent = Inches(0.1)
            if keep_block:
                p.paragraph_format.keep_with_next = True
            run = p.add_run(sub if sub else " ")
            set_font(run, ascii_font=MONO, east=MONO, size=8.5)
            set_shading(p, CODE_FILL)
            count += 1
    if count:
        doc.paragraphs[-1].paragraph_format.space_after = Pt(8)

def add_table(doc, rows):
    max_cols = max(len(r) for r in rows)
    table = doc.add_table(rows=len(rows), cols=max_cols)
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    usable = 6.5

    def weight_of(text):
        return sum(2 if ord(ch) > 0x2E80 else 1 for ch in text)

    weights = []
    min_widths = []
    for c in range(max_cols):
        w = max((weight_of(rows[r][c]) for r in range(len(rows))), default=2)
        weights.append(min(max(w, 4), 80))
        longest = max((max((len(seg) for seg in re.split(r"[ ,/]", rows[r][c])), default=1) for r in range(len(rows))), default=1)
        min_widths.append(int(Inches(0.25) + Pt(longest * 9.5)))
    total = sum(weights)
    cols = [max(int(Inches(usable * weights[c] / total)), min_widths[c]) for c in range(max_cols)]
    col_sum = sum(cols)
    if col_sum > int(Inches(usable)):
        ratio = int(Inches(usable)) / col_sum
        cols = [int(x * ratio) for x in cols]
    for c in range(max_cols):
        for cell in table.columns[c].cells:
            cell.width = cols[c]
    trPr = table.rows[0]._tr.get_or_add_trPr()
    tblHeader = OxmlElement("w:tblHeader")
    tblHeader.set(qn("w:val"), "true")
    trPr.append(tblHeader)
    for r, row in enumerate(rows):
        for c in range(max_cols):
            text = row[c] if c < len(row) else ""
            cell = table.cell(r, c)
            set_cell_borders(cell)
            p = cell.paragraphs[0]
            p.paragraph_format.space_after = Pt(2)
            p.paragraph_format.space_before = Pt(2)
            if r == 0:
                set_cell_fill(cell, HEADER_FILL)
                run = p.add_run(text)
                set_font(run, size=9.5, bold=True, color=RGBColor(0xFF, 0xFF, 0xFF))
            else:
                if r % 2 == 0:
                    set_cell_fill(cell, ROW_ALT_FILL)
                add_inline_runs(p, text, size=9.5)
    return table

def add_page_number(footer):
    p = footer.paragraphs[0]
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = p.add_run()
    fld1 = OxmlElement("w:fldChar")
    fld1.set(qn("w:fldCharType"), "begin")
    instr = OxmlElement("w:instrText")
    instr.set(qn("xml:space"), "preserve")
    instr.text = " PAGE "
    fld2 = OxmlElement("w:fldChar")
    fld2.set(qn("w:fldCharType"), "end")
    run._r.append(fld1)
    run._r.append(instr)
    run._r.append(fld2)
    set_font(run, size=9, color=GRAY)

LABELED = re.compile(r"^(实现细节|CLI 契约|注)：(.*)$", re.S)

def convert(md_path, docx_path, title, subtitle, date_line, author_line):
    text = Path(md_path).read_text(encoding="utf-8")
    doc = Document()
    sec0 = doc.sections[0]
    for sec in (sec0,):
        sec.page_width = Inches(8.5)
        sec.page_height = Inches(11)
        sec.top_margin = Inches(0.9)
        sec.bottom_margin = Inches(0.9)
        sec.left_margin = Inches(1.0)
        sec.right_margin = Inches(1.0)

    normal = doc.styles["Normal"]
    normal.font.name = ASCII
    normal.font.size = Pt(10.5)
    normal._element.rPr.rFonts.set(qn("w:eastAsia"), EAST)
    normal.paragraph_format.space_after = Pt(5)
    normal.paragraph_format.line_spacing = 1.22

    for style_name in ("Title", "Heading 1", "Heading 2", "Heading 3"):
        st = doc.styles[style_name]
        st.font.color.rgb = BLACK
        st.font.name = ASCII
        if st.element.rPr is not None:
            st.element.rPr.rFonts.set(qn("w:eastAsia"), EAST)

    # 封面（第一 section，无页码）
    for _ in range(12):
        doc.add_paragraph()
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = p.add_run(title)
    set_font(run, size=20, bold=True)
    p2 = doc.add_paragraph()
    p2.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p2.paragraph_format.space_before = Pt(10)
    run2 = p2.add_run(subtitle)
    set_font(run2, size=12, color=GRAY)
    doc.add_paragraph()
    p3 = doc.add_paragraph()
    p3.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run3 = p3.add_run(date_line)
    set_font(run3, size=10.5, color=GRAY)
    p4 = doc.add_paragraph()
    p4.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run4 = p4.add_run(author_line)
    set_font(run4, size=10.5, color=GRAY)

    # 正文 section（带页码，从 1 开始）
    sec1 = doc.add_section(WD_SECTION.NEW_PAGE)
    sec1.page_width = Inches(8.5)
    sec1.page_height = Inches(11)
    sec1.top_margin = Inches(0.9)
    sec1.bottom_margin = Inches(0.9)
    sec1.left_margin = Inches(1.0)
    sec1.right_margin = Inches(1.0)
    pg_num = OxmlElement("w:pgNumType")
    pg_num.set(qn("w:start"), "1")
    sec1._sectPr.append(pg_num)
    sec1.footer.is_linked_to_previous = False
    add_page_number(sec1.footer)

    lines = text.splitlines()
    i = 0
    while i < len(lines):
        line = lines[i]
        if not line.strip() or line.strip() == "---":
            i += 1
            continue
        if line.startswith("```"):
            if len(doc.paragraphs):
                doc.paragraphs[-1].paragraph_format.keep_with_next = True
            block = []
            i += 1
            while i < len(lines) and not lines[i].startswith("```"):
                block.append(lines[i])
                i += 1
            i += 1
            add_code_block(doc, block)
            continue
        if line.startswith("|") and i + 1 < len(lines) and re.match(r"^\s*\|[\s\-:|]+\|\s*$", lines[i + 1]):
            rows = [[c.strip() for c in line.strip().strip("|").split("|")]]
            i += 2
            while i < len(lines) and lines[i].startswith("|"):
                rows.append([c.strip() for c in lines[i].strip().strip("|").split("|")])
                i += 1
            add_table(doc, rows)
            doc.add_paragraph()
            continue
        if line.startswith("#### "):
            style_heading(doc, 3, line[5:].strip())
        elif line.startswith("### "):
            style_heading(doc, 2, line[4:].strip())
        elif line.startswith("## "):
            style_heading(doc, 1, line[3:].strip())
        elif line.startswith("# "):
            style_heading(doc, 1, line[2:].strip())
        elif line.startswith("- [ ] "):
            p = doc.add_paragraph(style="List Bullet")
            p.paragraph_format.keep_with_next = True
            run = p.add_run("☐ ")
            set_font(run, size=10.5)
            add_inline_runs(p, line[6:].strip())
        elif line.startswith("- "):
            p = doc.add_paragraph(style="List Bullet")
            p.paragraph_format.keep_with_next = True
            add_inline_runs(p, line[2:].strip())
        elif re.match(r"^\d+\. ", line):
            p = doc.add_paragraph()
            p.paragraph_format.keep_with_next = True
            add_inline_runs(p, line.strip())
        elif line.startswith(">"):
            p = doc.add_paragraph()
            p.paragraph_format.left_indent = Inches(0.25)
            add_inline_runs(p, line.lstrip("> ").strip(), color=GRAY)
        else:
            m = LABELED.match(line.strip())
            if m and len(m.group(2)) > 0:
                p = doc.add_paragraph()
                nxt = i + 1
                while nxt < len(lines) and not lines[nxt].strip():
                    nxt += 1
                if nxt < len(lines) and lines[nxt].strip().startswith(("- ", "- [ ]")):
                    p.paragraph_format.keep_with_next = True
                run = p.add_run(m.group(1) + "：")
                set_font(run, size=10.5, bold=True)
                add_inline_runs(p, m.group(2))
            else:
                p = doc.add_paragraph()
                nxt = i + 1
                while nxt < len(lines) and not lines[nxt].strip():
                    nxt += 1
                if nxt < len(lines) and lines[nxt].strip().startswith(("- ", "- [ ]")):
                    p.paragraph_format.keep_with_next = True
                add_inline_runs(p, line.strip())
        i += 1
    doc.save(docx_path)
    print("saved:", docx_path)

if __name__ == "__main__":
    base = Path(r"D:\嘉立创EDA工具生态赛")
    convert(
        base / "docs/specs/2026-12-09-boarddiff-design.md",
        base / "docs/boarddiff设计文档.docx",
        "boarddiff 设计文档",
        "嘉立创EDA 工程语义 Diff 与变更审查工具 设计方案",
        "2026年12月9日",
        "klein4861",
    )
    convert(
        base / "docs/plans/2026-12-09-boarddiff-implementation.md",
        base / "docs/boarddiff实施计划.docx",
        "boarddiff 实施计划",
        "Task 1 至 Task 14 分步实施路线",
        "2026年12月9日",
        "klein4861",
    )