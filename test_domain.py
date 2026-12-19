import hashlib
import sqlite3
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest.mock import patch

import domain as d
import files
from store import Store, SCHEMA

SAMPLE = dict(name="Тестов Пример", source=d.PPP, snils="00000000001", org="АО ЁЛКА",
              reg="000-000-000001", start="2009-01-30", end="2016-09-11", due="2026-01-11",
              phone="+7 (000) доб. 7", note="Учебный пример")


class TestStore(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "учёт.db"
        self.s = Store(self.path)
        self.addCleanup(lambda: self.s.db.close())
        self.k = self.s.save(SAMPLE)

    def mark(self, *steps):
        for step in steps:
            self.s.toggle(self.k, step)
        return self.s.get(self.k)

    def test_identifiers(self):
        self.assertEqual(d.identifier(" 000-000-000001 "), "000000000001")
        self.assertEqual(d.format_id(d.identifier("123456789012")), "123-456-789012")
        for value in ("0" * 11, "0" * 13, "а" + "0" * 11, "３" * 12, "0-00000000000"):
            with self.assertRaisesRegex(ValueError, d.REG_ERROR):
                self.s.save(dict(SAMPLE, reg=value))
        for kw in [dict(snils="0" * 10), dict(start="2018-01-01"), dict(end="2016-02-31")]:
            with self.assertRaises(ValueError):
                self.s.save(dict(SAMPLE, **kw))
        self.assertEqual(len(self.s.records()), 1)
        self.assertGreater(self.s.save(SAMPLE), self.k)
        t = self.s.get(self.k)
        for q in ("тЕсТоВ", "ёлка", SAMPLE["reg"], "000000000001", "000-000-000 01"):
            self.assertTrue(d.matches(t, q))
        self.assertEqual(d.days(t, date(2026, 1, 12)), -1)
        self.assertEqual(d.days(t, date(2026, 1, 11)), 0)

    def test_dependencies(self):
        self.mark(1, 2, 3, 4)
        self.assertIn("подпись", d.stage(self.s.get(self.k))[0])
        with self.assertRaisesRegex(ValueError, "Подпись"):
            self.mark(5)
        t = self.mark(101, 5, 6, 7, 8, 9, 11, 10)
        self.assertEqual(d.progress(t), 11)
        for step in (12, 13):
            with self.assertRaisesRegex(ValueError, "ЭП"):
                self.mark(step)
        self.assertFalse(d.done(t))

    def test_ppp_orders(self):
        for first, last in ((12, 13), (13, 12)):
            self.k = self.s.save(SAMPLE)
            t = self.mark(1, 2, 3, 101, 4, 5, 6, 7, 8, 9, 10, 102, 11, first)
            self.assertEqual(d.progress(t), 12)
            self.assertIsNone(t["finished"])
            self.assertIn("ЭВДГ" if first == 12 else "отправка", d.stage(t)[0])
            self.assertTrue(self.mark(last)["finished"])
            self.s.db.close()
            self.s = Store(self.path)
            self.assertTrue(d.done(self.s.get(self.k)))
            self.s.toggle(self.k, last, remove=True)
            self.assertIsNone(self.s.get(self.k)["finished"])

    def test_sed_cascade(self):
        sed = dict(SAMPLE, source="СЭД")
        self.s.save(sed, self.k)
        with self.assertRaises(ValueError):
            self.mark(13)
        t = self.mark(4, 1, 2, 3, 101, 5, 6, 7, 8, 9, 10, 11, 102, 12)
        self.assertFalse(d.done(t))
        self.assertIn("записк", d.stage(t)[0])
        t = self.mark(d.MEMO)
        self.s.details(self.k, 6, "№17", "2026-01-10")
        self.assertTrue(t["finished"])
        self.assertIsNone(d.days(t))
        with self.assertRaises(ValueError):
            self.s.save(SAMPLE, self.k)
        with self.assertRaises(ValueError):
            self.s.toggle(self.k, 101, remove=True)
        self.assertTrue(self.s.get(self.k)["finished"])
        affected = d.cascade(t, 101)
        self.assertEqual(set(affected), {101, 5, 6, 7, 8, 9, 10, 11, 102, 12, d.MEMO})
        self.s.toggle(self.k, 101, remove=True, confirmed=affected)
        self.assertEqual(set(self.s.get(self.k)["marks"]), {1, 2, 3, 4})
        self.assertIn("№17", str(self.s.rows(self.k, "events")))

    def test_independent_letter_and_nested_read(self):
        self.assertEqual(d.stage(self.mark(4))[1], "Составить решение")
        before = self.s.rows(self.k, "events")
        with self.assertRaises(RuntimeError):
            with self.s.write():
                self.s.event(self.k, "Не сохранять")
                self.s.records()
                self.s.get(self.k)
                raise RuntimeError()
        self.assertEqual(self.s.rows(self.k, "events"), before)

    def test_rollback(self):
        self.s.db.execute("CREATE TRIGGER broken BEFORE INSERT ON events BEGIN SELECT RAISE(ABORT,'full'); END")
        with self.assertRaises(sqlite3.IntegrityError):
            self.mark(1)
        self.assertFalse(self.s.get(self.k)["marks"])
        self.assertFalse(self.s.get(self.k)["locked"])

    def test_paper(self):
        self.mark(1, 2, 3, 4, 101, 5, 6, 7)
        state = lambda: d.documents(self.s.get(self.k))
        self.assertEqual(state(), ("Не указаны", "0/0"))
        i = self.s.document(self.k, "Справка")
        self.assertEqual(state(), ("Не поступили", "0/1"))
        self.s.document(self.k, "Приказ", "2026-01-02")
        self.assertEqual(state(), ("Частично", "1/2"))
        self.s.document(self.k, "Справка", "2026-01-02", doc_id=i)
        self.assertEqual(state(), ("Получены", "2/2"))
        self.assertEqual(d.progress(self.s.get(self.k)), 7)
        self.assertEqual(d.stage(self.s.get(self.k))[0], "Подготовка акта")

    def test_links_and_backup(self):
        root = self.path.parent
        source = root / "Приказ (тест).PDF"
        payload = b"unique-synthetic-payload-493" * 100
        source.write_bytes(payload)
        digest = hashlib.sha256(payload).hexdigest()
        i = self.s.document(self.k, "Тест", "2026-01-11", "прим", str(source))
        self.s.comment(self.k, "Один")
        self.s.comment(self.k, "Два")
        copy = root / "backup.db"
        self.s.backup(copy)
        self.assertEqual(set(root.iterdir()), {source, self.path, copy})
        for path in (self.path, copy):
            self.assertNotIn(payload[:50], path.read_bytes())
        backup = Store(copy)
        self.addCleanup(backup.db.close)
        self.assertEqual(backup.get(self.k)["comments"], 2)
        self.assertEqual(backup.get(self.k)["phone"], SAMPLE["phone"])
        self.assertEqual(backup.rows(self.k, "docs")[0]["path"], str(source))
        moved = source.rename(root / "Переезд.pdf")
        self.assertEqual(files.problem(str(source)), "Файл не найден")
        for path in (str(moved), ""):
            self.s.document(self.k, "Тест", "2026-01-11", "прим", path, i)
            self.assertEqual(self.s.get(self.k)["received"], 1)
        self.assertEqual(hashlib.sha256(moved.read_bytes()).hexdigest(), digest)
        with patch("os.startfile", side_effect=OSError(0, "test", None, 1155)):
            with self.assertRaisesRegex(ValueError, "программа"):
                files.launch(str(moved))

    def test_act_link(self):
        t = self.mark(1, 2, 3)
        second = self.s.save(SAMPLE)
        path = self.path.parent / "Мой акт.docx"
        path.write_bytes(b"synthetic draft")
        self.s.link_act(self.k, str(path))
        self.s.db.close()
        self.s = Store(self.path)
        self.assertEqual(self.s.get(self.k)["act_path"], str(path))
        self.assertEqual(self.s.get(second)["act_path"], "")
        moved = path.rename(self.path.parent / "Готовый акт.docx")
        with self.assertRaises(ValueError):
            self.s.link_act(self.k, str(path))
        self.s.link_act(self.k, str(moved))
        self.assertEqual(self.s.get(self.k)["act_path"], str(moved))
        self.s.link_act(self.k, "")
        self.assertEqual(self.s.get(self.k), t)
        self.assertEqual(moved.read_bytes(), b"synthetic draft")

    def test_custom(self):
        routes = {d.PPP: ["Сверка", "Копия"], d.SED: ["Архив"]}
        self.s.configure(d.THEMES[2], d.SED, routes)
        self.assertEqual(d.total(self.s.get(self.k)), 13)
        begin = (1, 2, 3, 101, 4, 5, 6, 7, 8, 9, 10, 102, 11)
        for source, last in ((d.SED, d.MEMO), (d.PPP, 12), (d.PPP, 13)):
            self.s.configure(d.THEMES[2], d.SED, routes)
            self.k = self.s.save(SAMPLE)
            self.s.configure(d.THEMES[0], d.PPP, {d.PPP: [], d.SED: []})
            self.s.save(dict(SAMPLE, source=source), self.k)
            t = self.mark(*begin)
            self.assertEqual(d.stage(t)[1], routes[source][0])
            self.assertEqual(d.total(t), 14 if source == d.SED else 15)
            with self.assertRaises(ValueError):
                self.mark(12)
            if source == d.PPP:
                with self.assertRaises(ValueError):
                    self.mark(1002)
                self.mark(1001, 1002, 25-last)
            else:
                with self.assertRaises(ValueError):
                    self.mark(13)
                self.mark(1001, 12)
            self.assertFalse(d.done(self.s.get(self.k)))
            t = self.mark(last)
            self.assertTrue(d.done(t))
            self.assertEqual(d.progress(t), d.total(t))
            with self.assertRaises(ValueError):
                self.s.toggle(self.k, 1001, remove=True)
            self.s.toggle(self.k, 1001, remove=True, confirmed=d.cascade(t, 1001))
            self.assertEqual(set(self.s.get(self.k)["marks"]), set(begin))
        with self.assertRaises(ValueError):
            self.s.configure(d.THEMES[1], d.SED, {d.PPP: ["Копия", "копия"], d.SED: []})
        self.assertEqual(self.s.preferences()[0], d.THEMES[0])

    def test_upgrade(self):
        path = self.path.parent / "v1.sqlite"
        db = sqlite3.connect(str(path))
        db.executescript(SCHEMA)
        db.execute("INSERT INTO tasks(source,name,snils,org,reg,start,end,due,phone,note) "
                   "VALUES(:source,:name,:snils,:org,:reg,:start,:end,:due,:phone,:note)", d.validate(SAMPLE))
        db.commit()
        db.close()
        with patch("store.ADD_ACT", "INVALID SQL"), self.assertRaises(sqlite3.OperationalError):
            Store(path)
        old = sqlite3.connect(str(path))
        self.assertEqual(old.execute("PRAGMA user_version").fetchone()[0], 1)
        old.close()
        new = Store(path)
        self.assertEqual(new.get(1)["reg"], "000000000001")
        self.assertEqual(new.get(1)["act_path"], "")
        new.db.close()
        copies = list(path.parent.glob("v1.sqlite.v1-*.bak"))
        self.assertEqual(len(copies), 2)
        for copy in copies:
            old = sqlite3.connect(str(copy))
            self.assertEqual(old.execute("PRAGMA user_version").fetchone()[0], 1)
            self.assertEqual(old.execute("SELECT name FROM tasks").fetchone()[0], SAMPLE["name"])
            old.close()

    def test_receipt_without_files(self):
        self.mark(1, 2, 3, 101, 4, 5, 6, 7)
        with self.assertRaises(ValueError):
            self.s.receipt(self.k, d.WAIT, "2026-02-29")
        self.s.receipt(self.k, d.WAIT, "2026-01-08")
        self.s.receipt(self.k, d.RECEIVED)
        t = self.s.get(self.k)
        self.assertEqual((d.stage(t)[0], t["docs"], d.receipt_due(t)), ("Подготовка акта", 0, ""))
        self.s.receipt(self.k, d.EXTRA, "2026-02-02")
        self.s.document(self.k, "Необязательно", "2026-01-11")
        self.s.db.close()
        self.s = Store(self.path)
        t = self.s.get(self.k)
        self.assertEqual((d.stage(t)[0], d.receipt_due(t), t["initial_due"]),
                         ("Ждём документы", "2026-02-02", "2026-01-08"))
        self.s.receipt(self.k, "")
        self.assertEqual(d.documents(self.s.get(self.k))[0], "Получены")

    def test_slots(self):
        self.s.save(dict(SAMPLE, source=d.SED), self.k)
        for slot, (_, fmt) in d.SLOTS.items():
            f = self.path.parent / (slot + (".docx" if fmt == "Word" else ".PDF"))
            f.write_bytes(b"fixture")
            self.s.link(self.k, slot, str(f))
        t = self.s.get(self.k)
        self.assertEqual(set(t["links"]), set(d.SLOTS))
        self.assertEqual((t["docs"], t["act_path"], t["marks"]), (0, "", {}))
        with self.assertRaises(ValueError):
            self.s.link(self.k, "decision_pdf", t["links"]["request_word"])
        with self.assertRaises(ValueError):
            self.s.save(SAMPLE, self.k)
        self.s.link(self.k, "sed_in", "")
        self.s.link(self.k, "sed_out", "")
        self.s.save(SAMPLE, self.k)
        self.assertTrue(Path(t["links"]["sed_in"]).is_file())
        with self.assertRaises(ValueError):
            self.s.link(self.k, "sed_in", t["links"]["sed_in"])

    def test_closed_v3(self):
        from store import ADD_ACT, ADD_ROUTE, PREFS
        path = self.path.parent / "v3.sqlite"
        old = sqlite3.connect(str(path))
        old.executescript(SCHEMA + ADD_ACT + ";" + ADD_ROUTE + ";" + PREFS + ";PRAGMA user_version=3;")
        old.execute("INSERT INTO tasks(source,name,snils,org,reg,start,end,due,phone,note,finished,locked) "
                    "VALUES('СЭД',:name,:snils,:org,:reg,:start,:end,:due,:phone,:note,'2026-01-11',1)",
                    d.validate(SAMPLE))
        for i in (*range(1, 13), d.DEC, d.ACT):
            old.execute("INSERT INTO marks VALUES(1,?,'2026-01-11','','')", (i,))
        old.commit()
        old.close()
        journal = Store(path)
        self.addCleanup(journal.db.close)
        self.assertEqual(journal.get(1)["finished"], "2026-01-11")
        self.assertNotIn(d.MEMO, journal.get(1)["marks"])
        self.assertEqual(d.total(journal.get(1)), 12)
        journal.toggle(1, 12, remove=True)
        self.assertIsNone(journal.toggle(1, 12))
        self.assertTrue(journal.toggle(1, d.MEMO))
        self.assertEqual(len(list(path.parent.glob("v3.sqlite.v3-*.bak"))), 1)

    def test_incomplete_v1(self):
        path = self.path.parent / "broken.sqlite"
        db = sqlite3.connect(str(path))
        db.executescript(SCHEMA.replace("phone TEXT NOT NULL, ", ""))
        db.close()
        original = path.read_bytes()
        with self.assertRaises(ValueError):
            Store(path)
        self.assertEqual(original, path.read_bytes())

    def test_foreign_db(self):
        path = self.path.parent / "other.db"
        for content in [b"", b"not a database"]:
            path.write_bytes(content)
            with self.assertRaises((ValueError, sqlite3.Error)):
                Store(path)
            self.assertEqual(path.read_bytes(), content)
