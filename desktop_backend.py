import base64
import datetime as dt
import os
import sys
from pathlib import Path
from typing import Dict, List, Tuple

from doc_builder import DocumentBuildError, build_report_from_markup
from parser import (
    ParserError,
    apply_code_line_overrides,
    extract_code_refs,
    extract_screenshot_slots,
    parse_code_zip,
    parse_generated_report_text,
)


def _decode_b64(data: str) -> bytes:
    return base64.b64decode(data.encode("utf-8")) if data else b""


def _decode_source(raw: bytes) -> str:
    for enc in ("utf-8", "cp1251", "latin-1"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", errors="ignore")


def _normalize_path(path: str) -> str:
    return path.strip().replace("\\", "/").lstrip("./")


def _resolve_template_path() -> str:
    candidates = []
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        candidates.append(os.path.join(meipass, "template.docx"))
    candidates.append(os.path.join(os.getcwd(), "template.docx"))
    candidates.append(os.path.join(os.path.dirname(__file__), "template.docx"))

    for p in candidates:
        if os.path.exists(p):
            return p
    return candidates[-1]


def _save_report_locally(filename: str, data: bytes) -> str:
    candidates = [
        Path.home() / "Downloads",
        Path.home() / "Загрузки",
        Path.cwd(),
    ]
    target_dir = None
    for c in candidates:
        if c.exists() and c.is_dir():
            target_dir = c
            break
    if target_dir is None:
        return ""

    target = target_dir / filename
    if target.exists():
        stamp = dt.datetime.now().strftime("%Y%m%d_%H%M%S")
        target = target_dir / f"{target.stem}_{stamp}{target.suffix}"

    try:
        target.write_bytes(data)
        return str(target)
    except OSError:
        return ""


class DesktopBackend:
    def ping(self):
        return {"ok": True}

    def _collect_code_files(self, attachments: List[dict]) -> Tuple[Dict[str, str], List[str]]:
        code_files: Dict[str, str] = {}
        warnings: List[str] = []

        for att in attachments:
            att_type = str(att.get("type", "")).lower()
            name = str(att.get("name", "")).strip()
            raw = _decode_b64(str(att.get("data", "")))
            if not raw:
                continue

            if att_type == "zip":
                try:
                    parsed = parse_code_zip(raw)
                    if parsed.warning:
                        warnings.append(parsed.warning)
                    for path, text in parsed.files.items():
                        code_files[_normalize_path(path)] = text
                except ParserError as exc:
                    warnings.append(str(exc))
                continue

            if att_type == "code":
                code_files[_normalize_path(name)] = _decode_source(raw)

        return code_files, warnings

    def _collect_images(self, attachments: List[dict]) -> Dict[str, bytes]:
        out: Dict[str, bytes] = {}
        for att in attachments:
            att_type = str(att.get("type", "")).lower()
            if att_type != "image":
                continue
            name = str(att.get("name", "")).strip()
            raw = _decode_b64(str(att.get("data", "")))
            if name and raw:
                out[name] = raw
        return out

    def process_content(self, payload: dict):
        try:
            content = str(payload.get("content", ""))
            attachments = payload.get("attachments", []) or []

            sections = parse_generated_report_text(content)
            code_files, warnings = self._collect_code_files(attachments)

            slots = extract_screenshot_slots(sections)
            refs = extract_code_refs(sections)

            refs_out = []
            for idx, ref in enumerate(refs):
                path = _normalize_path(str(ref.get("path", "")))
                refs_out.append(
                    {
                        "index": idx,
                        "path": path,
                        "lines": str(ref.get("lines", "")),
                        "section_title": str(ref.get("section_title", "")),
                        "exists": path in code_files,
                    }
                )

            slots_out = [
                {
                    "id": int(slot["id"]),
                    "caption": str(slot["caption"]),
                    "section_title": str(slot["section_title"]),
                }
                for slot in slots
            ]

            return {
                "ok": True,
                "warnings": warnings,
                "slots": slots_out,
                "code_refs": refs_out,
            }
        except ParserError as exc:
            return {"ok": False, "error": str(exc)}
        except Exception as exc:
            return {"ok": False, "error": f"Ошибка анализа: {exc}"}

    def generate_report(self, payload: dict):
        try:
            title_data = payload.get("titleData", {}) or {}
            content = str(payload.get("content", ""))
            attachments = payload.get("attachments", []) or []
            line_overrides = payload.get("line_overrides", {}) or {}
            screenshot_map = payload.get("screenshot_map", {}) or {}

            sections = parse_generated_report_text(content)
            apply_code_line_overrides(sections, {str(k): str(v) for k, v in line_overrides.items()})

            code_files, warnings = self._collect_code_files(attachments)

            slots = extract_screenshot_slots(sections)
            images_by_name = self._collect_images(attachments)
            images_by_id: Dict[int, Tuple[str, bytes]] = {}

            used_names: set[str] = set()
            for slot in slots:
                sid = int(slot["id"])
                mapped_name = str(screenshot_map.get(str(sid), "")).strip()
                if mapped_name and mapped_name in images_by_name:
                    images_by_id[sid] = (mapped_name, images_by_name[mapped_name])
                    used_names.add(mapped_name)

            remaining_images = [(n, b) for n, b in images_by_name.items() if n not in used_names]
            remaining_images.sort(key=lambda x: x[0].lower())
            if remaining_images:
                remaining_iter = iter(remaining_images)
                for slot in sorted(slots, key=lambda s: int(s["id"])):
                    sid = int(slot["id"])
                    if sid in images_by_id:
                        continue
                    try:
                        name, data = next(remaining_iter)
                    except StopIteration:
                        break
                    images_by_id[sid] = (name, data)

            placeholders = {
                "{{teacher}}": str(title_data.get("teacher", "")).strip(),
                "{{teacher_position}}": str(title_data.get("teacherPosition", "")).strip(),
                "{{subject}}": str(title_data.get("subject", "")).strip(),
                "{{topic}}": str(title_data.get("topic", "")).strip(),
                "{{group}}": str(title_data.get("group", "")).strip(),
                "{{student}}": str(title_data.get("student", "")).strip(),
                "{{course_code}}": str(title_data.get("courseCode", "")).strip(),
                "{{year}}": str(title_data.get("year", "")).strip() or str(dt.datetime.now().year),
                "{{work_type}}": str(title_data.get("workType", "")).strip(),
            }

            report_bytes = build_report_from_markup(
                template_path=_resolve_template_path(),
                placeholders=placeholders,
                sections=sections,
                code_files=code_files,
                images_by_id=images_by_id,
            )

            student = str(title_data.get("student", "student")).strip() or "student"
            safe_student = "".join(ch if ch.isascii() and (ch.isalnum() or ch in ("-", "_")) else "_" for ch in student)
            if not safe_student.strip("_"):
                safe_student = "student"
            file_name = f"report_{safe_student}.docx"
            saved_path = _save_report_locally(file_name, report_bytes)

            return {
                "ok": True,
                "warnings": warnings,
                "file_name": file_name,
                "saved_path": saved_path,
                "report_base64": base64.b64encode(report_bytes).decode("utf-8"),
            }
        except ParserError as exc:
            return {"ok": False, "error": str(exc)}
        except DocumentBuildError as exc:
            return {"ok": False, "error": str(exc)}
        except Exception as exc:
            return {"ok": False, "error": f"Ошибка сборки отчета: {exc}"}
