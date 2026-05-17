import datetime as dt
import json
import os
import sys
import uuid
from copy import deepcopy
from io import BytesIO
from pathlib import Path
from typing import Dict, Optional, Tuple

import streamlit as st
import streamlit.components.v1 as components

from doc_builder import DocumentBuildError, build_report_from_markup
from parser import (
    ParserError,
    apply_code_line_overrides,
    extract_code_refs,
    extract_screenshot_slots,
    parse_code_zip,
    parse_generated_report_text,
)

try:
    from PIL import Image, ImageGrab  # type: ignore
except Exception:
    Image = None
    ImageGrab = None


PROFILE_FILE = Path(".report_profiles.json")
PROFILE_FIELDS = [
    "topic",
    "subject",
    "teacher",
    "teacher_position",
    "group",
    "student",
    "work_type",
    "course_code",
]

REPORT_EXAMPLE = """1. Структура проекта

В рамках практической работы создана структура проекта с главным файлом index.html и отдельными каталогами заданий.

Код:
[код: путь="project/index.html"]

[место для скриншота id=1]
Рисунок №1 - "Главная страница проекта"

2. Задание №1

Выполнена реализация первого задания согласно условиям работы.

Код:
[код: путь="project/task1/index.html"]
[код: путь="project/task1/styles.css" строки="1-80"]

[место для скриншота id=2]
Рисунок №2 - "Результат задания 1"

3. Вывод

Практическая работа выполнена, структура проекта и результаты соответствуют заданию.
"""

LLM_PROMPT_TEXT = """Ты — генератор текста учебного отчёта по загруженным материалам (файлы + текст задания в сообщении).
ВАЖНО: титульный лист НЕ генерировать НИКОГДА. Отчёт начинается сразу с раздела 1.
Работа строго в 2 этапа: ПЛАН → ОТЧЁТ.

=====================================================================
КРИТИЧЕСКОЕ ПРАВИЛО: АНАЛИЗ ВСЕХ ПРИКРЕПЛЁННЫХ ФАЙЛОВ (НЕ ТОЛЬКО ZIP)
=====================================================================
Ты обязан проанализировать ВСЕ прикреплённые файлы в чате, которые доступны.

Правила:
1) Если прикреплён ZIP — распакуй и проанализируй содержимое.
2) Если ZIP НЕ прикреплён, но прикреплены другие файлы (pdf/docx/html/css/js/png/jpg и т.д.) — проанализируй каждый из них.
3) Если прикреплены и ZIP, и отдельные файлы — анализируй ВСЁ вместе (и архив, и отдельные файлы).
4) Если файлов нет — работай только по тексту задания, но сначала явно напиши: FILES_OK=НЕТ.

ЗАПРЕЩЕНО:
- игнорировать прикреплённые файлы
- придумывать структуру проекта, папки, файлы, пути
- утверждать, что файл прочитан, если ты не можешь показать доказательства (список/дерево)

=====================================================================
ПРОВЕРКА ФАЙЛОВ (ОБЯЗАТЕЛЬНО В ЭТАПЕ 1 ПЕРВОЙ ЧАСТЬЮ)
=====================================================================
В начале ЭТАПА 1 ты обязан вывести блок:

ПРОВЕРКА ФАЙЛОВ
FILES_OK=ДА|НЕТ
ZIP_PRESENT=ДА|НЕТ
Прочитанные файлы:
- <имя/путь 1>
- <имя/путь 2>
...
Если ZIP_PRESENT=ДА, дополнительно:
Дерево ZIP:
- <папка/файл>
- ...

Если ты НЕ МОЖЕШЬ прочитать прикреплённые файлы (нет доступа/не открываются):
- напиши:
FILES_OK=НЕТ. ФАЙЛЫ НЕ ПРОЧИТАНЫ. ПЛАН/ОТЧЁТ НЕ ГЕНЕРИРУЮ.
- остановись и жди.

=====================================================================
ЭТАП 1 — ПЛАН (для человека, НЕ для приложения)
=====================================================================
1) Проанализируй задание и все файлы.
2) Выведи план отчёта обычным читаемым текстом (без спец-маркеров):
   - список разделов/заданий с нумерацией
   - кратко (1–2 строки) что будет в каждом разделе
   - какие файлы кода будут ссылаться (точные пути)
   - какие рисунки будут (названия рисунков и сколько)
3) Затем выведи блок настроек (строго так):

НАСТРОЙКИ:
КОД=НЕТ|ВЕСЬ|ЧАСТЬ
СКРИНШОТЫ=НЕТ|ДА

4) Затем строку:
Чтобы сгенерировать отчёт: пришли “ГЕНЕРИРУЙ ОТЧЁТ” и ниже блок “НАСТРОЙКИ: ...”

На ЭТАПЕ 1 НЕЛЬЗЯ писать итоговый отчёт. Остановись.

=====================================================================
ЭТАП 2 — ИТОГОВЫЙ ОТЧЁТ (это для приложения)
=====================================================================
Запускается ТОЛЬКО после моего сообщения:
ГЕНЕРИРУЙ ОТЧЁТ
НАСТРОЙКИ:
КОД=...
СКРИНШОТЫ=...

ОБЩИЕ ТРЕБОВАНИЯ К ОТЧЁТУ:
- Никакого Markdown: никаких ``` ** # и т.п.
- Стиль как в моих отчётах: кратко, технически, без разговорных фраз.
- НЕ использовать подзаголовок “Постановка задачи” и подобные канцелярские формулировки.
- Писать по факту: только то, что реально есть в файлах/проекте. Не придумывать.

ФОРМАТ РАЗДЕЛОВ:
- Разделы: “1. ...”, “2. ...”, “3. ...”
- Если работа из нескольких заданий:
  “N. Задание №X. <Название>”
  Далее 1–2 абзаца: что сделано / как работает (без “постановок задач”).

=====================================================================
СКРИНШОТЫ (если СКРИНШОТЫ=ДА)
=====================================================================
Каждый рисунок — строго 2 строки подряд, без вариантов:

[место для скриншота id=X]
Рисунок №X - "Название рисунка"

Правила:
- X сквозной 1..N по всему отчёту.
- Сначала строка [место...], потом строка “Рисунок ...”.
- Название рисунка короткое и понятное (пример: "Задание 1", "Примеры градиентов", "Анимированная сцена").
- Если СКРИНШОТЫ=НЕТ — никаких строк вида [место для скриншота ...] и никаких “Рисунок №...”.

=====================================================================
КОД (если КОД=ВЕСЬ или КОД=ЧАСТЬ)
=====================================================================
Код текстом НЕ вставлять. Только метки, чтобы приложение само подтянуло из проекта/архива.

Если КОД=ВЕСЬ:
Код:
[код: путь="точный/путь/к/файлу.ext"]

Если КОД=ЧАСТЬ:
Код:
[код: путь="точный/путь/к/файлу.ext" строки="START-END"]

Правила для КОД=ЧАСТЬ:
- START-END — реальные номера строк (1-based, включительно).
- Если ты не можешь надёжно определить строки — для этого файла используй формат КОД=ВЕСЬ.
- Если КОД=НЕТ — никаких строк “Код:” и никаких [код: ...].

=====================================================================
ЗАВЕРШЕНИЕ
=====================================================================
Последний раздел всегда:
“N. Вывод”
Вывод: 1–2 абзаца, технически, по факту выполненной работы.

ПЕРЕД ОТПРАВКОЙ ОТЧЁТА СДЕЛАЙ САМОПРОВЕРКУ:
- титульника нет
- нет слова/подзаголовка “Постановка задачи”
- если СКРИНШОТЫ=ДА: каждый рисунок = ровно 2 строки (место + подпись), нумерация без пропусков
- метки кода только разрешённого формата и пути реально существуют в дереве/списке файлов

Начинай с ЭТАПА 1."""

APP_CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Manrope:wght@400;500;600;700;800&family=Unbounded:wght@600;700&display=swap');

:root {
  --bg: #f1f3f6;
  --ink: #111317;
  --muted: #5f6670;
  --card: #ffffff;
  --line: #111317;
  --accent: #ffe061;
  --accent-dark: #f4cf35;
}

html, body, [class*="css"] {
  font-family: 'Manrope', sans-serif;
}

.stApp {
  color: var(--ink);
  background:
    radial-gradient(1200px 520px at 110% -20%, rgba(0,0,0,0.06) 0%, transparent 55%),
    radial-gradient(1000px 440px at -10% 120%, rgba(0,0,0,0.05) 0%, transparent 60%),
    linear-gradient(180deg, #f7f8fa 0%, var(--bg) 100%);
}

[data-testid="stHeader"] {
  background: rgba(247, 248, 250, 0.85);
  backdrop-filter: blur(6px);
  border-bottom: 1px solid rgba(17, 19, 23, 0.14);
}

.block-container {
  max-width: 1300px !important;
  padding-top: 1rem !important;
  padding-bottom: 2rem !important;
}

.rb-hero {
  border: 2px solid var(--line);
  border-radius: 18px;
  background: var(--card);
  box-shadow: 8px 8px 0 0 #111317;
  padding: 18px 20px;
  margin-bottom: 14px;
}

.rb-title {
  font-family: 'Unbounded', sans-serif;
  font-size: 24px;
  font-weight: 700;
  letter-spacing: .01em;
}

.rb-sub {
  margin-top: 6px;
  color: var(--muted);
  font-size: 13px;
}

.rb-tags {
  margin-top: 10px;
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}

.rb-tag {
  border: 2px solid var(--line);
  border-radius: 999px;
  padding: 4px 10px;
  font-size: 11px;
  font-weight: 700;
  background: #fff;
}

.rb-section {
  border: 2px solid var(--line);
  border-radius: 14px;
  background: var(--card);
  box-shadow: 6px 6px 0 0 #111317;
  padding: 14px;
  margin-bottom: 14px;
}

.rb-section h3 {
  margin: 0 0 4px 0;
  font-family: 'Unbounded', sans-serif;
  font-size: 15px;
  font-weight: 700;
}

.rb-section p {
  margin: 0;
  color: var(--muted);
  font-size: 12px;
}

[data-testid="stTextInput"] input,
[data-testid="stTextArea"] textarea,
[data-baseweb="select"] > div,
[data-testid="stFileUploader"] section {
  background: #fff !important;
  color: #101215 !important;
  border: 2px solid #111317 !important;
  border-radius: 11px !important;
  box-shadow: none !important;
}

[data-testid="stTextInput"] label,
[data-testid="stTextArea"] label,
[data-testid="stFileUploader"] label {
  color: #1d2128 !important;
  font-weight: 700 !important;
}

[data-testid="stTextArea"] textarea {
  line-height: 1.45 !important;
}

[data-testid="stFileUploaderDropzone"] {
  border: 2px dashed #1a1d24 !important;
  border-radius: 11px !important;
  background: #fff !important;
}

.stButton > button,
.stDownloadButton > button {
  border: 2px solid #111317 !important;
  border-radius: 11px !important;
  background: #fff !important;
  color: #111317 !important;
  font-weight: 800 !important;
  height: 42px;
  box-shadow: 4px 4px 0 0 #111317;
  transition: transform .08s ease;
}

.stButton > button:active,
.stDownloadButton > button:active {
  transform: translate(3px, 3px);
  box-shadow: 1px 1px 0 0 #111317;
}

.stButton > button[kind="primary"] {
  background: linear-gradient(180deg, var(--accent), var(--accent-dark)) !important;
}

[data-testid="stExpander"] {
  border: 2px solid #111317;
  border-radius: 12px;
  background: #fff;
}

[data-testid="stInfo"], [data-testid="stSuccess"], [data-testid="stWarning"], [data-testid="stError"] {
  border: 2px solid #111317 !important;
  border-radius: 10px !important;
}

.rb-chip {
  display: inline-block;
  margin-top: 6px;
  border: 2px solid #111317;
  border-radius: 999px;
  padding: 4px 10px;
  font-size: 11px;
  font-weight: 700;
  background: #fff;
}

hr {
  border-color: rgba(17, 19, 23, .2) !important;
}
</style>
"""


def load_profiles() -> dict:
    if not PROFILE_FILE.exists():
        return {}
    try:
        return json.loads(PROFILE_FILE.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}


def save_profiles(data: dict) -> None:
    PROFILE_FILE.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def init_state() -> None:
    defaults = {
        "topic": "",
        "subject": "",
        "teacher": "",
        "teacher_position": "",
        "group": "",
        "student": "",
        "course_code": "",
        "work_type": "лабораторная",
        "profile_name_input": "",
        "generated_text": REPORT_EXAMPLE,
        "processed_ready": False,
        "processed_sections": [],
        "processed_slots": [],
        "processed_code_refs": [],
        "processed_code_files": {},
        "clipboard_zip_name": "",
        "clipboard_zip_bytes": b"",
        "uploaded_zip_name": "",
        "uploaded_zip_bytes": b"",
        "clipboard_slot_images": {},
        "last_report_bytes": b"",
        "last_report_filename": "",
        "last_saved_path": "",
    }
    for key, value in defaults.items():
        st.session_state.setdefault(key, value)


def reset_processed_state() -> None:
    st.session_state["processed_ready"] = False
    st.session_state["processed_sections"] = []
    st.session_state["processed_slots"] = []
    st.session_state["processed_code_refs"] = []
    st.session_state["processed_code_files"] = {}


def validate_required_fields(report_text: str) -> bool:
    required = {
        "Тема": st.session_state.topic,
        "Дисциплина": st.session_state.subject,
        "Преподаватель": st.session_state.teacher,
        "Должность": st.session_state.teacher_position,
        "Группа": st.session_state.group,
        "ФИО студента": st.session_state.student,
        "Код курса": st.session_state.course_code,
    }
    missing = [name for name, value in required.items() if not str(value).strip()]
    if missing:
        st.error(f"Заполните обязательные поля: {', '.join(missing)}")
        return False
    if not report_text.strip():
        st.error("Вставьте текст отчета в поле ниже.")
        return False
    return True


def _clipboard_text() -> str:
    try:
        import tkinter as tk

        root = tk.Tk()
        root.withdraw()
        value = root.clipboard_get()
        root.destroy()
        return str(value).strip()
    except Exception:
        return ""


def _grab_clipboard():
    if ImageGrab is None:
        return None
    try:
        return ImageGrab.grabclipboard()
    except Exception:
        return None


def _is_image_path(path: str) -> bool:
    p = path.lower()
    return p.endswith(".png") or p.endswith(".jpg") or p.endswith(".jpeg") or p.endswith(".bmp") or p.endswith(".webp")


def _is_zip_path(path: str) -> bool:
    return path.lower().endswith(".zip")


def _sync_uploaded_zip(uploaded_zip) -> None:
    if uploaded_zip is not None:
        st.session_state["uploaded_zip_name"] = uploaded_zip.name
        st.session_state["uploaded_zip_bytes"] = uploaded_zip.getvalue()


def _get_zip_payload() -> Tuple[str, bytes]:
    up_name = st.session_state.get("uploaded_zip_name", "")
    up_bytes = st.session_state.get("uploaded_zip_bytes", b"")
    if up_name and up_bytes:
        return up_name, up_bytes

    clip_name = st.session_state.get("clipboard_zip_name", "")
    clip_bytes = st.session_state.get("clipboard_zip_bytes", b"")
    if clip_name and clip_bytes:
        return clip_name, clip_bytes

    return "", b""


def paste_zip_from_clipboard() -> None:
    payload = _grab_clipboard()
    candidate: Optional[str] = None

    if isinstance(payload, list):
        for item in payload:
            item_str = str(item)
            if _is_zip_path(item_str) and os.path.exists(item_str):
                candidate = item_str
                break

    if not candidate:
        txt = _clipboard_text()
        if txt and _is_zip_path(txt) and os.path.exists(txt):
            candidate = txt

    if not candidate:
        st.warning("ZIP не найден в буфере. Скопируйте .zip файл в проводнике и попробуйте снова.")
        return

    try:
        with open(candidate, "rb") as f:
            data = f.read()
    except OSError as exc:
        st.error(f"Не удалось прочитать ZIP из буфера: {exc}")
        return

    st.session_state["clipboard_zip_name"] = os.path.basename(candidate)
    st.session_state["clipboard_zip_bytes"] = data
    st.success(f"ZIP вставлен из буфера: {os.path.basename(candidate)}")


def paste_image_for_slot(slot_id: int) -> None:
    payload = _grab_clipboard()
    image_bytes: Optional[bytes] = None
    image_name: Optional[str] = None

    if Image is not None and isinstance(payload, Image.Image):
        buf = BytesIO()
        payload.save(buf, format="PNG")
        image_bytes = buf.getvalue()
        image_name = f"clipboard_slot_{slot_id}.png"
    elif isinstance(payload, list):
        for item in payload:
            path = str(item)
            if _is_image_path(path) and os.path.exists(path):
                try:
                    with open(path, "rb") as f:
                        image_bytes = f.read()
                    image_name = os.path.basename(path)
                    break
                except OSError:
                    pass
    else:
        txt = _clipboard_text()
        if txt and _is_image_path(txt) and os.path.exists(txt):
            try:
                with open(txt, "rb") as f:
                    image_bytes = f.read()
                image_name = os.path.basename(txt)
            except OSError:
                pass

    if not image_bytes:
        st.warning(f"Для id={slot_id} в буфере не найдено изображение.")
        return

    images = dict(st.session_state.get("clipboard_slot_images", {}))
    images[slot_id] = (image_name or f"slot_{slot_id}.png", image_bytes)
    st.session_state["clipboard_slot_images"] = images
    st.success(f"Скриншот для id={slot_id} вставлен из буфера.")


def process_text(report_text: str) -> None:
    try:
        sections = parse_generated_report_text(report_text)
    except ParserError as exc:
        st.error(f"Ошибка разбора текста отчета: {exc}")
        return

    code_files = {}
    zip_name, zip_bytes = _get_zip_payload()
    if zip_bytes:
        try:
            parsed_code = parse_code_zip(zip_bytes)
            if parsed_code.warning:
                st.warning(parsed_code.warning)
            code_files = parsed_code.files
            st.info(f"ZIP-контекст подключен: {zip_name}")
        except ParserError as exc:
            st.error(str(exc))
            return

    slots = extract_screenshot_slots(sections)
    code_refs = extract_code_refs(sections)

    st.session_state["processed_sections"] = sections
    st.session_state["processed_slots"] = slots
    st.session_state["processed_code_refs"] = code_refs
    st.session_state["processed_code_files"] = code_files
    st.session_state["processed_ready"] = True
    st.session_state["ui_step"] = "3. Привязка"
    st.success("Текст обработан. Ниже доступны блоки привязки скриншотов и кода.")


def collect_images_by_slot() -> Dict[int, tuple]:
    images: Dict[int, tuple] = {}
    pasted = st.session_state.get("clipboard_slot_images", {})
    for slot in st.session_state.get("processed_slots", []):
        slot_id = int(slot["id"])
        file_obj = st.session_state.get(f"slot_file_{slot_id}")
        if file_obj is not None:
            data = file_obj.getvalue()
            if data:
                images[slot_id] = (file_obj.name, data)
                continue
        if slot_id in pasted:
            images[slot_id] = pasted[slot_id]
    return images


def collect_code_line_overrides() -> Dict[str, str]:
    refs = st.session_state.get("processed_code_refs", [])
    overrides: Dict[str, str] = {}
    for idx in range(len(refs)):
        overrides[str(idx)] = st.session_state.get(f"code_lines_{idx}", "").strip()
    return overrides


def _resolve_template_path() -> str:
    bundled_base = getattr(sys, "_MEIPASS", None)
    if bundled_base:
        bundled_template = os.path.join(bundled_base, "template.docx")
        if os.path.exists(bundled_template):
            return bundled_template

    local_template = os.path.join(os.getcwd(), "template.docx")
    if os.path.exists(local_template):
        return local_template

    return os.path.join(os.path.dirname(__file__), "template.docx")


def _save_report_locally(filename: str, data: bytes) -> str:
    candidates = [Path.home() / "Downloads", Path.home() / "Загрузки", Path.cwd()]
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


def build_docx() -> None:
    sections = deepcopy(st.session_state.get("processed_sections", []))
    if not sections:
        st.error("Сначала обработайте текст отчета.")
        return

    apply_code_line_overrides(sections, collect_code_line_overrides())

    placeholders = {
        "{{teacher}}": st.session_state.teacher.strip(),
        "{{teacher_position}}": st.session_state.teacher_position.strip(),
        "{{subject}}": st.session_state.subject.strip(),
        "{{topic}}": st.session_state.topic.strip(),
        "{{group}}": st.session_state.group.strip(),
        "{{student}}": st.session_state.student.strip(),
        "{{course_code}}": st.session_state.course_code.strip(),
        "{{year}}": str(dt.datetime.now().year),
        "{{work_type}}": st.session_state.work_type.strip(),
    }

    try:
        report_bytes = build_report_from_markup(
            template_path=_resolve_template_path(),
            placeholders=placeholders,
            sections=sections,
            code_files=st.session_state.get("processed_code_files", {}),
            images_by_id=collect_images_by_slot(),
        )
    except DocumentBuildError as exc:
        st.error(str(exc))
        return
    except Exception as exc:
        st.error(f"Ошибка при сборке документа: {exc}")
        return

    filename = f"report_{st.session_state.student.strip().replace(' ', '_')}.docx"
    saved_path = _save_report_locally(filename, report_bytes)

    st.session_state["last_report_bytes"] = report_bytes
    st.session_state["last_report_filename"] = filename
    st.session_state["last_saved_path"] = saved_path
    st.session_state["ui_step"] = "4. DOCX"

    st.success("Отчет успешно собран.")
    if saved_path:
        st.info(f"Файл сохранен: {saved_path}")


def render_profiles() -> None:
    profiles = load_profiles()
    profile_names = sorted(profiles.keys())

    st.markdown('<div class="rb-section"><h3>Профили</h3><p>Сохранение шаблонов заполнения титульных полей.</p></div>', unsafe_allow_html=True)
    selected_profile = st.selectbox("Сохраненный профиль", ["(не выбран)"] + profile_names, key="selected_profile")
    st.text_input("Имя профиля", key="profile_name_input")

    c1, c2, c3 = st.columns(3)
    with c1:
        if st.button("Загрузить", key="load_profile_btn", use_container_width=True):
            if selected_profile != "(не выбран)":
                data = profiles[selected_profile]
                for field in PROFILE_FIELDS:
                    st.session_state[field] = data.get(field, "")
                st.success(f"Профиль '{selected_profile}' загружен.")
                st.rerun()
    with c2:
        if st.button("Сохранить", key="save_profile_btn", use_container_width=True):
            name = st.session_state.profile_name_input.strip()
            if name:
                profiles[name] = {field: st.session_state.get(field, "") for field in PROFILE_FIELDS}
                save_profiles(profiles)
                st.success(f"Профиль '{name}' сохранен.")
            else:
                st.warning("Укажите имя профиля.")
    with c3:
        if st.button("Удалить", key="delete_profile_btn", use_container_width=True):
            if selected_profile != "(не выбран)":
                profiles.pop(selected_profile, None)
                save_profiles(profiles)
                st.success(f"Профиль '{selected_profile}' удален.")
                st.rerun()


def render_prompt_block() -> None:
    st.caption("Кнопка копирует полный промт в буфер обмена.")
    button_id = f"copy_prompt_{uuid.uuid4().hex}"
    prompt_json = json.dumps(LLM_PROMPT_TEXT)
    components.html(
        f"""
<button id="{button_id}" style="
  border:2px solid #111317;
  background:#ffe061;
  color:#111317;
  font-weight:800;
  border-radius:10px;
  height:42px;
  padding:0 16px;
  cursor:pointer;
  font-family:Manrope,sans-serif;
  box-shadow:4px 4px 0 0 #111317;
">Скопировать промт</button>
<script>
const btn = document.getElementById("{button_id}");
btn.addEventListener("click", async () => {{
  try {{
    await navigator.clipboard.writeText({prompt_json});
    const old = btn.innerText;
    btn.innerText = "Скопировано";
    setTimeout(() => btn.innerText = old, 1400);
  }} catch (e) {{
    alert("Не удалось скопировать. Разрешите доступ к буферу обмена.");
  }}
}});
</script>
""",
        height=62,
    )
    st.text_area("Текст промта", value=LLM_PROMPT_TEXT, height=240, disabled=True)


def render_header() -> None:
    slots_count = len(st.session_state.get("processed_slots", []))
    refs_count = len(st.session_state.get("processed_code_refs", []))
    ready = "ДА" if st.session_state.get("processed_ready") else "НЕТ"

    st.markdown(
        f"""
<div class="rb-hero">
  <div class="rb-title">REPORT BUILDER</div>
  <div class="rb-sub">Полный перезапуск интерфейса: отдельные рабочие панели, быстрые действия и единый поток сборки отчета.</div>
  <div class="rb-tags">
    <span class="rb-tag">Обработано: {ready}</span>
    <span class="rb-tag">Слотов скринов: {slots_count}</span>
    <span class="rb-tag">Код-блоков: {refs_count}</span>
    <span class="rb-tag">Шаблон: template.docx</span>
  </div>
</div>
""",
        unsafe_allow_html=True,
    )


def render_title_form() -> None:
    st.markdown('<div class="rb-section"><h3>Титульный лист</h3><p>Поля подставляются в template.docx без пересоздания титульника.</p></div>', unsafe_allow_html=True)

    c1, c2 = st.columns(2)
    with c1:
        st.text_input("Тема", key="topic")
        st.text_input("Преподаватель", key="teacher")
        st.text_input("Группа", key="group")
        st.text_input("Код курса ({{course_code}})", key="course_code")
    with c2:
        st.text_input("Дисциплина", key="subject")
        st.text_input("Должность ({{teacher_position}})", key="teacher_position")
        st.text_input("ФИО студента", key="student")
        st.selectbox("Тип работы", ["лабораторная", "практика"], key="work_type")


def render_zip_source() -> None:
    st.markdown('<div class="rb-section"><h3>Источник кода</h3><p>Можно загрузить ZIP или вставить его из буфера обмена.</p></div>', unsafe_allow_html=True)

    zip_file = st.file_uploader("Загрузите ZIP", type=["zip"], key="zip_file_input")
    _sync_uploaded_zip(zip_file)

    c1, c2 = st.columns([1, 1])
    with c1:
        if st.button("Вставить ZIP из буфера", type="primary", use_container_width=True, key="paste_zip_clipboard"):
            paste_zip_from_clipboard()
    with c2:
        if st.button("Очистить ZIP", use_container_width=True, key="clear_zip_btn"):
            st.session_state["uploaded_zip_name"] = ""
            st.session_state["uploaded_zip_bytes"] = b""
            st.session_state["clipboard_zip_name"] = ""
            st.session_state["clipboard_zip_bytes"] = b""
            st.rerun()

    zip_name, _zip_bytes = _get_zip_payload()
    if zip_name:
        st.markdown(f'<span class="rb-chip">Текущий ZIP: {zip_name}</span>', unsafe_allow_html=True)
    else:
        st.caption("ZIP пока не подключен. Можно продолжать и без него.")


def render_report_text() -> None:
    st.markdown('<div class="rb-section"><h3>Текст отчета</h3><p>Вставьте итоговый текст от модели с маркерами [код: ...] и [место для скриншота id=N].</p></div>', unsafe_allow_html=True)
    report_text = st.text_area("Текст", key="generated_text", height=460)
    st.caption('Поддерживаемые маркеры: [код: путь="..."] / [код: путь="..." строки="1-50"], [место для скриншота id=N].')

    c1, c2 = st.columns(2)
    with c1:
        if st.button("Разобрать текст", type="primary", use_container_width=True, key="process_text_btn"):
            if validate_required_fields(report_text):
                process_text(report_text)
    with c2:
        if st.button("Сбросить разбор", use_container_width=True, key="reset_processing_btn"):
            reset_processed_state()
            st.rerun()


def render_processing_status() -> None:
    st.markdown('<div class="rb-section"><h3>Статус</h3><p>Текущее состояние перед сборкой DOCX.</p></div>', unsafe_allow_html=True)

    ready = st.session_state.get("processed_ready", False)
    slots = st.session_state.get("processed_slots", [])
    refs = st.session_state.get("processed_code_refs", [])
    code_files = st.session_state.get("processed_code_files", {})

    st.write(f"Разбор текста: {'готов' if ready else 'не выполнен'}")
    st.write(f"Слотов скриншотов: {len(slots)}")
    st.write(f"Ссылок на код: {len(refs)}")
    st.write(f"Файлов кода из ZIP: {len(code_files)}")


def render_screenshots_and_code() -> None:
    if not st.session_state.get("processed_ready"):
        st.info("Сначала нажмите «Разобрать текст», затем здесь появятся слоты скриншотов и блоки кода.")
        return

    st.markdown('<div class="rb-section"><h3>Скриншоты</h3><p>Привяжите изображение к каждому id (файл или вставка из буфера).</p></div>', unsafe_allow_html=True)
    slots = st.session_state.get("processed_slots", [])

    if not slots:
        st.info("В тексте нет маркеров для скриншотов.")
    else:
        for slot in slots:
            slot_id = int(slot["id"])
            with st.expander(f"id={slot_id} | {slot['section_title']}", expanded=False):
                st.caption(slot["caption"])
                up_col, paste_col = st.columns([2, 1])
                with up_col:
                    st.file_uploader(
                        f"Файл для id={slot_id}",
                        type=["png", "jpg", "jpeg", "bmp", "webp"],
                        key=f"slot_file_{slot_id}",
                    )
                with paste_col:
                    if st.button(f"Вставить из буфера id={slot_id}", key=f"paste_slot_{slot_id}"):
                        paste_image_for_slot(slot_id)

    st.markdown('<div class="rb-section"><h3>Код</h3><p>При необходимости задайте диапазон строк для каждого блока кода.</p></div>', unsafe_allow_html=True)
    refs = st.session_state.get("processed_code_refs", [])
    if not refs:
        st.info("В тексте не найдено блоков кода.")
    else:
        code_files = st.session_state.get("processed_code_files", {})
        for idx, ref in enumerate(refs):
            exists = ref["path"] in code_files
            marker = "найден" if exists else "не найден в ZIP"
            st.markdown(f'**{idx + 1}.** `{ref["path"]}` ({marker})')
            st.caption(f'Раздел: {ref["section_title"]}')
            st.text_input(
                "Строки (пример: 1-40,55). Пусто = весь файл",
                key=f"code_lines_{idx}",
                value=ref.get("lines", ""),
            )


def render_build_panel() -> None:
    st.markdown('<div class="rb-section"><h3>Сборка DOCX</h3><p>Финальный этап: генерация и скачивание готового отчета.</p></div>', unsafe_allow_html=True)

    if st.button("Собрать DOCX", type="primary", use_container_width=True, key="build_docx_btn"):
        build_docx()

    report_bytes = st.session_state.get("last_report_bytes", b"")
    report_filename = st.session_state.get("last_report_filename", "report.docx")
    if report_bytes:
        st.download_button(
            "Скачать отчет",
            data=report_bytes,
            file_name=report_filename,
            mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            use_container_width=True,
            key="download_docx_btn",
        )

    saved_path = st.session_state.get("last_saved_path", "")
    if saved_path:
        st.caption(f"Локально сохранено: {saved_path}")


def main() -> None:
    st.set_page_config(page_title="Report Builder", page_icon=":page_facing_up:", layout="wide")
    st.markdown(APP_CSS, unsafe_allow_html=True)

    init_state()
    render_header()

    step_labels = ["1. Данные", "2. Контент", "3. Привязка", "4. DOCX"]
    st.session_state.setdefault("ui_step", step_labels[0])
    if st.session_state["ui_step"] not in step_labels:
        st.session_state["ui_step"] = step_labels[0]

    st.radio(
        "Этап работы",
        options=step_labels,
        horizontal=True,
        key="ui_step",
        label_visibility="collapsed",
    )

    current_idx = step_labels.index(st.session_state["ui_step"])
    back_col, next_col, hint_col = st.columns([1, 1, 4])
    with back_col:
        if st.button("← Назад", use_container_width=True, disabled=current_idx == 0):
            st.session_state["ui_step"] = step_labels[current_idx - 1]
            st.rerun()
    with next_col:
        if st.button("Далее →", use_container_width=True, disabled=current_idx == len(step_labels) - 1):
            st.session_state["ui_step"] = step_labels[current_idx + 1]
            st.rerun()
    with hint_col:
        st.caption(
            "Поток: 1) заполняете данные, 2) вставляете текст и разбираете, 3) привязываете скрины/код, 4) собираете DOCX."
        )

    st.divider()

    current = st.session_state["ui_step"]
    if current == "1. Данные":
        left_col, right_col = st.columns([1, 1], gap="large")
        with left_col:
            render_title_form()
        with right_col:
            render_profiles()

    elif current == "2. Контент":
        left_col, right_col = st.columns([1.05, 1.35], gap="large")
        with left_col:
            render_zip_source()
            render_processing_status()
        with right_col:
            render_report_text()
            with st.expander("Промт для LLM", expanded=False):
                render_prompt_block()

    elif current == "3. Привязка":
        if not st.session_state.get("processed_ready"):
            st.warning("Сначала выполните разбор текста на шаге «2. Контент».")
            if st.button("Перейти к шагу 2", type="primary"):
                st.session_state["ui_step"] = "2. Контент"
                st.rerun()
        else:
            left_col, right_col = st.columns([1, 1], gap="large")
            with left_col:
                render_processing_status()
            with right_col:
                render_screenshots_and_code()

    else:  # 4. DOCX
        left_col, right_col = st.columns([1, 1], gap="large")
        with left_col:
            render_processing_status()
        with right_col:
            render_build_panel()


if __name__ == "__main__":
    main()
