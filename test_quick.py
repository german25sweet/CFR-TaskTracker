import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from PySide2.QtCore import QEvent, QMimeData, QPoint, QUrl, Qt, QTimer
from PySide2.QtGui import QDragEnterEvent, QDropEvent
from PySide2.QtTest import QTest
from PySide2.QtWidgets import QApplication, QMessageBox, QPushButton

import domain as d
import drafts
import quick_actions
from copying import summary
from main import application, Store, Window, Workspace
from store import SCHEMA, ADD_ACT, ADD_ROUTE, PREFS, V4, V5
from test_domain import SAMPLE


class Quick(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or application()

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "demo.sqlite"
        old = sqlite3.connect(str(self.path))
        old.executescript(SCHEMA + ADD_ACT + ";" + ADD_ROUTE + ";" + PREFS + ";" + ";".join(V4+V5))
        old.close()
        self.db = Store(self.path)
        self.addCleanup(self.db.db.close)
        self.addCleanup(self.app.sendPostedEvents, None, QEvent.DeferredDelete)
        self.key = self.db.save(dict(SAMPLE, name="Иванов Тест", phone="+7 (000) 111-22-33"))
        self.ws = Workspace(Window, self.db, True, None)
        self.addCleanup(self.ws.deleteLater)
        self.ws.resize(1366, 810)
        self.ws.show()
        self.ws.activateWindow()
        self.win = self.ws.currentWidget()
        self.app.processEvents()

    def test_fill(self):
        self.win.form()
        f = self.win.widget().fields
        f["reg"].insert(" 000‑ 000 —  000  001 ")
        f["snils"].insert("000 000—000- 01")
        f["phone"].setText("7000111223")
        f["phone"].selectAll()
        f["phone"].insert("70001112233")
        self.assertEqual(f["phone"].text(), "+7 (000) 111-22-33")
        f["phone"].selectAll()
        f["phone"].insert("+7–000 11122 33")
        self.assertEqual(f["reg"].text(), "000-000-000001")
        self.assertEqual(f["snils"].text(), "000-000-000 01")
        self.assertEqual(f["phone"].text(), "+7 (000) 111-22-33")
        f["reg"].setText("a000000000001")
        with self.assertRaises(ValueError):
            d.identifier(f["reg"].text())
        f["start"].setFocus()
        f["start"].insert("21122026")
        self.assertTrue(f["end"].hasFocus())
        f["start"].clear()
        f["start"].setFocus()
        QTest.keyClicks(f["start"], "21122026")
        self.assertEqual(f["start"].week.text(), "· Понедельник")
        self.assertTrue(f["end"].hasFocus())
        QTest.keyClicks(f["end"], "31022027")
        self.assertTrue(f["end"].hasFocus())
        self.assertFalse(f["end"].week.text())
        f["end"].selectAll()
        QTest.keyClicks(f["end"], "31122026")
        self.assertTrue(f["due"].hasFocus())
        with patch("widgets.QApplication") as qt:
            qt.clipboard.return_value.text.return_value = "01012027"
            QTest.keyClick(f["due"], Qt.Key_V, Qt.ControlModifier)
        self.assertTrue(f["phone"].hasFocus())

    def test_registry(self):
        page = self.win.widget()
        page.search.setText("Bdfyjd")
        self.assertEqual([x["id"] for x in page.model.items], [self.key])
        self.assertTrue(page.search.isClearButtonEnabled())
        self.assertTrue(d.matches(self.db.get(self.key), "000—000 000 01"))
        menu = quick_actions.actions(self.win, self.key)
        action = next(a for a in menu.actions() if a.text().startswith("Отметить"))
        with patch.object(QMessageBox, "question", return_value=QMessageBox.No):
            action.trigger()
        self.assertFalse(self.db.get(self.key)["marks"])
        with patch.object(QMessageBox, "question", return_value=QMessageBox.Yes):
            action.trigger()
        self.assertIn(1, self.db.get(self.key)["marks"])
        self.assertEqual(self.win.widget().search.text(), "Bdfyjd")
        def fill():
            dlg = self.app.activeModalWidget()
            dlg.title.setText("Позвонить")
            dlg.ok.click()
        QTimer.singleShot(100, fill)
        quick_actions.reminder(self.win, self.db.get(self.key))
        self.assertEqual(self.db.reminders()[0]["title"], "Позвонить")
        folder = str(self.path.parent)
        with patch("quick_actions.QFileDialog.getExistingDirectory", return_value=folder) as choose, \
                patch("quick_actions.os.startfile") as launch:
            quick_actions.folder(self.win, self.key)
            quick_actions.folder(self.win, self.key)
            choose.assert_called_once()
            launch.assert_called_with(folder)
        quick_actions.comment(self.win, self.key)
        self.assertEqual(self.win.widget().tab, "notes")
        self.assertIs(self.win.focusWidget(), self.win.widget().input)

    def test_copy_and_pin(self):
        self.db.comment(self.key, "Первый")
        self.db.comment(self.key, "Второй")
        self.win.card(self.key, "notes")
        page = self.win.widget()
        self.app.processEvents()
        for control in page.copies.values():
            center = control.mapTo(page, control.rect().center())
            self.assertIs(page.childAt(center), control)
        seen = []
        def select_digits():
            menu = self.app.activePopupWidget()
            if menu:
                seen.append(menu.actions()[1].text())
                menu.actions()[1].trigger()
                menu.close()
        with patch("copying.copy") as copy:
            QTimer.singleShot(100, select_digits)
            center = page.copies[1].mapTo(page, page.copies[1].rect().center())
            QTest.mouseClick(page.childAt(center), Qt.LeftButton)
            self.assertTrue(seen)
            self.assertEqual(copy.call_args.args[0], "000000000001")
        text = summary(page.task, True)
        for component in ("000000000001", "00000000001", "70001112233"):
            self.assertIn(component, text)
        with patch("copying.copy") as copy:
            page.copy_name.click()
            self.assertEqual(copy.call_args.args[0], "Иванов Тест")
        page.input.setText("Не закончил")
        pin = next(b for b in page.findChildren(QPushButton) if b.accessibleName().endswith("· Первый"))
        pin.click()
        self.assertEqual(self.win.widget().input.text(), "Не закончил")
        first, second = self.db.rows(self.key, "comments")
        self.assertEqual((first["text"], first["pinned"]), ("Первый", 1))
        self.db.pin_comment(self.key, second["id"], True)
        self.assertEqual([r["pinned"] for r in self.db.rows(self.key, "comments")], [1, 0])
        self.db.pin_comment(self.key, second["id"], False)
        self.assertFalse(any(r["pinned"] for r in self.db.rows(self.key, "comments")))

    def test_drop(self):
        self.win.card(self.key, "docs")
        page = self.win.widget()
        word, pdf, other = (self.path.with_suffix(ext) for ext in (".docx", ".pdf", ".doc"))
        for path in (word, pdf, other):
            path.write_bytes(b"fixture")
        def send(slot, *paths):
            button = page.links[slot].main
            data = QMimeData()
            data.setUrls([QUrl.fromLocalFile(str(path)) for path in paths])
            args = (QPoint(10, 10), Qt.CopyAction | Qt.MoveAction, data, Qt.LeftButton, Qt.NoModifier)
            enter = QDragEnterEvent(*args)
            button.dragEnterEvent(enter)
            if not enter.isAccepted():
                return False
            drop = QDropEvent(*args)
            button.dropEvent(drop)
            return drop.isAccepted() and drop.dropAction() == Qt.CopyAction
        self.assertFalse(send("act_pdf", word))
        self.assertFalse(send("decision_word", word, other))
        self.assertTrue(send("act_pdf", pdf))
        self.assertTrue(send("act_word", word))
        with patch.object(QMessageBox, "question", return_value=QMessageBox.No):
            self.assertFalse(send("act_word", other))
        self.assertEqual(self.db.get(self.key)["links"]["act_word"], str(word))
        with patch.object(QMessageBox, "question", return_value=QMessageBox.Yes):
            self.assertTrue(send("act_word", other))
        self.assertEqual(self.db.get(self.key)["links"]["act_word"], str(other))
        self.assertEqual(word.read_bytes(), b"fixture")
        self.assertFalse(self.db.get(self.key)["marks"])
        menu = quick_actions.actions(self.win, self.key)
        item = next(a for a in menu.actions() if a.text() == "Открыть акт проверки")
        sub = item.menu()
        with patch("quick_actions.files.launch") as launch:
            sub.actions()[1].trigger()
            launch.assert_called_once_with(str(pdf))

    def test_next(self):
        for source in (d.PPP, d.SED):
            key = self.db.save(dict(SAMPLE, source=source), routes={source: ["Проверить дело"],
                                                                   d.PPP if source == d.SED else d.SED: []})
            while True:
                task = self.db.get(key)
                step = d.next_step(task)
                if step is None:
                    break
                self.assertFalse(d.missing(task, step))
                if step in (13, d.MEMO):
                    self.assertIn(1001, task["marks"])
                    self.assertIn(12, task["marks"])
                    self.win.registry(False, key)
                    with patch.object(QMessageBox, "question", return_value=QMessageBox.Yes):
                        quick_actions.advance(self.win, task, step)
                    self.assertEqual(self.win.widget().undo, (key, step))
                else:
                    self.db.toggle(key, step)
            self.assertTrue(task["finished"])

    def test_drafts(self):
        self.assertTrue(list(self.path.parent.glob("demo.sqlite.v5-*.bak")))
        self.win.form()
        self.win.widget().fields["org"].setText("Новая")
        self.win.widget().sources[1].click()
        other = self.ws.new_tab()
        other.card(self.key, "docs")
        other.widget().input.setText("Согласовать срок")
        with patch("drafts.ask") as ask:
            drafts.offer_recovery(self.ws)
            ask.assert_not_called()
        self.assertEqual(len(self.db.drafts()), 2)
        for win in (self.win, other):
            win.draft.release()
        ws = Workspace(Window, self.db, True, None)
        self.addCleanup(ws.deleteLater)
        with patch("drafts.ask", return_value="restore"):
            drafts.offer_recovery(ws)
        page = ws.widget(1).widget()
        self.assertEqual((page.fields["org"].text(), page.source), ("Новая", d.SED))
        comment = ws.widget(2).widget()
        self.assertEqual(comment.input.text(), "Согласовать срок")
        self.db.db.execute("CREATE TRIGGER stop BEFORE DELETE ON drafts BEGIN SELECT RAISE(ABORT,'stop'); END")
        with self.assertRaises(sqlite3.IntegrityError):
            comment.save_comment()
        self.assertFalse(self.db.rows(self.key, "comments"))
        self.db.db.execute("DROP TRIGGER stop")
        comment.save_comment()
        self.assertEqual(len(self.db.drafts()), 1)
        with patch.object(QMessageBox, "question", return_value=QMessageBox.Yes):
            self.assertTrue(ws.close())
        self.assertFalse(self.db.drafts())

    def test_merge(self):
        self.db.save(dict(SAMPLE, phone="70000000009"), self.key)
        self.win.form(self.key)
        page = self.win.widget()
        self.assertEqual(page.fields["phone"].text(), "70000000009")
        page.fields["note"].setText("Изменение")
        self.db.save(dict(SAMPLE, phone="123", name=page.task["name"]), self.key)
        page.save()
        self.assertEqual(self.db.get(self.key)["phone"], "123")
        self.assertFalse(self.db.drafts())
