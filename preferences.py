import sqlite3
from PySide2.QtWidgets import (QDialog, QComboBox, QPlainTextEdit, QVBoxLayout, QHBoxLayout, QGridLayout, QWidget,
                               QTabWidget, QCheckBox, QScrollArea,
                               QLabel, QMessageBox, QApplication)
from PySide2.QtCore import Qt
from viewprefs import SCALES
import domain as d
import palette
from widgets import font, button, RED


class Settings(QDialog):
    def __init__(self, owner):
        super().__init__(owner)
        self.db = owner.db
        self.setWindowTitle("CFR · Настройки")
        self.owner = owner
        theme, source, routes = self.db.preferences()
        self.setFont(font(13))
        screen = QApplication.primaryScreen().availableGeometry()
        self.resize(min(740, screen.width()-32), min(510, screen.height()-60))
        root = QVBoxLayout(self)
        root.setContentsMargins(20, 16, 20, 18)
        title = QLabel("Настройки", self)
        title.setFont(font(23, 63))
        heading = QHBoxLayout()
        heading.addWidget(title)
        heading.addStretch()
        heading.addWidget(QLabel("Учебный профиль" if owner.demo else "Рабочий профиль"))
        root.addLayout(heading)
        self.tabs = QTabWidget()
        root.addWidget(self.tabs)
        palette.style(self.tabs, """
            QTabWidget::pane {border:1px solid #dfe5eb; background:white;}
            QTabBar::tab {background:#f4f7fa;padding:10px 20px;color:#647282;}
            QTabBar::tab:selected {background:#edf3ff;color:#285fd4;border-bottom:2px solid #285fd4;}
        """)
        appearance = QWidget()
        layout = QGridLayout(appearance)
        layout.setContentsMargins(18, 12, 18, 12)
        layout.setHorizontalSpacing(20)
        layout.setColumnStretch(0, 1)
        layout.setColumnStretch(1, 1)
        self.section(appearance, "Внешний вид")
        self.theme = self.choice(layout, "Тема", 0, 0, d.THEMES, theme)
        self.scale = self.choice(layout, "Масштаб текста", 0, 1,
                                 [f"{i} %" for i in SCALES], f"{self.db.view.scale} %")
        self.density = self.choice(layout, "Строки реестра", 2, 0, ["Обычные", "Компактные"],
                                   "Компактные" if self.db.view.compact else "Обычные")
        self.preview = QLabel("Подготовка акта")
        palette.style(self.preview, "background:#edf3ff;color:#285fd4;padding:8px;border-radius:6px;")
        layout.addWidget(self.preview, 3, 1)
        self.scale.currentIndexChanged.connect(self.update_preview)
        self.update_preview()
        tip = QLabel("Масштаб изменится при следующем запуске. При увеличении текста вырастут и элементы управления. Остальные настройки применятся сразу.")
        tip.setWordWrap(True)
        layout.addWidget(tip, 4, 0, 1, 2)
        hint = QLabel("В реестре перетащите заголовок, чтобы переместить столбец, или его границу, чтобы изменить ширину.")
        hint.setWordWrap(True)
        layout.addWidget(hint, 5, 0, 1, 2)
        self.columns = QCheckBox("Сбросить ширину и порядок столбцов обоих списков")
        layout.addWidget(self.columns, 6, 0, 1, 2)
        workflows = QWidget()
        layout = QGridLayout(workflows)
        layout.setContentsMargins(18, 12, 18, 12)
        self.section(workflows, "Новые задания и этапы")
        self.source = self.choice(layout, "Источник нового задания", 0, 0, [d.PPP, d.SED], source)
        hint = QLabel("До 12 дополнительных этапов на маршрут, по одному в строке. Они идут после подписей, перед отправкой акта. Изменения действуют только для новых форм.")
        hint.setWordWrap(True)
        layout.addWidget(hint, 2, 0, 1, 2)
        self.routes = {}
        for col, src in enumerate((d.PPP, d.SED)):
            layout.addWidget(QLabel(f"{src}   ·   базовых действий 13"), 3, col)
            editor = QPlainTextEdit()
            layout.addWidget(editor, 4, col)
            editor.setAccessibleName("Дополнительные этапы " + src)
            editor.setFont(font(13))
            editor.setPlaceholderText("Например, сверить реквизиты")
            editor.setPlainText("\n".join(routes[src]))
            self.routes[src] = editor
        self.message = QLabel()
        self.message.setWordWrap(True)
        self.message.hide()
        root.addWidget(self.message)
        actions = QHBoxLayout()
        root.addLayout(actions)
        for text, width, slot, kind in (("Вернуть исходные", 162, self.reset, "link"),
                                        ("Отмена", 116, self.reject, "border"),
                                        ("Сохранить", 139, self.save, "primary")):
            b = button(self, text, 0, 0, width, 38, slot, kind)
            b.setFixedSize(width, 38)
            actions.addWidget(b)
            if kind == "link":
                actions.addStretch()

    def section(self, page, title):
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        page.setMinimumSize(440, 290)
        palette.style(page, "QWidget#section {background:white;}")
        page.setObjectName("section")
        scroll.setWidget(page)
        self.tabs.addTab(scroll, title)

    def update_preview(self):
        scale = SCALES[self.scale.currentIndex()]
        self.preview.setFont(font(round(13*scale/self.owner.resize_mode), 63))

    def choice(self, layout, name, row, col, items, current):
        layout.addWidget(QLabel(name), row, col)
        box = QComboBox()
        box.addItems(items)
        box.setCurrentText(current)
        box.setAccessibleName(name)
        layout.addWidget(box, row+1, col)
        return box

    def reset(self):
        if self.tabs.currentIndex():
            self.source.setCurrentIndex(0)
            for editor in self.routes.values():
                editor.clear()
            return
        self.scale.setCurrentIndex(1)
        self.density.setCurrentIndex(0)
        self.columns.setChecked(True)
        self.theme.setCurrentIndex(0)

    def save(self):
        routes = {k: [line.strip() for line in editor.toPlainText().splitlines() if line.strip()]
                  for k, editor in self.routes.items()}
        theme = self.theme.currentText()
        try:
            before = self.db.preferences()
            view = self.db.view
            old = view.scale, view.compact, view.tables
            view.scale = SCALES[self.scale.currentIndex()]
            view.compact = self.density.currentIndex() == 1
            if self.columns.isChecked():
                view.tables = {}
            try:
                changed = (view.scale, view.compact, view.tables) != old
                current = theme, self.source.currentText(), routes
                if before != current:
                    self.db.configure(*current, save_view=changed)
                elif changed:
                    view.save()
            except Exception:
                view.scale, view.compact, view.tables = old
                raise
        except (ValueError, OSError, sqlite3.Error) as exc:
            self.message.show()
            self.message.setText("Не удалось сохранить настройки. Проверьте доступ к журналу." if isinstance(exc, sqlite3.Error) else str(exc))
            palette.style(self.message, "color:" + RED)
            return
        palette.apply(theme)
        for i in range(self.owner.count()):
            page = self.owner.widget(i).widget()
            if hasattr(page, "restore_layout"):
                page.restore_layout()
        self.accept()


class ExtraSteps(QDialog):
    def __init__(self, owner):
        super().__init__(owner)
        self.setWindowTitle("Дополнительные этапы")
        self.setFont(font(13))
        self.owner = owner
        self.changed = False
        layout = QVBoxLayout(self)
        layout.setContentsMargins(22, 16, 22, 18)
        title = QLabel("Дополнительные этапы", self)
        title.setFont(font(19, 63))
        layout.addWidget(title)
        layout.addWidget(QLabel("После двух подписей акта выполните действия по порядку.", self))
        from widgets import scroll
        self.view, self.listing = scroll(self, 0, 0, 625, 200)
        layout.addWidget(self.view)
        self.view.setMinimumSize(622, 108)
        self.controls = {}
        self.resize(690, min(180+len(d.extras(owner.task))*52,
                             QApplication.primaryScreen().availableGeometry().height()-65))
        for i, name in d.extras(owner.task).items():
            b = button(self.listing, "", 0, 52*(i-1001), 598, 47,
                       lambda step=i: self.toggle(step), "border")
            b.setToolTip(name)
            self.controls[i] = b
        self.listing.resize(600, len(self.controls)*52)
        self.status = QLabel(self)
        self.status.setTextFormat(Qt.PlainText)
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        close = button(self, "Готово", 0, 0, 130, 36, self.accept, "primary")
        close.setFixedSize(130, 36)
        layout.addWidget(close, 0, Qt.AlignRight)
        self.draw()

    def draw(self):
        t = self.owner.db.get(self.owner.key)
        complete = 0
        for i, b in self.controls.items():
            checked = i in t["marks"]
            complete += checked
            text = ("✓  " if checked else "") + str(i-1000) + ". " + d.name(t, i)
            b.setText(b.fontMetrics().elidedText(text, Qt.ElideRight, 570).replace("&", "&&"))
            b.setEnabled(checked or not d.missing(t, i))
        self.status.setText(f"Выполнено {complete} из {len(self.controls)}. Отметки сохраняются сразу.")

    def toggle(self, step):
        db, key = self.owner.db, self.owner.key
        task = db.get(key)
        remove = step in task["marks"]
        affected = d.cascade(task, step) if remove else []
        if len(affected) > 1:
            question = "Снять вместе следующие отметки?\n\n" + "\n".join(d.name(task, i) for i in affected)
            if QMessageBox.question(self, "Исправление", question, QMessageBox.Yes | QMessageBox.No,
                                    QMessageBox.No) != QMessageBox.Yes:
                return
        db.toggle(key, step, remove=remove, confirmed=affected)
        self.changed = True
        self.draw()
