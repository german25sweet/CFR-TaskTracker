import tempfile
import unittest
from pathlib import Path

from PySide2.QtCore import QEvent, Qt, QPoint
from PySide2.QtTest import QTest
from PySide2.QtWidgets import QApplication

from main import application, Store, Window
from test_domain import SAMPLE
from form import Form
from registry import Registry


class TestUI(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or application()

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.db = Store(Path(temp.name) / "demo.sqlite")
        self.addCleanup(self.db.db.close)
        self.addCleanup(self.app.sendPostedEvents, None, QEvent.DeferredDelete)
        self.win = Window(self.db, True)
        self.win.show()
        self.app.processEvents()
        self.addCleanup(self.win.deleteLater)

    def test_form(self):
        self.assertEqual(self.win.widget().grab().toImage().pixelColor(8, 201).name(), "#f4f7fa")
        self.win.form()
        f = self.win.widget()
        self.assertIsInstance(f, Form)
        e = f.fields["reg"]
        QTest.keyClicks(e, "123456789012")
        e.setSelection(4, 3)
        QTest.keyClicks(e, "789")
        self.assertEqual(e.text(), "123-789-789012")
        self.assertNotIn("Введите", f.error.text())
        e.selectAll()
        QTest.keyClicks(e, "000000000001")
        self.assertEqual(e.text(), "000-000-000001")
        e.setCursorPosition(4)
        QTest.keyClick(e, Qt.Key_Backspace)
        self.assertEqual(e.text(), "000-000-00001")
        e.selectAll()
        QTest.keyClicks(e, "1234567890123")
        self.assertIn("12 цифр", f.error.text())
        for k, v in dict(SAMPLE, start="01.01.2012", end="05.12.2014", due="02.01.2000").items():
            if k not in ("source", "reg"):
                f.fields[k].setText(v)
        f.save()
        self.assertFalse(self.db.records())
        e.selectAll()
        QTest.keyClicks(e, "000000000001")
        f.save()
        self.assertIsInstance(self.win.widget(), Registry)
        self.assertEqual(self.db.get(1)["reg"], "000000000001")

    def test_steps(self):
        key = self.db.save(SAMPLE)
        self.win.card(key, "steps")
        for i in [1, 2, 3, 4, 101, 5, 6, 7, 8, 9, 10, 11, 102, 12]:
            self.win.widget().checks[i].click()
        self.win.card(key)
        self.assertEqual(self.win.widget().tab, "final")
        self.win.toggle(key, 13, False)
        self.assertTrue(self.win.widget().finished)
        self.win.toggle(key, 13, True)
        self.assertFalse(self.win.widget().finished)
        self.win.card(key, "docs")
        self.win.widget().input.setText("Комментарий")
        self.win.widget().save_comment()
        self.assertEqual(self.db.get(key)["comments"], 1)

    def test_act_versions(self):
        from unittest.mock import patch
        import domain as d

        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            draft = root / "Рабочий акт.docx"
            word = root / "Акт.doc"
            pdf = root / "Акт с ЭП.PDF"
            newer = root / "Новая версия.docx"
            for p in (draft, word, pdf, newer):
                p.write_bytes(b"fixture")
            for source in (d.PPP, d.SED):
                key = self.db.save(dict(SAMPLE, source=source))
                self.db.link_act(key, str(draft))
                self.win.card(key, "docs")
                page = self.win.widget()
                page.input.setText("Неотправленный текст")
                for name, file in (("act_word", word), ("act_pdf", pdf)):
                    shortcut = page.links[name]
                    with patch("shortcuts.QFileDialog.getOpenFileName", return_value=(str(file), "")):
                        shortcut.main.click()
                    with patch("files.os.startfile") as launch:
                        shortcut.main.click()
                        launch.assert_called_once_with(str(file))
                with self.assertRaises(ValueError):
                    page.links["act_pdf"].commit(str(word))
                with self.assertRaises(ValueError):
                    page.links["act_word"].commit(str(pdf))
                page.links["act_word"].commit(str(newer))
                self.assertEqual(page.input.text(), "Неотправленный текст")
                page.input.clear()
                self.win.card(key, "docs")
                page = self.win.widget()
                self.assertEqual(page.links["act_word"].path, str(newer))
                self.assertEqual(page.links["act_pdf"].path, str(pdf))
                page.links["act_word"].commit("")
                task = self.db.get(key)
                self.assertEqual(task["act_path"], str(draft))
                self.assertEqual(task["links"], {"act_pdf": str(pdf)})
                self.assertEqual((task["docs"], task["marks"], task["finished"]), (0, {}, None))
                self.assertTrue(all(p.exists() for p in (draft, word, pdf, newer)))

    def test_separate_act(self):
        from dialogs import ActDialog
        key = self.db.save(SAMPLE)
        self.win.card(key, "docs")
        page = self.win.widget()
        page.input.setText("Неотправленный текст")
        dlg = ActDialog(page)
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "Акт.docx"
            path.write_bytes(b"fixture")
            dlg.set_path(str(path))
            self.assertTrue(dlg.open_btn.isEnabled())
            self.assertEqual(self.db.get(key)["docs"], 0)
            path.rename(path.with_suffix(".doc"))
            dlg.update_path()
            self.assertEqual(dlg.message.text(), "Файл не найден")
            dlg.set_path("")
        self.assertEqual(page.input.text(), "Неотправленный текст")

    def test_shortcuts_and_receipts(self):
        import domain as d
        from shortcuts import Deadline
        from unittest.mock import patch
        key = self.db.save(dict(SAMPLE, source=d.SED))
        self.win.card(key)
        self.assertEqual(self.win.widget().tab, "steps")
        self.assertEqual(set(self.win.widget().links), {"sed_in", "sed_out"})
        self.win.widget().states[d.WAIT].click()
        page = self.win.widget()
        dlg = Deadline(page, d.EXTRA, "")
        dlg.field.setText("31.02.2026")
        dlg.save()
        self.assertEqual(self.db.get(key)["receipt"], d.WAIT)
        dlg.field.setText("01.03.2026")
        dlg.save()
        self.assertEqual(self.db.get(key)["receipt"], d.WAIT)
        page.states[d.EXTRA].click()
        self.assertEqual(d.receipt_due(self.db.get(key)), "2026-03-01")
        self.win.card(key, "docs")
        page = self.win.widget()
        page.input.setText("Черновик")
        self.assertEqual(set(page.links), set(d.SLOTS))
        with tempfile.TemporaryDirectory() as folder:
            p = Path(folder) / "Файл с пробелами.docx"
            p.write_bytes(b"test")
            slot = page.links["decision_word"]
            with patch("shortcuts.QFileDialog.getOpenFileName", return_value=(str(p), "")):
                slot.main.click()
            with patch("files.os.startfile") as launch:
                slot.main.click()
                launch.assert_called_once_with(str(p))
            p.unlink()
            slot.update()
            self.assertIn("Указать путь", slot.main.text())
            slot.commit("")
        self.assertEqual(page.input.text(), "Черновик")
        page.input.clear()

    def test_confirm_reset(self):
        from unittest.mock import patch
        from PySide2.QtWidgets import QMessageBox
        r = self.win.widget()
        self.assertTrue(r.clear_filters.isHidden())
        r.search.setText("Тест")
        self.assertFalse(r.clear_filters.isHidden())
        with patch.object(QMessageBox, "question", return_value=QMessageBox.No):
            r.clear_filters.click()
        self.assertEqual(r.search.text(), "Тест")
        with patch.object(QMessageBox, "question", return_value=QMessageBox.Yes):
            r.clear_filters.click()
        self.assertFalse(r.search.text())
        self.assertTrue(r.clear_filters.isHidden())

    def test_list(self):
        for i in range(10):
            self.db.save(dict(SAMPLE, name="Ёжов " + str(i), source="ППП" if i < 6 else "СЭД"))
        self.win.registry(False, 10)
        r = self.win.widget()
        self.app.processEvents()
        self.assertEqual(r.view.visualRect(r.model.index(0, 0)).height(), 64)
        self.assertEqual(r.view.indexAt(QPoint(80, 40)).row(), 0)
        self.assertEqual(r.view.currentIndex().row(), 2)
        r.search.setText("ёЖОВ")
        r.filter("source", "СЭД", "СЭД")
        self.assertEqual(len(r.model.items), 4)
        r.search.setText("Несуществующее")
        self.assertEqual(len(r.model.items), 0)
        r.reset()
        self.assertEqual(len(r.model.items), 7)
