"""Действия по правой кнопке всегда относятся к выбранной строке реестра."""
from pathlib import Path
import os

from PySide2.QtWidgets import QMenu, QMessageBox, QFileDialog

import domain as d
import files
from copying import copy_menu
from widgets import font


def comment(win, key):
    ws = win.browser
    if ws and ws.find_case(win, key):
        win = ws.currentWidget()
        page = win.widget()
        if getattr(page, "task", {}).get("id") != key:
            return
        if page.dirty() and not hasattr(page, "input"):
            QMessageBox.information(win, "Добавить комментарий", "Сначала сохраните изменения в карточке.")
            return
    page = win.widget()
    if not hasattr(page, "input") or page.key != key or not page.dirty():
        win.card(key, "notes")
    page = win.widget()
    if hasattr(page, "input") and page.key == key:
        page.input.setFocus()
        win.ensureWidgetVisible(page.input)


def reminder(win, task):
    from reminders import ReminderDialog
    dlg = ReminderDialog(win, task["org"] or task["name"], "Действие сохранится и в комментариях к делу.")
    dlg.ok.setText("Назначить напоминание")
    dlg.commit = lambda title, when: win.db.comment(task["id"], title, (title, when))
    if dlg.exec_():
        win.refresh_registry(win.widget(), win.widget().undo)
        if win.browser:
            win.browser.tick()
    dlg.deleteLater()


def folder(win, key, change=False):
    t = win.db.get(key)
    path = t["folder"]
    if change or not files.local_folder(path):
        start = t["act_path"] or next(iter(t["links"].values()), "")
        initial = str(Path(start).parent) if start else str(win.folder)
        path = QFileDialog.getExistingDirectory(win, f"Папка дела № {key:04d}",
                                                path if files.local_folder(path) else initial)
        if not path:
            return
        if not files.local_folder(path):
            raise ValueError("Выберите доступную локальную папку")
        win.db.set_folder(key, path)
    try:
        os.startfile(path)
    except OSError:
        raise ValueError("Windows не удалось открыть папку. Проверьте путь и доступ.")


def choose_act(win, task):
    path, _ = QFileDialog.getOpenFileName(win, "Выбрать и привязать рабочий акт",
                                          task["folder"] or str(win.folder), "Акт (*.doc *.docx *.pdf)")
    if path:
        win.db.link_act(task["id"], path, expected="")
        files.launch(path)


def advance(win, task, step):
    key = task["id"]
    text = f"Дело № {key:04d} · {task['name']}\n\n{d.name(task, step)}"
    if len(task["marks"]) + 1 == len(d.graph(task)):
        text += "\n\nЗадание перейдёт в завершённые."
    if QMessageBox.question(win, "Отметить следующий этап?", text, QMessageBox.Yes | QMessageBox.No,
                            QMessageBox.No) != QMessageBox.Yes:
        return
    if win.db.toggle(key, step, expected=task):
        win.registry(True, key, (key, step))
    else:
        win.refresh_registry(win.widget())


def actions(win, key):
    task = win.db.get(key)
    menu = QMenu(win)
    menu.setFont(font(13))
    menu.addAction("Добавить комментарий", lambda: comment(win, key))
    menu.addAction("Назначить напоминание", lambda: reminder(win, task))
    menu.addSeparator()
    menu.addAction("Открыть папку дела", lambda: folder(win, key))
    if task["folder"]:
        menu.addAction("Изменить папку дела…", lambda: folder(win, key, True))
    versions = [("Рабочий файл", task["act_path"]), ("Word", task["links"].get("act_word")),
                ("PDF с ЭП", task["links"].get("act_pdf"))]
    versions = [(name, path) for name, path in versions if path]
    if len(versions) > 1:
        sub = menu.addMenu("Открыть акт проверки")
        for title, path in versions:
            sub.addAction(title, lambda checked=False, p=path: files.launch(p))
    elif versions:
        menu.addAction("Открыть акт проверки", lambda: files.launch(versions[0][1]))
    else:
        menu.addAction("Открыть акт проверки · выбрать файл…", lambda: choose_act(win, task))
    copy_menu(menu, task)
    menu.addSeparator()
    step = d.next_step(task)
    if step is None:
        menu.addAction("Все этапы выполнены").setEnabled(False)
    else:
        menu.addAction("Отметить следующий этап…", lambda: advance(win, task, step))
    return menu
