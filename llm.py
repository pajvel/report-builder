import json
import os
import re
import time
from typing import Callable, Dict, List, Optional

import requests

OPENROUTER_URL = "https://openrouter.ai/api/v1/chat/completions"
OPENROUTER_MODELS_URL = "https://openrouter.ai/api/v1/models"
PREFERRED_FREE_MODELS = [
    "nvidia/nemotron-3-nano-30b-a3b:free",
    "meta-llama/llama-3.3-70b-instruct:free",
    "qwen/qwen-2.5-7b-instruct:free",
    "mistralai/mistral-7b-instruct:free",
]
TEMPERATURE = 0.4
TOP_P = 0.9
CONNECT_TIMEOUT = 10
READ_TIMEOUT = int(os.getenv("OPENROUTER_READ_TIMEOUT", "90"))
MAX_RETRIES = int(os.getenv("OPENROUTER_MAX_RETRIES", "2"))

ProgressCallback = Optional[Callable[[str], None]]
_LAST_USED_MODEL: Optional[str] = None


class LLMError(Exception):
    pass


def _emit(progress_cb: ProgressCallback, message: str) -> None:
    if progress_cb:
        progress_cb(message)


def _get_api_key(api_key: Optional[str]) -> str:
    key = (api_key or os.getenv("OPENROUTER_API_KEY") or "").strip()
    if not key:
        raise LLMError("Не найден OPENROUTER_API_KEY.")
    return key


def get_last_used_model() -> Optional[str]:
    return _LAST_USED_MODEL


def _extract_json_object(text: str) -> Optional[dict]:
    raw = (text or "").strip()
    if raw.startswith("```"):
        raw = raw.strip("`").strip()
        if raw.lower().startswith("json"):
            raw = raw[4:].strip()
    try:
        obj = json.loads(raw)
        if isinstance(obj, dict):
            return obj
    except Exception:
        pass

    m = re.search(r"\{.*\}", text or "", re.DOTALL)
    if not m:
        return None
    try:
        obj = json.loads(m.group(0))
        return obj if isinstance(obj, dict) else None
    except Exception:
        return None


def _is_valid_task_detail_text(text: str) -> bool:
    t = (text or "").strip()
    if len(t) < 220:
        return False
    if "'" in t:
        return False
    if re.search(r"\b[А-ЯA-Z]{4,}\b", t):
        return False
    return True


def _resolve_free_models(api_key: Optional[str], progress_cb: ProgressCallback = None) -> List[str]:
    key = _get_api_key(api_key)
    headers = {"Authorization": f"Bearer {key}", "Content-Type": "application/json"}
    try:
        response = requests.get(
            OPENROUTER_MODELS_URL,
            headers=headers,
            timeout=(CONNECT_TIMEOUT, READ_TIMEOUT),
        )
        response.raise_for_status()
        data = response.json()
        model_ids = [m.get("id", "") for m in data.get("data", []) if m.get("id")]
        free_models = [m for m in model_ids if m.endswith(":free")]
        preferred = [m for m in PREFERRED_FREE_MODELS if m in free_models]
        others = [m for m in free_models if m not in preferred]
        resolved = preferred + others
        if resolved:
            _emit(progress_cb, f"Доступно free-моделей: {len(resolved)}")
            return resolved[:20]
    except requests.RequestException:
        pass
    _emit(progress_cb, "Не удалось получить список моделей, использую базовый список.")
    return PREFERRED_FREE_MODELS.copy()


def _post_chat_single_model(
    model: str,
    prompt: str,
    max_tokens: int,
    api_key: Optional[str] = None,
    progress_cb: ProgressCallback = None,
    validate_response: Optional[Callable[[str], bool]] = None,
) -> str:
    global _LAST_USED_MODEL

    key = _get_api_key(api_key)
    headers = {"Authorization": f"Bearer {key}", "Content-Type": "application/json"}
    payload = {
        "model": model,
        "temperature": TEMPERATURE,
        "top_p": TOP_P,
        "max_tokens": max_tokens,
        "messages": [
            {
                "role": "system",
                "content": (
                    "Пиши на русском в спокойном академическом стиле. "
                    "Запрещены слова в капсе и одинарные кавычки."
                ),
            },
            {"role": "user", "content": prompt},
        ],
    }

    last_error = ""
    for attempt in range(MAX_RETRIES + 1):
        try:
            _emit(progress_cb, f"Запрос к API (попытка {attempt + 1}/{MAX_RETRIES + 1})...")
            response = requests.post(
                OPENROUTER_URL,
                headers=headers,
                json=payload,
                timeout=(CONNECT_TIMEOUT, READ_TIMEOUT),
            )
            if response.status_code in (402, 404, 429):
                last_error = f"{response.status_code} for {model}"
                if response.status_code == 429 and attempt < MAX_RETRIES:
                    time.sleep(2 + attempt)
                    continue
                break

            response.raise_for_status()
            data = response.json()
            content = (data.get("choices", [{}])[0].get("message", {}).get("content", "") or "").strip()
            if not content:
                last_error = f"empty response for {model}"
                break
            if validate_response and not validate_response(content):
                last_error = f"invalid response format/style for {model}"
                break

            _LAST_USED_MODEL = model
            return content
        except requests.RequestException as exc:
            last_error = str(exc)
            if attempt < MAX_RETRIES:
                time.sleep(1 + attempt)
                continue
            break
        except Exception as exc:
            last_error = f"bad payload: {exc}"
            break

    raise LLMError(f"{model} failed: {last_error}")


def _call_with_fallback(
    prompt: str,
    max_tokens: int,
    api_key: Optional[str] = None,
    progress_cb: ProgressCallback = None,
    validate_response: Optional[Callable[[str], bool]] = None,
    excluded_models: Optional[List[str]] = None,
) -> str:
    models = _resolve_free_models(api_key=api_key, progress_cb=progress_cb)
    if excluded_models:
        blocked = set(excluded_models)
        models = [m for m in models if m not in blocked]
    if not models:
        raise LLMError("Нет доступных free-моделей после исключения.")

    last_error = ""
    for model in models:
        _emit(progress_cb, f"Пробую модель: {model}")
        try:
            return _post_chat_single_model(
                model=model,
                prompt=prompt,
                max_tokens=max_tokens,
                api_key=api_key,
                progress_cb=progress_cb,
                validate_response=validate_response,
            )
        except LLMError as exc:
            last_error = str(exc)
            continue

    raise LLMError(f"OpenRouter недоступен для free-моделей. Последняя ошибка: {last_error}")


def check_llm_ready(
    api_key: Optional[str] = None,
    progress_cb: ProgressCallback = None,
    excluded_models: Optional[List[str]] = None,
) -> None:
    _emit(progress_cb, "Проверка доступности OpenRouter модели...")
    _call_with_fallback(
        prompt="Ответь одним словом: ОК",
        max_tokens=8,
        api_key=api_key,
        progress_cb=progress_cb,
        excluded_models=excluded_models,
    )
    _emit(progress_cb, "Модель отвечает, запускаю основную генерацию.")


def extract_assignment_tasks(
    topic: str,
    subject: str,
    work_type: str,
    assignment_text: str,
    expected_task_count: int = 0,
    economical_mode: bool = False,
    api_key: Optional[str] = None,
    progress_cb: ProgressCallback = None,
    excluded_models: Optional[List[str]] = None,
) -> List[Dict[str, str]]:
    assignment_limit = 12000 if economical_mode else 40000
    max_tokens = 1200 if economical_mode else 2200
    assignment_context = assignment_text[:assignment_limit]

    prompt = f"""
Проанализируй текст практической или лабораторной работы.

Заданием считается только крупный раздел верхнего уровня.
Игнорируй подпункты, подзадания, маркированные списки, строки таблиц и вложенные инструкции.

Верни строго JSON и ничего кроме JSON:
{{
  "task_count": 3,
  "tasks": [
    {{"title": "Задание 1", "description": "Кратко: что требуется сделать."}}
  ]
}}

Ограничения:
- task_count строго равен длине массива tasks.
- Нельзя дробить одно задание на несколько.
- Нельзя объединять разные задания.
- На этом этапе верни только список заданий и краткие описания.
{f"- Нужно вернуть ровно {expected_task_count} заданий." if expected_task_count > 0 else ""}

Контекст:
- Тема: {topic}
- Дисциплина: {subject}
- Тип работы: {work_type}
- Текст задания:
{assignment_context}
"""

    raw = _call_with_fallback(
        prompt=prompt,
        max_tokens=max_tokens,
        api_key=api_key,
        progress_cb=progress_cb,
        excluded_models=excluded_models,
    )

    parsed = _extract_json_object(raw)
    if not parsed or not isinstance(parsed.get("tasks"), list):
        raise LLMError("Модель вернула невалидный JSON со списком заданий.")

    tasks: List[Dict[str, str]] = []
    for item in parsed.get("tasks", []):
        if not isinstance(item, dict):
            continue
        title = str(item.get("title", "")).strip()
        desc = str(item.get("description", "")).strip()
        if title and desc:
            tasks.append({"title": title, "description": desc})

    declared = parsed.get("task_count")
    if not tasks:
        raise LLMError("Модель не вернула ни одного задания.")
    if isinstance(declared, int) and declared != len(tasks):
        raise LLMError(f"Модель вернула несогласованное количество: task_count={declared}, tasks={len(tasks)}.")
    if expected_task_count > 0 and len(tasks) != expected_task_count:
        raise LLMError(f"Найдено {len(tasks)} заданий, но ожидалось {expected_task_count}.")

    return tasks[:30]


def _build_style_anchor(generated_texts: List[str]) -> str:
    if not generated_texts:
        return ""
    compact = "\n\n".join(t.strip() for t in generated_texts[:2] if t.strip())
    return compact[:1400]


def generate_task_details_consistent(
    topic: str,
    subject: str,
    work_type: str,
    task_items: List[Dict[str, str]],
    assignment_text: str,
    code_context: str = "",
    economical_mode: bool = False,
    api_key: Optional[str] = None,
    progress_cb: ProgressCallback = None,
    excluded_models: Optional[List[str]] = None,
) -> List[Dict[str, str]]:
    models = _resolve_free_models(api_key=api_key, progress_cb=progress_cb)
    if excluded_models:
        blocked = set(excluded_models)
        models = [m for m in models if m not in blocked]
    if not models:
        raise LLMError("Нет доступных free-моделей для генерации описаний.")

    max_tokens = 420 if economical_mode else 760
    assignment_context = assignment_text[:8000]
    code_context_trimmed = code_context[:9000] if code_context else ""

    generated_by_index: Dict[int, str] = {}
    style_samples: List[str] = []

    for model in models:
        remaining = [i for i in range(1, len(task_items) + 1) if i not in generated_by_index]
        if not remaining:
            break

        _emit(progress_cb, f"Пробую модель для оставшихся заданий: {model} (осталось {len(remaining)})")
        style_anchor = _build_style_anchor(style_samples)

        for idx in remaining:
            task = task_items[idx - 1]
            title = task.get("title", f"Задание {idx}")
            brief = task.get("description", "")

            prompt = f"""
Сформируй описание выполнения для одного задания отчета.
Задание №{idx}: {title}
Краткое описание задания:
{brief}

Контекст задания:
{assignment_context}
{f"""

Контекст ZIP-кода:
{code_context_trimmed}
""" if code_context_trimmed else ""}
{f"""

Эталон стиля, которому нужно строго следовать:
{style_anchor}
""" if style_anchor else ""}

Правила:
- Не выдумывай факты, которых нет в задании или ZIP-коде.
- Если информации недостаточно, пиши: В предоставленных материалах это не указано.
- Не вставляй код, не цитируй фрагменты кода, только описывай выполнение.
- Не перечисляй имена файлов, классов, функций и переменных, если это прямо не требуется формулировкой задания.
- Держи единый стиль между всеми заданиями: одинаковый тон, формат абзацев и уровень детализации.
- Никаких слов в капсе.
- Никаких одинарных кавычек.
- 2-5 абзацев.
"""

            try:
                _emit(progress_cb, f"{model}: задание {idx}/{len(task_items)}")
                detail = _post_chat_single_model(
                    model=model,
                    prompt=prompt,
                    max_tokens=max_tokens,
                    api_key=api_key,
                    progress_cb=progress_cb,
                    validate_response=_is_valid_task_detail_text,
                ).strip()
                generated_by_index[idx] = detail
                style_samples.append(detail)
            except LLMError:
                _emit(progress_cb, f"{model}: не удалось на задании {idx}, переключаюсь на следующую модель.")
                break

    missing = [i for i in range(1, len(task_items) + 1) if i not in generated_by_index]
    if missing:
        raise LLMError(
            "Не удалось сгенерировать описания для всех заданий. "
            f"Не покрыты задания: {', '.join(str(i) for i in missing)}"
        )

    result: List[Dict[str, str]] = []
    for idx, task in enumerate(task_items, 1):
        result.append(
            {
                "title": task.get("title", f"Задание {idx}"),
                "description": generated_by_index[idx],
            }
        )

    return result
