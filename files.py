"""Ссылки на локальные оригиналы. Файловый сервис ничего не записывает."""
import os
import stat
from pathlib import PureWindowsPath

FORMATS = {".djv": "DjVu", ".djvu": "DjVu", ".pdf": "PDF", ".doc": "Word",
           ".docx": "Word", ".xls": "Excel", ".xlsx": "Excel"}


def filetype(path):
    if not path:
        return "—"
    p = PureWindowsPath(path)
    if not p.is_absolute() or p.drive.startswith("\\") or ":" in path[2:] or p.suffix.lower() not in FORMATS:
        raise ValueError("Выберите локальный файл DjVu, PDF, Word или Excel")
    return FORMATS[p.suffix.lower()]


def problem(path):
    if not path:
        return ""
    filetype(path)
    try:
        if not stat.S_ISREG(os.stat(path).st_mode):
            return "Файл не найден"
        with open(path, "rb"):
            pass
    except (FileNotFoundError, NotADirectoryError):
        return "Файл не найден"
    except PermissionError:
        return "Нет доступа к файлу"
    except OSError:
        return "Файл недоступен"
    return ""


def local_folder(path):
    if not path:
        return False
    p = PureWindowsPath(path)
    return (p.is_absolute() and not p.drive.startswith("\\") and ":" not in path[2:]
            and os.path.isdir(path))


def launch(path, folder=False):
    error = problem(path)
    if not path or error:
        raise ValueError(error or "Укажите путь")
    try:
        os.startfile(os.path.dirname(path) if folder else path)
    except PermissionError:
        raise ValueError("Нет доступа к файлу")
    except FileNotFoundError:
        raise ValueError("Файл не найден")
    except OSError as exc:
        if exc.winerror in (31, 1155):
            raise ValueError("Для этого формата не выбрана программа")
        raise ValueError("Windows не удалось открыть файл. Проверьте программу и доступ.")
