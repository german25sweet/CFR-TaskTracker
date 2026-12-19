from datetime import date

from palette import style
from copying import copy_button, value
from PySide2.QtCore import Qt
from PySide2.QtGui import QFontMetrics
from PySide2.QtWidgets import QCheckBox, QToolTip

import domain as d
from dialogs import Details, ActDialog, history
from preferences import ExtraSteps
from shortcuts import Shortcut, Deadline
from fonts import ASSETS
from registry import period, doc_color, due, COMPACT, date_with_day
from widgets import (Page, box, label, button, tag, bar, font, put,
                     INK, RIGHT, BLUE, GREEN, MUTED, RED, AMBER, BORDER, PALE)


def checkbox(parent, text, x, y, width, checked, action=None, small=False):
    item = put(QCheckBox(text, parent), x, y, width, 24)
    item.setFont(font(11 if small else 13))
    item.setChecked(checked)
    color = MUTED if small else GREEN if checked else INK
    icon = (ASSETS / "check.svg").as_posix()
    style(item, f"""
        QCheckBox {{spacing:12px; color:{color};}}
        QCheckBox::indicator {{width:14px;height:14px;border:1px solid #757575;border-radius:3px;}}
        QCheckBox::indicator:checked {{background:#2c2c2c; border:0;width:16px;height:16px;image:url("{icon}");}}
        QCheckBox::indicator:hover {{border-color:{BLUE};}}""")
    if action:
        item.setCursor(Qt.PointingHandCursor)
        def click():
            # Only the committed state may be shown, including while a dialog is open.
            item.setChecked(checked)
            action()
        item.clicked.connect(click)
    else:
        item.setEnabled(False)
    return item


class Card(Page):
    def __init__(self, app, task, tab):
        super().__init__(app, bool(task["finished"]))
        self.task = t = task
        self.key = key = t["id"]
        self.tab = tab
        self.progress = d.progress(t)
        self.total = d.total(t)
        self.docs, self.ratio = d.documents(t)
        self.doc_color = doc_color(t) if doc_color(t) != INK else MUTED
        self.doc_text = self.docs + (" · до " + d.display(d.receipt_due(t)) if d.receipt_due(t) else "")
        self.links = {}
        button(self, "К списку", 24, 89, 102, 36, self.back)
        self.title_width = name_w = min(510, QFontMetrics(font(24, 63)).horizontalAdvance(t["name"]) + 3)
        self.title = label(self, t["name"], 138, 86, name_w, 41, 24, INK, 63)
        self.copy_name = copy_button(self, 140+name_w, 94, "name", lambda: t["name"])
        self.source = tag(self, t["source"], 150 + name_w, 95)
        self.act_btn = button(self, "Акт проверки", 716, 90, 139, 34, self.act, "border", px=12)
        self.act_btn.setToolTip(t["act_path"] or "Выбрать рабочий файл акта")
        self.edit_btn = button(self, "Изменить", 864, 91, 98, 32, lambda: app.form(key), px=12)
        self.history_btn = button(self, "История", 968, 91, 90, 32, lambda: history(self), px=12)
        self.due_badge = self.make_deadline()
        self.number = label(self, f"№ {key:04}", 1252, 94, 90, 26, 12, MUTED, align=RIGHT)
        self.tabs = []
        if tab != "final":
            for x, w, code, name in ((24, 141, "steps", f"Этапы  {self.progress}/{self.total}"),
                                      (172, 165, "docs", "Документы"),
                                      (345, 130, "notes", f"Заметки  {t['comments'] + bool(t['note'])}")):
                self.tabs.append(button(self, name, x, 214, w, 34, lambda k=code: app.card(key, k),
                       "primary" if tab == code else "link"))

    def make_deadline(self):
        t = self.task
        stamp = ("Завершено " + d.display(t["finished"]) if t["finished"] else
                 date_with_day(t["due"]) + "  ·  " + due(t))
        tone = GREEN if t["finished"] else RED if d.days(t) < 0 else AMBER if d.days(t) <= 1 else BLUE
        return tag(self, stamp, 1082, 95, tone)

    def update_deadline(self):
        self.due_badge.hide()
        self.due_badge.deleteLater()
        self.due_badge = self.make_deadline()
        self.due_badge.show()
        self.heading(self.width())
        if hasattr(self, "mark_date"):
            self.mark_date.setText("Дата отметки: " + d.display(date.today().isoformat()))

    def heading(self, width):
        # The task identity stays on one line. Actions wrap together on narrow screens.
        edge = width-24
        self.number.move(edge-90, 94)
        right = edge - self.due_badge.width() - 98
        wrapped = width < 1140
        self.due_badge.move(right, 95)
        action_x = 24 if wrapped else right - 360
        action_y = 132 if wrapped else 90
        for button_, dx in ((self.act_btn, 0), (self.edit_btn, 146), (self.history_btn, 248)):
            button_.move(action_x+dx, action_y)
        name_w = min(self.title_width, (right if wrapped else action_x)-234)
        self.title.setFixedWidth(name_w)
        self.title.setText(self.title.fontMetrics().elidedText(self.task["name"], Qt.ElideRight, name_w))
        self.copy_name.move(142 + name_w, 94)
        self.source.move(176 + name_w, 95)
        return 42 if wrapped else 0

    def card_layout(self, width):
        shift = self.heading(width)
        span = width-48
        y = 138+shift
        self.summary.setGeometry(24, y, span, 64)
        self.layout_summary(span)
        y += 76
        for b in self.tabs:
            b.move(b.x(), y)
        if hasattr(self, "extra_btn"):
            self.extra_btn.move(487, y)
        if "sed_in" in self.links:
            if width < (1350 if hasattr(self, "extra_btn") else 1170):
                y += 42
            w = min(324, (span-12)//2)
            for i, slot in enumerate(("sed_in", "sed_out")):
                self.links[slot].place(width-24-w-(w+8)*(1-i), y, w)
        elif hasattr(self, "aside"):
            start = 687 if hasattr(self, "extra_btn") else 488
            self.aside.setVisible(width-start > 265)
            self.aside.setGeometry(start, y, max(0, width-24-start), 34)
        return y+46

    def link(self, panel, slot, x, y, width, title):
        self.links[slot] = Shortcut(self, panel, slot, x, y, width, title)

    def act(self):
        dlg = ActDialog(self)
        dlg.exec_()
        dlg.deleteLater()

    def refresh(self):
        self.app.card(self.key, self.tab)


class Steps(Card):
    def __init__(self, app, task):
        super().__init__(app, task, "steps")
        t = self.task
        self.summary = p = box(self, 24, 138, 1318, 64)
        self.org = label(p, (t["org"] or "—") + " · СНИЛС " + d.format_id(t["snils"], False), 17, 15, 530, 20, 12, INK, 57)
        self.copy_snils = copy_button(p, 525, 10, "snils", lambda: value(t, "snils"))
        self.period_label = label(p, "Период работы: " + period(t), 17, 35, 510, 19, 11, MUTED)
        self.copy_snils.raise_()
        self.process = box(p, 565, 6, 480, 52, "white", 0, False)
        stage = COMPACT[d.stage(t)[0]]
        self.stage_name = label(self.process, f"{stage}  ·  {self.progress}/{self.total}", 0, 7, 475, 20,
                                12, GREEN if t["finished"] else BLUE, 63)
        self.progress_bar = bar(self.process, 0, 35, 480, self.progress / self.total)
        self.docs_tag = tag(p, self.docs, 1112, 20, self.doc_color)
        if t["source"] == d.SED:
            self.link(self, "sed_in", 693, 214, 324, "Задание СЭД")
            self.link(self, "sed_out", 1018, 214, 324, "Итоговая записка")
        else:
            self.aside = label(self, "Отметки можно исправить", 992, 217, 350, 29, 12, MUTED, align=RIGHT)
        self.checks = {}
        self.step_panels = []
        for indices, x, title in [(range(1, 8), 24, "Решение и запрос"),
                                  (d.numbered(t)[7:], 486, "Акт и завершение")]:
            p = box(self, x, 260, 450, 456)
            self.step_panels.append(p)
            label(p, title, 17, 15, 292, 27, 18, INK, 63)
            for row, i in enumerate(indices):
                self.step(p, i, 49 + 56*row)
        self.receipts()
        extra = d.extras(t)
        if extra:
            checked = sum(i in t["marks"] for i in extra)
            self.extra_btn = button(self, f"Доп. этапы  {checked}/{len(extra)}", 487, 214, 188, 34, self.extra,
                   "primary" if d.stage(t)[0] == d.STAGES[10] else "border")
        if t["source"] == d.PPP and d.stage(t)[0] == d.STAGES[9]:
            button(p, "Перейти к ЭВДГ", 273, 12, 163, 30, lambda: app.card(self.key, "final"), "primary")
        self.feedback = label(self, "Отправку акта и загрузку в ЭВДГ можно отмечать в любом порядке после получения обеих подписей."
                              if t["source"] == d.PPP else "Для завершения СЭД после отправки акта отметьте направление итоговой служебной записки.",
                              24, 720, 1300, 33, 11, MUTED)
        if t["legacy_sed"]:
            self.feedback.setText("Задание завершено по прежнему маршруту. При возврате в работу потребуется итоговая записка.")
        elif extra:
            self.feedback.setText("После получения двух подписей откройте «Доп. этапы». Выполните их до финальных отметок.")

        self.emphasize()

    def emphasize(self):
        if self.task["finished"]:
            return
        stage = d.stage(self.task)[0]
        if stage == d.STAGES[5]:
            target = self.insurer
        elif stage == d.STAGES[10]:
            target = self.extra_btn
        else:
            target = next((control for i, control in self.checks.items()
                           if i not in self.task["marks"] and not d.missing(self.task, i)), None)
        if target is None:
            return
        target.setAccessibleDescription("Текущий этап · " + stage)
        if target is self.insurer:
            style(target, target.cfr_style + "QFrame#surface {border:2px solid #285fd4;}")
        elif isinstance(target, QCheckBox):
            style(target, target.cfr_style + """
                QCheckBox {background:#edf3ff;color:#285fd4;border-radius:4px;}
                QCheckBox::indicator:unchecked {border:2px solid #285fd4;width:12px;height:12px;}
            """)
            target.setFont(font(11 if target in
                                (self.checks[d.DEC], self.checks[d.ACT]) else 13, 63))

    def layout_summary(self, span):
        badge = span-self.docs_tag.width()-16
        self.docs_tag.move(badge, 20)
        pw = min(480, max(200, (badge-50)*2//5))
        self.process.setGeometry(badge-pw-16, 6, pw, 52)
        self.stage_name.setFixedWidth(pw)
        self.stage_name.setText(self.stage_name.fontMetrics().elidedText(self.stage_name.toolTip(), Qt.ElideMiddle, pw))
        self.progress_bar[0].setFixedWidth(pw)
        if self.progress_bar[1]:
            self.progress_bar[1].setFixedWidth(round(pw*self.progress/self.total))
        for item in (self.org, self.period_label):
            w = self.process.x()-30 - (29 if item is self.org else 0)
            item.setFixedWidth(w)
            metrics = item.fontMetrics()
            if item is self.org:
                suffix = " · СНИЛС " + d.format_id(self.task["snils"], False)
                space = max(0, w - metrics.horizontalAdvance(suffix) - 2)
                text = metrics.elidedText(self.task["org"] or "—", Qt.ElideRight, space) + suffix
                item.setText(text)
                self.copy_snils.move(19 + min(w, metrics.horizontalAdvance(text)), 12)
            else:
                item.setText(metrics.elidedText(item.toolTip(), Qt.ElideRight, w))

    def arrange(self, width):
        top = self.card_layout(width)
        span = width-48
        left, right = self.step_panels
        if span >= 1298:
            w = (span-418)//2
            left.setGeometry(24, top, w, 456)
            right.setGeometry(36+w, top, w, 456)
            self.insurer.move(width-418, top)
            self.material.move(width-418, top+286)
            end = top+456
        elif span >= 912:
            w = (span-12)//2
            left.setGeometry(24, top, w, 456)
            right.setGeometry(36+w, top, w, 456)
            self.insurer.move(24, top+468)
            self.material.move(36+w, top+468)
            end = top+742
        else:
            left.setGeometry(24, top, span, 456)
            right.setGeometry(24, top+468, span, 456)
            self.insurer.move(24, top+936)
            self.material.move(24, top+1222)
            end = top+1392
        self.feedback.setGeometry(24, end+4, span, 40)
        self.feedback.setWordWrap(True)
        self.setMinimumHeight(end+52)

    def receipts(self):
        t = self.task
        self.insurer = p = box(self, 948, 260, 394, 274)
        label(p, "Документы от страхователя", 17, 14, 363, 29, 18, INK, 63)
        self.states, self.dates, self.expired = {}, {}, {}
        for code, text, y, field in ((d.WAIT, "Ожидание документов", 55, "initial_due"),
                                     (d.RECEIVED, "Документы получены", 126, None),
                                     (d.EXTRA, "Ожидание дополнительных документов", 165, "extra_due")):
            selected = t["receipt"] == code
            self.states[code] = checkbox(p, text, 17, y, 362, selected, lambda k=code: self.change(k))
            if field:
                stamp = t[field]
                label(p, "Срок предоставления", 45, y+28, 146, 26, 12, MUTED)
                self.dates[code] = button(p, d.display(stamp) or "Указать срок", 198, y+26, 128, 30,
                                          lambda k=code: self.deadline(k), "border", px=12)
                self.expired[code] = label(p, "Истёк", 330, y+29, 59, 24, 11, RED, 63)
        self.update_receipt_dates()
        label(p, ("По перечню · " + self.docs) if t["docs"] and not t["receipt"] else
              "Статус можно отметить без прикрепления файлов.",
              17, 233, 363, 28, 12, MUTED)
        self.material = p = box(self, 948, 546, 394, 170)
        label(p, "Материалы проверки", 17, 14, 360, 28, 17, INK, 63)
        label(p, "Решение и запрос в Word и PDF с ЭП", 17, 47, 362, 22, 13, MUTED)
        button(p, "Перейти к документам", 17, 81, 225, 36,
               lambda: self.app.card(self.key, "docs"), "border")
        label(p, "В журнале сохраняются ссылки на оригиналы.", 17, 128, 365, 25, 12, MUTED)

    def update_receipt_dates(self):
        stamp = d.receipt_due(self.task)
        for code, warning in self.expired.items():
            warning.setVisible(bool(stamp and stamp < date.today().isoformat()
                                    and self.task["receipt"] == code))

    def update_deadline(self):
        super().update_deadline()
        self.update_receipt_dates()
        tone = doc_color(self.task)
        if tone != INK and tone != self.doc_color:
            self.doc_color = tone
            style(self.docs_tag, f"color:{tone}; background:{PALE[tone]}; border-radius:4px;")

    def change(self, code):
        self.db.receipt(self.key, "" if self.task["receipt"] == code else code)
        self.restore_view()
        self.app.widget().states[code].setFocus()

    def deadline(self, code):
        value = self.task["initial_due" if code == d.WAIT else "extra_due"]
        dialog = Deadline(self, code, value)
        if dialog.exec_():
            self.restore_view()
            self.app.widget().dates[code].setFocus()
        dialog.deleteLater()

    def restore_view(self):
        pos = self.app.verticalScrollBar().value(), self.app.horizontalScrollBar().value()
        self.refresh()
        self.app.verticalScrollBar().setValue(pos[0])
        self.app.horizontalScrollBar().setValue(pos[1])

    def extra(self):
        dlg = ExtraSteps(self)
        dlg.exec_()
        if dlg.changed:
            if self.task["finished"] and not self.db.get(self.key)["finished"]:
                self.app.registry(False, self.key)
            else:
                self.refresh()
        dlg.deleteLater()

    def toggle(self, step):
        missing = d.missing(self.task, step)
        if missing:
            style(self.feedback, "color:" + RED)
            self.feedback.setText("Сначала подтвердите действия · " + " · ".join(d.name(self.task, i) for i in missing[:1]))
            if not self.feedback.visibleRegion().contains(self.feedback.rect().center()):
                control = self.checks[step]
                QToolTip.showText(control.mapToGlobal(control.rect().bottomLeft()), control.toolTip(), control)
            return
        self.app.toggle(self.key, step, step in self.task["marks"])

    def step(self, p, i, y):
        m = self.task["marks"]
        item = self.checks[i] = checkbox(p, f"{13 if i == d.MEMO else i}. {d.NAMES[i]}", 17, y, 423, i in m, lambda: self.toggle(i))
        needed = d.missing(self.task, i)
        if needed:
            item.setToolTip("Сначала · " + d.name(self.task, needed[0]))
        if i in (3, 10):
            sig = d.DEC if i == 3 else d.ACT
            text = d.NAMES[sig] + (" · " + d.display(m[sig]["stamp"]) if sig in m else " · ещё нет")
            self.checks[sig] = checkbox(p, text, 45, y+25, 391, sig in m, lambda: self.toggle(sig), True)
            needs = d.missing(self.task, sig)
            if needs:
                self.checks[sig].setToolTip("Сначала · " + d.name(self.task, needs[0]))
            return
        hints = {1: "Подготовить решение", 4: "Письмо в формате Word",
                 5: "Подтверждаю приложение Word и подписанного решения",
                 7: "После отправки ожидаем документы", 8: "Документы · " + self.doc_text,
                 11: "Собственная подпись отмечается отдельно",
            12: "После подписей и доп. этапов" if d.extras(self.task) else "После получения обеих подписей",
                 13: "Обязательно для ППП · после обеих подписей",
                 d.MEMO: "После направления акта организации"}
        hint = hints.get(i, "Реквизиты можно указать после отметки")
        if i in m:
            row = m[i]
            hint = d.display(row["stamp"])
            if i in (2, 6, 9):
                if row["number"] or row["day"]:
                    hint = "№ " + (row["number"] or "—") + " · " + (d.display(row["day"]) or "без даты")
                button(p, "Номер и дата", 301, y+24, 134, 25, lambda: self.details(i), px=11)
            elif i == 5:
                hint += " · Приложены Word и подписанное решение"
            elif i == 7:
                hint += " · Запрос направлен"
        label(p, hint, 45, y+26, 252 if i in (2, 6, 9) and i in m else 391, 22, 11, BLUE if i in (13, d.MEMO) else MUTED)

    def details(self, step):
        if Details(self, step).exec_():
            self.refresh()


class Final(Card):
    def __init__(self, app, task):
        super().__init__(app, task, "final")
        t = self.task
        self.done_panel = p = box(self, 24, 142, 418, 560)
        label(p, t["org"] or "—", 25, 23, 370, 32, 22, INK, 63)
        for i, text in enumerate(("Рег. № " + d.format_id(t["reg"]), "Период: " + period(t),
                                  "СНИЛС: " + d.format_id(t["snils"], False))):
            label(p, text, 25, 68+i*19, 334, 21, 13, MUTED)
        for field, y in (("reg", 64), ("snils", 103)):
            copy_button(p, 360, y, field, lambda k=field: value(t, k))
        box(p, 25, 142, 370, 1, BORDER, 0, False)
        label(p, f"Выполнено {self.progress} из {self.total}", 25, 154, 360, 36, 22, INK, 63)
        bar(p, 25, 203, 370, self.progress/self.total, GREEN)
        tag(p, "Документы · " + self.doc_text, 25, 225, self.doc_color)
        for i, text in enumerate(("Решение и запрос — готово", "Акт составлен и зарегистрирован",
                                  "ЭП руководителя получена", "Собственная подпись поставлена",
                                  "Акт направлен организации")):
            checkbox(p, text, 25, 263+i*40, 363, True)
        button(p, "Все этапы", 24, 479, 120, 34, lambda: app.card(self.key, "steps"))
        button(p, "Документы", 153, 479, 120, 34, lambda: app.card(self.key, "docs"))
        self.last_panel = p = box(self, 466, 142, 876, 560)
        tag(p, "Осталось одно действие", 33, 33)
        title = label(p, "Отметить загрузку акта\nв ЭВДГ", 33, 72, 788, 82, 30, INK, 63)
        intro = label(p, "Загрузите подписанный акт в электронное выплатное дело гражданина, затем отметьте выполнение здесь.",
              33, 155, 810, 46, 15, MUTED, wrap=True)
        s = box(p, 33, 210, 812, 92, PALE[GREEN], 6, False)
        heading = label(s, "Обе подписи получены", 16, 13, 726, 25, 15, GREEN, 63)
        names = "Руководитель — " + d.display(t["marks"][d.ACT]["stamp"]) + " · Исполнитель — " + d.display(t["marks"][11]["stamp"])
        signed = label(s, names, 16, 43, 765, 21, 13, GREEN)
        sent = label(s, "Акт уже направлен организации. ЭВДГ ещё не отмечена.", 16, 62, 765, 21, 13, GREEN)
        submit = lambda: app.toggle(self.key, 13, False)
        check = checkbox(p, "13. Подписанный акт загружен в ЭВДГ", 33, 320, 800, False, submit)
        button(p, "Отметить загрузку в ЭВДГ", 33, 366, 286, 40, submit, "primary", GREEN)
        self.mark_date = label(p, "Дата отметки: " + d.display(date.today().isoformat()), 335, 369, 400, 34, 12, MUTED)
        outcome = label(p, "После отметки задание автоматически исчезнет из списка «В работе» и появится в «Завершённых».",
              33, 422, 810, 58, 13, GREEN, wrap=True)
        self.main_lines = (title, intro, s, check, outcome)
        self.confirmation = (heading, signed, sent)
        self.info = label(self, "Это отметка о выполненном действии: загрузку в ЭВДГ вы выполняете во внешней программе.",
              24, 714, 1000, 25, 11, MUTED)

    def arrange(self, width):
        top = 142 + self.heading(width)
        side = width >= 1150
        self.done_panel.move(24, top if side else top+572)
        size = width-482 if side else width-48
        self.last_panel.setGeometry(458 if side else 24, top, size, 560)
        for item in self.main_lines:
            item.setFixedWidth(size-66)
        for item in self.confirmation:
            item.setFixedWidth(size-98)
        self.mark_date.setFixedWidth(size-365)
        end = top + (560 if side else 1132)
        self.info.setGeometry(24, end+9, width-48, 36)
        self.info.setWordWrap(True)
        self.setMinimumHeight(end+54)
