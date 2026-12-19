import sqlite3
import tempfile
from contextlib import closing
import unittest
from datetime import date, timedelta
from pathlib import Path
from unittest.mock import patch

from PySide2.QtCore import QEvent, QDate, Qt, QTimer
from PySide2.QtTest import QTest
from PySide2.QtWidgets import QApplication, QCalendarWidget
import domain as d
from main import application, Store, Window, Workspace
from preferences import Settings
from shortcuts import Deadline
from dialogs import Details, DocumentDialog
from registry import due
from test_domain import SAMPLE
from viewprefs import ViewPreferences
from widgets import DateField


class AppearanceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or application()

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name)/"demo.sqlite"
        self.db = Store(self.path)
        self.addCleanup(self.db.db.close)
        self.addCleanup(self.app.sendPostedEvents, None, QEvent.DeferredDelete)
        self.key = self.db.save(dict(SAMPLE, due=date.today().isoformat()))
        self.ws = Workspace(Window, self.db, True, None)
        self.addCleanup(self.ws.deleteLater)
        self.ws.resize(1366, 810)
        self.ws.show()
        self.win = self.ws.currentWidget()
        self.app.processEvents()

    def test_date_input(self):
        import domain as d
        from reminders import ReminderDialog

        self.win.form()
        fields = self.win.widget().fields
        for key in ("start", "end", "due"):
            field = fields[key]
            QTest.keyClicks(field, "25")
            self.assertEqual(field.text(), "25.")
            QTest.keyClicks(field, "12")
            self.assertEqual(field.text(), "25.12.")
            QTest.keyClicks(field, "2026")
            self.assertEqual(field.text(), "25.12.2026")
            self.assertEqual(d.iso(field.text()), "2026-12-25")
            field.clear()

        field = fields["start"]
        QTest.keyClicks(field, "01.03.2027")
        self.assertEqual(field.text(), "01.03.2027")
        field.setSelection(3, 2)
        QTest.keyClicks(field, "12")
        self.assertEqual(field.text(), "01.12.2027")
        field.setCursorPosition(3)
        QTest.keyClick(field, Qt.Key_Backspace)
        QTest.keyClicks(field, "5")
        self.assertEqual(field.text(), "05.12.2027")
        field.setCursorPosition(2)
        QTest.keyClick(field, Qt.Key_Delete)
        QTest.keyClicks(field, "0")
        self.assertEqual(field.text(), "05.02.2027")
        field.selectAll()
        field.insert("29022028")
        self.assertEqual(field.text(), "29.02.2028")
        for start, length, replacement, expected in (
                (0, 3, "10", "10.12.2026"), (0, 5, "1801", "18.01.2026"),
                (3, 3, "01", "25.01.2026"), (0, 6, "1801", "18.01.2026")):
            field.setText("25.12.2026")
            field.setSelection(start, length)
            QTest.keyClicks(field, replacement)
            self.assertEqual(field.text(), expected)
            field.setText("25.12.2026")
            field.setSelection(start, length)
            field.insert(replacement)
            self.assertEqual(field.text(), expected)
        field.setText("25.12.2026")
        field.selectAll()
        with patch("widgets.QApplication") as qt:
            qt.clipboard.return_value.text.return_value = "31122028"
            QTest.keyClick(field, Qt.Key_V, Qt.ControlModifier)
        self.assertEqual(field.text(), "31.12.2028")
        QTest.keyClick(field, Qt.Key_Z, Qt.ControlModifier)
        self.assertEqual(field.text(), "25.12.2026")
        for raw in ("31022026", "29022027", "2512202", "251220260", "2512ab26", "2.512.2026"):
            field.selectAll()
            field.insert(raw)
            with self.assertRaises(ValueError):
                d.iso(field.text())
        field.selectAll()
        QTest.keyClicks(field, "2512")
        for expected in ("25.1", "25.", "2", ""):
            QTest.keyClick(field, Qt.Key_Backspace)
            self.assertEqual(field.text(), expected)

        self.db.toggle(self.key, 1)
        self.db.toggle(self.key, 2)
        self.win.card(self.key, "steps")
        owner = self.win.widget()
        for dialog, attr in ((Deadline(owner, d.EXTRA, ""), "field"), (DocumentDialog(owner, None), "day"),
                             (Details(owner, 2), "day"), (ReminderDialog(owner, "Пример", "Звонок"), "day")):
            field = getattr(dialog, attr)
            field.selectAll()
            QTest.keyClicks(field, "01012030")
            self.assertEqual(field.text(), "01.01.2030")
            dialog.deleteLater()

    def test_calendar(self):
        self.win.form()
        page = self.win.widget()
        field = page.fields["start"]
        self.assertIsInstance(field, DateField)
        self.assertFalse(field.pick.icon().isNull())
        field.setText("05.09.2009")
        def respond():
            dialog = self.app.activeModalWidget()
            cal = dialog.findChild(QCalendarWidget)
            cal.setSelectedDate(QDate(2028, 2, 29))
            dialog.accept()
        QTimer.singleShot(40, respond)
        QTest.keyClick(field, Qt.Key_Down, Qt.AltModifier)
        self.assertEqual(field.text(), "29.02.2028")
        QTimer.singleShot(40, lambda: self.app.activeModalWidget().reject())
        field.pick.click()
        self.assertEqual(field.text(), "29.02.2028")
        self.assertIsInstance(page.fields["end"], DateField)
        self.assertIsInstance(page.fields["due"], DateField)
        self.assertFalse(isinstance(page.fields["reg"], DateField))
        field.clear()
        self.win.card(self.key, "steps")
        self.db.toggle(self.key, 1)
        self.db.toggle(self.key, 2)
        self.win.card(self.key, 'steps')
        owner = self.win.widget()
        self.assertIsInstance(Deadline(owner, d.WAIT, "").field, DateField)
        self.assertIsInstance(DocumentDialog(owner, None).day, DateField)
        self.assertIsInstance(Details(owner, 2).day, DateField)

    def test_columns_and_density(self):
        r = self.win.widget()
        r.header.moveSection(2, 0)
        r.header.resizeSection(2, 206)
        view = ViewPreferences(self.path)
        self.assertEqual(view.tables["active"]["order"][0], 2)
        self.assertEqual(view.tables["active"]["widths"][2], 206)
        self.assertNotIn("completed", view.tables)
        r.search.setText("Тестов")
        dlg = Settings(self.ws)
        dlg.density.setCurrentIndex(1)
        dlg.scale.setCurrentIndex(4)
        dlg.save()
        self.assertEqual(r.view.rowHeight(0), 46)
        self.assertEqual(r.search.text(), "Тестов")
        self.assertEqual(ViewPreferences(self.path).scale, 130)
        self.assertEqual(ViewPreferences(self.path.with_name("work.sqlite")).scale, 100)
        self.win.registry(True)
        self.assertEqual(self.win.widget().header.visualIndex(2), 2)
        self.win.registry(False)
        header = self.win.widget().header
        self.assertEqual(header.visualIndex(2), 0)
        self.assertEqual(header.sectionSize(2), 206)
        dlg = Settings(self.ws)
        dlg.reset()
        dlg.save()
        self.assertEqual(header.visualIndex(2), 2)
        self.assertEqual(ViewPreferences(self.path).tables, {})
        self.assertEqual(self.win.widget().view.rowHeight(0), 64)

    def test_layout_and_stage(self):
        self.win.card(self.key, "steps")
        page = self.win.widget()
        self.assertIn("Сегодня", page.due_badge.text())
        self.assertIn("Текущий этап", page.checks[1].accessibleDescription())
        for signature in (d.ACT, d.DEC):
            self.assertIn("Сначала", page.checks[signature].toolTip())
        page.checks[1].click()
        self.assertIn("Текущий этап", self.win.widget().checks[2].accessibleDescription())
        task = self.db.get(self.key)
        task["due"] = (date.today()+timedelta(days=1)).isoformat()
        self.assertEqual(due(task), "Завтра")
        self.ws.resize(772, 578)
        self.app.processEvents()
        page = self.win.widget()
        self.assertGreater(page.insurer.y(), page.step_panels[1].y())
        self.assertEqual(self.win.horizontalScrollBar().maximum(), 0)
        self.win.card(self.key, "docs")
        draft = self.win.widget().input
        draft.setText("Черновик")
        self.win.today = date.today()-timedelta(days=1)
        self.win.check_day()
        for width in (1600, 1024, 772, 1366):
            self.ws.resize(width, 810)
            self.app.processEvents()
            self.assertEqual(self.win.horizontalScrollBar().maximum(), 0)
            self.assertEqual(draft.text(), "Черновик")

    def test_reset_and_write_failure(self):
        original = self.db.preferences()
        dlg = Settings(self.ws)
        dlg.routes[d.SED].setPlainText("Первый этап")
        dlg.reset()
        self.assertEqual(dlg.routes[d.SED].toPlainText(), "Первый этап")
        dlg.scale.setCurrentIndex(0)
        with patch.object(self.db.view, "save", side_effect=OSError("Нет места")):
            dlg.save()
        self.assertEqual(self.db.preferences(), original)
        self.assertEqual(self.db.view.scale, 100)
        self.assertIn("Нет места", dlg.message.text())
        dlg.reject()

    def test_locked_settings(self):
        self.db.view.scale = 110
        self.db.view.save()
        self.db.db.execute("PRAGMA busy_timeout=1")
        before = self.db.preferences()
        with closing(sqlite3.connect(str(self.path))) as reader:
            reader.execute("BEGIN")
            reader.execute("SELECT * FROM preferences").fetchall()
            dlg = Settings(self.ws)
            dlg.routes[d.SED].setPlainText("Новый этап")
            dlg.scale.setCurrentIndex(4)
            dlg.save()
            self.assertIn("Не удалось", dlg.message.text())
            dlg.reject()
        self.assertEqual(self.db.preferences(), before)
        self.assertEqual(ViewPreferences(self.path).scale, 110)

    def test_receipt_rollover(self):
        self.db.receipt(self.key, d.WAIT)
        self.db.deadline(self.key, d.WAIT, date.today().isoformat())
        self.win.card(self.key, "steps")
        page = self.win.widget()
        self.assertTrue(page.expired[d.WAIT].isHidden())
        tomorrow = date.today() + timedelta(days=1)
        with patch("card.date") as dates, patch("domain.date") as domain_dates:
            dates.today.return_value = domain_dates.today.return_value = tomorrow
            domain_dates.fromisoformat.side_effect = date.fromisoformat
            page.update_deadline()
        self.assertFalse(page.expired[d.WAIT].isHidden())
        self.assertTrue(page.expired[d.EXTRA].isHidden())
        self.assertIn("Просрочено", page.due_badge.text())

    def test_bad_preferences(self):
        profile = self.db.view
        for invalid in ("[", "[]", "["*2000, '{"scale":300,"active":{"order":[],"widths":[]}}'):
            profile.path.write_text(invalid, encoding="utf-8")
            recovered = ViewPreferences(self.path)
            self.assertEqual(recovered.scale, 100)
            self.assertFalse(recovered.tables)
