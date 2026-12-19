from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from PySide2.QtCore import QEvent, Qt
from PySide2.QtTest import QTest
from PySide2.QtWidgets import QApplication, QMessageBox

from main import application, Window, Store
from workspace import Workspace
from preferences import Settings, ExtraSteps
from test_domain import SAMPLE
import domain as d


class TestWorkspace(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or application()

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.db = Store(Path(tmp.name) / "demo.sqlite")
        self.addCleanup(self.db.db.close)
        self.addCleanup(self.app.sendPostedEvents, None, QEvent.DeferredDelete)
        self.ws = Workspace(Window, self.db, True, None)
        self.addCleanup(self.ws.deleteLater)
        self.ws.show()
        self.ws.activateWindow()
        self.app.processEvents()

    def test_tabs(self):
        ws = self.ws
        self.assertTrue(ws.plus.isVisibleTo(ws))
        self.assertTrue(ws.rect().contains(ws.options.mapTo(ws, ws.options.rect().center())))
        self.assertIs(ws.childAt(ws.plus.mapTo(ws, ws.plus.rect().center())), ws.plus)
        a, b = [self.db.save(dict(SAMPLE, name=n)) for n in ("Петров", "Иванов")]
        first = ws.currentWidget()
        first.card(a)
        first.widget().input.setText("Черновик")
        QTest.keyClick(first, Qt.Key_T, Qt.ControlModifier)
        self.assertEqual(ws.count(), 2)
        second = ws.currentWidget()
        second.card(b)
        second.widget().input.setText("Второй")
        second.widget().save_comment()
        ws.tabBar().moveTab(1, 0)
        self.assertIs(ws.widget(0), second)
        QTest.keyClick(second, Qt.Key_Tab, Qt.ControlModifier)
        self.assertIs(ws.currentWidget(), first)
        self.assertEqual(first.widget().input.text(), "Черновик")
        with patch.object(QMessageBox, "question", return_value=QMessageBox.No):
            ws.close_current()
        self.assertEqual(ws.count(), 2)
        first.widget().save_comment()
        ws.close_current()
        self.assertEqual(ws.count(), 1)
        self.assertEqual(self.db.get(a)["comments"], 1)
        self.assertEqual(self.db.get(b)["comments"], 1)
        ws.close_current()
        self.assertEqual(ws.count(), 1)
        self.assertEqual(len(ws.currentWidget().widget().rows), 2)

    def test_undo_in_another_tab(self):
        ws = self.ws
        key = self.db.save(SAMPLE)
        for i in (1, 2, 3, 101, 4, 5, 6, 7, 8, 9, 10, 102, 11, 12):
            self.db.toggle(key, i)
        a = ws.currentWidget()
        for tab in ("steps", "docs"):
            a.card(key, "steps")
            a.toggle(key, 13, False)
            ws.new_tab()
            b = ws.currentWidget()
            b.registry(True)
            b.card(key, tab)
            if tab == "docs":
                b.widget().input.setText("Ввод")
            ws.setCurrentWidget(a)
            a.toggle(key, 13, True)
            if tab == "docs":
                with patch.object(QMessageBox, "question", return_value=QMessageBox.No) as prompt:
                    self.assertFalse(ws.close())
                    prompt.assert_called_once()
            ws.setCurrentWidget(b)
            self.assertFalse(b.widget().task["finished"])
            self.assertEqual(b.widget().progress, 12)
            if tab == "docs":
                self.assertEqual(b.widget().input.text(), "Ввод")
                b.widget().input.clear()
            else:
                self.assertFalse(b.widget().checks[13].isChecked())
            ws.close_current()

    def test_settings(self):
        w = self.ws.currentWidget()
        w.form()
        w.widget().fields["name"].setText("Черновик")
        dlg = Settings(self.ws)
        dlg.theme.setCurrentIndex(1)
        dlg.source.setCurrentIndex(1)
        dlg.routes[d.SED].setPlainText("Сверить акт\nПроверить адрес")
        dlg.save()
        self.assertEqual(w.widget().fields["name"].text(), "Черновик")
        self.ws.new_tab()
        w = self.ws.currentWidget()
        w.form()
        self.assertEqual(w.widget().source, d.SED)
        k = self.db.save(dict(SAMPLE, source=d.SED))
        for i in (1, 2, 3, 101, 4, 5, 6, 7, 8, 9, 10, 102, 11):
            self.db.toggle(k, i)
        w.card(k, "steps")
        self.assertEqual(w.widget().total, 15)
        self.assertNotIn(13, w.widget().checks)
        dialog = ExtraSteps(w.widget())
        self.assertFalse(dialog.controls[1002].isEnabled())
        dialog.controls[1001].click()
        dialog.controls[1002].click()
        self.assertTrue(dialog.changed)
        dialog.close()
        w.card(k, "steps")
        w.widget().checks[12].click()
        self.assertFalse(self.db.get(k)["finished"])
        w.widget().checks[d.MEMO].click()
        self.assertTrue(self.db.get(k)["finished"])
        self.assertTrue(w.widget().finished)
        w.toggle(k, d.MEMO, True)
        self.assertFalse(self.db.get(k)["finished"])
        dlg.reset()
        dlg.save()


if __name__ == "__main__":
    unittest.main()
