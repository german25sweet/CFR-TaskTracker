"""Ссылки на основные документы проверки и сроки поступления."""
from pathlib import Path

from PySide2.QtCore import Qt
from PySide2.QtWidgets import QDialog, QFileDialog, QMenu, QMessageBox, QPushButton

import domain as d
import files
from widgets import button, label, entry, appearance, BLUE, INK, MUTED, RED
from palette import style


class FileButton(QPushButton):
    def candidate(self, event):
        urls = event.mimeData().urls()
        if (not event.possibleActions() & Qt.CopyAction or len(urls) != 1
                or not urls[0].isLocalFile() or urls[0].host()):
            return None
        path = str(Path(urls[0].toLocalFile()))
        fmt = d.SLOTS[self.target_link.slot][1]
        try:
            if files.filetype(path) in ((fmt,) if fmt else ("Word", "PDF")) and not files.problem(path):
                return path
        except ValueError:
            pass
        return None

    def dragEnterEvent(self, event):
        if self.candidate(event):
            event.setDropAction(Qt.CopyAction)
            event.accept()
            appearance(self, "primary")
        else:
            event.ignore()

    def dragLeaveEvent(self, event):
        self.target_link.update()
        event.accept()

    def dropEvent(self, event):
        event.ignore()
        self.target_link.update()
        path = self.candidate(event)
        if not path:
            return
        old = self.target_link.owner.db.get(self.target_link.owner.key)["links"].get(self.target_link.slot)
        if old and old != path and QMessageBox.question(
                self, "Заменить ссылку?", "Указать другой файл? Оба оригинала останутся на месте.",
                QMessageBox.Yes | QMessageBox.No, QMessageBox.No) != QMessageBox.Yes:
            return
        self.target_link.commit(path, expected=old or "")
        event.setDropAction(Qt.CopyAction)
        event.accept()


class Shortcut:
    def __init__(self, owner, panel, slot, x, y, width, title):
        self.owner, self.slot, self.title = owner, slot, title
        self.main = button(panel, "", x, y, width-34, 34, self.activate, "border", px=12, cls=FileButton)
        self.main.target_link = self
        self.main.setAcceptDrops(True)
        self.more = button(panel, "•••", x+width-32, y, 32, 34, self.options, color=MUTED, px=11)
        self.more.setAccessibleName("Действия · " + d.SLOTS[slot][0] + " · " + title)
        self.update()

    def place(self, x, y, width):
        self.main.setGeometry(x, y, width-34, 34)
        self.more.move(x+width-32, y)

    def update(self):
        self.path = self.owner.task["links"].get(self.slot, "")
        error = files.problem(self.path)
        verb = "Указать путь" if error else "Открыть" if self.path else "Загрузить"
        self.main.setText(self.title + "  ·  " + verb)
        self.main.setAccessibleName(d.SLOTS[self.slot][0] + " · " + self.main.text())
        description = self.path or "Выбрать локальный файл"
        if error:
            description = error + "\n" + self.path
        description += "\nМожно перетащить сюда один файл " + (d.SLOTS[self.slot][1] or "Word или PDF")
        self.main.setToolTip(description)
        self.main.setAccessibleDescription(description)
        self.more.setVisible(bool(self.path))
        self.more.setToolTip("Заменить файл или убрать ссылку")
        appearance(self.main, "link" if self.path else "border", RED if error else BLUE)

    def commit(self, path, expected=None):
        self.owner.db.link(self.owner.key, self.slot, path, expected=expected)
        self.owner.task["links"] = self.owner.db.get(self.owner.key)["links"]
        self.update()

    def browse(self):
        name, fmt = d.SLOTS[self.slot]
        pattern = {"Word": "Word (*.doc *.docx)", "PDF": "PDF с ЭП (*.pdf)",
                   "": "Служебная записка (*.doc *.docx *.pdf)"}[fmt]
        path, _ = QFileDialog.getOpenFileName(self.owner, name + " · " + self.title,
                                              self.path or str(self.owner.app.folder), pattern)
        if path:
            self.commit(path)

    def activate(self):
        if not self.path or files.problem(self.path):
            self.browse()
        else:
            files.launch(self.path)

    def options(self):
        menu = QMenu(self.more)
        menu.addAction(Path(self.path).name[:48]).setEnabled(False)
        reveal = menu.addAction("Показать в папке")
        reveal.setEnabled(not files.problem(self.path))
        change = menu.addAction("Заменить файл…")
        remove = menu.addAction("Убрать ссылку…")
        selected = menu.exec_(self.more.mapToGlobal(self.more.rect().bottomLeft()))
        if selected == reveal:
            files.launch(self.path, True)
        elif selected == change:
            self.browse()
        elif selected == remove and QMessageBox.question(
                self.owner, self.title, "Убрать ссылку? Файл останется в своей папке.",
                QMessageBox.Yes | QMessageBox.No, QMessageBox.No) == QMessageBox.Yes:
            self.commit("")
        menu.deleteLater()


class Deadline(QDialog):
    def __init__(self, owner, state, value):
        super().__init__(owner)
        self.owner, self.state = owner, state
        self.setWindowTitle("Документы от страхователя")
        self.setFixedSize(466, 238)
        title = "Ожидание дополнительных документов" if state == d.EXTRA else "Ожидание документов"
        label(self, title, 22, 16, 422, 30, 17, INK, 63)
        label(self, "Срок предоставления", 22, 53, 420, 22, 12, MUTED)
        self.field = entry(self, "Срок предоставления", 22, 82, 420, d.display(value), "ДД.ММ.ГГГГ")
        self.field.selectAll()
        self.field.returnPressed.connect(self.save)
        self.error = label(self, "Изменение срока сохраняет текущий статус", 22, 136, 420, 22, 12, MUTED)
        button(self, "Отмена", 173, 180, 118, 36, self.reject, "border")
        button(self, "Сохранить", 301, 180, 141, 36, self.save, "primary")

    def save(self):
        raw = self.field.text().strip()
        try:
            self.owner.db.deadline(self.owner.key, self.state, d.iso(raw) if raw else "")
        except ValueError as exc:
            self.error.setText(str(exc))
            style(self.error, "color:" + RED)
            self.field.setFocus()
            return
        self.accept()
