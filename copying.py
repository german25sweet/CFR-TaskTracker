"""Копирование реквизитов из карточки, формы и реестра."""
import re

from PySide2.QtGui import QPainter, QPen, QColor
from PySide2.QtWidgets import QApplication, QMenu, QPushButton, QToolTip

import domain as d
from palette import color
from widgets import button, MUTED, BLUE

TITLES = {"name": "ФИО", "snils": "СНИЛС", "reg": "Регистрационный номер", "phone": "Телефон"}


def value(task, field):
    text = task[field]
    return d.format_id(text, field == "reg") if field in ("reg", "snils") else text


def numbers(text):
    return re.sub(r"[^0-9]", "", text)


def summary(task, plain=False):
    lines = []
    for field in ("name", "snils", "org", "reg", "phone"):
        text = value(task, field)
        if plain and field in ("snils", "reg", "phone"):
            text = numbers(text)
        if text:
            lines.append(TITLES.get(field, "Организация") + " · " + text)
    return "\n".join(lines)


def copy(text, control):
    QApplication.clipboard().setText(text)
    QToolTip.showText(control.mapToGlobal(control.rect().center()), "Скопировано", control)


def choices(menu, text, control):
    menu.addAction("С оформлением    " + text[:30].replace("&", "&&"), lambda: copy(text, control))
    digits = numbers(text)
    if digits:
        menu.addAction("Только цифры    " + digits[:30], lambda: copy(digits, control))


def copy_menu(parent, task):
    menu = parent.addMenu("Скопировать реквизиты")
    control = parent.parentWidget()
    menu.addAction("Все реквизиты", lambda: copy(summary(task), control))
    menu.addAction("Все · номера без разделителей", lambda: copy(summary(task, True), control))
    menu.addSeparator()
    for field, title in TITLES.items():
        text = value(task, field)
        if field == "name":
            menu.addAction(title, lambda: copy(task["name"], control))
        elif text:
            choices(menu.addMenu(title), text, control)


class CopyButton(QPushButton):
    def paintEvent(self, event):
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setPen(QPen(QColor(color(BLUE if self.underMouse() else MUTED)), 1.4))
        painter.drawRoundedRect(10, 9, 10, 12, 2, 2)
        painter.drawLine(7, 17, 5, 17)
        painter.drawLine(5, 17, 5, 5)
        painter.drawLine(5, 5, 15, 5)
        painter.drawLine(15, 5, 15, 6)
        painter.end()


def copy_button(parent, x, y, field, get_value):
    def activate():
        text = get_value()
        if not text:
            return
        if field == "name":
            copy(text, control)
        else:
            menu = QMenu(control)
            choices(menu, text, control)
            menu.exec_(control.mapToGlobal(control.rect().bottomLeft()))
            menu.deleteLater()

    control = button(parent, "", x, y, 26, 26, activate, cls=CopyButton)
    control.setAccessibleName("Скопировать · " + TITLES[field])
    control.setToolTip(control.accessibleName() + ("" if field == "name" else " · с оформлением или только цифры"))
    return control
