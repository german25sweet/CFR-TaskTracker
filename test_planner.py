from datetime import datetime, timedelta
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

from PySide2.QtCore import QEvent, Qt, QTimer
from PySide2.QtTest import QTest
from PySide2.QtWidgets import QApplication, QMessageBox, QPushButton

from main import application, Store, Window, Workspace
from reminders import Day, ReminderDialog
from store import SCHEMA, ADD_ACT, ADD_ROUTE, PREFS, V4
from test_domain import SAMPLE


class Storage(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "work.sqlite"
        with sqlite3.connect(str(self.path)) as conn:
            conn.executescript(SCHEMA + ADD_ACT + ";" + ADD_ROUTE + ";" + PREFS + ";" + ";".join(V4))
        conn.close()
        self.data = Store(self.path)
        self.addCleanup(self.data.db.close)
        self.key = self.data.save(SAMPLE)

    def test_reminder_atomicity(self):
        data = self.data
        self.assertEqual(len(list(self.path.parent.glob("work.sqlite.v4-*.bak"))), 1)
        self.assertEqual(data.db.execute("PRAGMA user_version").fetchone()[0], 6)
        when = datetime(2034, 12, 21, 10)
        before = data.rows(self.key, "events")
        with self.assertRaises(ValueError):
            data.comment(self.key, "Текст", (" ", when))
        self.assertEqual(data.rows(self.key, "events"), before)
        self.assertEqual(data.rows(self.key, "comments"), [])
        data.comment(self.key, "Договорились", ("Звонок", when))
        self.assertEqual(tuple(data.reminder_counts(when)), (1, 1))
        row, = data.reminders()
        self.assertEqual(row["text"], "Договорились")
        data.update_reminder(row, "move", when + timedelta(hours=3))
        with self.assertRaises(ValueError):
            data.update_reminder(row, "finish")
        data.update_reminder(data.reminders()[0], "finish")
        self.assertTrue(data.rows(self.key, "comments")[0]["finished"])
        self.assertEqual(tuple(data.reminder_counts(when)), (0, 0))
        data.update_reminder(data.reminders()[0], "reopen")
        self.assertEqual(tuple(data.reminder_counts(when)), (1, 0))
        self.assertFalse(data.get(self.key)["marks"])
        self.assertEqual(data.db.execute("PRAGMA integrity_check").fetchone()[0], "ok")

    def test_session_rollback(self):
        single = dict(position=0, kind="steps", task=self.key, active=1, pinned=1)
        self.data.save_tabs(iter([single]))
        with self.assertRaises(sqlite3.IntegrityError):
            self.data.save_tabs([single, dict(single, position=1, active=0)])
        self.assertEqual(self.data.tabs(), [single])


class Browser(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or application()

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "work.sqlite"
        self.data = Store(self.path)
        self.addCleanup(self.data.db.close)
        self.addCleanup(self.app.sendPostedEvents, None, QEvent.DeferredDelete)
        self.key = self.data.save(dict(SAMPLE, due="2000-01-01"))
        self.ws = Workspace(Window, self.data, True, None)
        self.addCleanup(self.ws.deleteLater)
        self.ws.resize(1000, 675)
        self.ws.show()
        self.ws.activateWindow()
        self.app.processEvents()

    def test_browser(self):
        ws = self.ws
        registry = ws.currentWidget()
        page = registry.widget()
        page.search.setText("Тестов")
        pos = page.view.visualRect(page.model.index(0, 0)).center()
        QTest.mouseClick(page.view.viewport(), Qt.MiddleButton, pos=pos)
        self.assertEqual(ws.count(), 2)
        self.assertIs(ws.currentWidget(), registry)
        case = ws.widget(1)
        self.assertIn("Просрочено", ws.tabToolTip(1))
        self.assertFalse(ws.tabIcon(1).isNull())
        case.widget().input.setText("Черновик")
        with patch.object(ws, "confirm_switch", side_effect=[False, True]):
            registry.card(self.key)
            self.assertIs(ws.currentWidget(), registry)
            registry.form(self.key)
            self.assertIs(ws.currentWidget(), case)
        self.assertEqual(case.widget().input.text(), "Черновик")
        ws.pin(case)
        self.assertIs(ws.widget(0), case)
        ws.close_current()
        self.assertEqual(ws.count(), 2)
        ws.close_others(case)
        self.assertEqual(ws.count(), 1)
        QTest.keyClick(ws, Qt.Key_T, Qt.ControlModifier | Qt.ShiftModifier)
        self.assertEqual(ws.count(), 2)
        self.assertEqual(ws.currentWidget().widget().search.text(), "Тестов")
        case.widget().input.clear()
        ws.day()
        self.assertTrue(ws.close())
        reopened = Workspace(Window, self.data, True, None)
        self.addCleanup(reopened.deleteLater)
        self.assertEqual(reopened.count(), 3)
        self.assertTrue(reopened.widget(0).pinned)
        self.assertEqual(reopened.widget(0).widget().key, self.key)
        self.assertIsInstance(reopened.currentWidget().widget(), Day)
        self.assertNotIn("Тестов", str(self.data.tabs()))

    def test_group_discard_cancel(self):
        ws = self.ws
        keep = ws.currentWidget()
        second = ws.new_tab()
        second.card(self.key, "notes")
        second.widget().input.setText("Ввод")
        third = ws.new_tab()
        third.form()
        third.widget().fields["name"].setText("Ещё один")
        with patch.object(QMessageBox, "question", side_effect=[QMessageBox.Yes, QMessageBox.No]):
            ws.close_others(keep)
        self.assertEqual(ws.count(), 3)
        self.assertFalse(ws.closed)
        self.assertEqual(second.widget().input.text(), "Ввод")
        self.assertEqual(third.widget().fields["name"].text(), "Ещё один")

    def test_dialog_commit_retry(self):
        case = self.ws.currentWidget()
        case.card(self.key, "notes")
        note = case.widget()
        note.input.setText("Согласовать срок")
        self.data.db.execute("PRAGMA busy_timeout=1")
        blocker = sqlite3.connect(str(self.path))
        self.addCleanup(blocker.close)
        blocker.execute("BEGIN IMMEDIATE")
        tried = []

        def retry():
            dialog = self.app.activeModalWidget()
            dialog.title.setText("Позвонить")
            dialog.ok.click()
            tried.append((dialog.isVisible(), bool(dialog.error.text()), dialog.title.text()))
            blocker.rollback()
            dialog.ok.click()
            if dialog.isVisible():
                dialog.reject()

        QTimer.singleShot(100, retry)
        note.remind.click()
        self.assertEqual(tried, [(True, True, "Позвонить")])
        self.assertEqual(len(self.data.reminders()), 1)
        self.assertEqual(len(self.data.rows(self.key, "comments")), 1)

    def test_other_connection(self):
        ws = self.ws
        self.data.comment(self.key, "Договорённость", ("Сверить", datetime.now()))
        case = ws.currentWidget()
        case.card(self.key, "notes")
        case.widget().input.setText("Ввод")
        ws.day()
        other = Store(self.path)
        self.addCleanup(other.db.close)
        other.update_reminder(other.reminders()[0], "finish")
        ws.tick()
        self.assertTrue(ws.currentWidget().widget().rows[0]["finished"])
        ws.setCurrentWidget(case)
        self.assertEqual(case.widget().input.text(), "Ввод")
        from PySide2.QtWidgets import QLabel
        labels = case.widget().note_panel.findChildren(QLabel)
        self.assertTrue(any(label.text().startswith("Выполнено") for label in labels))

    def test_day(self):
        ws = self.ws
        case = ws.currentWidget()
        case.card(self.key, "notes")
        case.widget().input.setText("Договорённость")
        QTimer.singleShot(100, lambda: self.app.activeModalWidget().reject())
        case.widget().remind.click()
        self.assertEqual(case.widget().input.text(), "Договорённость")
        self.assertFalse(self.data.reminders())

        def fill_dialog():
            dialog = self.app.activeModalWidget()
            if isinstance(dialog, ReminderDialog):
                dialog.title.setText("Позвонить")
                dialog.ok.click()
            else:
                dialog.reject()

        QTimer.singleShot(100, fill_dialog)
        case.widget().remind.click()
        case.widget().input.setText("Черновик")
        ws.agenda.click()
        page = ws.currentWidget().widget()
        row, = page.rows
        due = datetime.fromisoformat(row["due"])
        page.snooze(row, 15)
        self.assertEqual(datetime.fromisoformat(page.rows[0]["due"]), due + timedelta(minutes=15))
        page.change(page.rows[0], "move", datetime.now() - timedelta(days=1))
        page.show_group(0)
        self.assertEqual(ws.badge, (1, 1))
        finish = next(b for b in page.panels[0].findChildren(QPushButton) if b.text() == "Выполнить")
        finish.setFocus()
        page.update_time()
        self.assertIs(page.focusWidget(), finish)
        finish.click()
        self.assertTrue(page.rows[0]["finished"])
        self.assertEqual(ws.badge, (0, 0))
        ws.setCurrentWidget(case)
        self.assertEqual(case.widget().input.text(), "Черновик")
        ws.day()
        self.assertEqual(ws.count(), 2)
        self.assertIs(ws.currentWidget().widget(), page)


if __name__ == "__main__":
    unittest.main()
