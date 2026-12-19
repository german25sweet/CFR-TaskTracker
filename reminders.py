"""Личные договорённости по делам. Время локальное, с точностью до минуты."""
import sqlite3
from datetime import datetime, timedelta

from PySide2.QtCore import Qt, QTime, QDate
from PySide2.QtWidgets import QAbstractSpinBox, QDialog, QMenu, QTimeEdit

import domain as d
from registry import RU
from palette import style
from widgets import (Page, appearance, box, button, entry, font, label, put, tag,
                     PALE, BLUE, GREEN, MUTED, RED, INK, RIGHT)


class ReminderDialog(QDialog):
    def __init__(self, parent, org, text, row=None):
        super().__init__(parent)
        self.commit = None
        self.setWindowTitle("Перенести напоминание" if row else "Добавить напоминание")
        self.setFixedSize(490, 376)
        self.setFont(font(13))
        label(self, org, 24, 16, 442, 32, 18, INK, 63)
        label(self, text, 24, 50, 442, 28, 12, MUTED)
        label(self, "Что нужно сделать", 24, 86, 420, 22, 12, MUTED)
        self.title = entry(self, "Действие", 24, 110, 442, row["title"] if row else "",
                           "Например, перезвонить бухгалтеру")
        self.title.setMaxLength(160)
        self.title.setReadOnly(bool(row))
        if row:
            self.title.setCursorPosition(0)
            self.title.setToolTip(row["title"])
        initial = datetime.fromisoformat(row["due"]) if row else datetime.now()+timedelta(hours=1)
        label(self, "Дата", 24, 171, 230, 21, 12, MUTED)
        label(self, "Местное время", 285, 171, 180, 21, 12, MUTED)
        self.day = entry(self, "Дата напоминания", 24, 196, 241, initial.strftime("%d.%m.%Y"), "ДД.ММ.ГГГГ")
        self.time = put(QTimeEdit(self), 285, 196, 181, 46)
        self.day.following = self.time
        self.time.setAccessibleName("Время напоминания")
        self.time.setFont(font(15))
        self.time.setButtonSymbols(QAbstractSpinBox.NoButtons)
        self.time.setDisplayFormat("HH:mm")
        self.time.setTime(QTime(initial.hour, initial.minute))
        style(self.time, "QTimeEdit {background:white;border:1px solid #dfe5eb;border-radius:8px;padding:0 12px;}"
                         "QTimeEdit:focus {border:1px solid #285fd4;}")
        self.error = label(self, "", 24, 250, 442, 42, 13, RED, wrap=True)
        button(self, "Отмена", 24, 310, 98, 40, self.reject, "border")
        self.ok = button(self, "Перенести" if row else "Сохранить с напоминанием", 197, 310, 269, 40,
                         self.submit, "primary")
        self.ok.setDefault(True)
        (self.day if row else self.title).setFocus()

    def submit(self):
        title = self.title.text().strip()
        if not title:
            self.title.setFocus()
            self.error.setText("Укажите действие, о котором нужно напомнить.")
            return
        try:
            self.when = datetime.fromisoformat(d.iso(self.day.text().strip()) + " " + self.time.time().toString("HH:mm"))
            if self.when < datetime.now().replace(second=0, microsecond=0):
                raise ValueError("Выберите текущее или более позднее время.")
        except ValueError as exc:
            self.error.setText(str(exc))
            self.day.setFocus()
            return
        try:
            if self.commit:
                self.commit(title, self.when)
        except sqlite3.Error:
            self.error.setText("Не удалось сохранить. Проверьте доступ к базе и повторите попытку.")
            return
        except ValueError as exc:
            self.error.setText(str(exc))
            return
        self.accept()


class Day(Page):
    def __init__(self, app):
        super().__init__(app)
        appearance(self.nav[0], "link")
        label(self, "Мой день", 24, 86, 200, 39, 27, INK, 63)
        self.today = label(self, "", 238, 87, 400, 36, 14, MUTED, align=RIGHT)
        self.mode = 0
        self.filters = [button(self, "", 24+i*175, 140, 166, 36, lambda i=i: self.show_group(i))
                        for i in range(3)]
        self.rows = []
        self.panels = []
        self.overview()

    def overview(self):
        self.refresh(overview=True)
        self.app.verticalScrollBar().setValue(0)

    def show_group(self, mode):
        self.mode = mode
        self.refresh()
        self.app.verticalScrollBar().setValue(0)

    def refresh(self, overview=False):
        self.counts()
        previous = getattr(self, "moment", "")
        self.moment = datetime.now().isoformat(" ", "minutes")
        self.app.seen = self.db.revision()
        self.today.setText(RU.toString(QDate.currentDate(), "dddd, d MMMM yyyy").capitalize())
        self.rows = self.db.reminders()
        if overview or (previous[:10] != self.moment[:10] and self.mode != 2):
            first = self.rows[0] if self.rows else None
            self.mode = 2 if first and first["finished"] else int(bool(first and first["due"][:10] > self.moment[:10]))
        self.draw()

    def update_time(self):
        moment = datetime.now().isoformat(" ", "minutes")
        if moment[:10] != self.moment[:10] or self.app.seen != self.db.revision():
            self.refresh()
            return
        self.moment = moment
        for panel in self.panels:
            if hasattr(panel, "row"):
                self.update_status(panel)

    def update_status(self, panel):
        row = panel.row
        if row["finished"]:
            state, tone = "Выполнено", GREEN
        elif row["due"] < self.moment:
            state, tone = "Просрочено", RED
        elif row["due"] == self.moment:
            state, tone = "Сейчас", BLUE
        else:
            state = "Сегодня" if row["due"][:10] == self.moment[:10] else "Запланировано"
            tone = BLUE
        panel.state.setText(state)
        panel.state.setToolTip(state)
        style(panel.state, f"color:{tone}; background:{PALE[tone]};border-radius:4px;")
        style(panel.clock, f"color:{tone};background:transparent;")

    def arrange(self, width):
        self.today.move(width-424, 87)
        self.draw()

    def draw(self):
        for panel in self.panels:
            panel.hide()
            panel.deleteLater()
        self.panels = []
        groups = [[], [], []]
        for row in self.rows:
            groups[2 if row["finished"] else int(row["due"][:10] > self.moment[:10])].append(row)
        labels = ["На сегодня", "Предстоящие", "Выполненные"]
        for i, control in enumerate(self.filters):
            control.setText(f"{labels[i]}  {len(groups[i])}")
            appearance(control, "primary" if i == self.mode else "border")
        top = 198
        span = self.width()-48
        if not groups[self.mode]:
            p = box(self, 24, top, span, 160)
            self.panels.append(p)
            empty = ["На сегодня напоминаний нет", "Нет предстоящих напоминаний", "Пока нет выполненных напоминаний"]
            label(p, empty[self.mode], 20, 38, span-40, 35, 18, INK, 63, Qt.AlignCenter)
            tip = ("Выберите «Напомнить…» под комментарием в заметках дела." if self.mode != 2 else
                   "Здесь появятся напоминания, которые вы отметите выполненными.")
            label(p, tip, 20, 78, span-40, 36, 13, MUTED, align=Qt.AlignCenter)
            p.show()
        for row in groups[self.mode]:
            top += self.item(row, top, span) + 12
        self.setMinimumHeight(max(380, top+12))

    def item(self, row, top, span):
        narrow = span < 970
        h = 183 if narrow else 138
        p = box(self, 24, top, span, h)
        self.panels.append(p)
        finished = row["finished"]
        stamp = finished or row["due"]
        p.row = row
        p.state = tag(p, "", 18, 19, BLUE, width=121)
        p.clock = label(p, stamp[11:16], 18, 47, 150, 37, 24, BLUE, 63)
        self.update_status(p)
        label(p, d.display(stamp), 18, 85, 145, 24, 13, MUTED)
        tw = span-186 if narrow else span-651
        label(p, row["org"], 166, 14, tw, 24, 13, BLUE, 63)
        label(p, row["title"], 166, 39, tw, 29, 17, INK, 63)
        label(p, row["text"], 166, 69, tw, 23, 13, MUTED)
        label(p, "№ %04d · %s" % (row["task"], row["name"]), 166, 95, tw, 24, 12, MUTED)
        x, y = span-388, 130 if narrow else 51
        button(p, "К делу", 18 if narrow else x-91, y, 83, 34,
               lambda: self.app.browser.open_case(row["task"], tab="notes"))
        if finished:
            button(p, "Вернуть", span-140, y, 122, 36, lambda: self.change(row, "reopen"), "border")
        else:
            snooze = button(p, "Отложить…", x, y, 114, 36,
                            lambda: menu.popup(snooze.mapToGlobal(snooze.rect().bottomLeft())), "border")
            menu = QMenu(snooze)
            for name, minutes in [("На 15 минут", 15), ("На час", 60), ("На день", 1440)]:
                menu.addAction(name).triggered.connect(lambda checked=False, n=minutes: self.snooze(row, n))
            button(p, "Перенести", x+122, y, 113, 36, lambda: self.move_reminder(row), "border")
            button(p, "Выполнить", x+243, y, 127, 36, lambda: self.change(row, "finish"), "primary", GREEN)
        p.show()
        return h

    def change(self, row, action, when=None):
        self.db.update_reminder(row, action, when)
        self.after_change(row, action, when)

    def after_change(self, row, action, when):
        if action != "finish":
            due = when.isoformat() if when else row["due"]
            self.mode = int(due[:10] > datetime.now().date().isoformat())
        self.refresh()
        self.app.browser.tick()

    def snooze(self, row, minutes):
        start = max(datetime.now(), datetime.fromisoformat(row["due"]))
        try:
            self.change(row, "snooze", start + timedelta(minutes=minutes))
        except OverflowError:
            raise ValueError("Дата выходит за пределы календаря") from None

    def move_reminder(self, row):
        dialog = ReminderDialog(self, row["org"], row["text"], row)
        dialog.commit = lambda title, when: self.db.update_reminder(row, "move", when)
        if dialog.exec_():
            self.after_change(row, "move", dialog.when)
        dialog.deleteLater()
