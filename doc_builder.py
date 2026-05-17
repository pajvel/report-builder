import io
import os
from copy import deepcopy
from typing import Dict, List, Tuple

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_LINE_SPACING
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor

from parser import ReportSection


class DocumentBuildError(Exception):
    pass


def build_report_from_markup(
    template_path: str,
    placeholders: Dict[str, str],
    sections: List[ReportSection],
    code_files: Dict[str, str],
    images_by_id: Dict[int, Tuple[str, bytes]],
) -> bytes:
    if not os.path.exists(template_path):
        raise DocumentBuildError(f"Не найден шаблон: {template_path}")

    doc = Document(template_path)
    _replace_placeholders(doc, placeholders)
    _configure_toc_styles(doc)
    _add_page_numbers(doc)
    _add_toc_page(doc)
    doc.add_page_break()

    prepared_sections = deepcopy(sections)
    for section in prepared_sections:
        _add_heading(doc, section.title)
        for el in section.elements:
            el_type = el.get("type")
            if el_type == "text":
                _add_body_paragraph(doc, el.get("text", ""))
            elif el_type == "code":
                _add_code_by_path(
                    doc,
                    path=el.get("path", ""),
                    line_spec=el.get("lines", ""),
                    code_files=code_files,
                )
            elif el_type == "screenshot":
                _add_screenshot_by_id(
                    doc,
                    shot_id=int(el.get("id", 0)),
                    caption=el.get("caption", ""),
                    images_by_id=images_by_id,
                )

    _force_document_text_black(doc)

    out = io.BytesIO()
    doc.save(out)
    out.seek(0)
    return out.getvalue()


def _replace_placeholders(doc: Document, placeholders: Dict[str, str]) -> None:
    for paragraph in doc.paragraphs:
        _replace_in_paragraph_runs(paragraph, placeholders)
    for table in doc.tables:
        for row in table.rows:
            for cell in row.cells:
                for paragraph in cell.paragraphs:
                    _replace_in_paragraph_runs(paragraph, placeholders)
    for section in doc.sections:
        for paragraph in section.header.paragraphs:
            _replace_in_paragraph_runs(paragraph, placeholders)
        for paragraph in section.footer.paragraphs:
            _replace_in_paragraph_runs(paragraph, placeholders)


def _replace_in_paragraph_runs(paragraph, placeholders: Dict[str, str]) -> None:
    if not paragraph.runs:
        return
    for key, value in placeholders.items():
        _replace_placeholder_preserve_runs(paragraph, key, value)


def _replace_placeholder_preserve_runs(paragraph, placeholder: str, replacement: str) -> None:
    if not placeholder:
        return
    while True:
        runs = paragraph.runs
        full_text = "".join(run.text for run in runs)
        start = full_text.find(placeholder)
        if start == -1:
            return
        end = start + len(placeholder)
        start_run, start_offset = _locate_run_offset(runs, start)
        end_run, end_offset = _locate_run_offset(runs, end)

        if start_run == end_run:
            text = runs[start_run].text
            runs[start_run].text = text[:start_offset] + replacement + text[end_offset:]
            _inherit_run_format_from_neighbors(paragraph, start_run)
            if placeholder == "{{teacher_position}}":
                _force_times_new_roman(runs[start_run])
            continue

        start_prefix = runs[start_run].text[:start_offset]
        end_suffix = runs[end_run].text[end_offset:]
        runs[start_run].text = start_prefix + replacement + end_suffix
        _inherit_run_format_from_neighbors(paragraph, start_run)
        if placeholder == "{{teacher_position}}":
            _force_times_new_roman(runs[start_run])
        for j in range(start_run + 1, end_run + 1):
            runs[j].text = ""


def _locate_run_offset(runs, absolute_pos: int):
    consumed = 0
    for i, run in enumerate(runs):
        run_len = len(run.text)
        if absolute_pos <= consumed + run_len:
            return i, absolute_pos - consumed
        consumed += run_len
    return len(runs) - 1, len(runs[-1].text)


def _inherit_run_format_from_neighbors(paragraph, run_index: int) -> None:
    runs = paragraph.runs
    if run_index < 0 or run_index >= len(runs):
        return
    target = runs[run_index]
    source = None
    for i in range(run_index - 1, -1, -1):
        if runs[i].text.strip():
            source = runs[i]
            break
    if source is None:
        for i in range(run_index + 1, len(runs)):
            if runs[i].text.strip():
                source = runs[i]
                break
    if source is None:
        return
    target.style = source.style
    target.font.name = source.font.name
    target.font.size = source.font.size
    target.bold = source.bold
    target.italic = source.italic
    target.underline = source.underline


def _force_times_new_roman(run) -> None:
    run.font.name = "Times New Roman"
    run.font.color.rgb = RGBColor(0, 0, 0)
    r_pr = run._element.get_or_add_rPr()
    r_fonts = r_pr.get_or_add_rFonts()
    r_fonts.set(qn("w:ascii"), "Times New Roman")
    r_fonts.set(qn("w:hAnsi"), "Times New Roman")
    r_fonts.set(qn("w:eastAsia"), "Times New Roman")
    r_fonts.set(qn("w:cs"), "Times New Roman")


def _set_run_black(run) -> None:
    run.font.color.rgb = RGBColor(0, 0, 0)


def _force_document_text_black(doc: Document) -> None:
    for paragraph in doc.paragraphs:
        for run in paragraph.runs:
            _set_run_black(run)

    for table in doc.tables:
        for row in table.rows:
            for cell in row.cells:
                for paragraph in cell.paragraphs:
                    for run in paragraph.runs:
                        _set_run_black(run)

    for section in doc.sections:
        for paragraph in section.header.paragraphs:
            for run in paragraph.runs:
                _set_run_black(run)
        for paragraph in section.footer.paragraphs:
            for run in paragraph.runs:
                _set_run_black(run)


def _apply_body_style(paragraph) -> None:
    paragraph.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    paragraph.paragraph_format.line_spacing_rule = WD_LINE_SPACING.ONE_POINT_FIVE
    paragraph.paragraph_format.space_before = Pt(0)
    paragraph.paragraph_format.space_after = Pt(0)
    for run in paragraph.runs:
        run.font.name = "Times New Roman"
        run.font.size = Pt(14)
        _set_run_black(run)


def _add_heading(doc: Document, text: str) -> None:
    p = doc.add_paragraph(style="Heading 1")
    run = p.add_run(text)
    run.bold = True
    run.font.name = "Times New Roman"
    run.font.size = Pt(14)
    _set_run_black(run)
    p.paragraph_format.line_spacing_rule = WD_LINE_SPACING.ONE_POINT_FIVE
    p.paragraph_format.space_before = Pt(0)
    p.paragraph_format.space_after = Pt(0)
    p.alignment = WD_ALIGN_PARAGRAPH.LEFT


def _add_body_paragraph(doc: Document, text: str) -> None:
    if not text.strip():
        return
    p = doc.add_paragraph(text.strip())
    _apply_body_style(p)


def _add_code_by_path(doc: Document, path: str, line_spec: str, code_files: Dict[str, str]) -> None:
    norm = path.strip().replace("\\", "/").lstrip("./")
    code_text = code_files.get(norm, "")
    header_suffix = f" (строки: {line_spec})" if line_spec else ""
    _add_body_paragraph(doc, f"Код: {norm}{header_suffix}")

    if not code_text:
        _add_body_paragraph(doc, f"[Файл не найден в ZIP: {norm}]")
        return

    lines = code_text.splitlines()
    selected = _select_lines(lines, line_spec)
    if not selected:
        _add_body_paragraph(doc, "[Не удалось выделить строки по диапазону]")
        return

    for line in selected:
        p = doc.add_paragraph(line)
        p.alignment = WD_ALIGN_PARAGRAPH.LEFT
        p.paragraph_format.line_spacing_rule = WD_LINE_SPACING.SINGLE
        p.paragraph_format.line_spacing = 1.0
        p.paragraph_format.space_before = Pt(0)
        p.paragraph_format.space_after = Pt(0)
        p.paragraph_format.left_indent = Pt(0)
        p.paragraph_format.right_indent = Pt(0)
        p.paragraph_format.first_line_indent = Pt(0)
        run = p.runs[0] if p.runs else p.add_run(line)
        run.font.name = "Times New Roman"
        run.font.size = Pt(12)
        _set_run_black(run)


def _select_lines(lines: List[str], line_spec: str) -> List[str]:
    if not line_spec or not line_spec.strip():
        return lines

    selected: List[str] = []
    total = len(lines)
    tokens = [t.strip() for t in line_spec.split(",") if t.strip()]
    for token in tokens:
        if "-" in token:
            start_str, end_str = token.split("-", 1)
            if not start_str.isdigit() or not end_str.isdigit():
                continue
            start = max(1, int(start_str))
            end = min(total, int(end_str))
            if start > end:
                continue
            for idx in range(start, end + 1):
                selected.append(lines[idx - 1])
        else:
            if not token.isdigit():
                continue
            idx = int(token)
            if 1 <= idx <= total:
                selected.append(lines[idx - 1])
    return selected


def _add_screenshot_by_id(
    doc: Document,
    shot_id: int,
    caption: str,
    images_by_id: Dict[int, Tuple[str, bytes]],
) -> None:
    image_info = images_by_id.get(shot_id)
    if image_info:
        _, data = image_info
        stream = io.BytesIO(data)
        p = doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        run = p.add_run()
        run.add_picture(stream, width=Inches(6))
    else:
        p = doc.add_paragraph(f"[Место для скриншота id={shot_id}]")
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        for r in p.runs:
            r.font.name = "Times New Roman"
            r.font.size = Pt(14)
            _set_run_black(r)
            r.italic = True

    cap = doc.add_paragraph(caption or f"Рисунок №{shot_id} - «Скриншот {shot_id}»")
    cap.alignment = WD_ALIGN_PARAGRAPH.CENTER
    for r in cap.runs:
        r.font.name = "Times New Roman"
        r.font.size = Pt(14)
        _set_run_black(r)


def _add_toc_page(doc: Document) -> None:
    title = doc.add_paragraph()
    title_run = title.add_run("Оглавление")
    title_run.bold = True
    title_run.font.name = "Times New Roman"
    title_run.font.size = Pt(12)
    _set_run_black(title_run)
    title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    title.paragraph_format.line_spacing_rule = WD_LINE_SPACING.ONE_POINT_FIVE

    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.LEFT
    p.paragraph_format.line_spacing_rule = WD_LINE_SPACING.ONE_POINT_FIVE

    fld_begin = OxmlElement("w:fldChar")
    fld_begin.set(qn("w:fldCharType"), "begin")

    instr = OxmlElement("w:instrText")
    instr.set(qn("xml:space"), "preserve")
    instr.text = r'TOC \o "1-1" \h \z \u'

    fld_sep = OxmlElement("w:fldChar")
    fld_sep.set(qn("w:fldCharType"), "separate")

    hint = OxmlElement("w:t")
    hint.text = "Обновите оглавление: клик правой кнопкой -> Обновить поле"

    fld_end = OxmlElement("w:fldChar")
    fld_end.set(qn("w:fldCharType"), "end")

    r_begin = p.add_run()._r
    r_begin.append(fld_begin)

    r_instr = p.add_run()._r
    r_instr.append(instr)

    r_sep = p.add_run()._r
    r_sep.append(fld_sep)

    r_hint = p.add_run()._r
    r_hint.append(hint)
    hint_run = p.runs[-1]
    hint_run.font.name = "Times New Roman"
    hint_run.font.size = Pt(12)
    _set_run_black(hint_run)

    r_end = p.add_run()._r
    r_end.append(fld_end)


def _configure_toc_styles(doc: Document) -> None:
    for i in range(1, 10):
        style_name = f"TOC {i}"
        try:
            style = doc.styles[style_name]
        except KeyError:
            continue
        style.font.name = "Times New Roman"
        style.font.size = Pt(12)
        style.font.color.rgb = RGBColor(0, 0, 0)


def _add_page_numbers(doc: Document) -> None:
    for idx, section in enumerate(doc.sections):
        if idx == 0:
            section.different_first_page_header_footer = True

        footer = section.footer
        p = footer.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER

        run = p.add_run()
        run.font.name = "Times New Roman"
        run.font.size = Pt(12)
        _set_run_black(run)

        fld_begin = OxmlElement("w:fldChar")
        fld_begin.set(qn("w:fldCharType"), "begin")
        instr = OxmlElement("w:instrText")
        instr.set(qn("xml:space"), "preserve")
        instr.text = "PAGE"
        fld_end = OxmlElement("w:fldChar")
        fld_end.set(qn("w:fldCharType"), "end")

        run._r.append(fld_begin)
        run._r.append(instr)
        run._r.append(fld_end)
