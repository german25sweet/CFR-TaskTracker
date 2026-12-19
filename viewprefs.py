"""Display preferences belong to one local profile, independently of case data."""
import json
import os
from pathlib import Path
from tempfile import NamedTemporaryFile

SCALES = (90, 100, 110, 120, 130)
COLUMNS = 6


class ViewPreferences:
    def __init__(self, path):
        self.path = Path(path).with_suffix(".view.json")
        self.tables = {}
        self.scale = 100
        self.compact = False
        try:
            if self.path.stat().st_size > 65536:
                return
            values = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError, RecursionError):
            return
        if not isinstance(values, dict):
            return
        scale = values.get("scale")
        if type(scale) is int and scale in SCALES:
            self.scale = scale
        self.compact = values.get("compact") is True
        for key in ("active", "completed"):
            table = values.get(key)
            if not isinstance(table, dict):
                continue
            order = table.get("order")
            widths = table.get("widths")
            if (isinstance(order, list) and all(type(i) is int for i in order)
                    and sorted(order) == list(range(COLUMNS))
                    and isinstance(widths, list) and len(widths) == COLUMNS
                    and all(type(w) is int and 60 <= w <= 4096 for w in widths)):
                self.tables[key] = dict(order=order, widths=widths)

    def snapshot(self):
        if not self.path.exists():
            return None
        if self.path.stat().st_size > 65536:
            raise OSError("Файл настроек вида повреждён. Сохраните его копию и переместите из папки профиля.")
        return self.path.read_bytes()

    def restore(self, data):
        if data is None:
            self.path.unlink(missing_ok=True)
        else:
            self._write(data)

    def save(self):
        payload = dict(self.tables, scale=self.scale, compact=self.compact)
        self._write(json.dumps(payload).encode("utf-8"))

    def _write(self, data):
        tmp = None
        try:
            with NamedTemporaryFile(dir=self.path.parent, delete=False) as f:
                tmp = Path(f.name)
                f.write(data)
            os.replace(tmp, self.path)
        finally:
            if tmp:
                tmp.unlink(missing_ok=True)
