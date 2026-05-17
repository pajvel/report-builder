# ReportBuilder

Десктоп-приложение под Windows: генерация отчётов с помощью LLM. React/TypeScript UI + Python-бэк, упаковано в single-exe через PyInstaller — двойной клик и работает без установки Python.

## Стек
- **Backend:** Python · LLM SDK · LLM-кэш
- **Frontend:** React · TypeScript · Vite
- **Сборка:** PyInstaller → один `.exe` ~36 МБ
- **Архитектура:** `launcher → desktop_backend → doc_builder → llm`

## Структура
```
├── launcher.py            # Точка входа
├── desktop_backend.py     # HTTP-мост между Python и UI
├── doc_builder.py         # Сборка финального документа
├── llm.py                 # LLM-обёртка с кэшированием
├── app.py                 # Streamlit-вариант UI
├── parser.py              # Парсинг входных данных
├── build_exe.ps1          # PyInstaller-скрипт для сборки .exe
└── frontend/              # React/TS UI
    ├── App.tsx
    ├── components/
    └── services/
```

## Запуск (dev)

Backend:
```bash
pip install -r requirements.txt   # см. py-зависимости в launcher.py
python launcher.py
```

Frontend:
```bash
cd frontend
npm install
npm run dev
```

## Сборка .exe
```powershell
.\build_exe.ps1
```

## Конфигурация
Положи свой ключ LLM-провайдера в `.env` (не коммитится).
