"""Локальное хранилище журнала. Каждое изменение и его история атомарны."""
import sqlite3
import json
from contextlib import contextmanager, closing
from datetime import date, datetime
from pathlib import Path

import domain as d
from viewprefs import ViewPreferences
from files import filetype, problem

SCHEMA = """
CREATE TABLE tasks(
 id INTEGER PRIMARY KEY AUTOINCREMENT, source TEXT NOT NULL CHECK(source IN ('ППП','СЭД')),
 name TEXT NOT NULL, snils TEXT NOT NULL CHECK(length(snils)=11 AND snils NOT GLOB '*[^0-9]*'),
 org TEXT NOT NULL, reg TEXT NOT NULL CHECK(length(reg)=12 AND reg NOT GLOB '*[^0-9]*'),
 start TEXT NOT NULL, end TEXT NOT NULL, due TEXT NOT NULL, phone TEXT NOT NULL, note TEXT NOT NULL,
 locked INTEGER DEFAULT 0, finished TEXT, CHECK(start <= end));
CREATE TABLE marks(task INTEGER REFERENCES tasks(id), step INTEGER, stamp TEXT NOT NULL,
 number TEXT, day TEXT, PRIMARY KEY(task,step));
CREATE TABLE docs(id INTEGER PRIMARY KEY, task INTEGER NOT NULL REFERENCES tasks(id),
 name TEXT NOT NULL, received TEXT, note TEXT NOT NULL, path TEXT NOT NULL, format TEXT NOT NULL);
CREATE TABLE comments(id INTEGER PRIMARY KEY, task INTEGER NOT NULL REFERENCES tasks(id),
 stamp TEXT NOT NULL, text TEXT NOT NULL);
CREATE TABLE events(id INTEGER PRIMARY KEY, task INTEGER NOT NULL REFERENCES tasks(id),
 stamp TEXT NOT NULL, text TEXT NOT NULL);
CREATE INDEX doc_task ON docs(task);
CREATE INDEX comment_task ON comments(task);
CREATE INDEX event_task ON events(task);
CREATE INDEX by_due ON tasks(due);
PRAGMA user_version=1;
"""
ADD_ACT = "ALTER TABLE tasks ADD COLUMN act_path TEXT NOT NULL DEFAULT ''"
ADD_ROUTE = """ALTER TABLE tasks ADD COLUMN routes TEXT NOT NULL DEFAULT '{"ППП":[],"СЭД":[]}'"""
PREFS = """CREATE TABLE preferences(
 id INTEGER PRIMARY KEY CHECK(id=1), theme TEXT NOT NULL, source TEXT NOT NULL, routes TEXT NOT NULL)"""
V4 = [
    "ALTER TABLE tasks ADD COLUMN receipt TEXT NOT NULL DEFAULT '' CHECK(receipt IN ('','waiting','received','extra'))",
    "ALTER TABLE tasks ADD COLUMN initial_due TEXT NOT NULL DEFAULT ''",
    "ALTER TABLE tasks ADD COLUMN extra_due TEXT NOT NULL DEFAULT ''",
    "ALTER TABLE tasks ADD COLUMN legacy_sed INTEGER NOT NULL DEFAULT 0 CHECK(legacy_sed IN (0,1))",
    "UPDATE tasks SET legacy_sed=1 WHERE source='СЭД' AND finished IS NOT NULL",
    """CREATE TABLE links(task INTEGER NOT NULL REFERENCES tasks(id), slot TEXT NOT NULL,
       path TEXT NOT NULL, PRIMARY KEY(task,slot))""",
    f"""CREATE TRIGGER require_memo BEFORE UPDATE OF finished ON tasks
       WHEN NEW.source='СЭД' AND
         ((NEW.finished IS NOT NULL AND NEW.legacy_sed=0 AND
           NOT EXISTS(SELECT 1 FROM marks WHERE task=NEW.id AND step={d.MEMO}))
           OR (NEW.finished IS NULL AND NEW.legacy_sed=1))
       BEGIN SELECT RAISE(ABORT,'Закройте старую версию CFR'); END""",
    """CREATE TRIGGER keep_sed_links BEFORE UPDATE OF source ON tasks
       WHEN NEW.source='ППП' AND OLD.source='СЭД' AND
         EXISTS(SELECT 1 FROM links WHERE task=NEW.id AND slot IN ('sed_in','sed_out'))
       BEGIN SELECT RAISE(ABORT,'Уберите ссылки на записки СЭД'); END""",
    "PRAGMA user_version=4",
]
V5 = [
    """CREATE TABLE reminders(
       id INTEGER PRIMARY KEY, comment_id INTEGER NOT NULL UNIQUE REFERENCES comments(id),
       title TEXT NOT NULL CHECK(length(trim(title)) BETWEEN 1 AND 160),
       due TEXT NOT NULL, finished TEXT)""",
    "CREATE INDEX reminder_due ON reminders(finished, due)",
    """CREATE TABLE open_tabs(
       position INTEGER PRIMARY KEY, kind TEXT NOT NULL, task INTEGER REFERENCES tasks(id),
       pinned INTEGER NOT NULL CHECK(pinned IN (0,1)), active INTEGER NOT NULL CHECK(active IN (0,1)),
       CHECK((task IS NULL AND kind IN ('active','complete','day','new')) OR
             (task IS NOT NULL AND kind IN ('steps','docs','notes','final','edit'))),
       UNIQUE(task))""",
    "CREATE UNIQUE INDEX one_day ON open_tabs(kind) WHERE kind='day'",
    "CREATE UNIQUE INDEX one_active ON open_tabs(active) WHERE active=1",
    "PRAGMA user_version=5",
]
V6 = [
    "ALTER TABLE comments ADD COLUMN pinned INTEGER NOT NULL DEFAULT 0 CHECK(pinned IN (0,1))",
    "CREATE UNIQUE INDEX one_pin ON comments(task) WHERE pinned=1",
    "ALTER TABLE tasks ADD COLUMN folder TEXT NOT NULL DEFAULT ''",
    """CREATE TABLE drafts(
       token TEXT PRIMARY KEY NOT NULL, kind TEXT NOT NULL CHECK(kind IN ('form','comment')),
       task INTEGER REFERENCES tasks(id), payload TEXT NOT NULL, stamp TEXT NOT NULL,
       CHECK(kind='form' OR task IS NOT NULL))""",
    "PRAGMA user_version=6",
]
COLUMNS = {
    "tasks": ("id", *d.FIELDS, "locked", "finished"),
    "docs": ("id", "task", "name", "received", "note", "path", "format"),
    "events": ("id", "task", "stamp", "text"),
    "comments": ("id", "task", "stamp", "text"),
    "marks": ("task", "step", "stamp", "number", "day"),
}
SELECT = """SELECT t.*, (SELECT count(*) FROM docs WHERE task=t.id) docs,
 (SELECT count(received) FROM docs WHERE task=t.id) received,
 (SELECT count(*) FROM comments WHERE task=t.id) comments,
 (SELECT text FROM comments WHERE task=t.id ORDER BY id DESC LIMIT 1) last_comment,
 (SELECT stamp FROM comments WHERE task=t.id ORDER BY id DESC LIMIT 1) last_stamp
 FROM tasks t"""


def now():
    return datetime.now().isoformat(" ", "seconds")


class Store:
    def __init__(self, path):
        path = Path(path)
        self.path = path
        self.draft_writes = 0
        self.view = ViewPreferences(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        existing = path.exists()
        if existing and not path.stat().st_size:
            raise ValueError("Пустой файл базы. Используйте резервную копию.")
        self.db = sqlite3.connect(str(path), isolation_level=None, timeout=2)
        self.db.row_factory = sqlite3.Row
        try:
            self.db.execute("PRAGMA foreign_keys=ON")
            if not existing:
                self.db.executescript("BEGIN IMMEDIATE;" + SCHEMA + ADD_ACT + ";" + ADD_ROUTE +
                                      ";" + PREFS + ";" + ";".join(V4 + V5 + V6) + ";COMMIT;")
            version = self.db.execute("PRAGMA user_version").fetchone()[0]
            if version not in (1, 2, 3, 4, 5, 6):
                raise ValueError("Неизвестная версия базы. Нужна проверка или восстановление.")
            if self.db.execute("PRAGMA quick_check").fetchone()[0] != "ok":
                raise ValueError("База повреждена. Используйте резервную копию.")
            if self.db.execute("PRAGMA foreign_key_check").fetchone():
                raise ValueError("Нарушены связи в базе")
            for name, fields in COLUMNS.items():
                actual = {r["name"] for r in self.db.execute(f"PRAGMA table_info({name})")}
                if not actual.issuperset(fields):
                    raise ValueError("Неизвестный состав базы. Открытие отменено.")
            if version >= 2:
                self.db.execute("SELECT act_path FROM tasks LIMIT 0")
            if version < 6:
                self.upgrade(path, version)
            self.db.execute("SELECT act_path,routes,receipt,initial_due,extra_due,legacy_sed FROM tasks LIMIT 0")
            self.db.execute("SELECT task,slot,path FROM links LIMIT 0")
            self.check_workspace()
            self.preferences()
        except Exception:
            self.db.close()
            raise

    def upgrade(self, path, version):
        # Reserve the write lock while the second connection copies the last committed version.
        with self.write():
            if self.db.execute("PRAGMA user_version").fetchone()[0] != version:
                return
            expected = {"tasks", "docs", "marks", "events", "comments"}
            tables = {r[0] for r in self.db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            if not expected.issubset(tables):
                raise ValueError("Неизвестный состав базы. Обновление отменено.")
            copy = path.with_name(path.name + datetime.now().strftime(f".v{version}-%Y%m%d-%H%M%S-%f.bak"))
            with closing(sqlite3.connect(str(path))) as reader:
                self.backup(copy, reader)
            if version == 3:
                self.db.execute("SELECT routes FROM tasks LIMIT 0")
            if version == 1:
                self.db.execute(ADD_ACT)
            if version < 3:
                self.db.execute(ADD_ROUTE)
                self.db.execute(PREFS)
            if version < 4:
                for sql in V4:
                    self.db.execute(sql)
                self.upgrade_routes()
            if version < 5:
                for sql in V5:
                    self.db.execute(sql)
            for sql in V6:
                self.db.execute(sql)
            self.check_workspace()
            self.db.execute("SELECT act_path,routes,receipt,initial_due,extra_due,legacy_sed FROM tasks LIMIT 0")
            self.db.execute("SELECT task,slot,path FROM links LIMIT 0")
            self.preferences()
            self.records()

    def revision(self):
        # total_changes tracks our writes. data_version tracks other connections.
        return self.db.total_changes - self.draft_writes, self.db.execute("PRAGMA data_version").fetchone()[0]

    def put_draft(self, token, kind, key, payload):
        with self.write():
            self.db.execute("""INSERT INTO drafts(token,kind,task,payload,stamp) VALUES(?,?,?,?,?)
                ON CONFLICT(token) DO UPDATE SET payload=excluded.payload,stamp=excluded.stamp""",
                (token, kind, key, json.dumps(payload, ensure_ascii=False), now()))
        self.draft_writes += 1

    def drafts(self):
        return [dict(row) for row in self.db.execute("SELECT * FROM drafts ORDER BY stamp,rowid")]

    def _forget(self, token):
        if token:
            self.db.execute("DELETE FROM drafts WHERE token=?", (token,))

    def discard(self, tokens):
        if tokens:
            with self.write():
                for token in tokens:
                    self._forget(token)

    def pin_comment(self, key, comment_id, pinned):
        with self.write():
            if pinned:
                self.db.execute("UPDATE comments SET pinned=0 WHERE task=? AND pinned=1", (key,))
            if self.db.execute("UPDATE comments SET pinned=? WHERE task=? AND id=?",
                               (int(pinned), key, comment_id)).rowcount != 1:
                raise ValueError("Комментарий не найден")

    def set_folder(self, key, path):
        with self.write():
            self.db.execute("UPDATE tasks SET folder=? WHERE id=?", (path, key))

    def check_workspace(self):
        self.db.execute("SELECT token,kind,task,payload,stamp FROM drafts LIMIT 0")
        self.db.execute("SELECT pinned FROM comments LIMIT 0")
        self.db.execute("SELECT folder FROM tasks LIMIT 0")
        self.db.execute("SELECT id,comment_id,title,due,finished FROM reminders LIMIT 0")
        self.db.execute("SELECT position,kind,task,pinned,active FROM open_tabs LIMIT 0")

    def tabs(self):
        return [dict(row) for row in self.db.execute("SELECT * FROM open_tabs ORDER BY position")]

    def save_tabs(self, tabs, discard=()):
        tabs = list(tabs)
        if sum(tab["active"] for tab in tabs) != 1:
            raise ValueError("Выберите активную вкладку")
        with self.write():
            for token in discard:
                self._forget(token)
            self.db.execute("DELETE FROM open_tabs")
            self.db.executemany("INSERT INTO open_tabs(position,kind,task,pinned,active) "
                                "VALUES(:position,:kind,:task,:pinned,:active)", tabs)

    def upgrade_routes(self):
        # A previous custom step can have the new mandatory step's exact name.
        for table in ("preferences", "tasks"):
            for row in self.db.execute(f"SELECT id,routes,source FROM {table}").fetchall():
                routes = d.routes(json.loads(row["routes"]), stored=True)
                items = routes[d.SED]
                duplicate = next((i for i, name in enumerate(items)
                                  if name.casefold() == d.NAMES[d.MEMO].casefold()), None)
                if duplicate is None:
                    continue
                key = row["id"]
                sed_task = table == "tasks" and row["source"] == d.SED
                if sed_task and self.db.execute(
                        "SELECT 1 FROM marks WHERE task=? AND step=?", (key, 1001 + duplicate)).fetchone():
                    # Preserve the numbering and meaning of recorded actions.
                    for suffix in range(1, 14):
                        title = f"{items[duplicate]} (доп. {suffix})"
                        if title.casefold() not in {s.casefold() for s in items}:
                            items[duplicate] = title
                            break
                else:
                    items.pop(duplicate)
                self.db.execute(f"UPDATE {table} SET routes=? WHERE id=?",
                                (json.dumps(routes, ensure_ascii=False), key))
                if sed_task:
                    self.event(key, "Маршрут СЭД обновлён · итоговая записка выделена в отдельный этап")

    def preferences(self):
        row = self.db.execute("SELECT theme,source,routes FROM preferences WHERE id=1").fetchone()
        if row is None:
            return d.THEMES[0], d.PPP, {d.PPP: [], d.SED: []}
        if row[0] not in d.THEMES or row[1] not in (d.PPP, d.SED):
            raise ValueError("Проверьте параметры профиля")
        return row[0], row[1], d.routes(json.loads(row[2]), stored=True)

    def configure(self, theme, source, routes, *, save_view=False):
        if theme not in d.THEMES or source not in (d.PPP, d.SED):
            raise ValueError("Выберите тему и источник")
        payload = json.dumps(d.routes(routes), ensure_ascii=False)
        written = False
        try:
            with self.write(exclusive=save_view):
                self.db.execute("INSERT OR REPLACE INTO preferences VALUES(1,?,?,?)",
                                (theme, source, payload))
                if save_view:
                    previous = self.view.snapshot()
                    self.view.save()
                    written = True
        except sqlite3.Error:
            if written:
                self.view.restore(previous)
            raise

    def backup(self, path, reader=None):
        with Path(path).open("xb"):
            pass
        with closing(sqlite3.connect(str(path))) as dest:
            (reader or self.db).backup(dest)
            if dest.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                raise ValueError("Нарушена целостность копии")

    @contextmanager
    def write(self, *, exclusive=False):
        with self.db:
            self.db.execute("BEGIN EXCLUSIVE" if exclusive else "BEGIN IMMEDIATE")
            yield

    def event(self, key, text):
        self.db.execute("INSERT INTO events(task,stamp,text) VALUES(?,?,?)", (key, now(), text))

    def records(self, key=None):
        if self.db.in_transaction:
            return self._records(key)
        with self.db:
            self.db.execute("BEGIN")
            return self._records(key)

    def _records(self, key):
        where, args = ("", ()) if key is None else (" WHERE id=?", (key,))
        rows = {r["id"]: dict(r, marks={}, links={}) for r in self.db.execute(SELECT + where, args)}
        scope = " WHERE task=?" if key is not None else ""
        for m in self.db.execute("SELECT * FROM marks" + scope, args):
            rows[m["task"]]["marks"][m["step"]] = dict(m)
        for link in self.db.execute("SELECT * FROM links" + scope, args):
            rows[link["task"]]["links"][link["slot"]] = link["path"]
        for t in rows.values():
            t["routes"] = d.routes(json.loads(t["routes"]), stored=True)
            if t["legacy_sed"] and (t["source"] != d.SED or not t["finished"]):
                raise ValueError("Нарушена отметка о завершении СЭД")
            if bool(t["finished"]) != d.done(t) or any(d.missing(t, k) for k in t["marks"]):
                raise ValueError("Нарушена последовательность отметок в базе")
        return list(rows.values())

    def get(self, key):
        rows = self.records(key)
        if not rows:
            raise ValueError("Задание не найдено")
        return rows[0]

    def rows(self, key, table):
        if table not in ("docs", "comments", "events"):
            raise ValueError("Неизвестный список")
        if table == "comments":
            return [dict(r) for r in self.db.execute(
                """SELECT c.*, r.title, r.due, r.finished FROM comments c
                   LEFT JOIN reminders r ON r.comment_id=c.id WHERE c.task=? ORDER BY c.pinned DESC,c.id DESC""", (key,))]
        order = "ASC" if table == "docs" else "DESC"
        return [dict(r) for r in self.db.execute(
            f"SELECT * FROM {table} WHERE task=? ORDER BY id {order}", (key,))]

    def save(self, data, key=None, routes=None, *, draft=None, original=None):
        values = d.validate(data)
        with self.write():
            if key is None:
                columns = ",".join(d.FIELDS)
                params = ",".join(":" + k for k in d.FIELDS)
                templates = self.preferences()[2] if routes is None else d.routes(routes)
                values["routes"] = json.dumps(templates, ensure_ascii=False)
                key = self.db.execute(f"INSERT INTO tasks({columns},routes) VALUES({params},:routes)", values).lastrowid
                self.event(key, "Задание создано")
            else:
                old = self.get(key)
                if original is not None:
                    for field in d.FIELDS:
                        if values[field] == original[field]:
                            values[field] = old[field]
                        elif old[field] not in (original[field], values[field]):
                            raise ValueError("Поле изменено в другой копии CFR. Сверьте данные перед повторным вводом.")
                    values = d.validate(values)
                if old["locked"] and old["source"] != values["source"]:
                    raise ValueError("После первой отметки менять источник нельзя")
                if old["source"] != values["source"] and {"sed_in", "sed_out"}.intersection(old["links"]):
                    raise ValueError("Перед сменой источника уберите ссылки на служебные записки СЭД")
                args = ",".join(k + "=:" + k for k in d.FIELDS)
                self.db.execute(f"UPDATE tasks SET {args} WHERE id=:id", dict(values, id=key))
                self.event(key, "Карточка изменена")
            self._forget(draft)
        return key

    def toggle(self, key, step, *, remove=False, confirmed=(), expected=None):
        with self.write():
            t = self.get(key)
            if expected is not None and (d.next_step(t) != step or expected["marks"] != t["marks"]
                                         or any(t[k] != expected[k] for k in (*d.FIELDS, "routes"))):
                raise ValueError("Задание изменилось. Проверьте следующий этап.")
            m = t["marks"]
            if remove != (step in m):
                raise ValueError("Отметки изменились. Откройте карточку заново.")
            unmet = d.missing(t, step)
            if unmet:
                raise ValueError("Сначала подтвердите действия\n" + "\n".join(d.name(t, i) for i in unmet))
            if remove:
                steps = d.cascade(t, step)
                if len(steps) > 1 and list(confirmed) != steps:
                    raise ValueError("Подтвердите снятие всех связанных отметок")
                for i in reversed(steps):
                    meta = m.pop(i)
                    self.db.execute("DELETE FROM marks WHERE task=? AND step=?", (key, i))
                    self.event(key, f"Снято · {d.name(t, i)} {meta['number']} {d.display(meta['day'])}".rstrip())
            else:
                self.db.execute("INSERT INTO marks VALUES(?,?,?,'','')", (key, step, now()))
                m[step] = True
                self.event(key, "Отмечено · " + d.name(t, step))
            stamp = now() if d.done(t) else None
            self.db.execute("UPDATE tasks SET finished=?, locked=1, legacy_sed=0 WHERE id=?", (stamp, key))
            if stamp or t["finished"]:
                self.event(key, "Завершено автоматически" if stamp else "Возвращено в работу")
        return stamp

    def details(self, key, step, number, day):
        if day:
            date.fromisoformat(day)
        with self.write():
            if step not in (2, 6, 9) or step not in self.get(key)["marks"]:
                raise ValueError("Сначала отметьте действие")
            self.db.execute("UPDATE marks SET number=?,day=? WHERE task=? AND step=?", (number, day, key, step))
            self.event(key, f"Реквизиты · {d.NAMES[step]} · {number} {d.display(day)}")

    def receipt(self, key, state, deadline=None):
        if state not in ("", *d.RECEIPTS) or (deadline and state not in (d.WAIT, d.EXTRA)):
            raise ValueError("Проверьте статус документов и срок")
        if deadline:
            deadline = date.fromisoformat(deadline).isoformat()
        with self.write():
            t = self.get(key)
            if deadline is None:
                deadline = t["initial_due"] if state == d.WAIT else t["extra_due"] if state == d.EXTRA else ""
            initial = deadline if state == d.WAIT else t["initial_due"]
            extra = deadline if state == d.EXTRA else t["extra_due"]
            if (t["receipt"], t["initial_due"], t["extra_due"]) == (state, initial, extra):
                return
            self.db.execute("UPDATE tasks SET receipt=?, initial_due=?, extra_due=? WHERE id=?",
                            (state, initial, extra, key))
            text = d.RECEIPTS.get(state, "По перечню")
            self.event(key, "Документы от страхователя · " + text + (" до " + d.display(deadline) if deadline else ""))

    def deadline(self, key, kind, value):
        if kind not in (d.WAIT, d.EXTRA):
            raise ValueError("Выберите вид запроса")
        deadline = date.fromisoformat(value).isoformat() if value else ""
        field = "initial_due" if kind == d.WAIT else "extra_due"
        with self.write():
            if self.get(key)[field] == deadline:
                return
            self.db.execute(f"UPDATE tasks SET {field}=? WHERE id=?", (deadline, key))
            label = "Срок предоставления документов" if kind == d.WAIT else "Срок дополнительных документов"
            self.event(key, label + " · " + (d.display(deadline) or "снят"))

    def link(self, key, slot, path, *, expected=None):
        if slot not in d.SLOTS:
            raise ValueError("Неизвестный вид документа")
        title, fmt = d.SLOTS[slot]
        if path:
            actual = filetype(path)
            if actual not in ((fmt,) if fmt else ("Word", "PDF")):
                raise ValueError("Выберите файл " + (fmt or "Word или PDF"))
            error = problem(path)
            if error:
                raise ValueError(error)
        with self.write():
            t = self.get(key)
            if slot in ("sed_in", "sed_out") and t["source"] != d.SED:
                raise ValueError("Служебные записки доступны только для СЭД")
            old = t["links"].get(slot, "")
            if expected is not None and old != expected:
                raise ValueError("Ссылка изменилась. Откройте карточку заново.")
            if old == path:
                return
            if path:
                self.db.execute("INSERT OR REPLACE INTO links VALUES(?,?,?)", (key, slot, path))
            else:
                self.db.execute("DELETE FROM links WHERE task=? AND slot=?", (key, slot))
            action = "Убрана ссылка" if not path else "Заменена ссылка" if old else "Добавлена ссылка"
            self.event(key, f"{action} · {title} {fmt}".rstrip())

    def link_act(self, key, path, *, expected=None):
        if path:
            filetype(path)
            error = problem(path)
            if error:
                raise ValueError(error)
        with self.write():
            old = self.get(key)["act_path"]
            if expected is not None and old != expected:
                raise ValueError("Рабочий акт уже выбран. Откройте меню заново.")
            if old == path:
                return
            self.db.execute("UPDATE tasks SET act_path=? WHERE id=?", (path, key))
            text = "Ссылка на акт изменена" if old else "Добавлена ссылка на акт"
            self.event(key, text if path else "Убрана ссылка на акт")

    @staticmethod
    def reminder_time(when):
        if not isinstance(when, datetime) or when.tzinfo is not None:
            raise ValueError("Укажите местное время напоминания")
        return when.isoformat(" ", "minutes")

    def comment(self, key, text, reminder=None, *, draft=None):
        if not text.strip():
            raise ValueError("Введите комментарий")
        with self.write():
            comment_id = self.db.execute("INSERT INTO comments(task,stamp,text) VALUES(?,?,?)",
                                         (key, now(), text.strip())).lastrowid
            self.event(key, "Добавлен комментарий")
            if reminder is not None:
                title, when = reminder
                if not 1 <= len(title.strip()) <= 160:
                    raise ValueError("Укажите действие до 160 символов")
                due = self.reminder_time(when)
                self.db.execute("INSERT INTO reminders(comment_id,title,due) VALUES(?,?,?)",
                                (comment_id, title.strip(), due))
                self.event(key, "Назначено напоминание · " + when.strftime("%d.%m.%Y %H:%M"))

            self._forget(draft)

    def reminders(self):
        return [dict(r) for r in self.db.execute(
            """SELECT r.*, c.task, c.text, t.org, t.name FROM reminders r
               JOIN comments c ON c.id=r.comment_id JOIN tasks t ON t.id=c.task
               ORDER BY r.finished IS NOT NULL, r.finished DESC, r.due, r.id""")]

    def reminder_counts(self, moment):
        return self.db.execute(
            """SELECT count(*), count(CASE WHEN due<=? THEN 1 END) FROM reminders
               WHERE finished IS NULL AND due<?""",
            (self.reminder_time(moment), moment.strftime("%Y-%m-%d") + " 24:00")).fetchone()

    def update_reminder(self, row, action, when=None):
        with self.write():
            current = self.db.execute("""SELECT c.task, r.title FROM reminders r
                JOIN comments c ON c.id=r.comment_id WHERE r.id=?""", (row["id"],)).fetchone()
            if not current or current["task"] != row["task"] or current["title"] != row["title"]:
                raise ValueError("Напоминание изменилось. Обновите список.")
            due, finished = row["due"], row["finished"]
            if action == "finish" and not finished:
                finished = now()
                message = "Напоминание выполнено"
            elif action == "reopen" and finished:
                finished = None
                message = "Напоминание возвращено"
            elif action in ("move", "snooze") and not finished:
                due = self.reminder_time(when)
                message = ("Напоминание отложено" if action == "snooze" else "Напоминание перенесено")
                message += " · " + when.strftime("%d.%m.%Y %H:%M")
            else:
                raise ValueError("Действие недоступно")
            result = self.db.execute("UPDATE reminders SET due=?, finished=? WHERE id=? AND due=? AND finished IS ?",
                                     (due, finished, row["id"], row["due"], row["finished"]))
            if not result.rowcount:
                raise ValueError("Напоминание уже изменено. Откройте «Мой день» заново.")
            self.event(row["task"], message + " · " + row["title"])

    def document(self, key, name, received=None, note="", path="", doc_id=None):
        if not name.strip():
            raise ValueError("Введите название документа")
        if received is not None:
            date.fromisoformat(received)
        with self.write():
            old = next((r for r in self.rows(key, "docs") if r["id"] == doc_id), None)
            if doc_id is not None and not old:
                raise ValueError("Запись документа не найдена")
            fmt = filetype(path)
            if path and (not old or old["path"] != path):
                error = problem(path)
                if error:
                    raise ValueError(error)
            args = (name.strip(), received, note, path, fmt, key)
            if old:
                self.db.execute("UPDATE docs SET name=?,received=?,note=?,path=?,format=? WHERE task=? AND id=?",
                                args + (doc_id,))
            else:
                doc_id = self.db.execute(
                    "INSERT INTO docs(name,received,note,path,format,task) VALUES(?,?,?,?,?,?)", args).lastrowid
            self.event(key, ("Документ изменён · " if old else "Добавлен документ · ") + name)
        return doc_id
