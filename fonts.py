from pathlib import Path
from PySide2.QtGui import QFontDatabase, QFont
from PySide2.QtWidgets import QApplication

ASSETS = Path(__file__).resolve().parent / "assets"


def load_fonts():
    for style in ("Regular", "Medium", "SemiBold", "Bold"):
        font_id = QFontDatabase.addApplicationFont(str(ASSETS / f"NotoSans-{style}.ttf"))
        if font_id < 0 or not any(name.startswith("Noto Sans") for name in QFontDatabase.applicationFontFamilies(font_id)):
            raise RuntimeError(f"Не удалось загрузить Noto Sans {style}")
    font = QFont("Noto Sans")
    font.setPixelSize(13)
    QApplication.setFont(font)
