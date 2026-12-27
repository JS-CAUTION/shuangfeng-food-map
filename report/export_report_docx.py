"""将 experiment_report.md 导出为排版精美的 Word (.docx) 对照实验报告。

输出：report/湖南娄底双峰县家乡美食地图_对照实验报告.docx
特性：
- 统一微软雅黑（设置 w:eastAsia 防止 WPS/Word 中文字体回退）
- 暖棕乡土风味配色，与交互式美食地图、对比图表保持一致
- 自动渲染表格、公式框、行内加粗/代码、高清实验图表
- 自动附带 附录 A（13 道风味图鉴表）与 附录 B（对照组 A 原始 9 条审计样本表）
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import pandas as pd
from docx import Document
from docx.enum.table import WD_ALIGN_VERTICAL, WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import nsdecls, qn
from docx.shared import Cm, Inches, Pt, RGBColor

BASE_DIR = Path(__file__).resolve().parent.parent
MD_PATH = BASE_DIR / "report" / "experiment_report.md"
CATALOG_PATH = BASE_DIR / "data" / "food_catalog_13.csv"
EVAL_JSON_PATH = BASE_DIR / "experiments" / "eval_results.json"
OUT_DOCX = BASE_DIR / "report" / "湖南娄底双峰县家乡美食地图_对照实验报告.docx"

FONT_CN = "微软雅黑"
COLOR_BLACK = RGBColor(0x00, 0x00, 0x00)
COLOR_PRIMARY = COLOR_BLACK
COLOR_SECONDARY = COLOR_BLACK
COLOR_TEXT = COLOR_BLACK
COLOR_MUTED = COLOR_BLACK
HEX_PRIMARY = "000000"
HEX_HEADER_BG = "EDEDED"
HEX_ZEBRA = "FAFAFA"
HEX_CALLOUT_BG = "F7F7F7"
HEX_CALLOUT_BORDER = "000000"
HEX_BORDER = "BFBFBF"


def set_run_font(run, name: str = FONT_CN, size_pt: float = 10.5, bold: bool = False,
                 italic: bool = False, color: RGBColor = COLOR_TEXT) -> None:
    run.font.name = name
    run.font.size = Pt(size_pt)
    run.bold = bold
    run.italic = italic
    run.font.color.rgb = color
    rPr = run._r.get_or_add_rPr()
    rFonts = rPr.find(qn("w:rFonts"))
    if rFonts is None:
        rFonts = OxmlElement("w:rFonts")
        rPr.insert(0, rFonts)
    for attr in ("ascii", "hAnsi", "eastAsia", "cs"):
        rFonts.set(qn(f"w:{attr}"), name)


def set_cell_shading(cell, fill_hex: str) -> None:
    tcPr = cell._tc.get_or_add_tcPr()
    shd = parse_xml(f'<w:shd {nsdecls("w")} w:fill="{fill_hex}"/>')
    tcPr.append(shd)


def set_cell_margins(cell, top: int = 80, bottom: int = 80, left: int = 110, right: int = 110) -> None:
    tcPr = cell._tc.get_or_add_tcPr()
    tcMar = OxmlElement("w:tcMar")
    for side, val in (("top", top), ("bottom", bottom), ("left", left), ("right", right)):
        node = OxmlElement(f"w:{side}")
        node.set(qn("w:w"), str(val))
        node.set(qn("w:type"), "dxa")
        tcMar.append(node)
    tcPr.append(tcMar)


def set_table_borders(table, border_hex: str = HEX_BORDER) -> None:
    tblPr = table._tbl.tblPr
    borders = parse_xml(
        f'<w:tblBorders {nsdecls("w")}>'
        f'  <w:top w:val="single" w:sz="6" w:space="0" w:color="{HEX_PRIMARY}"/>'
        f'  <w:bottom w:val="single" w:sz="6" w:space="0" w:color="{HEX_PRIMARY}"/>'
        f'  <w:left w:val="none"/>'
        f'  <w:right w:val="none"/>'
        f'  <w:insideH w:val="single" w:sz="4" w:space="0" w:color="{border_hex}"/>'
        f'  <w:insideV w:val="single" w:sz="4" w:space="0" w:color="{border_hex}"/>'
        f'</w:tblBorders>'
    )
    tblPr.append(borders)


def prevent_row_split(row) -> None:
    trPr = row._tr.get_or_add_trPr()
    trPr.append(OxmlElement("w:cantSplit"))


def repeat_header_row(row) -> None:
    trPr = row._tr.get_or_add_trPr()
    trPr.append(OxmlElement("w:tblHeader"))


def add_callout_box(doc: Document, lines: list[str], bg_hex: str = HEX_CALLOUT_BG,
                    border_hex: str = HEX_CALLOUT_BORDER, center: bool = False, font_size: float = 10.5) -> None:
    tbl = doc.add_table(rows=1, cols=1)
    tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    cell = tbl.cell(0, 0)
    cell.width = Cm(16.0)
    set_cell_shading(cell, bg_hex)
    set_cell_margins(cell, top=110, bottom=110, left=180, right=160)
    tcPr = cell._tc.get_or_add_tcPr()
    tcBorders = parse_xml(
        f'<w:tcBorders {nsdecls("w")}>'
        f'  <w:top w:val="single" w:sz="4" w:space="0" w:color="CCCCCC"/>'
        f'  <w:bottom w:val="single" w:sz="4" w:space="0" w:color="CCCCCC"/>'
        f'  <w:left w:val="single" w:sz="18" w:space="0" w:color="{border_hex}"/>'
        f'  <w:right w:val="single" w:sz="4" w:space="0" w:color="CCCCCC"/>'
        f'</w:tcBorders>'
    )
    tcPr.append(tcBorders)
    for idx, line in enumerate(lines):
        p = cell.paragraphs[0] if idx == 0 else cell.add_paragraph()
        p.paragraph_format.space_before = Pt(2)
        p.paragraph_format.space_after = Pt(2)
        p.paragraph_format.line_spacing = 1.35
        if center:
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        add_rich_text(p, line, base_size=font_size, base_color=COLOR_PRIMARY if center else COLOR_TEXT, default_bold=center)
    prevent_row_split(tbl.rows[0])
    spacer = doc.add_paragraph()
    spacer.paragraph_format.space_before = Pt(0)
    spacer.paragraph_format.space_after = Pt(4)


def clean_inline_math(text: str) -> str:
    """将文中出现的少量 LaTeX 数学记号转换为 Word 中整洁易读的 Unicode 文本。"""
    replacements = [
        (r"$w_t = 0.50$", "wₜ = 0.50"),
        (r"$w_v = 0.30$", "wᵥ = 0.30"),
        (r"$w_l = 0.20$", "wₗ = 0.20"),
        (r"$S_{\text{taste}}$", "S_taste"),
        (r"$S_{\text{value}}$", "S_value"),
        (r"$S_{\text{local}}$", "S_local"),
        (r"$c_i = \mathbf{v}_i \cdot \mathbf{u}$", "cᵢ = vᵢ · u"),
        (r"$0.25 + 0.75 \cdot \frac{c_i - c_{\min}}{c_{\max} - c_{\min}}$", "0.25 + 0.75 × (cᵢ − c_min) / (c_max − c_min)"),
        (r"$p_i \le B$", "pᵢ ≤ B"),
        (r"$[0.68, 1.0]$", "[0.68, 1.0]"),
        (r"$+0.05$", "+0.05"),
        (r"$0.68 \cdot e^{-2.2 (p_i - B)/B}$", "0.68 × exp(−2.2 × (pᵢ − B) / B)"),
        (r"$d_i$", "dᵢ"),
        (r"$\mathbf{v}_i$", "vᵢ"),
        (r"$\mathbf{u}$", "u"),
        (r"$q$", "q"),
        (r"$B$", "B"),
    ]
    for old, new in replacements:
        text = text.replace(old, new)
    return text


INLINE_PATTERN = re.compile(r"(\*\*[^*]+\*\*|`[^`]+`|\*[^*]+\*)")


def add_rich_text(p, text: str, base_size: float = 10.5, base_color: RGBColor = COLOR_TEXT,
                  default_bold: bool = False) -> None:
    text = clean_inline_math(text)
    pos = 0
    for m in INLINE_PATTERN.finditer(text):
        if m.start() > pos:
            r = p.add_run(text[pos:m.start()])
            set_run_font(r, size_pt=base_size, bold=default_bold, color=base_color)
        tok = m.group(0)
        if tok.startswith("**") and tok.endswith("**"):
            r = p.add_run(tok[2:-2])
            set_run_font(r, size_pt=base_size, bold=True, color=base_color)
        elif tok.startswith("`") and tok.endswith("`"):
            r = p.add_run(tok[1:-1])
            set_run_font(r, name="Consolas", size_pt=max(8.5, base_size - 0.8),
                         bold=default_bold, color=COLOR_BLACK)
            # 为行内代码加浅灰底纹
            rPr = r._r.get_or_add_rPr()
            rPr.append(parse_xml(f'<w:shd {nsdecls("w")} w:val="clear" w:color="auto" w:fill="F2F2F2"/>'))
        elif tok.startswith("*") and tok.endswith("*"):
            r = p.add_run(tok[1:-1])
            set_run_font(r, size_pt=base_size, italic=True, bold=default_bold, color=base_color)
        pos = m.end()
    if pos < len(text):
        r = p.add_run(text[pos:])
        set_run_font(r, size_pt=base_size, bold=default_bold, color=base_color)


def add_styled_table(doc: Document, headers: list[str], rows: list[list[str]],
                     col_widths_cm: list[float] | None = None, font_size: float = 9.0,
                     alignments: list | None = None) -> None:
    tbl = doc.add_table(rows=len(rows) + 1, cols=len(headers))
    tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    tbl.autofit = False
    set_table_borders(tbl)

    # 表头
    hdr_row = tbl.rows[0]
    repeat_header_row(hdr_row)
    prevent_row_split(hdr_row)
    for j, h in enumerate(headers):
        cell = hdr_row.cells[j]
        if col_widths_cm:
            cell.width = Cm(col_widths_cm[j])
        cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
        set_cell_shading(cell, HEX_HEADER_BG)
        set_cell_margins(cell, top=90, bottom=90, left=85, right=85)
        p = cell.paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.paragraph_format.space_before = Pt(0)
        p.paragraph_format.space_after = Pt(0)
        r = p.add_run(h)
        set_run_font(r, size_pt=font_size, bold=True, color=COLOR_BLACK)

    # 数据行
    for i, row_data in enumerate(rows):
        row = tbl.rows[i + 1]
        prevent_row_split(row)
        for j, val in enumerate(row_data):
            cell = row.cells[j]
            if col_widths_cm:
                cell.width = Cm(col_widths_cm[j])
            cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
            if i % 2 == 1:
                set_cell_shading(cell, HEX_ZEBRA)
            set_cell_margins(cell, top=70, bottom=70, left=85, right=85)
            p = cell.paragraphs[0]
            p.paragraph_format.space_before = Pt(0)
            p.paragraph_format.space_after = Pt(0)
            p.paragraph_format.line_spacing = 1.2
            if alignments and j < len(alignments):
                p.alignment = alignments[j]
            add_rich_text(p, str(val), base_size=font_size, base_color=COLOR_TEXT)

    spacer = doc.add_paragraph()
    spacer.paragraph_format.space_before = Pt(0)
    spacer.paragraph_format.space_after = Pt(6)


def add_page_number_field(paragraph) -> None:
    def _field(name: str):
        r_begin = paragraph.add_run()
        set_run_font(r_begin, size_pt=9, color=COLOR_MUTED)
        r_begin._r.append(parse_xml(f'<w:fldChar {nsdecls("w")} w:fldCharType="begin"/>'))
        r_instr = paragraph.add_run()
        set_run_font(r_instr, size_pt=9, color=COLOR_MUTED)
        r_instr._r.append(parse_xml(f'<w:instrText {nsdecls("w")} xml:space="preserve"> {name} </w:instrText>'))
        r_sep = paragraph.add_run()
        set_run_font(r_sep, size_pt=9, color=COLOR_MUTED)
        r_sep._r.append(parse_xml(f'<w:fldChar {nsdecls("w")} w:fldCharType="separate"/>'))
        r_val = paragraph.add_run("1")
        set_run_font(r_val, size_pt=9, color=COLOR_MUTED)
        r_end = paragraph.add_run()
        set_run_font(r_end, size_pt=9, color=COLOR_MUTED)
        r_end._r.append(parse_xml(f'<w:fldChar {nsdecls("w")} w:fldCharType="end"/>'))

    r1 = paragraph.add_run("第 ")
    set_run_font(r1, size_pt=9, color=COLOR_MUTED)
    _field("PAGE")
    r2 = paragraph.add_run(" 页 / 共 ")
    set_run_font(r2, size_pt=9, color=COLOR_MUTED)
    _field("NUMPAGES")
    r3 = paragraph.add_run(" 页")
    set_run_font(r3, size_pt=9, color=COLOR_MUTED)


def add_heading(doc: Document, text: str, level: int) -> None:
    p = doc.add_paragraph()
    p.paragraph_format.keep_with_next = True
    if level == 1:
        p.paragraph_format.space_before = Pt(14)
        p.paragraph_format.space_after = Pt(6)
        pPr = p._p.get_or_add_pPr()
        pPr.append(parse_xml(
            f'<w:pBdr {nsdecls("w")}>'
            f'  <w:bottom w:val="single" w:sz="10" w:space="3" w:color="{HEX_CALLOUT_BORDER}"/>'
            f'</w:pBdr>'
        ))
        r = p.add_run(text)
        set_run_font(r, size_pt=14, bold=True, color=COLOR_PRIMARY)
    else:
        p.paragraph_format.space_before = Pt(10)
        p.paragraph_format.space_after = Pt(4)
        r = p.add_run(text)
        set_run_font(r, size_pt=11.5, bold=True, color=COLOR_SECONDARY)


def build_docx() -> Path:
    doc = Document()
    # 页面设置：A4，舒适页边距
    section = doc.sections[0]
    section.page_width = Cm(21.0)
    section.page_height = Cm(29.7)
    section.top_margin = Cm(2.2)
    section.bottom_margin = Cm(2.1)
    section.left_margin = Cm(2.3)
    section.right_margin = Cm(2.3)
    section.different_first_page_header_footer = True

    # 后续页眉页脚
    hdr = section.header.paragraphs[0]
    hdr.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    r_hdr = hdr.add_run("湖南娄底·双峰县家乡美食地图构建与幻觉风险评估报告")
    set_run_font(r_hdr, size_pt=8.5, color=COLOR_MUTED)
    ftr = section.footer.paragraphs[0]
    ftr.alignment = WD_ALIGN_PARAGRAPH.CENTER
    add_page_number_field(ftr)

    # 首页页脚居中页码
    ftr1 = section.first_page_footer.paragraphs[0]
    ftr1.alignment = WD_ALIGN_PARAGRAPH.CENTER
    add_page_number_field(ftr1)

    # 默认正文样式
    normal = doc.styles["Normal"]
    normal.font.name = FONT_CN
    normal.font.size = Pt(10.5)
    normal._element.rPr.rFonts.set(qn("w:eastAsia"), FONT_CN)

    # 封面标题区
    title_p = doc.add_paragraph()
    title_p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    title_p.paragraph_format.space_before = Pt(24)
    title_p.paragraph_format.space_after = Pt(8)
    r_title = title_p.add_run("基于开源大模型的家乡美食地图构建与\n幻觉风险评估报告")
    set_run_font(r_title, size_pt=20, bold=True, color=COLOR_PRIMARY)

    sub_p = doc.add_paragraph()
    sub_p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    sub_p.paragraph_format.space_after = Pt(14)
    r_sub = sub_p.add_run("——以湖南娄底·双峰县（杏子铺镇为原点）为例")
    set_run_font(r_sub, size_pt=12.5, bold=True, color=COLOR_SECONDARY)

    meta_rows = [
        "**课程题目**：考试题 3——基于开源大模型构建贴合个人口味、高性价比的家乡美食地图",
        "**研究区域**：湖南省娄底市双峰县（杏子铺镇、永丰街道、青树坪镇、荷叶镇、梓门桥镇香铺坳、锁石镇）",
        "**核心技术栈**：Ollama 本地部署 `bge-m3`（1024 维向量嵌入）+ `qwen2.5:7b`（Q4_K_M）+ `Folium` + `Streamlit`",
        "**开源仓库**：https://github.com/JS-CAUTION/shuangfeng-food-map",
        "**报告日期**：2026-12-27（数据实跑验证日期：2026-12-25）",
    ]
    add_callout_box(doc, meta_rows, font_size=9.5)

    # 解析 Markdown 正文
    raw_lines = MD_PATH.read_text(encoding="utf-8").splitlines()
    fig_idx = 0
    i = 0
    # 跳过开头已独立排版为封面的标题和元信息直到第一个 ## 1.
    while i < len(raw_lines) and not raw_lines[i].startswith("## "):
        i += 1

    while i < len(raw_lines):
        line = raw_lines[i].rstrip()
        stripped = line.strip()
        if not stripped or stripped == "---":
            i += 1
            continue

        if stripped.startswith("## "):
            add_heading(doc, stripped[3:].strip(), level=1)
            i += 1
            continue

        if stripped.startswith("### "):
            add_heading(doc, stripped[4:].strip(), level=2)
            i += 1
            continue

        if stripped.startswith("$$"):
            add_callout_box(
                doc,
                ["Scoreᵢ = 100 × ( wₜ · S_taste(i) + wᵥ · S_value(i) + wₗ · S_local(i) )"],
                bg_hex="F5F5F5",
                border_hex=HEX_PRIMARY,
                center=True,
                font_size=11.0,
            )
            i += 1
            continue

        img_match = re.match(r"^!\[([^\]]*)\]\(([^)]+)\)$", stripped)
        if img_match:
            caption, rel_path = img_match.group(1), img_match.group(2)
            img_path = (MD_PATH.parent / rel_path).resolve()
            if img_path.exists():
                fig_idx += 1
                p_img = doc.add_paragraph()
                p_img.alignment = WD_ALIGN_PARAGRAPH.CENTER
                p_img.paragraph_format.space_before = Pt(6)
                p_img.paragraph_format.space_after = Pt(2)
                p_img.paragraph_format.keep_with_next = True
                p_img.add_run().add_picture(str(img_path), width=Inches(5.9))

                p_cap = doc.add_paragraph()
                p_cap.alignment = WD_ALIGN_PARAGRAPH.CENTER
                p_cap.paragraph_format.space_after = Pt(8)
                rc = p_cap.add_run(f"图 {fig_idx}：{caption}")
                set_run_font(rc, size_pt=9.0, italic=True, color=COLOR_MUTED)
            i += 1
            continue

        # Markdown 表格块
        if stripped.startswith("|") and i + 1 < len(raw_lines) and raw_lines[i + 1].strip().startswith("|"):
            tbl_lines = []
            while i < len(raw_lines) and raw_lines[i].strip().startswith("|"):
                tbl_lines.append(raw_lines[i].strip())
                i += 1
            if len(tbl_lines) >= 3:
                headers = [c.strip() for c in tbl_lines[0].strip("|").split("|")]
                body = [
                    [c.strip() for c in row_l.strip("|").split("|")]
                    for row_l in tbl_lines[2:]
                ]
                widths = [5.8, 4.0, 4.0, 2.4] if len(headers) == 4 else None
                aligns = [WD_ALIGN_PARAGRAPH.LEFT, WD_ALIGN_PARAGRAPH.CENTER,
                          WD_ALIGN_PARAGRAPH.CENTER, WD_ALIGN_PARAGRAPH.CENTER] if len(headers) == 4 else None
                add_styled_table(doc, headers, body, col_widths_cm=widths, font_size=9.5, alignments=aligns)
            continue

        # 列表项（有序 / 无序 / 缩进子项）
        ul_match = re.match(r"^(\s*)-\s+(.*)$", line)
        ol_match = re.match(r"^(\s*)(\d+)\.\s+(.*)$", line)
        if ul_match:
            indent_spaces, content = len(ul_match.group(1)), ul_match.group(2)
            p = doc.add_paragraph()
            p.paragraph_format.left_indent = Cm(0.75 + (0.55 if indent_spaces >= 2 else 0.0))
            p.paragraph_format.first_line_indent = Cm(-0.35)
            p.paragraph_format.space_before = Pt(1.5)
            p.paragraph_format.space_after = Pt(2.5)
            p.paragraph_format.line_spacing = 1.32
            bullet = "◦  " if indent_spaces >= 2 else "•  "
            rb = p.add_run(bullet)
            set_run_font(rb, size_pt=10.0, bold=True, color=COLOR_SECONDARY)
            add_rich_text(p, content, base_size=10.0)
            i += 1
            continue
        if ol_match:
            num, content = ol_match.group(2), ol_match.group(3)
            p = doc.add_paragraph()
            p.paragraph_format.left_indent = Cm(0.75)
            p.paragraph_format.first_line_indent = Cm(-0.45)
            p.paragraph_format.space_before = Pt(1.5)
            p.paragraph_format.space_after = Pt(2.5)
            p.paragraph_format.line_spacing = 1.32
            rn = p.add_run(f"{num}. ")
            set_run_font(rn, size_pt=10.0, bold=True, color=COLOR_SECONDARY)
            add_rich_text(p, content, base_size=10.0)
            i += 1
            continue

        # 普通段落
        p = doc.add_paragraph()
        p.paragraph_format.space_before = Pt(2)
        p.paragraph_format.space_after = Pt(4.5)
        p.paragraph_format.line_spacing = 1.38
        p.paragraph_format.first_line_indent = Cm(0.74)
        add_rich_text(p, stripped, base_size=10.2)
        i += 1

    # 附录 A：13 道双峰地方风味图鉴汇总表
    doc.add_page_break()
    add_heading(doc, "附录 A：双峰 13 道地方风味与特产图鉴汇总", level=1)
    cat_df = pd.read_csv(CATALOG_PATH, dtype=str).fillna("")
    cat_rows = [
        [r["id"], r["dish_name"], r["category"], r["origin_area"], r["taste_description"]]
        for _, r in cat_df.iterrows()
    ]
    add_styled_table(
        doc,
        ["编号", "美食/特产名称", "品类", "核心产区/地域", "原图核验口味特点"],
        cat_rows,
        col_widths_cm=[1.3, 2.8, 1.4, 3.0, 7.9],
        font_size=8.6,
        alignments=[WD_ALIGN_PARAGRAPH.CENTER, WD_ALIGN_PARAGRAPH.LEFT,
                    WD_ALIGN_PARAGRAPH.CENTER, WD_ALIGN_PARAGRAPH.LEFT, WD_ALIGN_PARAGRAPH.LEFT],
    )

    # 附录 B：对照组 A（纯 qwen2.5:7b 无核验直出）9 条原始审计样本
    add_heading(doc, "附录 B：对照组 A（纯 qwen2.5:7b 无核验直出）原始审计样本", level=1)
    eval_data = json.loads(EVAL_JSON_PATH.read_text(encoding="utf-8"))
    b_rows = []
    for case in eval_data["cases"]:
        qid = case["query_id"]
        for a in case["baseline_audit"]:
            b_rows.append([
                qid,
                str(a["name"]),
                str(a["address"]),
                f"¥{a['avg_price_cny']}",
                str(a["open_status"]),
                str(a["risk_label"]),
            ])
    add_styled_table(
        doc,
        ["查询", "模型生成店名", "生成地址", "人均", "营业宣称", "风险评估"],
        b_rows,
        col_widths_cm=[1.1, 2.8, 5.2, 1.3, 1.7, 4.3],
        font_size=8.4,
        alignments=[WD_ALIGN_PARAGRAPH.CENTER, WD_ALIGN_PARAGRAPH.LEFT,
                    WD_ALIGN_PARAGRAPH.LEFT, WD_ALIGN_PARAGRAPH.CENTER,
                    WD_ALIGN_PARAGRAPH.CENTER, WD_ALIGN_PARAGRAPH.LEFT],
    )

    OUT_DOCX.parent.mkdir(parents=True, exist_ok=True)
    doc.save(str(OUT_DOCX))
    return OUT_DOCX


if __name__ == "__main__":
    saved = build_docx()
    print(f"已导出 Word 报告：{saved}（{saved.stat().st_size / 1024:.1f} KB）")
