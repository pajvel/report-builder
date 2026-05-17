import io
import os
import re
import zipfile
from dataclasses import dataclass
from typing import Dict, List, Optional


SUPPORTED_CODE_EXTENSIONS = {
    ".py",
    ".cpp",
    ".js",
    ".java",
    ".ts",
    ".tsx",
    ".html",
    ".htm",
    ".css",
}


class ParserError(Exception):
    pass


@dataclass
class ParsedCode:
    has_code: bool
    files: Dict[str, str]
    warning: Optional[str] = None


@dataclass
class ReportSection:
    title: str
    elements: List[dict]


def parse_code_zip(zip_bytes: bytes) -> ParsedCode:
    if not zip_bytes:
        return ParsedCode(False, {}, "ZIP архив пустой.")

    files: Dict[str, str] = {}
    try:
        with zipfile.ZipFile(io.BytesIO(zip_bytes)) as archive:
            for info in archive.infolist():
                if info.is_dir():
                    continue
                ext = os.path.splitext(info.filename.lower())[1]
                if ext not in SUPPORTED_CODE_EXTENSIONS:
                    continue
                with archive.open(info) as fh:
                    raw = fh.read()
                files[_normalize_path(info.filename)] = _decode_source(raw)
    except zipfile.BadZipFile as exc:
        raise ParserError("Некорректный ZIP архив.") from exc

    if not files:
        return ParsedCode(False, {}, "В ZIP архиве не найдено поддерживаемых файлов кода.")
    return ParsedCode(True, files)


def parse_generated_report_text(text: str) -> List[ReportSection]:
    if not text or not text.strip():
        raise ParserError("Текст отчета пустой.")

    lines = [line.rstrip() for line in text.replace("\r\n", "\n").split("\n")]
    sections: List[ReportSection] = []
    current: Optional[ReportSection] = None

    title_re = re.compile(r"^\s*(\d+)\.\s+(.+?)\s*$")
    conclusion_re = re.compile(r"^\s*(вывод|conclusion)\s*$", re.IGNORECASE)
    code_block_re = re.compile(r"^\s*\[(?:код|code)\s*:\s*(.+?)\s*\]\s*$", re.IGNORECASE)
    screen_re = re.compile(
        r"^\s*\[(?:место\s+для\s+скриншота|screenshot\s+slot)\s+id\s*=\s*(\d+)\s*\]\s*$",
        re.IGNORECASE,
    )
    caption_re = re.compile(r'^\s*Рисунок\s*№\s*(\d+)\s*[-–]\s*"?(.+?)"?\s*$', re.IGNORECASE)

    i = 0
    while i < len(lines):
        line = lines[i].strip()
        if not line:
            i += 1
            continue

        m_title = title_re.match(line)
        m_conclusion = conclusion_re.match(line)
        if m_title or m_conclusion:
            title = f"{m_title.group(1)}. {m_title.group(2)}" if m_title else "Вывод"
            current = ReportSection(title=title, elements=[])
            sections.append(current)
            i += 1
            continue

        if current is None:
            current = ReportSection(title="1. Раздел", elements=[])
            sections.append(current)

        m_code = code_block_re.match(line)
        if m_code:
            attrs = _parse_code_attrs(m_code.group(1))
            if attrs.get("path"):
                current.elements.append(
                    {
                        "type": "code",
                        "path": attrs["path"],
                        "lines": attrs.get("lines", ""),
                    }
                )
            i += 1
            continue

        m_shot = screen_re.match(line)
        if m_shot:
            shot_id = int(m_shot.group(1))
            caption = f"Рисунок №{shot_id} - «Скриншот {shot_id}»"
            if i + 1 < len(lines):
                m_cap = caption_re.match(lines[i + 1].strip())
                if m_cap and int(m_cap.group(1)) == shot_id:
                    caption = _to_guillemets_caption(shot_id, m_cap.group(2).strip())
                    i += 1
            current.elements.append({"type": "screenshot", "id": shot_id, "caption": caption})
            i += 1
            continue

        if line.lower() in {"код:", "code:"}:
            i += 1
            continue

        current.elements.append({"type": "text", "text": line})
        i += 1

    if not sections:
        raise ParserError("Не удалось разобрать структуру отчета.")
    return sections


def extract_screenshot_slots(sections: List[ReportSection]) -> List[dict]:
    slots: List[dict] = []
    for section_idx, section in enumerate(sections):
        for element_idx, el in enumerate(section.elements):
            if el.get("type") == "screenshot":
                slots.append(
                    {
                        "section_idx": section_idx,
                        "element_idx": element_idx,
                        "id": int(el.get("id", 0)),
                        "caption": str(el.get("caption", "")),
                        "section_title": section.title,
                    }
                )
    slots.sort(key=lambda x: x["id"])
    return slots


def extract_code_refs(sections: List[ReportSection]) -> List[dict]:
    refs: List[dict] = []
    for section_idx, section in enumerate(sections):
        for element_idx, el in enumerate(section.elements):
            if el.get("type") == "code":
                refs.append(
                    {
                        "section_idx": section_idx,
                        "element_idx": element_idx,
                        "path": str(el.get("path", "")),
                        "lines": str(el.get("lines", "")),
                        "section_title": section.title,
                    }
                )
    return refs


def apply_code_line_overrides(sections: List[ReportSection], overrides: Dict[str, str]) -> None:
    refs = extract_code_refs(sections)
    for idx, ref in enumerate(refs):
        key = str(idx)
        if key not in overrides:
            continue
        value = overrides[key].strip()
        sections[ref["section_idx"]].elements[ref["element_idx"]]["lines"] = value


def _parse_code_attrs(inner: str) -> Dict[str, str]:
    path = ""
    lines = ""

    m_path = re.search(r'(?:путь|path)\s*=\s*"([^"]+)"', inner, re.IGNORECASE)
    if not m_path:
        m_path = re.search(r"(?:путь|path)\s*=\s*([^\s;]+)", inner, re.IGNORECASE)
    if m_path:
        path = _normalize_path(m_path.group(1))

    m_lines = re.search(r'(?:строки|lines)\s*=\s*"([0-9,\-\s]+)"', inner, re.IGNORECASE)
    if not m_lines:
        m_lines = re.search(r"(?:строки|lines)\s*=\s*([0-9,\-\s]+)", inner, re.IGNORECASE)
    if m_lines:
        lines = re.sub(r"\s+", "", m_lines.group(1))

    return {"path": path, "lines": lines}


def _decode_source(raw: bytes) -> str:
    for enc in ("utf-8", "cp1251", "latin-1"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", errors="ignore")


def _normalize_path(path: str) -> str:
    return path.strip().replace("\\", "/").lstrip("./")


def _to_guillemets_caption(shot_id: int, text: str) -> str:
    clean = text.strip().strip('"').strip("«").strip("»").strip()
    return f"Рисунок №{shot_id} - «{clean}»"
