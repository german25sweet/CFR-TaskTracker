import argparse
import os
import sqlite3
import sys
import traceback
from datetime import date
from pathlib import Path

from PySide2.QtCore import Qt, QTimer, QTranslator, QLibraryInfo
from PySide2.QtWidgets import QApplication, QMessageBox, QScrollArea

from fonts import load_fonts
import domain as d
from card import Steps, Final
from documents import Documents
from form import Form
from drafts import Draft, offer_recovery
from registry import Registry
from store import Store
from widgets import STYLE, text_scale, font
from workspace import Workspace
from viewprefs import ViewPreferences


def report(cls, exc, tb):
    if sys.stderr:
        traceback.print_exception(cls, exc, tb)
    text = "Не удалось записать или прочитать данные. Проверьте доступ и свободное место.\n" if isinstance(exc, (sqlite3.Error, OSError)) else ""
    QMessageBox.warning(QApplication.activeWindow(), "CFR · Ошибка", text + str(exc))


class Window(QScrollArea):
    def __init__(self, db, demo, folder=None, setup=None):
        super().__init__()
        self.db = db
        self.draft = Draft(self)
        self.browser = None
        self.demo = demo
        self.folder = folder or ""
        self.setWindowTitle("CFR 1.4 · Контроль заданий" + (" · ДЕМО" if demo else ""))
        self.setAlignment(Qt.AlignHCenter | Qt.AlignTop)
        self.setWidgetResizable(True)
        screen = QApplication.primaryScreen().availableGeometry()
        self.resize(min(screen.width()-20, 1366), min(screen.height()-56, 768))
        self.completed = False
        if setup:
            setup(self)
        else:
            self.registry(False)
        self.today = date.today()
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.check_day)
        self.timer.start(30000)
        QApplication.instance().applicationStateChanged.connect(self.focus_changed)

    def focus_changed(self, state):
        if state == Qt.ApplicationActive:
            page = self.widget()
            if isinstance(page, Documents):
                page.check_paths()
            for shortcut in getattr(page, "links", {}).values():
                shortcut.update()

    def check_day(self):
        if date.today() == self.today:
            return
        self.today = date.today()
        page = self.widget()
        if isinstance(page, Registry):
            self.refresh_registry(page, page.undo)
        elif hasattr(page, "update_deadline"):
            page.update_deadline()

    def refresh_registry(self, page, undo=None):
        index = page.view.currentIndex()
        select = page.model.items[index.row()]["id"] if index.isValid() else None
        self.registry(self.completed, select, undo)
        current = self.widget()
        current.search.setText(page.search.text())
        if page.reverse:
            current.sort_due()
        for code, (control, title, value) in page.filters.items():
            if value:
                current.filter(code, value, control.toolTip())
        current.refresh(page.page, select)

    def navigate(self, create):
        if self.widget() and not self.widget().leave():
            return False
        page = create()
        if not self.draft.paused:
            self.draft.forget()
        old = self.takeWidget()
        if old:
            old.hide()
            old.deleteLater()
        self.setWidget(page)
        self.verticalScrollBar().setValue(0)
        self.horizontalScrollBar().setValue(0)
        page.show()
        if self.browser:
            self.browser.rename(self)
            self.seen = self.db.revision()
        return True

    def refresh_notes(self):
        page = self.widget()
        if not isinstance(page, Documents):
            return
        text = page.input.text()
        self.draft.paused = True
        try:
            page.input.clear()
            self.card(page.key, page.tab)
        finally:
            self.widget().input.setText(text)
            self.draft.paused = False

    def registry(self, completed, select=None, undo=None):
        if self.navigate(lambda: Registry(self, completed, select, undo)):
            self.completed = completed

    def form(self, key=None):
        if key and self.browser and self.browser.find_case(self, key):
            return
        self.navigate(lambda: Form(self, self.db.get(key) if key else None))

    def card(self, key, tab=None):
        if self.browser and self.browser.find_case(self, key):
            return
        task = self.db.get(key)
        if tab == "final" and d.stage(task)[0] != d.STAGES[9]:
            tab = "steps"
        if not tab:
            tab = "final" if d.stage(task)[0] == d.STAGES[9] else "steps" if task["source"] == d.SED else "docs"
        def create():
            if tab == "steps":
                return Steps(self, task)
            if tab == "final" and d.stage(task)[0] == d.STAGES[9]:
                return Final(self, task)
            return Documents(self, task, tab)
        if self.navigate(create):
            self.completed = bool(task["finished"])

    def toggle(self, key, step, remove):
        task = self.db.get(key)
        affected = d.cascade(task, step) if remove else []
        if len(affected) > 1:
            msg = "Снять вместе следующие отметки?\n\n" + "\n".join(d.name(task, i) for i in affected)
            if QMessageBox.question(self, "Исправление", msg, QMessageBox.Yes | QMessageBox.No,
                                    QMessageBox.No) != QMessageBox.Yes:
                return
        finished = self.db.toggle(key, step, remove=remove, confirmed=affected)
        if finished:
            self.registry(True, key, (key, step))
        elif task["finished"]:
            self.registry(False, key)
        else:
            pos = self.verticalScrollBar().value(), self.horizontalScrollBar().value()
            self.card(key, "steps")
            self.verticalScrollBar().setValue(pos[0])
            self.horizontalScrollBar().setValue(pos[1])
            self.widget().checks[step].setFocus()

    def closeEvent(self, event):
        if not self.widget().leave():
            event.ignore()
        else:
            self.draft.forget()
            super().closeEvent(event)


def application(scale=100):
    text_scale(scale)
    if scale > 100:
        os.environ["QT_SCALE_FACTOR"] = str(scale / 100)
    QApplication.setAttribute(Qt.AA_EnableHighDpiScaling)
    QApplication.setAttribute(Qt.AA_UseHighDpiPixmaps)
    QApplication.setHighDpiScaleFactorRoundingPolicy(Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)
    app = QApplication([])
    app.setStyle("Fusion")
    app.setStyleSheet(STYLE)
    sys.excepthook = report
    load_fonts()
    if scale < 100:
        app.setFont(font(13))
    app.translator = QTranslator()
    translations = (str(Path(sys._MEIPASS) / "PySide2" / "translations")
                    if hasattr(sys, "_MEIPASS") else QLibraryInfo.location(QLibraryInfo.TranslationsPath))
    app.translator.load("qtbase_ru", translations)
    app.installTranslator(app.translator)
    return app


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--demo", action="store_true")
    parser.add_argument("--data-dir", type=Path)
    parser.add_argument("--folder", type=Path)
    args = parser.parse_args()
    root = args.data_dir or Path(os.environ["LOCALAPPDATA"]) / "CFR" / "TaskTracker"
    path = root / ("demo.sqlite" if args.demo else "work.sqlite")
    scale = ViewPreferences(path).scale
    app = application(scale)
    store = Store(path)
    try:
        window = Workspace(Window, store, args.demo, args.folder)
        window.show()
        offer_recovery(window)
        return app.exec_()
    finally:
        store.db.close()


if __name__ == "__main__":
    sys.exit(main())
