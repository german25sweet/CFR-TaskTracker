import re

from palette import style
from PySide2.QtCore import Qt
from PySide2.QtWidgets import QLineEdit

import domain as d
from copying import copy_button
from widgets import (Page, box, label, entry, tag, button, appearance,
                     BLUE, MUTED, RED, GREEN, PALE, INK, RIGHT)


class Number(QLineEdit):
    reg = True

    def __init__(self, parent):
        super().__init__(parent)
        self.textChanged.connect(self.normalize)

    def normalize(self, text):
        pos = self.cursorPosition()
        digits = "".join(c for c in text if c in "0123456789")
        if d.SEPARATORS.sub("", text) != digits or len(digits) > (12 if self.reg else 11):
            return  # Оставляем ошибочную вставку видимой и не даём сохранить.
        count = sum(c in "0123456789" for c in text[:pos])
        formatted = d.format_id(digits, self.reg)
        if formatted != text:
            self.setText(formatted)
            self.setCursorPosition(len(d.format_id(digits[:count], self.reg)))

    def keyPressEvent(self, e):
        pos, s = self.cursorPosition(), self.text()
        if not self.hasSelectedText():
            if e.key() == Qt.Key_Backspace and pos > 0 and s[pos - 1] in "- ":
                self.setCursorPosition(pos - 1)
            if e.key() == Qt.Key_Delete and pos < len(s) and s[pos] in "- ":
                self.setCursorPosition(pos + 1)
        super().keyPressEvent(e)


class Snils(Number):
    reg = False


class Phone(QLineEdit):
    def __init__(self, parent):
        super().__init__(parent)
        self.edit_key = False
        self.textEdited.connect(self.normalize)

    def keyPressEvent(self, event):
        self.edit_key = event.key() in (Qt.Key_Backspace, Qt.Key_Delete) or len(event.text()) == 1 and not (
            event.modifiers() & (Qt.ControlModifier | Qt.AltModifier))
        try:
            super().keyPressEvent(event)
        finally:
            self.edit_key = False

    def normalize(self, text):
        # Форматируем вставку целого телефона, оставляя добавочные номера и заметки как есть.
        if self.edit_key:
            return
        digits = d.SEPARATORS.sub("", text).replace("(", "").replace(")", "")
        found = re.fullmatch(r"(\+?7|8)?([0-9]{3})([0-9]{3})([0-9]{2})([0-9]{2})", digits)
        if found:
            code, area, start, middle, end = found.groups()
            code = "+7" if code == "7" else code or ""
            self.setText(f"{code} ({area}) {start}-{middle}-{end}".strip())


class Form(Page):
    def __init__(self, app, task=None):
        super().__init__(app)
        self.task = t = task or {}
        self.original = {k: t[k] for k in d.FIELDS} if task else None
        self.copies = {}
        _, initial_source, routes = self.db.preferences()
        self.routes = t.get("routes", routes)
        self.source = t.get("source", initial_source)
        self.fields = {}
        button(self, "Назад", 24, 89, 82, 36, self.back)
        label(self, "Изменить задание" if task else "Новое задание", 118, 87, 510, 40, 25, INK, 63)
        self.required = label(self, "* Обязательные поля", 1082, 88, 260, 38, 12, MUTED, align=RIGHT)
        self.main_panel = p = box(self, 24, 138, 846, 568)
        label(p, "Источник задания *", 25, 24, 210, 20, 12, MUTED, 57)
        self.sources = []
        for i, name in enumerate((d.PPP, d.SED)):
            b = button(p, name, 25 + i * 112, 49, 104, 34, lambda s=name: self.choose(s))
            self.sources.append(b)
        self.hint = label(p, "", 249, 49, 568, 34, 12, MUTED)
        dates = {"start", "end", "due"}
        for k, title, x, y, w in (
                ("name", "ФИО гражданина *", 25, 93, 478),
                ("snils", "СНИЛС *", 523, 93, 300),
                ("org", "Наименование организации", 25, 179, 478),
                ("reg", "Регистрационный номер страхователя *", 523, 169, 300),
                ("start", "Период проверки: с *", 25, 265, 389),
                ("end", "по *", 434, 265, 389),
                ("due", "Срок выполнения задания *", 25, 341, 389),
                ("phone", "Телефон организации", 434, 341, 389),
                ("note", "Заметка по заданию", 25, 417, 798)):
            label(p, title, x, y, w, 20, 11 if k == "reg" else 12, MUTED, 57)
            value = t.get(k, "")
            if k in dates:
                value = d.display(value)
            if k in ("snils", "reg"):
                value = d.format_id(value, k == "reg")
            if k == "reg":
                self.help = label(p, "12 цифр · дефисы появятся автоматически", x, y+24, w, 20, 11, MUTED)
                y += 24
            cls = {"reg": Number, "snils": Snils, "phone": Phone}.get(k, QLineEdit)
            e = entry(p, title, x, y + 26, w, value, "ДД.ММ.ГГГГ" if k in dates else "", cls)
            self.fields[k] = e
            if k in ("name", "reg", "snils", "phone"):
                control = self.copies[k] = copy_button(e, w-37, 10, k, e.text)
                control.setFocusPolicy(Qt.NoFocus)
                control.setVisible(bool(value))
                e.setTextMargins(0, 0, 23, 0)
                e.textChanged.connect(lambda value, b=control: b.setVisible(bool(value)))
            e.returnPressed.connect(self.save)
        self.error = label(p, "Документы добавляются ссылками на файлы", 25, 493, 510, 36, 12, MUTED)
        self.fields["reg"].textChanged.connect(self.validate_reg)
        for current, following in (("start", "end"), ("end", "due"), ("due", "phone")):
            self.fields[current].following = self.fields[following]
        button(p, "Отмена", 547, 493, 94, 36, self.back, "border")
        button(p, "Сохранить" if task else "Создать задание", 653, 493, 170, 36, self.save, "primary")
        self.route = None
        self.choose(self.source)
        self.initial = self.values()
        for field in self.fields.values():
            field.textChanged.connect(app.draft.changed)
        for source in self.sources:
            source.clicked.connect(app.draft.changed)
        self.footer = label(self, ("Демонстрационные данные · " if app.demo else "") + "Период может охватывать несколько лет",
              24, 716, 900, 22, 11, MUTED)

    def validate_reg(self, _value):
        try:
            d.identifier(self.fields["reg"].text())
        except ValueError:
            style(self.error, "color:" + RED)
            self.error.setText(d.REG_ERROR)
        else:
            style(self.error, "color:" + MUTED)
            self.error.setText("Документы добавляются ссылками на файлы")

    def choose(self, source):
        locked = self.task.get("locked")
        if locked and source != self.source:
            return
        self.source = source
        ppp = source == d.PPP
        for b in self.sources:
            appearance(b, "primary" if b.text() == source else "border")
            b.setEnabled(not locked or b.text() == source)
        self.hint.setText("После первой отметки менять источник нельзя" if locked else
                          "Для ППП добавится обязательный шаг ЭВДГ" if ppp else "Последний этап СЭД — отправка служебной записки")
        if self.route:
            self.route.hide()
            self.route.deleteLater()
        p = self.route = box(self, 894, 138, 448, 568)
        legacy = self.task.get("legacy_sed")
        total = d.total(dict(source=source, routes=self.routes, legacy_sed=legacy))
        tag(p, f"{source} · {total} действий", 25, 25)
        label(p, "Маршрут проверки", 25, 60, 400, 38, 22, INK, 63)
        label(p, "Этапы появятся в карточке автоматически. Отмечайте действия по мере выполнения.",
              25, 105, 400, 48, 13, MUTED, wrap=True)
        for i, (num, name, desc) in enumerate((
                ("01—03", "Решение", "Подготовка, журнал, подпись руководителя"),
                ("04—07", "Запрос", "Письмо, СЭД, выгрузка и отправка"),
                ("08—11", "Акт и подписи", "Документы, акт, журнал и две подписи"),
                ("12" if legacy else "12—13", "Завершение", "Отправка акта" + (" и загрузка в ЭВДГ" if ppp else "" if legacy else " и служебной записки")))):
            y = 164 + i * 71
            tag(p, num, 25, y + 15, MUTED, 62)
            label(p, name, 99, y+7, 320, 21, 14, INK, 63)
            label(p, desc, 99, y+29, 325, 19, 11, MUTED)
        end = box(p, 25, 448, 400, 88, PALE[GREEN], 6, False)
        label(end, "Завершится автоматически", 12, 10, 365, 23, 14, GREEN, 63)
        extra = self.routes[source]
        if extra:
            label(p, f"Доп. этапы до отправки · {len(extra)}  —  " + ", ".join(extra),
                  25, 416, 398, 26, 12, BLUE, 63)
        label(end, "Когда отмечены все этапы, задание переходит в «Завершённые».",
              12, 34, 375, 42, 12, GREEN, wrap=True)
        p.show()
        self.arrange(self.width())

    def arrange(self, width):
        self.required.move(width-284, 88)
        side = width >= 1348
        w = width-510 if side else min(width-48, 966)
        self.main_panel.resize(w, 568)
        delta = w-846
        for item in self.main_panel.children():
            if not hasattr(item, "geometry"):
                continue
            if not hasattr(item, "form_rect"):
                item.form_rect = item.geometry()
            r = item.form_rect
            x, length = r.x(), r.width()
            if x >= 520:
                x += delta
            elif x == 434:
                x += delta//2
                length += delta-delta//2
            elif length == 389:
                length += delta//2
            elif length >= 478:
                length += delta
            item.setGeometry(x, r.y(), length, r.height())
        for field, copy in self.copies.items():
            copy.move(self.fields[field].width()-37, 10)
        self.route.move(width-472 if side else 24, 138 if side else 720)
        bottom = self.route.geometry().bottom()
        if hasattr(self, "footer"):
            self.footer.setGeometry(24, bottom+10, width-48, 24)
        self.setMinimumHeight(bottom+52)

    def values(self):
        return dict({k: v.text() for k, v in self.fields.items()}, source=self.source)

    def dirty(self):
        return self.values() != self.initial

    def save(self):
        values = self.values()
        try:
            for k in ("start", "end", "due"):
                try:
                    values[k] = d.iso(values[k])
                except ValueError as exc:
                    self.fields[k].setFocus()
                    raise ValueError(self.fields[k].accessibleName().rstrip(" *") + ". " + str(exc))
            key = self.db.save(values, self.task.get("id"), self.routes,
                               draft=self.app.draft.token, original=self.original)
            self.app.draft.release()
        except ValueError as exc:
            style(self.error, "color:" + RED)
            self.error.setText(str(exc))
            return
        self.initial = self.values()
        self.app.registry(bool(self.task.get("finished")), key)
