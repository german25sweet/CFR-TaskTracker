from datetime import date
from pathlib import Path

from palette import style
from PySide2.QtCore import Qt
from PySide2.QtWidgets import QDialog, QFileDialog, QVBoxLayout, QListWidget, QApplication, QScrollArea, QMessageBox

import domain as d
import files
from widgets import (label, entry, box, button, appearance, discard, INK, MUTED, GREEN, BG,
                     BLUE, RED, PALE)


def choose(parent, current):
    start = current or str(getattr(parent, "folder", ""))
    path, _ = QFileDialog.getOpenFileName(parent, "Выбрать оригинал", start,
        "Документы (*.djvu *.djv *.pdf *.doc *.docx *.xls *.xlsx);;DjVu (*.djvu *.djv);;PDF (*.pdf);;Word (*.doc *.docx);;Excel (*.xls *.xlsx)")
    return path


class DocumentDialog(QDialog):
    def __init__(self, owner, doc=None):
        super().__init__(owner)
        self.owner = owner
        self.folder = owner.app.folder
        self.doc = r = doc or {}
        self.path = r.get("path", "")
        height = min(606, QApplication.primaryScreen().availableGeometry().height() - 54)
        self.setFixedSize(604 if height < 606 else 580, height)
        title = "Изменить документ" if doc else "Добавить документ"
        self.setWindowTitle(title)
        view = QScrollArea(self)
        view.setGeometry(self.rect())
        p = box(None, 0, 0, 580, 606)
        p.setFixedSize(580, 606)
        view.setWidget(p)
        label(p, title, 25, 20, 522, 38, 23, INK, 63)
        label(p, f"Ссылка на исходный файл по заданию № {owner.key:04}", 25, 64, 530, 24, 12, MUTED)
        label(p, "Название документа *", 25, 95, 520, 20, 12, MUTED, 57)
        self.name = entry(p, "Название документа", 25, 122, 532, r.get("name", ""))
        button(p, "Выбрать файл", 25, 174, 160, 36, self.browse, "border")
        label(p, "DjVu · PDF · Word · Excel", 197, 181, 190, 22, 12, MUTED)
        self.unlink = button(p, "Убрать ссылку из дела", 385, 174, 172, 36, lambda: self.link(""), px=12)
        panel = box(p, 25, 222, 532, 92, BG, 6, False)
        self.file = label(panel, "", 12, 9, 500, 24, 14, INK, 63)
        self.location = label(panel, "", 12, 34, 500, 20, 11, MUTED)
        label(panel, "Сохраняется путь к этому файлу, без копирования.", 12, 55, 500, 20, 11, BLUE)
        label(p, "Поступление документа", 25, 325, 320, 22, 12, MUTED, 57)
        self.yes = button(p, "Получен", 25, 350, 150, 34, lambda: self.receive(True))
        self.no = button(p, "Ожидается", 183, 350, 150, 34, lambda: self.receive(False))
        self.day = entry(p, "Дата получения", 341, 350, 170, d.display(r.get("received")), "ДД.ММ.ГГГГ", h=34)
        label(p, "Примечание", 25, 395, 400, 20, 12, MUTED, 57)
        self.note = entry(p, "Примечание", 25, 422, 532, r.get("note", ""))
        self.day.following = self.note
        self.info = box(p, 25, 474, 532, 54, PALE[GREEN], 6, False)
        self.message = label(self.info, "Файл остаётся на компьютере", 12, 9, 506, 22, 13, GREEN, 63)
        label(self.info, "По ярлыку откроется тот же оригинал.", 12, 31, 505, 20, 11, GREEN)
        button(p, "Отмена", 257, 540, 100, 36, self.reject, "border")
        self.save_btn = button(p, "Сохранить", 369, 540, 188, 36, self.save, "primary")
        self.receive(bool(r.get("received")))
        self.link(self.path)
        self.initial = self.values()

    def values(self):
        return self.name.text(), self.received, self.day.text(), self.note.text(), self.path

    def reject(self):
        if self.values() == self.initial or discard(self):
            super().reject()

    def receive(self, yes):
        self.received = yes
        appearance(self.yes, "primary" if yes else "border")
        appearance(self.no, "border" if yes else "primary")
        self.day.setVisible(yes)
        if yes and not self.day.text():
            self.day.setText(d.display(date.today().isoformat()))

    def browse(self):
        path = choose(self, self.path)
        if path:
            self.link(path)

    def link(self, path):
        self.path = path
        self.file.setText(Path(path).name if path else "Без файла")
        self.location.setText(path or "Бумажный документ можно получить без ссылки")
        self.location.setToolTip(path)
        self.unlink.setVisible(bool(path))
        self.save_btn.setText("Сохранить ссылку" if path else "Сохранить")

    def save(self):
        try:
            self.owner.db.document(self.owner.key, self.name.text(),
                d.iso(self.day.text()) if self.received else None, self.note.text(), self.path, self.doc.get("id"))
        except ValueError as exc:
            self.message.setText(str(exc))
            style(self.message, "color:" + RED)
            return
        self.accept()


class ActDialog(QDialog):
    """Отдельная ссылка на оригинал акта, не на входящий документ."""
    def __init__(self, owner):
        super().__init__(owner)
        self.owner = owner
        self.folder = owner.app.folder
        self.setWindowTitle("Рабочий файл акта")
        self.setFixedSize(588, 296)
        p = box(self, 0, 0, 588, 296)
        label(p, "Рабочий файл акта", 24, 16, 347, 36, 22, INK, 63)
        label(p, f"Задание № {owner.key:04}", 399, 18, 165, 32, 12, MUTED)
        label(p, "Готовый акт в Word и PDF с ЭП можно прикрепить в «Документах».",
              24, 56, 545, 22, 13, MUTED)
        panel = box(p, 24, 90, 540, 80, BG, 6, False)
        self.file = label(panel, "", 12, 8, 515, 24, 14, INK, 63)
        self.location = label(panel, "", 12, 35, 515, 35, 11, MUTED, wrap=True)
        self.browse_btn = button(p, "Выбрать файл", 24, 183, 162, 36, self.browse, "primary")
        self.open_btn = button(p, "Открыть акт", 194, 183, 135, 36, self.open_act, "border")
        self.folder_btn = button(p, "В папке", 337, 183, 94, 36, lambda: self.open_act(True))
        self.remove_btn = button(p, "Убрать ссылку", 435, 183, 129, 36, self.unlink, color=RED, px=12)
        self.message = label(p, "Выбор файла не отмечает составление акта.", 24, 236, 410, 38, 12, MUTED)
        button(p, "Закрыть", 461, 237, 103, 34, self.accept, "border")
        self.update_path()
        QApplication.instance().applicationStateChanged.connect(self.recheck)

    def recheck(self, state):
        if state == Qt.ApplicationActive:
            self.message.setText("Выбор файла не отмечает составление акта.")
            style(self.message, "color:" + MUTED)
            self.update_path()

    def update_path(self):
        self.path = self.owner.db.get(self.owner.key)["act_path"]
        name = Path(self.path).name if self.path else "Акт пока не выбран"
        error = files.problem(self.path)
        self.file.setText(self.file.fontMetrics().elidedText(name, Qt.ElideMiddle, self.file.width()))
        self.file.setToolTip(name)
        self.location.setText(self.path or "Выберите оригинал. В журнале останется только ссылка.")
        self.location.setToolTip(self.path)
        self.browse_btn.setText("Указать путь" if error else "Заменить файл" if self.path else "Выбрать файл")
        self.open_btn.setEnabled(bool(self.path and not error))
        self.folder_btn.setEnabled(bool(self.path and not error))
        self.remove_btn.setEnabled(bool(self.path))
        if error:
            self.message.setText(error)
            style(self.message, "color:" + RED)

    def set_path(self, path):
        self.owner.db.link_act(self.owner.key, path)
        self.owner.task["act_path"] = path
        self.owner.act_btn.setToolTip(path or "Выбрать файл акта")
        self.message.setText("Ссылка сохранена" if path else "Ссылка убрана. Оригинал остался в папке.")
        style(self.message, "color:" + GREEN)
        self.update_path()

    def open_act(self, folder=False):
        try:
            files.launch(self.path, folder)
        finally:
            self.update_path()

    def browse(self):
        path = choose(self, self.path)
        if path:
            self.set_path(path)

    def unlink(self):
        if QMessageBox.question(self, "Акт проверки", "Убрать ссылку на акт? Сам файл останется в папке.",
                                QMessageBox.Yes | QMessageBox.No, QMessageBox.No) == QMessageBox.Yes:
            self.set_path("")


class Details(QDialog):
    def __init__(self, owner, step):
        super().__init__(owner)
        self.setWindowTitle(d.NAMES[step])
        self.setFixedSize(470, 192)
        self.owner, self.step = owner, step
        row = owner.task["marks"][step]
        label(self, "Номер", 20, 16, 215)
        label(self, "Дата", 251, 16, 184)
        self.number = entry(self, "Номер", 20, 43, 216, row["number"])
        self.day = entry(self, "Дата", 251, 43, 196, d.display(row["day"]), "ДД.ММ.ГГГГ")
        label(self, "Оба поля необязательны", 20, 99, 425, 20, 12, MUTED)
        button(self, "Отмена", 160, 135, 120, 35, self.reject, "border")
        button(self, "Сохранить", 290, 135, 157, 35, self.save, "primary")

    def save(self):
        day = self.day.text()
        self.owner.db.details(self.owner.key, self.step, self.number.text(), d.iso(day) if day else "")
        self.accept()


def history(owner):
    dlg = QDialog(owner)
    dlg.setWindowTitle("История изменений")
    layout = QVBoxLayout(dlg)
    listing = QListWidget()
    listing.setWordWrap(True)
    for row in owner.db.rows(owner.key, "events"):
        listing.addItem(d.display(row["stamp"]) + row["stamp"][10:] + "   " + row["text"])
    layout.addWidget(listing)
    dlg.resize(740, 410)
    dlg.exec_()
