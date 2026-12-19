"""Палитра профиля. Стили хранятся в исходных цветах макета для переключения без потери ввода."""
import re
from PySide2.QtWidgets import QApplication
import domain as d

KEYS = "white #182736 #647282 #f4f7fa #dfe5eb #285fd4 #245e4f #9c6413 #b43d43 #edf3ff #e8f3ed #fceef0 #fff4de #d9d9d9 #194ba9 #164336 #757575 #2c2c2c".split()
DARK = "#1e2836 #edf4fe #b6c4d6 #131b26 #435168 #94b9ff #83dcb7 #ffd182 #ff9aab #263e62 #1a413b #512b39 #473b29 #52627a #b1ccff #aeebd3 #a7b5c3 #3561aa".split()
SAGE = "#fffef8 #233c38 #586c64 #eff3ea #ccd9cb #326452 #85512c #8c4f18 #a73538 #e1eee3 #f4e8d9 #f8e3df #ffecca #becdc3 #234837 #643819 #64766c #326452".split()
COLORS = {d.THEMES[0]: {}, d.THEMES[1]: dict(zip(KEYS, DARK)), d.THEMES[2]: dict(zip(KEYS, SAGE))}
_current = {}
pattern = re.compile(r"#[a-fA-F0-9]{6}\b|\bwhite\b")


def color(value):
    return _current.get(value, value)


def css(text):
    if not _current:
        return text
    # In dark mode buttons use ink on a light accent instead of the usual white text.
    if _current is COLORS[d.THEMES[1]]:
        text = text.replace("color:white;", "color:#112039;")
    return pattern.sub(lambda match: color(match.group()), text)


def style(item, text):
    item.cfr_style = text
    item.setStyleSheet(css(text))


def apply(theme):
    from widgets import STYLE
    global _current
    _current = COLORS[theme]
    app = QApplication.instance()
    app.setStyleSheet(css(STYLE))
    for widget in app.allWidgets():
        if hasattr(widget, "cfr_style"):
            widget.setStyleSheet(css(widget.cfr_style))
        widget.update()
