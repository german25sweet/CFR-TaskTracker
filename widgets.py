"""Стандартные элементы и метрики выбранного макета Figma."""
import re

from palette import style, color
from fonts import ASSETS
from PySide2.QtCore import Qt, QDate, QLocale
from PySide2.QtGui import QFont, QFontMetrics, QIcon, QColor, QTextCharFormat, QKeySequence
from PySide2.QtWidgets import (QFrame, QLabel, QPushButton, QLineEdit, QMessageBox,
                               QHBoxLayout, QWidget, QScrollArea, QCalendarWidget,
                               QDialog, QVBoxLayout, QToolButton, QApplication)

INK, MUTED, BG, BORDER = "#182736", "#647282", "#f4f7fa", "#dfe5eb"
BLUE, GREEN, AMBER, RED = "#285fd4", "#245e4f", "#9c6413", "#b43d43"
PALE = {BLUE: "#edf3ff", GREEN: "#e8f3ed", RED: "#fceef0", AMBER: "#fff4de", MUTED: BG}
LEFT = Qt.AlignLeft | Qt.AlignVCenter
RIGHT = Qt.AlignRight | Qt.AlignVCenter
STYLE = f"""
QWidget {{ color:{INK}; }}
QWidget#page {{background:{BG};}}
QLineEdit, QPlainTextEdit {{background:white; border:1px solid #d9d9d9; border-radius:8px;
 padding:0px 15px; selection-background-color:{BLUE};}}
QLineEdit:focus, QPlainTextEdit:focus {{border:1px solid {BLUE};}}
QToolTip, QMenu {{background:white; color:{INK}; border:1px solid {BORDER}; padding:5px;}}
QMenu::item {{padding:7px 12px;}}
QMenu::item:selected {{background:{PALE[BLUE]};color:{BLUE};}}
QToolTip {{ background-color:white; color:{INK}; }}
QComboBox {{background:white; border:1px solid {BORDER}; padding:6px; border-radius:5px;}}
QComboBox QAbstractItemView {{background:white; selection-background-color:{PALE[BLUE]}; selection-color:{INK};}}
QScrollArea, QListView {{border:0; background:white;}}
QMessageBox, QDialog {{ background:white; }}
QMessageBox QPushButton, QDialogButtonBox QPushButton {{min-width:80px;padding:7px 12px;
 background:white; color:{INK}; border:1px solid {BORDER}; border-radius:5px;}}
QMessageBox QPushButton:focus, QMessageBox QPushButton:default {{border-color:{BLUE};}}
QMessageBox QPushButton:hover, QDialogButtonBox QPushButton:hover {{background:{PALE[BLUE]};}}
"""


_text_scale = 1.0


def text_scale(percent):
    # Qt 5 clips some child widgets at a device ratio below one.
    global _text_scale
    _text_scale = min(percent, 100) / 100


def font(px=13, weight=50):
    f = QFont("Noto Sans")
    f.setPixelSize(round(px * _text_scale))
    f.setWeight(weight)
    f.setHintingPreference(QFont.PreferNoHinting)
    return f


def put(widget, x, y, w, h):
    widget.setGeometry(x, y, w, h)
    return widget


def box(parent, x, y, w, h, color="white", radius=8, border=True):
    frame = put(QFrame(parent), x, y, w, h)
    frame.setObjectName("surface")
    edge = f"1px solid {BORDER}" if border else "0"
    style(frame, f"QFrame#surface {{background:{color};border:{edge};border-radius:{radius}px;}}")
    return frame


def label(parent, text, x, y, w, h=20, px=13, color=INK, weight=50, align=LEFT, wrap=False):
    item = put(QLabel(parent), x, y, w, h)
    item.setTextFormat(Qt.PlainText)
    item.setFont(font(px, weight))
    item.setAlignment(align)
    style(item, f"color:{color}; background:transparent; border:none;")
    item.setWordWrap(wrap)
    item.setToolTip(text)
    if not wrap and "\n" not in text:
        text = QFontMetrics(item.font()).elidedText(text, Qt.ElideRight, w)
    item.setText(text)
    return item


def tag(parent, text, x, y, color=BLUE, width=None):
    width = width or (QFontMetrics(font(11, 63)).horizontalAdvance(text) + 17)
    item = label(parent, text, x, y, width, 24, 11, color, 63, Qt.AlignCenter)
    style(item, f"color:{color}; background:{PALE[color]}; border-radius:4px;")
    return item


def appearance(button, kind, color=BLUE):
    background = color if kind == "primary" else "white" if kind == "border" else "transparent"
    ink = "white" if kind == "primary" else INK if kind == "border" else color
    line = BORDER if kind == "border" else "transparent"
    hover = "#194ba9" if color == BLUE else "#164336"
    style(button, f"""
        QPushButton {{color:{ink};background:{background}; border-radius:6px; border:1px solid {line};}}
        QPushButton:hover {{background:{hover if kind == 'primary' else PALE.get(color, BG)};}}
        QPushButton:pressed {{border-color:{INK};}}
        QPushButton:focus {{border:1px dotted {'white' if kind == 'primary' else BLUE};}}
        QPushButton:disabled {{color:{MUTED}; background:{BG};}}""")


def button(parent, text, x, y, w, h, callback, kind="link", color=BLUE, px=13, cls=QPushButton):
    b = put(cls(text, parent), x, y, w, h)
    b.setAutoDefault(False)
    b.setFont(font(px, 63))
    b.setCursor(Qt.PointingHandCursor)
    appearance(b, kind, color)
    b.clicked.connect(lambda checked=False: callback())
    return b


class DateField(QLineEdit):
    def __init__(self, parent):
        super().__init__(parent)
        self.pick = button(self, "", 0, 0, 32, 30, self.calendar)
        self.pick.setIcon(QIcon(str(ASSETS / "calendar.svg")))
        self.pick.setToolTip("Выбрать дату · Alt+↓")
        self.setTextMargins(0, 0, 23, 0)
        self.following = None
        self.week = label(self, "", 0, 0, 100, 24, 12, MUTED)
        self.week.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.textChanged.connect(self.format_date)
        self.textChanged.connect(self.weekday)
        self.textEdited.connect(self.advance)
        self.weekday()

    def weekday(self, *_):
        day = QDate.fromString(self.text(), "dd.MM.yyyy")
        name = QLocale(QLocale.Russian).dayName(day.dayOfWeek()).capitalize() if day.isValid() else ""
        self.setToolTip(self.text() + " · " + name if name else "Можно ввести 8 цифр без точек")
        x = self.fontMetrics().horizontalAdvance(self.text()) + 26
        space = self.width() - 38 - x
        text = "· " + name
        if self.week.fontMetrics().horizontalAdvance(text) > space:
            text = QLocale(QLocale.Russian).dayName(day.dayOfWeek(), QLocale.ShortFormat).capitalize() if name else ""
        self.week.setGeometry(x, 0, max(0, space), self.height())
        self.week.setText(text if name and self.week.fontMetrics().horizontalAdvance(text) <= space else "")

    def advance(self, text):
        if self.following is None or not self.hasFocus() or self.cursorPosition() != len(text):
            return
        if re.fullmatch(r"[0-9]{8}", text):
            text = text[:2] + "." + text[2:4] + "." + text[4:]
        if QDate.fromString(text, "dd.MM.yyyy").isValid():
            self.following.setFocus(Qt.TabFocusReason)
            self.following.selectAll()

    def format_date(self, text):
        # Keep malformed input visible for validation. Never guess a missing digit.
        pos = self.cursorPosition()
        digits = text.replace(".", "")
        # While replacing a selection across dots, leave the untouched suffix alone.
        if pos < len(text) and len(digits) != 8:
            return
        if not re.fullmatch(r"[0-9]{2}\.?(?:[0-9]?|[0-9]{2}\.?[0-9]{0,4})", text):
            return
        formatted = digits[:2] + "." + digits[2:4]
        if len(digits) >= 4:
            formatted += "." + digits[4:]
        if formatted == text:
            if text[pos:pos+1] == ".":
                self.setCursorPosition(pos + 1)
        elif pos == len(text) and formatted == text + ".":
            self.insert(".")
        else:
            count = len(text[:pos].replace(".", ""))
            self.setText(formatted)
            self.setCursorPosition(count + (count >= 2) + (count >= 4))

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.pick.move(self.width()-36, (self.height()-30)//2)
        self.weekday()

    def keyPressEvent(self, event):
        if event.key() == Qt.Key_Down and event.modifiers() & Qt.AltModifier:
            self.calendar()
            return
        if event.matches(QKeySequence.Paste) and not self.isReadOnly() and self.selectedText() == self.text():
            value = QApplication.clipboard().text().strip()
            if re.fullmatch(r"[0-9]{8}", value):
                # Insert once so Undo returns the original selection in one step.
                self.insert(value[:2] + "." + value[2:4] + "." + value[4:])
                return
        if not self.hasSelectedText() and not event.modifiers() & (Qt.ControlModifier | Qt.AltModifier):
            pos, text = self.cursorPosition(), self.text()
            if pos and text[pos-1] == ".":
                if event.text() == ".":
                    return
                if event.key() == Qt.Key_Backspace and pos >= 2:
                    self.setSelection(pos-2, 2 if pos == len(text) else 1)
            if event.key() == Qt.Key_Delete and text[pos:pos+1] == ".":
                self.setCursorPosition(pos + 1)
        super().keyPressEvent(event)

    def calendar(self):
        dlg = QDialog(self)
        dlg.setWindowTitle(self.accessibleName().rstrip(" *"))
        dlg.setFont(font(13))
        layout = QVBoxLayout(dlg)
        layout.setContentsMargins(14, 14, 14, 14)
        cal = QCalendarWidget()
        cal.setLocale(QLocale(QLocale.Russian, QLocale.Russia))
        cal.setFirstDayOfWeek(Qt.Monday)
        weekend = QTextCharFormat()
        weekend.setForeground(QColor(color(RED)))
        for day in (Qt.Saturday, Qt.Sunday):
            cal.setWeekdayTextFormat(day, weekend)
        for key, arrow in (("prev", Qt.LeftArrow), ("next", Qt.RightArrow)):
            change = cal.findChild(QToolButton, "qt_calendar_" + key + "month")
            if change:
                change.setArrowType(arrow)
        cal.setVerticalHeaderFormat(QCalendarWidget.NoVerticalHeader)
        cal.setMinimumWidth(316)
        cal.setMinimumDate(QDate(1, 1, 1))
        value = QDate.fromString(self.text().strip(), "dd.MM.yyyy")
        cal.setSelectedDate(value if value.isValid() else QDate.currentDate())
        layout.addWidget(cal)
        style(cal, """
            QCalendarWidget QWidget#qt_calendar_navigationbar {background:#edf3ff;}
            QCalendarWidget QToolButton {background:transparent;color:#285fd4;padding:6px;border:none;}
            QCalendarWidget QToolButton:hover {background:#dfe5eb;}
            QCalendarWidget QTableView {background:white;color:#182736;alternate-background-color:#f4f7fa;
                selection-background-color:#285fd4;selection-color:white;outline:0;}
        """)
        actions = QHBoxLayout()
        layout.addLayout(actions)
        for text, callback in (("Сегодня", lambda: cal.setSelectedDate(QDate.currentDate())),
                               ("Отмена", dlg.reject), ("Выбрать", dlg.accept)):
            b = button(dlg, text, 0, 0, 98, 36, callback, "primary" if text == "Выбрать" else "link")
            b.setFixedHeight(36)
            actions.addWidget(b)
        cal.activated.connect(lambda _: dlg.accept())
        cal.setFocus()
        if dlg.exec_():
            self.setText(cal.selectedDate().toString("dd.MM.yyyy"))
        dlg.deleteLater()
        self.setFocus()


def entry(parent, name, x, y, w, value="", placeholder="", cls=QLineEdit, h=46):
    if placeholder == "ДД.ММ.ГГГГ":
        cls = DateField
    e = put(cls(parent), x, y, w, h)
    e.setAccessibleName(name)
    if isinstance(e, DateField):
        e.pick.setAccessibleName('Календарь · ' + name)
    e.setFont(font(14))
    e.setPlaceholderText(placeholder)
    e.setText(value)
    return e


def bar(parent, x, y, w, fraction, color=BLUE):
    track = box(parent, x, y, w, 6, BORDER, 3, False)
    fill = box(parent, x, y, round(w * fraction), 6, color, 3, False) if fraction else None
    return track, fill


def discard(parent):
    return QMessageBox.question(parent, "Несохранённые изменения",
        "Выйти без сохранения изменений?", QMessageBox.Yes | QMessageBox.No, QMessageBox.No) == QMessageBox.Yes


def scroll(parent, x, y, w, h):
    view = put(QScrollArea(parent), x, y, w, h)
    view.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
    content = QWidget()
    style(content, "background:white;")
    view.setWidget(content)
    return view, content


class Page(QWidget):
    def __init__(self, app, completed=False):
        super().__init__()
        self.setObjectName("page")
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.setMinimumSize(720, 740)
        self.app = app
        self.db = app.db
        self.head = head = box(self, 0, 0, 1366, 64, "white", 0, False)
        color = GREEN if completed else BLUE
        layout = QHBoxLayout(head)
        layout.setContentsMargins(24, 0, 24, 0)
        layout.setSpacing(16)
        layout.addWidget(label(head, "CFR", 0, 0, 42, 34, 22, color, 75))
        self.caption = label(head, "Контроль заданий", 0, 0, 220, 30, 14, INK, 57)
        layout.addWidget(self.caption)
        layout.addStretch()
        self.nav = []
        for i, (text, width, callback) in enumerate((
                ("В работе", 152, lambda: app.registry(False)),
                ("Завершённые", 184, lambda: app.registry(True)),
                ("Создать задание", 170, lambda: app.form()))):
            b = button(head, text, 0, 0, width, 36, callback,
                       "primary" if i in (completed, 2) else "link", color)
            b.setFixedSize(width, 36 if i == 2 else 34)
            layout.addWidget(b)
            self.nav.append(b)
        self.counts()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        width = self.width()
        self.head.resize(width, 64)
        self.caption.setVisible(width >= 840)
        self.arrange(width)

    def arrange(self, width):
        pass

    def counts(self):
        counts = dict(self.db.db.execute("SELECT finished IS NOT NULL, count(*) FROM tasks GROUP BY 1"))
        for index, name in enumerate(("В работе", "Завершённые")):
            self.nav[index].setText(f"{name}  {counts.get(index, 0)}")

    def dirty(self):
        return False

    def leave(self):
        return not self.dirty() or discard(self)

    def back(self):
        self.app.registry(self.app.completed)
