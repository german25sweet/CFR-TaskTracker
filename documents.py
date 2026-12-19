from pathlib import Path

from palette import style
from copying import copy_button, value as copy_value
from PySide2.QtCore import Qt, QTimer
from PySide2.QtGui import QFontMetrics

import domain as d
import files
from card import Card
from reminders import ReminderDialog
from dialogs import DocumentDialog, choose
from registry import period, plural
from widgets import (box, label, button, tag, entry, font, scroll, INK, RIGHT, BLUE,
                     GREEN, MUTED, RED, AMBER, BG, PALE)


PRIMARY_ROWS = (("decision", "Решение"), ("request", "Запрос документов"), ("act", "Акт проверки"))


class Documents(Card):
    def __init__(self, app, task, tab):
        super().__init__(app, task, tab)
        t = self.task
        self.summary = p = box(self, 24, 138, 1318, 64)
        self.details = []
        for x, w, title, value in (
                (13, 253, "СНИЛС", d.format_id(t["snils"], False)),
                (287, 362, "Организация", (t["org"] or "—") + " · рег. № " + d.format_id(t["reg"])),
                (671, 299, "Период проверки", period(t)),
                (995, 305, "Телефон организации", t["phone"] or "—")):
            self.details.append((label(p, title.upper(), x, 11, w, 17, 10, MUTED, 57),
                                 label(p, value, x, 29, w, 22, 13, INK, 57)))
        self.copies = {i: copy_button(p, 0, 26, k, lambda field=k: copy_value(t, field))
                       for i, k in ((0, "snils"), (1, "reg"), (3, "phone")) if t[k]}
        if t["source"] == d.SED:
            self.link(self, "sed_in", 693, 214, 324, "Задание СЭД")
            self.link(self, "sed_out", 1018, 214, 324, "Итоговая записка")
        else:
            self.aside = label(self, "Текущий этап · " + d.stage(t)[0].lower(), 879, 217, 463, 29, 12, MUTED, align=RIGHT)
        self.primary = p = box(self, 24, 260, 854, 196)
        label(p, "Решение, запрос и акт", 17, 12, 340, 32, 19, INK, 63)
        self.link_tip = label(p, "Сохраняются ссылки на оригиналы", 445, 14, 386, 28, 12, MUTED, align=RIGHT)
        for i, (key, title) in enumerate(PRIMARY_ROWS):
            y = 54 + 46*i
            label(p, title, 18, y, 185, 34, 14, INK, 63)
            self.link(p, key + "_word", 251, y, 266, "Word")
            self.link(p, key + "_pdf", 527, y, 315, "PDF с ЭП")
        self.others = p = box(self, 24, 468, 854, 254)
        label(p, "Другие документы", 17, 12, 194, 34, 16, INK, 63)
        label(p, "От страхователя", 225, 15, 107, 28, 12, MUTED)
        tag(p, self.docs, 340, 17, self.doc_color)
        self.add = button(p, "Добавить документ", 659, 12, 178, 34, self.edit, color=MUTED, px=12)
        self.doc_head = head = box(p, 17, 57, 822, 28, BG, 4, False)
        for x, title in ((8, "Документ и файл"), (300, "Формат"), (402, "Поступление"), (534, "Действия")):
            label(head, title, x, 2, 190, 24, 11, MUTED, 57)
        self.view, self.listing = scroll(p, 17, 89, 822, 150)
        self.status = label(self, "Укажите статус на вкладке «Этапы». Прикреплять документы страхователя необязательно. Подпись PDF программа не проверяет.",
                            24, 729, 1310, 27, 11, MUTED)
        self.draw_docs()
        self.notes()
        if tab == "notes":
            self.input.setFocus()

    def layout_summary(self, span):
        edges = [0, span//5, span*49//100, span*76//100, span]
        if span < 950:
            edges = [0, 157, 157 + (span-330)//2, span-173, span]
        for i, pair in enumerate(self.details):
            for item in pair:
                w = edges[i+1]-edges[i]-22
                if i in self.copies:
                    w -= 28
                    length = pair[1].fontMetrics().horizontalAdvance(pair[1].toolTip())
                    self.copies[i].move(edges[i]+15+min(w, length), 27)
                item.setGeometry(edges[i]+12, item.y(), w, item.height())
                text = item.toolTip()
                if i == 1 and pair[1].fontMetrics().horizontalAdvance(pair[1].toolTip()) > w:
                    text = ("Рег. № " + d.format_id(self.task["reg"]) if item is pair[1]
                            else self.task["org"] or "Организация")
                    if item is pair[1] and item.fontMetrics().horizontalAdvance(text) > w:
                        text = "№ " + d.format_id(self.task["reg"])
                if i == 2 and item is pair[1]:
                    item.setFont(font(12 if span < 790 else 13, 57))
                    if item.fontMetrics().horizontalAdvance(text) > w:
                        text = text.replace(" — ", "–")
                if i == 3 and item is pair[0] and span < 950:
                    text = "ТЕЛЕФОН"
                item.setText(item.fontMetrics().elidedText(text, Qt.ElideRight, w))

    def arrange(self, width):
        top = self.card_layout(width)
        side = width >= 1346
        span = width-48
        wide = span-462 if side else min(span, 1100)
        if not side and self.tab == "notes":
            self.note_panel.move(24, top)
            top += 474
        else:
            self.note_panel.move(width-472 if side else 24, top if side else top+474)
        self.primary.setGeometry(24, top, wide, 196)
        self.link_tip.move(wide-409, 14)
        self.link_tip.setVisible(wide >= 780)
        col = (wide-232)//2
        for key, _ in PRIMARY_ROWS:
            word, pdf = self.links[key+"_word"], self.links[key+"_pdf"]
            word.place(207, word.main.y(), col)
            pdf.place(217+col, pdf.main.y(), col)
        self.others.setGeometry(24, top+208, wide, 254)
        self.add.move(wide-195, 12)
        self.doc_head.setFixedWidth(wide-32)
        self.view.setFixedWidth(wide-32)
        delta = min(0, wide-854)
        self.fit_row(self.doc_head, delta)
        self.listing.setFixedWidth(self.list_width + delta)
        for row in self.listing.children():
            if hasattr(row, "children"):
                row.setFixedWidth(self.list_width+delta)
                self.fit_row(row, delta)
        bottom = max(top+462, self.note_panel.geometry().bottom())
        self.status.setGeometry(24, bottom+3, span, 43)
        self.status.setWordWrap(True)
        self.setMinimumHeight(bottom+54)

    @staticmethod
    def fit_row(row, delta):
        for item in row.children():
            if not hasattr(item, "geometry"):
                continue
            if not hasattr(item, "column_rect"):
                item.column_rect = item.geometry()
            r = item.column_rect
            if r.x() >= 300:
                item.move(r.x()+delta, r.y())
            elif r.x() == 8:
                item.setFixedWidth(280+delta)
                item.setText(item.fontMetrics().elidedText(getattr(item, "column_text", item.toolTip()), Qt.ElideRight, 280+delta))

    def draw_docs(self):
        for child in self.listing.children():
            child.hide()
            child.deleteLater()
        rows = self.db.rows(self.key, "docs")
        height = 60 * len(rows) - (16 if rows and not rows[-1]["path"] else 0)
        self.list_width = 804 if height > self.view.height() else 822
        self.listing.setFixedSize(self.list_width, max(self.view.height(), height))
        if not rows:
            label(self.listing, "Здесь можно сохранить ссылки на дополнительные материалы.",
                  8, 28, 790, 26, 13, MUTED).show()
        self.errors = {}
        for i, doc in enumerate(rows):
            p = box(self.listing, 0, i*60, self.listing.width(), 60, "white", 0, False)
            self.row(p, doc)
            p.show()
        if hasattr(self, "note_panel"):
            self.arrange(self.width())

    def row(self, p, doc):
        path, stamp = doc["path"], doc["received"]
        error = files.problem(path)
        self.errors[path] = error
        name = label(p, doc["name"], 8, 7 if path else 12, 280, 21, 12, INK, 57)
        name.column_text = doc["name"]
        name.setToolTip(doc["name"] + "\n" + doc["note"])
        if path:
            filename = label(p, Path(path).name, 8, 28, 280, 19, 11, MUTED)
            filename.column_text = Path(path).name
            filename.setToolTip(path)
        label(p, doc["format"], 300, 11, 92, 29, 11, BLUE if path else MUTED, 63)
        label(p, "Получен" if stamp else "Ожидается", 402, 8 if stamp else 12, 124, 21, 12, GREEN if stamp else AMBER)
        label(p, d.display(stamp), 402, 28, 124, 19, 10, MUTED)
        if path and not error:
            button(p, "Открыть файл", 527, 12, 103, 34, lambda: self.open_file(path), px=12)
            button(p, "В папке", 633, 12, 70, 34, lambda: self.open_file(path, True), px=11)
        elif error:
            button(p, "Указать путь", 527, 12, 100, 34, lambda: self.relink(doc), px=12)
            label(p, error, 636, 5, 76, 48, 11, RED, wrap=True)
        else:
            button(p, "Выбрать файл", 529, 5, 151, 34, lambda: self.relink(doc), px=12)
        button(p, "Изменить", 712, 12 if path else 5, 89, 34, lambda: self.edit(doc), color=MUTED, px=11)

    def check_paths(self):
        if any(files.problem(path) != old for path, old in self.errors.items()):
            self.draw_docs()

    def open_file(self, path, folder=False):
        try:
            files.launch(path, folder)
        except ValueError as exc:
            self.status.setText(str(exc))
            style(self.status, "color:" + RED)
        self.check_paths()

    def relink(self, doc):
        current = doc["path"] or str(self.app.folder)
        path = choose(self, current)
        if path:
            self.db.document(self.key, doc["name"], doc["received"], doc["note"], path, doc["id"])
            self.draw_docs()
            self.saved("Ссылка сохранена. Оригинал остался в выбранной папке.")

    def edit(self, doc=None):
        dialog = DocumentDialog(self, doc)
        if dialog.exec_():
            self.app.refresh_notes()
            page = self.app.widget()
            page.saved("Изменения сохранены")
        dialog.deleteLater()

    def saved(self, message):
        style(self.status, "color:" + GREEN)
        self.status.setText(message)

    def notes(self):
        self.note_panel = p = box(self, 894, 260, 448, 462)
        label(p, "Заметки по делу", 17, 14, 346, 32, 20, INK, 63)
        b = box(p, 17, 55, 416, 82, PALE[BLUE], 6, False)
        label(b, "ЗАМЕТКА", 12, 10, 136, 19, 10, BLUE, 63)
        button(b, "Изменить", 309, 3, 104, 29, lambda: self.app.form(self.key), px=11)
        note = self.task["note"] or "Нет заметки"
        clipped = QFontMetrics(font(12)).elidedText(note, Qt.ElideRight, 745)
        label(b, clipped, 12, 29, 390, 46, 12, wrap=True).setToolTip(note)
        label(p, "Личные комментарии", 17, 149, 277, 24, 14, INK, 63)
        rows = self.db.rows(self.key, "comments")
        label(p, plural(len(rows), ("запись", "записи", "записей")), 304, 149, 129, 24, 11, MUTED, align=RIGHT)
        _, content = scroll(p, 17, 185, 416, 141)
        y = 0
        for row in rows:
            stamp = row["stamp"]
            pinned = row["pinned"]
            caption = ("Закреплено  ·  " if pinned else "") + d.display(stamp) + " · " + stamp[11:16]
            label(content, caption, 0, y, 260, 20, 11, BLUE if pinned else MUTED, 57)
            toggle = button(content, "Открепить" if pinned else "Закрепить", 276, y, 108, 21,
                            lambda r=row: self.pin(r), color=BLUE if pinned else MUTED, px=11)
            toggle.setToolTip("Снять закрепление" if pinned else "Показывать первым вместо предыдущего закреплённого")
            toggle.setAccessibleName(toggle.text() + " комментарий · " + row["text"][:60])
            message = label(content, row["text"], 0, y+20, 393, 36, 12, wrap=True)
            message.setAlignment(Qt.AlignLeft | Qt.AlignTop)
            message.setFixedHeight(max(38, message.heightForWidth(393)))
            y += message.height() + 22
            if row["due"]:
                status = "Выполнено" if row["finished"] else "Напомнить"
                when = row["finished"] or row["due"]
                label(content, f"{status} · {d.display(when)} в {when[11:16]} · {row['title']}",
                      0, y, 391, 21, 11, GREEN if row["finished"] else BLUE, 63)
                y += 22
            y += 14
        content.resize(396, max(141, y-10))
        self.input = entry(p, "Личный комментарий", 17, 335, 416, placeholder="Добавить личный комментарий…")
        self.input.returnPressed.connect(self.save_comment)
        self.remind = button(p, "Напомнить…", 17, 385, 147, 34, self.set_reminder, "border")
        self.note_hint = label(p, "", 17, 422, 416, 28, 12, RED)
        self.input.textChanged.connect(self.note_hint.clear)
        self.input.textChanged.connect(self.app.draft.changed)
        self.remind.setToolTip("Сохранить комментарий с напоминанием в разделе «Мой день»")
        button(p, "Сохранить", 321, 385, 112, 34, self.save_comment, "primary")

    def pin(self, row):
        self.db.pin_comment(self.key, row["id"], not row["pinned"])
        self.app.refresh_notes()
        page = self.app.widget()
        self.app.ensureWidgetVisible(page.note_panel, 0, 0)

    def dirty(self):
        return bool(self.input.text())

    def set_reminder(self):
        if not self.input.text().strip():
            self.input.setFocus()
            style(self.note_hint, "color:" + RED)
            self.note_hint.setText("Сначала введите комментарий.")
            self.show_hint()
            return
        dialog = ReminderDialog(self, self.task["org"], self.input.text())
        dialog.commit = lambda title, when: self.db.comment(self.key, self.input.text(), (title, when),
                                                           draft=self.app.draft.token)
        if dialog.exec_():
            self.comment_saved(True)
        dialog.deleteLater()

    def save_comment(self):
        self.db.comment(self.key, self.input.text(), draft=self.app.draft.token)
        self.comment_saved(False)

    def comment_saved(self, reminder):
        self.app.draft.release()
        self.input.clear()
        self.refresh()
        page = self.app.widget()
        page.note_hint.setText("Напоминание добавлено в «Мой день»" if reminder else "Комментарий сохранён")
        style(page.note_hint, "color:" + GREEN)
        page.show_hint()

    def show_hint(self):
        # Wait for the scroll area to settle after focus and layout changes.
        timer = QTimer(self)
        timer.setSingleShot(True)
        timer.timeout.connect(self.reveal_hint)
        timer.timeout.connect(timer.deleteLater)
        timer.start(0)

    def reveal_hint(self):
        if self.app.widget() is self:
            self.app.ensureWidgetVisible(self.note_hint, 0, 12)
