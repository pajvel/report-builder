import ctypes
import os
import sys
import traceback
from pathlib import Path

import webview

from desktop_backend import DesktopBackend


APP_TITLE = "OT4ET EBACHILKA"


def _base_dir() -> str:
    if getattr(sys, "frozen", False):
        return os.path.dirname(os.path.abspath(sys.executable))
    return os.path.dirname(os.path.abspath(__file__))


def _log_path() -> str:
    return os.path.join(_base_dir(), "reportbuilder_error.log")


def _write_log(message: str) -> None:
    with open(_log_path(), "a", encoding="utf-8") as f:
        f.write(message + "\n")


def _show_message_box(title: str, message: str) -> None:
    if os.name == "nt":
        ctypes.windll.user32.MessageBoxW(0, message, title, 0x10)


def _resolve_frontend_index() -> str:
    candidates = []
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        candidates.append(os.path.join(meipass, "frontend_dist", "index.html"))
    candidates.append(os.path.join(_base_dir(), "frontend_dist", "index.html"))
    candidates.append(os.path.join(_base_dir(), "ot4et_ebachilka", "dist", "index.html"))

    for p in candidates:
        if os.path.exists(p):
            return p

    raise FileNotFoundError(
        "Не найден frontend index.html. Сначала соберите фронт: cd ot4et_ebachilka && npm run build"
    )


def main() -> None:
    try:
        index_path = _resolve_frontend_index()
        url = Path(index_path).resolve().as_uri()

        webview.create_window(
            title=APP_TITLE,
            url=url,
            js_api=DesktopBackend(),
            width=1400,
            height=920,
            min_size=(1120, 760),
        )
        webview.start(debug=not getattr(sys, "frozen", False))
    except Exception:
        _write_log(traceback.format_exc())
        _show_message_box("Report Builder", f"Ошибка запуска. Лог: {_log_path()}")
        raise


if __name__ == "__main__":
    main()
