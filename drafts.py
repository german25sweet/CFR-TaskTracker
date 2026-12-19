"""Локальное восстановление незаконченного ввода, по одному черновику на вкладку."""
import json
import os
import re
import sqlite3
from uuid import uuid4

from PySide2.QtCore import QLockFile, QObject, QTimer
from PySide2.QtWidgets import QMessageBox

import domain as d
from palette import style
from widgets import RED


def acquire(db, token):
    if not re.fullmatch("[0-9a-f]{32}", token):
        return None
    lock = QLockFile(str(db.path.with_name(db.path.name + "." + token + ".lock")))
    lock.setStaleLockTime(0)  # Живую вкладку нельзя считать брошенной из-за срока работы.
    if lock.tryLock(0):
        return lock
    # Qt 5 под Windows открывает активный lock без FILE_SHARE_DELETE. После
    # переноса Data с другого ПК лишь осиротевший файл можно удалить.
    if os.name == "nt" and lock.removeStaleLockFile() and lock.tryLock(0):
        return lock
    return None


class Draft(QObject):
    def __init__(self, win):
        super().__init__(win)
        self.win = win
        self.db = win.db
        self.token = self.lock = None
        self.paused = False
        self.retry = QTimer(self)
        self.retry.setSingleShot(True)
        self.retry.timeout.connect(self.changed)
        win.destroyed.connect(self.release)

    def release(self):
        self.retry.stop()
        if self.lock:
            self.lock.unlock()
        self.token = self.lock = None

    def forget(self):
        if self.token:
            self.db.discard([self.token])
        self.release()

    def changed(self, *_):
        if self.paused:
            return
        page = self.win.widget()
        if not page or not (hasattr(page, "fields") or hasattr(page, "input")):
            return
        form = hasattr(page, "fields")
        hint = page.error if form else page.note_hint
        try:
            if not page.dirty():
                self.forget()
            else:
                if not self.token:
                    token = uuid4().hex
                    lock = acquire(self.db, token)
                    if not lock:
                        raise OSError("Не удалось защитить черновик")
                    self.token, self.lock = token, lock
                payload = (dict(values=page.values(), initial=page.initial, routes=page.routes)
                           if form else page.input.text())
                self.db.put_draft(self.token, "form" if form else "comment", page.task.get("id"), payload)
            self.retry.stop()
            if hint.text() == self.warning:
                hint.clear()
        except (sqlite3.Error, OSError):
            style(hint, "color:" + RED)
            hint.setText(self.warning)
            self.retry.start(3000)

    warning = "Черновик не записан. Проверьте доступ и место на диске."


def ask(parent, row):
    subject = "Комментарий" if row["kind"] == "comment" else "Карточка"
    case = " · дело № %04d" % row["task"] if row["task"] else " · новое задание"
    box = QMessageBox(QMessageBox.Question, "Восстановление черновика",
                      subject + case + "\n" + d.display(row["stamp"]) + " · " + row["stamp"][11:16],
                      parent=parent)
    box.setInformativeText("Восстановить несохранённый ввод? Перед сохранением проверьте данные.")
    restore = box.addButton("Восстановить", QMessageBox.AcceptRole)
    remove = box.addButton("Удалить черновик", QMessageBox.DestructiveRole)
    later = box.addButton("Позже", QMessageBox.RejectRole)
    for choice in (restore, remove, later):
        width = max(90, choice.fontMetrics().horizontalAdvance(choice.text()) + 20)
        choice.setStyleSheet(f"min-width:{width}px;")
    box.setDefaultButton(restore)
    box.setEscapeButton(later)
    box.exec_()
    action = {restore: "restore", remove: "delete"}.get(box.clickedButton())
    box.deleteLater()
    return action


def restore(ws, row, lock):
    key, form = row["task"], row["kind"] == "form"
    payload = json.loads(row["payload"])
    if form:
        values = payload["values"]
        if (set(values) != set(d.FIELDS) or values["source"] not in (d.PPP, d.SED)
                or not all(isinstance(v, str) for v in values.values())):
            raise ValueError
        routes = d.routes(payload["routes"], stored=True)
    elif not isinstance(payload, str):
        raise ValueError
    if form and key:
        task = ws.db.get(key)
        if task["locked"] and values["source"] != task["source"] and values["source"] != payload["initial"]["source"]:
            QMessageBox.information(ws, "Черновик оставлен",
                                    "Источник уже закреплён первой отметкой. Сменить его нельзя. "
                                    "Остальные поля можно восстановить отдельно.")
            if not any(values[k] != payload["initial"][k] for k in values if k != "source"):
                return None
    win = None
    for i in range(ws.count()):
        candidate = ws.widget(i)
        page = candidate.widget()
        if key and getattr(page, "task", {}).get("id") == key:
            if page.dirty():
                return False
            win = candidate
            break
        if not key and hasattr(page, "fields") and not page.task and not page.dirty():
            win = candidate
            break
    if not win:
        win = ws.new_tab()
    ws.setCurrentWidget(win)
    win.form(key) if form else win.card(key, "notes")
    page = win.widget()
    win.draft.paused = True
    try:
        if form:
            if not key:
                page.routes = routes
            # При параллельном изменении дела оставляем новые значения нетронутых полей.
            for field, control in page.fields.items():
                if not key or values[field] != payload["initial"][field]:
                    control.setText(values[field])
            if not key or values["source"] != payload["initial"]["source"]:
                page.choose(values["source"])
            if key and page.initial != payload["initial"]:
                style(page.error, "color:" + RED)
                page.error.setText("Карточка менялась. Сверьте восстановленные поля.")
        else:
            page.input.setText(payload)
            page.input.setFocus()
            win.ensureWidgetVisible(page.input)
        win.draft.token, win.draft.lock = row["token"], lock
    finally:
        win.draft.paused = False
    return True


def offer_recovery(ws):
    for row in ws.db.drafts():
        lock = acquire(ws.db, row["token"])
        if not lock:
            continue
        try:
            # Другая копия программы могла сохранить запись до получения блокировки.
            if row not in ws.db.drafts():
                continue
            action = ask(ws, row)
            if action == "delete":
                ws.db.discard([row["token"]])
            elif action == "restore":
                result = restore(ws, row, lock)
                if result:
                    lock = None
                elif result is False:
                    QMessageBox.information(ws, "Черновик оставлен",
                                            "В деле уже есть ввод. Вернёмся к черновику при следующем запуске.")
        except (sqlite3.Error, KeyError, ValueError, TypeError):
            QMessageBox.warning(ws, "Черновик оставлен", "Проверьте доступ к базе и целостность черновика.")
        finally:
            if lock:
                lock.unlock()
