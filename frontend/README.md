# OT4ET_EBACHILKA Desktop

Нативное desktop-приложение (EXE) с UI из макета `ot4et_ebachilka` и Python-ядром генерации DOCX.

## Что внутри

- Frontend: React + Vite (дизайн макета)
- Desktop shell: `pywebview`
- Backend logic: `desktop_backend.py` + `doc_builder.py` + `parser.py`
- Титульник: строго из `template.docx` с заменой плейсхолдеров

## Локальный запуск (без EXE)

1. Соберите фронт:
   - `cd ot4et_ebachilka`
   - `npm install`
   - `npm run build`
2. Запустите desktop окно:
   - `cd ..`
   - `py -3 launcher.py`

## Сборка EXE

В корне проекта:

- `./build_exe.ps1`

На выходе:

- `dist/ReportBuilder.exe`

## Важно

- Приложение не использует Streamlit.
- Для работы UI нужен встроенный Desktop API (`window.pywebview.api`), поэтому запускайте через `launcher.py`/EXE.
