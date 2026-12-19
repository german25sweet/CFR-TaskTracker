import sqlite3
from datetime import datetime

from PySide2.QtCore import Qt, QTimer, QSize
from PySide2.QtGui import QKeySequence, QPainter, QIcon, QPixmap, QColor
from PySide2.QtWidgets import (QTabWidget, QTabBar, QShortcut, QWidget, QApplication,
                               QMessageBox, QMenu)

from widgets import button, font, appearance, BLUE, RED
import domain as d
from reminders import Day
from preferences import Settings
from fonts import ASSETS
from registry import Registry
from card import Card
from form import Form
import palette


class BrowserBar(QTabBar):
    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MiddleButton:
            i = self.tabAt(event.pos())
            if i >= 0:
                self.tabCloseRequested.emit(i)
            return
        super().mouseReleaseEvent(event)


class TabTools(QWidget):
    def sizeHint(self):
        return self.size()


class Workspace(QTabWidget):
    def __init__(self, window_class, db, demo, folder):
        super().__init__()
        self.db, self.demo, self.folder = db, demo, folder
        self.window_class = window_class
        palette.apply(db.preferences()[0])
        self.setTabBar(BrowserBar(self))
        self.setMovable(True)
        self.setTabsClosable(True)
        self.setDocumentMode(True)
        self.tabBar().setExpanding(False)
        self.setElideMode(Qt.ElideRight)
        self.setUsesScrollButtons(True)
        self.tabBar().setFont(font(13, 57))
        self.setObjectName("browser")
        palette.style(self, """
            QTabWidget#browser {background:#f4f7fa;}
            QTabWidget#browser::pane {border:0;}
            QTabBar::tab {height:39px;min-width:106px;max-width:210px;
                background:#f4f7fa;color:#647282;border-top:3px solid transparent;
                padding:0 12px;border-right:1px solid #dfe5eb;}
            QTabBar::tab:hover {background:#edf3ff;color:#285fd4;}
            QTabBar::tab:selected {background:white;color:#182736;border-top:3px solid #285fd4;}
            QTabBar QToolButton {background:white;color:#182736;border:1px solid #dfe5eb;}
            QTabBar QToolButton:hover {background:#edf3ff;}
            QTabBar QToolButton:disabled {color:#647282;}
            QTabBar::close-button {image:url("CLOSE_ICON");border-radius:8px;width:16px;height:16px;}
            QTabBar::close-button:hover {background:#c7dafa;}
        """.replace("CLOSE_ICON", (ASSETS / "close.svg").as_posix()))
        self.closed = []
        self.setIconSize(QSize(23, 18))
        self.tabBar().setContextMenuPolicy(Qt.CustomContextMenu)
        self.tabBar().customContextMenuRequested.connect(self.tab_menu)
        tools = TabTools(self)
        tools.setFixedSize(336, 42)
        self.plus = button(tools, "+", 4, 3, 42, 36, self.new_tab, px=24)
        self.plus.setToolTip("Новая вкладка · Ctrl+T")
        self.plus.setAccessibleName("Новая вкладка")
        self.agenda = button(tools, "Мой день", 50, 4, 138, 34, self.day, "border")
        self.options = button(tools, "Настройки", 198, 4, 128, 34, self.settings, "border")
        self.options.setToolTip("Настройки · Ctrl+,")
        self.setCornerWidget(tools)
        self.tabCloseRequested.connect(self.close_tab)
        self.currentChanged.connect(self.activate)
        self.tabBarDoubleClicked.connect(lambda i: self.new_tab() if i == -1 else None)
        for key, action in [("Ctrl+T", self.new_tab), ("Ctrl+W", self.close_current),
                            ("Ctrl+Shift+T", self.reopen), ("Ctrl+D", self.day),
                            ("Ctrl+,", self.settings), ("F11", self.compact)]:
            QShortcut(QKeySequence(key), self).activated.connect(action)
        self.badge = None
        self.restore_session()
        self.tick()
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.tick)
        self.timer.start(15000)
        self.setWindowTitle(self.currentWidget().windowTitle())
        screen = QApplication.primaryScreen().availableGeometry()
        self.resize_mode = db.view.scale
        self.resize(min(1366, screen.width()-20), min(810, screen.height()-56))

    def compact(self):
        show = self.tabBar().isHidden()
        self.tabBar().setVisible(show)
        self.cornerWidget().setVisible(show)
        self.updateGeometry()

    def new_tab(self, background=False, setup=None, pinned=False):
        if self.tabBar().isHidden():
            self.compact()
        win = self.window_class(self.db, self.demo, self.folder, setup=setup)
        win.pinned = pinned
        win.browser = self
        win.seen = self.db.revision()
        i = self.addTab(win, "")
        if not background:
            self.setCurrentIndex(i)
        self.rename(win)
        return win

    def open_case(self, key, tab=None, background=False):
        if not self.find_case(None, key):
            self.new_tab(background, lambda win: win.card(key, tab))

    def day(self):
        for i in range(self.count()):
            if isinstance(self.widget(i).widget(), Day):
                self.setCurrentIndex(i)
                self.widget(i).widget().overview()
                return
        self.new_tab(setup=lambda win: win.navigate(lambda: Day(win)))

    def settings(self):
        dlg = Settings(self)
        dlg.exec_()
        dlg.deleteLater()
        for i in range(self.count()):
            self.rename(self.widget(i))

    @staticmethod
    def icon(pinned, late):
        if not pinned and not late:
            return QIcon()
        pix = QPixmap(46, 36)
        pix.setDevicePixelRatio(2)
        pix.fill(Qt.transparent)
        painter = QPainter(pix)
        painter.setRenderHint(QPainter.Antialiasing)
        if pinned:
            painter.translate(7, 9)
            painter.rotate(30)
            painter.setPen(Qt.NoPen)
            painter.setBrush(QColor(palette.color(BLUE)))
            painter.drawRoundedRect(-4, -7, 8, 2, 1, 1)
            painter.drawRect(-2, -6, 4, 6)
            painter.drawRoundedRect(-5, -1, 10, 3, 1, 1)
            painter.drawRect(-1, 2, 2, 5)
            painter.resetTransform()
        if late:
            painter.setPen(Qt.NoPen)
            painter.setBrush(QColor(palette.color(RED)))
            painter.drawEllipse(15 if pinned else 8, 5, 8, 8)
        painter.end()
        return QIcon(pix)

    def rename(self, win):
        i = self.indexOf(win)
        if i < 0:
            return
        page = win.widget()
        task = getattr(page, "task", None)
        if isinstance(page, Registry):
            text = "Завершённые" if page.finished else "В работе"
        elif isinstance(page, Day):
            text = "Мой день"
        elif task:
            text = "№ %04d · %s" % (task["id"], task["name"])
        else:
            text = "Новое задание"
        self.setTabText(i, text.replace("&", "&&"))
        late = False
        if task:
            record = self.db.db.execute("SELECT due,finished FROM tasks WHERE id=?", (task["id"],)).fetchone()
            late = bool(record and not record["finished"] and record["due"] < datetime.now().date().isoformat())
            if late:
                text += " · Просрочено · срок " + d.display(record["due"])
        self.setTabIcon(i, self.icon(win.pinned, late))
        for side in (QTabBar.RightSide, QTabBar.LeftSide):
            close = self.tabBar().tabButton(i, side)
            if close:
                close.setVisible(not win.pinned)
        self.setTabToolTip(i, text + (" · Закреплено" if win.pinned else " · Ctrl+W"))
        self.update_badge()

    def update_badge(self):
        now = datetime.now()
        tick = (self.db.revision(), now.isoformat(" ", "minutes"))
        if getattr(self, "checked", None) == tick:
            return
        today, due = self.db.reminder_counts(now)
        self.checked = tick
        if self.badge != (today, due):
            self.badge = today, due
            self.agenda.setText("Мой день" + (f"  {today}" if today else ""))
            appearance(self.agenda, "primary" if due else "border", RED if due else BLUE)
            self.agenda.setToolTip(f"На сегодня и ранее — {today}. Пора выполнить — {due}. Ctrl+D")

    def tick(self):
        self.update_badge()
        current = (self.db.revision(), datetime.now().date())
        if getattr(self, "last_tick", None) != current:
            self.last_tick = current
            for i in range(self.count()):
                win = self.widget(i)
                if getattr(win.widget(), "task", None):
                    self.rename(win)
        if self.currentWidget():
            page = self.currentWidget().widget()
            if isinstance(page, Day) and (page.moment != datetime.now().isoformat(" ", "minutes")
                                          or self.currentWidget().seen != current[0]):
                if not QApplication.activePopupWidget() and not QApplication.activeModalWidget():
                    page.update_time()

    def confirm_switch(self, key):
        msg = QMessageBox(QMessageBox.Information, "Дело уже открыто",
                          f"Дело № {key:04d} уже открыто в другой вкладке.", parent=self)
        switch = msg.addButton("Перейти к вкладке", QMessageBox.AcceptRole)
        stay = msg.addButton("Остаться", QMessageBox.RejectRole)
        msg.setDefaultButton(stay)
        msg.setEscapeButton(stay)
        msg.exec_()
        result = msg.clickedButton() is switch
        msg.deleteLater()
        return result

    def find_case(self, current, key):
        for i in range(self.count()):
            win = self.widget(i)
            if win is not current and getattr(win.widget(), "task", {}).get("id") == key:
                if self.confirm_switch(key):
                    self.setCurrentWidget(win)
                return True
        return False

    def activate(self, i):
        if i < 0:
            return
        win = self.widget(i)
        page = win.widget()
        if isinstance(page, Registry):
            page.restore_layout()
        if isinstance(page, Day):
            page.refresh()
        elif win.seen != self.db.revision():
            # Other tabs may have finished tasks. Keep the current filters and selection.
            if isinstance(page, Registry):
                win.refresh_registry(page)
            elif isinstance(page, Card) and (hasattr(page, "input") or win.db.get(page.key) != page.task):
                # Another tab may have undone completion. Replace the stale page
                # without asking to discard a comment that stays in this tab.
                if hasattr(page, "input"):
                    win.refresh_notes()
                else:
                    win.card(page.key, page.tab)
                win.completed = bool(win.widget().task["finished"])
            elif isinstance(page, Form) and page.task:
                page.task.update(win.db.get(page.task["id"]))
                win.completed = bool(page.task["finished"])
                page.counts()
            else:
                page.counts()
            win.seen = self.db.revision()
        self.update_badge()
        for shortcut in getattr(win.widget(), "links", {}).values():
            shortcut.update()
        if hasattr(win.widget(), "check_paths"):
            win.widget().check_paths()

    def pin(self, win):
        win.pinned = not win.pinned
        left = sum(self.widget(i).pinned for i in range(self.count())) - int(win.pinned)
        self.tabBar().moveTab(self.indexOf(win), left)
        self.rename(win)

    def tab_menu(self, pos):
        bar = self.tabBar()
        win = self.widget(bar.tabAt(pos))
        menu = QMenu(self)
        if win:
            menu.addAction("Открепить вкладку" if win.pinned else "Закрепить вкладку",
                           lambda: self.pin(win))
            menu.addSeparator()
            menu.addAction("Закрыть вкладку", lambda: self.close_tab(self.indexOf(win))).setEnabled(not win.pinned)
            menu.addAction("Закрыть остальные", lambda: self.close_others(win)).setEnabled(bool(self.others(win)))
        menu.addAction("Открыть закрытую вкладку\tCtrl+Shift+T", self.reopen).setEnabled(bool(self.closed))
        menu.exec_(bar.mapToGlobal(pos))
        menu.deleteLater()

    def snapshot(self, win, history=False):
        page = win.widget()
        key = getattr(page, "task", {}).get("id")
        extra = {}
        if isinstance(page, Registry):
            kind = "complete" if page.finished else "active"
            if history:
                index = page.view.currentIndex()
                extra["registry"] = (page.search.text(), page.reverse, page.page,
                                     page.model.items[index.row()]["id"] if index.isValid() else None,
                                     [(k, v, b.toolTip()) for k, (b, _, v) in page.filters.items() if v])
        elif isinstance(page, Day):
            kind = "day"
            if history:
                extra["mode"] = page.mode
        elif isinstance(page, Form):
            kind = "edit" if key else "new"
        else:
            kind = page.tab
        return dict(position=self.indexOf(win), kind=kind, task=key, pinned=win.pinned,
                    active=win is self.currentWidget(), **extra)

    @staticmethod
    def load_page(win, state):
        kind, key = state["kind"], state["task"]
        if kind == "day":
            win.navigate(lambda: Day(win))
            if "mode" in state:
                win.widget().show_group(state["mode"])
        elif kind in ("edit", "new"):
            win.form(key)
            win.completed = bool(win.widget().task.get("finished"))
        elif key:
            win.card(key, kind)
        else:
            win.registry(kind == "complete")
            if "registry" in state:
                search, reverse, number, select, filters = state["registry"]
                page = win.widget()
                page.search.setText(search)
                if reverse:
                    page.sort_due()
                for code, value, title in filters:
                    page.filter(code, value, title)
                page.refresh(number, select)

    def restore_session(self):
        selected = None
        for state in self.db.tabs():
            win = self.new_tab(True, lambda w: self.load_page(w, state), bool(state["pinned"]))
            if state["active"]:
                selected = win
        if selected:
            self.setCurrentWidget(selected)
        elif not self.count():
            self.new_tab()

    def reopen(self):
        if not self.closed:
            return
        state = self.closed[-1]
        if state["task"] and self.find_case(None, state["task"]):
            if getattr(self.currentWidget().widget(), "task", {}).get("id") == state["task"]:
                self.closed.pop()
            return
        if state["kind"] == "day" and any(isinstance(self.widget(i).widget(), Day) for i in range(self.count())):
            self.day()
        else:
            win = self.new_tab(setup=lambda w: self.load_page(w, state))
            left = sum(self.widget(i).pinned for i in range(self.count()))
            self.tabBar().moveTab(self.indexOf(win), min(self.count()-1, max(left, state["position"])))
        self.closed.pop()

    def close_current(self):
        self.close_tab(self.currentIndex())

    def close_tab(self, i):
        win = self.widget(i)
        if win and not win.pinned and self.allow_leave([win]):
            self.remove_windows([win])

    def others(self, keep):
        return [self.widget(i) for i in range(self.count())
                if self.widget(i) is not keep and not self.widget(i).pinned]

    def close_others(self, keep):
        others = self.others(keep)
        if self.allow_leave(others):
            self.setCurrentWidget(keep)
            self.remove_windows(others)

    def remove_windows(self, windows):
        self.db.discard([w.draft.token for w in windows if w.draft.token])
        for win in reversed(windows):
            win.draft.release()
            self.closed.append(self.snapshot(win, history=True))
            self.removeTab(self.indexOf(win))
            win.deleteLater()
        if not self.count():
            self.new_tab()

    def allow_leave(self, windows):
        for win in windows:
            if win.widget().dirty():
                self.setCurrentWidget(win)
                if not win.widget().leave():
                    return False
        return True

    def closeEvent(self, event):
        selected = self.currentWidget()
        windows = [self.widget(i) for i in range(self.count())]
        if not self.allow_leave(windows):
            event.ignore()
            return
        self.setCurrentWidget(selected)
        try:
            self.db.save_tabs([self.snapshot(win) for win in windows],
                              [w.draft.token for w in windows if w.draft.token])
        except (sqlite3.Error, ValueError):
            if QMessageBox.question(self, "Не удалось сохранить вкладки",
                                    "Проверьте доступ к базе и свободное место. Закрыть CFR без сохранения вкладок?",
                                    QMessageBox.Yes | QMessageBox.No, QMessageBox.No) != QMessageBox.Yes:
                event.ignore()
                return
        for win in windows:
            win.draft.release()
        self.timer.stop()
        event.accept()
