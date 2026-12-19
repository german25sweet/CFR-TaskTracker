from PySide2.QtCore import Qt, QDate, QAbstractTableModel, QModelIndex, QRect, QLocale
from PySide2.QtGui import QFontMetrics
from PySide2.QtWidgets import QTableView, QAbstractItemView, QHeaderView, QPushButton, QStyledItemDelegate, QStyle, QMenu, QMessageBox

import domain as d
from copying import copy_button
from quick_actions import actions
from palette import color, style
from widgets import (Page, box, label, button, tag, bar, entry, put, font,
                     PALE, BG, BLUE, GREEN, MUTED, RED, AMBER, INK, LEFT, RIGHT)

RU = QLocale(QLocale.Russian)
COMPACT = dict(zip(d.STAGES, ("Подготовка решения", "Решение на подписи",
    "Подготовка запроса", "Запрос в СЭД", "Отправка запроса", "Ждём документы",
    "Подготовка акта", "Акт на подписи", "Отправка акта", "Осталась ЭВДГ", "Доп. этапы", "Служебная записка", "Завершено")))
ACTIVE = [(12, "Гражданин"), (202, "Организация"), (360, "Текущий этап"),
          (510, "Документы"), (642, "Срок"), (762, "Готово")]
FINISHED = [(12, "Гражданин"), (272, "Организация"), (552, "Источник"),
            (682, "Период проверки"), (902, "Завершено"), (1082, "Результат")]


def plural(n, forms=("задание", "задания", "заданий")):
    i = 2 if 11 <= n % 100 <= 14 else 0 if n % 10 == 1 else 1 if n % 10 in (2, 3, 4) else 2
    return f"{n} {forms[i]}"


def due(t):
    days = d.days(t)
    count = plural(abs(days), ("день", "дня", "дней"))
    if days < 0:
        return f"Просрочка {abs(days)} дн." if days < -99 else "Просрочено " + count
    return "Сегодня" if days == 0 else "Завтра" if days == 1 else "Через " + count


def date_with_day(iso, short=False):
    day = QDate.fromString(iso[:10], Qt.ISODate).dayOfWeek()
    name = RU.dayName(day, QLocale.ShortFormat if short else QLocale.LongFormat).capitalize()
    return d.display(iso) + " · " + name


def period(t):
    return d.display(t["start"]) + " — " + d.display(t["end"])


def doc_color(t):
    if t.get("receipt") in (d.WAIT, d.EXTRA):
        return RED if d.receipt_hint(t).startswith("Просрочено") else AMBER
    return {d.DOC_STATES[2]: AMBER, d.DOC_STATES[3]: GREEN}.get(d.documents(t)[0], INK)


class Tasks(QAbstractTableModel):
    def __init__(self, owner, columns):
        super().__init__(owner)
        self.items = []
        self.columns = columns

    def replace(self, rows):
        self.beginResetModel()
        self.items = rows
        self.endResetModel()

    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.items)

    def columnCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.columns)

    def headerData(self, section, orientation, role):
        if role == Qt.DisplayRole and orientation == Qt.Horizontal:
            return self.columns[section][1]
        if role == Qt.ToolTipRole:
            return "Потяните за заголовок, чтобы переместить столбец, или за границу, чтобы изменить ширину."

    def data(self, index, role):
        if index.isValid() and role in (Qt.DisplayRole, Qt.ToolTipRole, Qt.AccessibleTextRole):
            t = self.items[index.row()]
            lines = cell(t, index.column())
            if not t["finished"] and index.column() == 4:
                lines[0] = (date_with_day(t["due"]), INK)
            return " · ".join(text for text, _ in lines if text)


def cell(t, col):
    progress = f"{d.progress(t)} / {d.total(t)}"
    if t["finished"]:
        result = " · ЭВДГ отмечена" if t["source"] == d.PPP else (
            " · прежний маршрут" if t["legacy_sed"] else " · записка направлена")
        values = [t["name"], t["org"] or "—", t["source"], period(t),
                  d.display(t["finished"]) + " · " + t["finished"][11:16], progress + result]
        return [(values[col], GREEN if col == 5 else INK)]
    if col == 0:
        first, _, rest = t["name"].partition(" ")
        return [(first, INK), ((rest + " · " if rest else "") + t["source"], MUTED)]
    if col == 1:
        return [(t["org"] or "—", INK), ("Рег. № " + d.format_id(t["reg"]), MUTED)]
    if col == 2:
        stage, hint = d.stage(t)
        return [(COMPACT[stage], BLUE), (hint, MUTED)]
    if col == 3:
        tone = doc_color(t)
        hint = d.receipt_hint(t)
        if hint.startswith("Просрочено"):
            hint = "Истёк " + d.display(d.receipt_due(t))
        return [(d.documents(t)[0], tone), (hint, RED if tone == RED else MUTED)]
    if col == 4:
        days = d.days(t)
        return [(date_with_day(t["due"], True), RED if days < 0 else INK),
                (f"Просрочка {abs(days)} дн." if days < 0 else due(t),
                 RED if days < 0 else AMBER if days <= 1 else MUTED)]
    return [(progress, INK), ("действий", MUTED)]


class Row(QStyledItemDelegate):
    def paint(self, painter, opt, index):
        lines = cell(index.model().items[index.row()], index.column())
        selected = opt.state & QStyle.State_Selected
        painter.save()
        painter.setClipRect(opt.rect)
        if selected or opt.state & QStyle.State_MouseOver:
            shade = PALE[GREEN if len(lines) == 1 else BLUE] if selected else BG
            painter.fillRect(opt.rect, color(shade))
        col = index.column()
        for i, (text, tone) in enumerate(lines):
            f = font(11 if i else 13 if col == 0 else 12, 50 if i else 63 if col in (0, 2) else 57)
            painter.setFont(f)
            painter.setPen(color(tone))
            rect = opt.rect.adjusted(10, 0, -6, 0)
            if col == 4 and len(lines) == 2 and not i:
                task = index.model().items[index.row()]
                if QFontMetrics(f).horizontalAdvance(date_with_day(task["due"])) <= rect.width():
                    text = date_with_day(task["due"])
                elif QFontMetrics(f).horizontalAdvance(text) > rect.width():
                    text = d.display(task["due"])
            if len(lines) == 2:
                rect.setTop(opt.rect.center().y() + (-19 if not i else 1))
                rect.setHeight(20)
            painter.drawText(rect, LEFT, QFontMetrics(f).elidedText(text, Qt.ElideRight, rect.width()))
        painter.restore()


class ColumnHeader(QHeaderView):
    """Persist only the final position, never write a file for every mouse pixel."""
    dragging = False
    changed = False

    def mousePressEvent(self, event):
        self.dragging = True
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event):
        super().mouseReleaseEvent(event)
        self.dragging = False
        if self.changed:
            self.changed = False
            self.commit()


class TaskTable(QTableView):
    def __init__(self, parent, app):
        super().__init__(parent)
        self.app = app
        self.middle_key = None

    def contextMenuEvent(self, event):
        index = self.indexAt(event.pos())
        if not index.isValid():
            return
        self.setCurrentIndex(index)
        menu = actions(self.app, self.model().items[index.row()]["id"])
        menu.exec_(event.globalPos())
        menu.deleteLater()

    def mousePressEvent(self, event):
        if event.button() == Qt.MiddleButton:
            index = self.indexAt(event.pos())
            self.middle_key = self.model().items[index.row()]["id"] if index.isValid() else None
            return
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MiddleButton:
            index = self.indexAt(event.pos())
            key, self.middle_key = self.middle_key, None
            if key and index.isValid() and self.model().items[index.row()]["id"] == key:
                if self.app.browser:
                    self.app.browser.open_case(key, background=True)
                else:
                    self.app.card(key)
            return
        super().mouseReleaseEvent(event)


class Registry(Page):
    def __init__(self, app, completed, select=None, undo=None):
        super().__init__(app, completed)
        self.finished = completed
        self.undo = undo
        self.size_per_page = 5 if completed else 7
        self.rows = [t for t in self.db.records() if bool(t["finished"]) == completed]
        self.page = 0
        self.filters = {}
        self.pages = self.preview = None
        self.reverse = False
        if completed:
            self.notice()
        y = 168 if completed else 88
        label(self, "Завершённые" if completed else "В работе", 24, y, 195 if completed else 127, 38, 26, INK, 63)
        count = tag(self, plural(len(self.rows)), 225 if completed else 152, y+7, GREEN if completed else BLUE)
        late = 0 if completed else sum(d.days(t) < 0 for t in self.rows)
        if late:
            tag(self, f"{late} просрочено", count.x() + count.width() + 12, 95, RED)
        self.date_label = label(self, "Данные и история остаются доступны" if completed else RU.toString(
            QDate.currentDate(), "d MMMM yyyy") + " · " + RU.dayName(QDate.currentDate().dayOfWeek()).capitalize(),
            952, y, 390, 38, 12, MUTED, align=RIGHT)
        sy = 222 if completed else 138
        self.search = entry(self, "Поиск", 24, sy, 550 if completed else 462,
                            placeholder="Поиск по ФИО, СНИЛС, организации")
        self.search.setClearButtonEnabled(True)
        self.add_filter("source", 586 if completed else 494, sy+1, 152 if completed else 144, "Источник: все", [d.PPP, d.SED])
        if completed:
            months = sorted({t["finished"][:7] for t in self.rows}, reverse=True)
            self.add_filter("month", 750, 223, 158, "Все месяцы", months)
            self.return_button = button(self, "К активным заданиям", 1132, 664, 210, 34, lambda: app.registry(False), color=GREEN)
            self.footer = label(self, "Завершённые задания доступны для просмотра документов, заметок и истории действий.",
                  24, 668, 870, 26, 12, MUTED)
        else:
            self.add_filter("stage", 646, 139, 142, "Любой этап", d.STAGES[:-1])
            self.add_filter("docs", 796, 139, 165, "Документы: все", d.DOC_STATES)
            self.quick = button(self, "Открыть карточку", 0, 0, 184, 36,
                                lambda: self.open(self.view.currentIndex().row()), "border")
            self.sort = button(self, "По сроку", 969, 139, 112, 36, self.sort_due, "border")
            self.footer = label(self, "Изменения сохраняются автоматически", 24, 720, 440, 22, 11, MUTED)
            self.tail = label(self, "После последнего этапа задание перейдёт в «Завершённые»", 840, 720, 502, 22, 11, GREEN, align=RIGHT)
        self.clear_filters = button(self, "Сбросить фильтры", 1160, sy+1, 182, 36,
                                    self.confirm_reset, color=MUTED, px=12)
        self.table_key = "completed" if completed else "active"
        self.panel = panel = box(self, 24, 188, 862, 520)
        self.columns = FINISHED if completed else ACTIVE
        self.view = TaskTable(panel, app)
        self.view.setToolTip("Правая кнопка — быстрые действия. Средняя — новая вкладка.")
        self.view.setShowGrid(False)
        self.view.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.view.setSelectionMode(QAbstractItemView.SingleSelection)
        self.view.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.view.setHorizontalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.view.setMouseTracking(True)
        self.view.verticalHeader().hide()
        self.model = Tasks(self.view, self.columns)
        self.view.setModel(self.model)
        self.view.setItemDelegate(Row(self.view))
        self.header = ColumnHeader(Qt.Horizontal, self.view)
        self.view.setHorizontalHeader(self.header)
        self.header.commit = self.save_layout
        self.header.setFont(font(11, 63))
        self.header.setFixedHeight(36)
        self.header.setDefaultAlignment(LEFT)
        self.header.setMinimumSectionSize(72)
        self.header.setMaximumSectionSize(4096)
        self.header.setSectionsMovable(True)
        self.header.setHighlightSections(False)
        style(self.view, """
            QTableView {background:white;border:none;outline:0;}
            QTableView:focus {border-bottom:1px solid #285fd4;}
            QHeaderView {background:#f4f7fa;}
            QHeaderView::section {background:#f4f7fa;color:#647282;border:0;
                padding-left:10px;border-right:1px solid #dfe5eb;}
            QHeaderView::section:hover {background:#edf3ff;color:#285fd4;}
        """)
        self.arranging = False
        self.header.sectionMoved.connect(self.save_layout)
        self.header.sectionResized.connect(self.save_layout)
        self.view.selectionModel().currentRowChanged.connect(self.selected)
        self.view.activated.connect(lambda idx: self.open(idx.row()))
        if completed:
            self.view.clicked.connect(lambda idx: self.open(idx.row()))
        self.empty = label(panel, "Заданий не найдено", 30, 60, 480, 40, 14, MUTED)
        self.search.textChanged.connect(lambda: self.refresh())
        self.refresh(select=select)
        self.arrange(self.width())

    def save_layout(self, *_):
        if self.arranging:
            return
        if self.header.dragging:
            self.header.changed = True
            return
        prefs = self.db.view
        prefs.tables[self.table_key] = dict(
            widths=[self.header.sectionSize(i) for i in range(len(self.columns))],
            order=[self.header.logicalIndex(i) for i in range(len(self.columns))])
        try:
            prefs.save()
        except OSError:
            self.footer.setText("Не удалось сохранить ширину и порядок столбцов")
        self.paginate()

    def restore_layout(self):
        self.arranging = True
        try:
            compact = self.db.view.compact
            self.view.verticalHeader().setDefaultSectionSize(46 if compact else 64)
            saved = self.db.view.tables.get(self.table_key)
            total = self.panel.width() - 3
            if saved:
                order, widths = saved["order"], saved["widths"]
            else:
                order = range(len(self.columns))
                base = 1316 if self.finished else 860
                edges = [0] + [round((x-10)*total/base) for x, _ in self.columns[1:]] + [total]
                widths = [b-a for a, b in zip(edges, edges[1:])]
            for pos, index in enumerate(order):
                self.header.moveSection(self.header.visualIndex(index), pos)
                self.header.resizeSection(index, widths[index])
        finally:
            self.arranging = False
        self.paginate()

    def paginate(self):
        height = self.view.height() - self.header.height()
        if self.header.length() > self.view.width() - 1:
            height -= self.view.horizontalScrollBar().sizeHint().height()
        limit = max(1, (height-1)//self.view.verticalHeader().defaultSectionSize())
        if self.size_per_page != limit:
            index = self.view.currentIndex()
            key = self.model.items[index.row()]["id"] if index.isValid() else None
            first = self.page*self.size_per_page
            self.size_per_page = limit
            self.refresh(first//limit, key)

    def arrange(self, width):
        span = width-48
        wide = width >= 1256
        split = not self.finished and width < 1070
        self.date_label.setGeometry(width-414, 168 if self.finished else 88, 390, 38)
        sy = 222 if self.finished else 138
        if not self.finished:
            self.quick.setVisible(not wide)
            self.quick.move(width-208, 88)
            self.date_label.setVisible(wide)
        if self.finished:
            self.banner.resize(span, 64)
            self.banner_action.move(span-216, 15)
            for item in self.banner_labels:
                item.setFixedWidth(span-245)
        buttons = [row[0] for row in self.filters.values()]
        if not self.finished:
            buttons.append(self.sort)
        if split:
            self.search.setGeometry(24, sy, span-180, 38)
            x = 24
        else:
            available = span - sum(b.width()+8 for b in buttons) - 154
            self.search.setGeometry(24, sy, min(available, 550 if self.finished else 462), 38)
            x = self.search.geometry().right()+9
        for b in buttons:
            b.move(x, sy+1+(46 if split else 0))
            x += b.width()+8
        self.clear_filters.setGeometry(width-174, sy+1, 150, 36)
        top = 276 if self.finished else 188 + (46 if split else 0)
        side = wide and not self.finished
        height = max(404 if self.finished else 520, self.height()-top-60) if side or self.finished else 520
        tw = span-456 if side else span
        self.panel.setGeometry(24, top, tw, height)
        self.view.setGeometry(1, 1, tw-2, height-34)
        if self.finished:
            self.return_button.move(width-234, top+height+6)
        base = top+height
        if not side and not self.finished:
            base += 532
        self.footer.setGeometry(24, base+6, span-222 if self.finished else span, 34)
        self.footer.setWordWrap(True)
        if not self.finished:
            self.tail.setVisible(width > 940)
            self.tail.move(width-526, base+12)
        self.setMinimumHeight((740 if self.finished else 754) if side or self.finished else base+48)
        self.restore_layout()
        self.place_selection()

    def place_selection(self):
        if self.pages:
            self.pages.setGeometry(26, self.panel.geometry().bottom()-33, self.panel.width()-4, 33)
            buttons = self.pages.findChildren(QPushButton)
            for j, b in enumerate(buttons):
                b.move(self.pages.width()-34*(len(buttons)-j)-4, 3)
        if self.preview:
            if self.width() >= 1256:
                self.preview.move(self.width()-464, self.panel.y())
            else:
                self.preview.move(24, self.panel.geometry().bottom()+13)

    def notice(self):
        self.banner = p = box(self, 24, 88, 1318, 64, PALE[GREEN], 8, False)
        if self.undo:
            key, step = self.undo
            task = self.db.get(key)
            title = f"Задание № {key:04} завершено автоматически"
            subtitle = f"{task['name']} · выполнены все {d.total(task)} действий"
            if task["source"] == d.PPP:
                subtitle += ", включая ЭВДГ"
            name, callback = "Отменить отметку", lambda: self.app.toggle(key, step, True)
        else:
            title = "Здесь хранятся выполненные задания"
            subtitle = "Откройте дело, чтобы посмотреть документы, заметки и историю отметок."
            name, callback = "К активным заданиям", lambda: self.app.registry(False)
        self.banner_labels = [label(p, title, 16, 11, 1040, 24, 15, GREEN, 63),
                              label(p, subtitle, 16, 35, 1040, 20, 12, GREEN)]
        self.banner_action = button(p, name, 1102, 15, 200, 34, callback, color=GREEN)

    def add_filter(self, key, x, y, w, title, choices):
        b = button(self, title, x, y, w, 36, lambda: menu.popup(b.mapToGlobal(b.rect().bottomLeft())), "border")
        menu = QMenu(b)
        for value in [""] + list(choices):
            name = value or title
            if value and key == "month":
                name = RU.standaloneMonthName(int(value[-2:])).capitalize() + " " + value[:4]
            menu.addAction(name).triggered.connect(lambda checked=False, v=value, n=name: self.filter(key, v, n))
        self.filters[key] = [b, title, ""]

    def filter(self, key, value, name):
        b, title, _ = self.filters[key]
        short = COMPACT.get(name, name)
        b.setFont(font(11 if QFontMetrics(font(13, 63)).horizontalAdvance(short) > b.width()-8 else 13, 63))
        b.setText(short)
        b.setToolTip(name)
        self.filters[key][2] = value
        self.refresh()

    def confirm_reset(self):
        if QMessageBox.question(self, "Сбросить фильтры?",
                                "Очистить поиск и вернуть исходную сортировку и фильтры? Задания останутся без изменений.",
                                QMessageBox.Yes | QMessageBox.No, QMessageBox.No) == QMessageBox.Yes:
            self.reset()

    def reset(self):
        for b, title, _ in self.filters.values():
            b.setFont(font(13, 63))
            b.setText(title)
            b.setToolTip("")
        for entry in self.filters.values():
            entry[2] = ""
        self.reverse = False
        if not self.finished:
            self.sort.setText("По сроку")
        self.search.clear()
        self.refresh()

    def sort_due(self):
        self.reverse = not self.reverse
        self.sort.setText("Сначала позже" if self.reverse else "По сроку")
        self.refresh()

    def refresh(self, page=0, select=None):
        f = {k: v[2] for k, v in self.filters.items()}
        self.clear_filters.setVisible(bool(self.search.text() or any(f.values()) or self.reverse))
        rows = [t for t in self.rows if d.matches(t, self.search.text())
                and (not f["source"] or f["source"] == t["source"])
                and (not f.get("month") or t["finished"].startswith(f["month"]))
                and (not f.get("stage") or d.stage(t)[0] == f["stage"])
                and (not f.get("docs") or d.documents(t)[0] == f["docs"])]
        rows.sort(key=lambda t: (t["finished"] or t["due"], t["id"]), reverse=self.finished or self.reverse)
        n = self.size_per_page
        index = next((i for i, t in enumerate(rows) if t["id"] == select), None)
        if index is not None:
            page = index // n
        page = max(0, min(page, (len(rows)-1)//n))
        self.page = page
        self.model.replace(rows[page*n:page*n+n])
        self.empty.setVisible(not rows)
        if rows and (not self.finished or select):
            self.view.setCurrentIndex(self.model.index((index or 0) % n, 0))
        else:
            self.selected(QModelIndex())
        if self.pages:
            self.pages.hide()
            self.pages.deleteLater()
        count = (len(rows)+n-1)//n
        self.pages = p = box(self, 26, 708 if self.finished else 673, 1314 if self.finished else 858, 33,
                             BG if self.finished else "white", 5, False)
        label(p, f"Показано {len(self.model.items)} из {len(rows)}", 11, 1, 340, 32, 11, MUTED)
        if count > 1:
            lo = max(0, min(page-2, count-5))
            nums = sorted({0, count-1, *range(lo, min(lo+5, count))})
            for i, num in enumerate(nums):
                button(p, str(num+1), p.width() - 34*(len(nums)-i)-4, 3, 33, 27,
                       lambda j=num: self.refresh(j), "primary" if page == num else "link", px=11)
        p.show()
        self.place_selection()
        if self.finished and count <= 1 and not self.search.text() and not any(f.values()):
            p.hide()

    def open(self, index):
        if index >= 0:
            self.app.card(self.model.items[index]["id"])

    def selected(self, idx, old=None):
        if self.finished:
            return
        self.quick.setEnabled(idx.isValid())
        if self.preview:
            self.preview.hide()
            self.preview.deleteLater()
        self.preview = p = box(self, 902, 188, 440, 520)
        self.place_selection()
        if not idx.isValid():
            label(p, "Выберите задание в реестре", 17, 18, 405, 28, 16, MUTED)
            p.show()
            return
        t = self.model.items[idx.row()]
        key, count = t["id"], d.progress(t)
        docs = d.documents(t)[0]
        name, hint = d.stage(t)
        notes = t["comments"] + bool(t["note"])
        label(p, t["name"], 17, 15, 372, 30, 20, INK, 63)
        copy_button(p, 395, 17, "name", lambda: t["name"])
        label(p, t["org"] or "—", 17, 51, 306, 24, 13, INK, 57)
        tag(p, t["source"], 336, 51)
        label(p, f"№ {key:04}", 377, 51, 48, 24, 11, MUTED, align=RIGHT)
        label(p, "Период: " + period(t), 17, 82, 407, 21, 12, MUTED)
        label(p, "Телефон организации: " + (t["phone"] or "—"), 17, 108, 371, 20, 12, INK, 57)
        if t["phone"]:
            copy_button(p, 395, 105, "phone", lambda: t["phone"])
        go = lambda tab: self.app.card(key, tab)
        button(p, "Этапы", 17, 136, 90, 30, lambda: go("steps"), "primary")
        button(p, "Документы", 111, 136, 162, 30, lambda: go("docs"))
        button(p, f"Заметки  {notes}", 275, 136, 122, 30, lambda: go("notes"))
        block = box(p, 17, 175, 408, 88, PALE[BLUE], 6, False)
        label(block, "ТЕКУЩИЙ ЭТАП", 12, 11, 185, 17, 10, BLUE, 63)
        label(block, due(t), 202, 7, 193, 24, 12, RED if d.days(t) < 0 else AMBER if d.days(t) <= 1 else BLUE, 63, RIGHT)
        label(block, name + (" от организации" if name == d.STAGES[5] else ""), 12, 29, 384, 24, 14, INK, 63)
        label(block, hint + " · " + docs, 12, 54, 380, 20, 11, MUTED)
        label(p, f"Выполнено {count} из {d.total(t)} действий", 17, 271, 275, 26, 12, INK, 57)
        button(p, "Все этапы", 320, 269, 98, 30, lambda: go("steps"))
        bar(p, 17, 305, 408, count / d.total(t))
        block = box(p, 17, 319, 408, 42, BG, 6, False)
        badge = tag(block, docs, 8, 9, AMBER if doc_color(t) == INK else doc_color(t))
        summary = d.receipt_hint(t) if t["receipt"] or t["docs"] else "Укажите статус на вкладке «Этапы»"
        label(block, summary, 20 + badge.width(), 8, 279, 26, 12, INK, 57)
        recent = ("Последний комментарий · " + d.display(t["last_stamp"]) + t["last_stamp"][10:16]
                  if t["last_stamp"] else "Заметка по делу")
        label(p, recent, 17, 368, 395, 19, 10, MUTED)
        label(p, t["last_comment"] or t["note"] or "Нет записей", 17, 386, 405, 22, 12)
        button(p, "Открыть карточку задания", 17, 433, 408, 34, lambda: go(None), "border")
        button(p, "Изменить задание", 137, 475, 166, 29, lambda: self.app.form(key), px=12)
        p.show()
