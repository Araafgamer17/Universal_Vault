import sys
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QCloseEvent, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QApplication,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QPlainTextEdit,
    QSizeGrip,
    QVBoxLayout,
    QWidget,
)


class TextEditor(QWidget):
    def __init__(self, file_path=None, master=None):
        self._owns_app = QApplication.instance() is None
        if self._owns_app:
            self.app = QApplication(sys.argv)
        else:
            self.app = QApplication.instance()

        super().__init__(master)

        self.file_path = None
        self._drag_pos = None
        self.setWindowTitle("Universal Vault Text Editor")
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.Window)
        self.resize(900, 600)
        self.setMinimumSize(480, 320)
        self.setAcceptDrops(True)
        self._setup_ui()
        self._setup_shortcuts()

        if file_path:
            self.load_file(file_path)
        self.show()

    def _setup_ui(self):
        self.setStyleSheet(
            """
            QWidget {
                background-color: #000000;
                color: #00FF41;
                font-family: Consolas, monospace;
            }
            QFrame#panel {
                background-color: #0a0a0a;
            }
            QPushButton {
                background-color: #111111;
                color: #00FF41;
                border: none;
                padding: 6px 12px;
                font-size: 12px;
                font-weight: bold;
            }
            QPushButton:hover {
                background-color: #1b1b1b;
            }
            QPushButton:pressed {
                background-color: #00FF41;
                color: #000000;
            }
            QPushButton#exitBtn {
                color: #ff4141;
                background-color: #0a0a0a;
                font-size: 14px;
                padding: 4px 10px;
            }
            QPushButton#exitBtn:hover {
                background-color: #2a0a0a;
            }
            QPlainTextEdit {
                background-color: #000000;
                color: #00FF41;
                border: none;
                selection-background-color: #003366;
                selection-color: #00FF41;
                padding: 10px;
                font-size: 13px;
            }
            QScrollBar:vertical, QScrollBar:horizontal {
                background: #0a0a0a;
            }
            """
        )

        root_layout = QVBoxLayout(self)
        root_layout.setContentsMargins(1, 1, 1, 1)
        root_layout.setSpacing(0)

        self.header = QFrame(self)
        self.header.setObjectName("panel")
        self.header.setFixedHeight(36)
        header_layout = QHBoxLayout(self.header)
        header_layout.setContentsMargins(10, 0, 4, 0)

        self.title_label = QLabel(" ▣ UNIVERSAL VAULT // TEXT EDITOR")
        self.title_label.setStyleSheet(
            "font-weight: bold; font-size: 12px; background: transparent;"
        )
        header_layout.addWidget(self.title_label)
        header_layout.addStretch()

        self.open_btn = QPushButton("OPEN FILE")
        self.open_btn.clicked.connect(self.open_file_dialog)
        header_layout.addWidget(self.open_btn)

        self.save_btn = QPushButton("SAVE")
        self.save_btn.clicked.connect(self.save_file)
        header_layout.addWidget(self.save_btn)

        self.exit_btn = QPushButton("✕")
        self.exit_btn.setObjectName("exitBtn")
        self.exit_btn.clicked.connect(self.close)
        header_layout.addWidget(self.exit_btn)
        root_layout.addWidget(self.header)

        self.editor = QPlainTextEdit(self)
        self.editor.setPlaceholderText("[ BEGIN TYPING ]")
        self.editor.cursorPositionChanged.connect(self._update_status)
        self.editor.document().modificationChanged.connect(self._update_title)
        root_layout.addWidget(self.editor, stretch=1)

        status_panel = QFrame(self)
        status_panel.setObjectName("panel")
        status_layout = QHBoxLayout(status_panel)
        status_layout.setContentsMargins(10, 5, 6, 5)

        self.status_lbl = QLabel("[ UNSAVED DOCUMENT ]")
        self.status_lbl.setStyleSheet("background: transparent; font-size: 11px;")
        status_layout.addWidget(self.status_lbl)
        status_layout.addStretch()

        self.cursor_lbl = QLabel("[ LINE 1, COL 1 ]")
        self.cursor_lbl.setStyleSheet(
            "color: #888888; background: transparent; font-size: 11px;"
        )
        status_layout.addWidget(self.cursor_lbl)
        status_layout.addWidget(QSizeGrip(self))
        root_layout.addWidget(status_panel)

    def _setup_shortcuts(self):
        QShortcut(QKeySequence.StandardKey.Open, self).activated.connect(
            self.open_file_dialog
        )
        QShortcut(QKeySequence.StandardKey.Save, self).activated.connect(self.save_file)
        QShortcut(QKeySequence("Ctrl+Shift+S"), self).activated.connect(
            self.save_file_as
        )
        QShortcut(QKeySequence.StandardKey.New, self).activated.connect(
            self.new_document
        )

    def _update_title(self, *_):
        name = Path(self.file_path).name if self.file_path else "UNTITLED"
        marker = " *" if self.editor.document().isModified() else ""
        self.title_label.setText(f" ▣ UNIVERSAL VAULT // {name.upper()}{marker}")
        self.setWindowTitle(f"{name}{marker} - Universal Vault Text Editor")
        self.status_lbl.setText(
            f"[ {'UNSAVED' if marker else 'READY'} ] {self.file_path or 'NEW DOCUMENT'}"
        )

    def _update_status(self):
        cursor = self.editor.textCursor()
        self.cursor_lbl.setText(
            f"[ LINE {cursor.blockNumber() + 1}, COL {cursor.positionInBlock() + 1} ]"
        )

    def _confirm_discard(self):
        if not self.editor.document().isModified():
            return True

        answer = QMessageBox.question(
            self,
            "Unsaved Changes",
            "Save changes before continuing?",
            QMessageBox.StandardButton.Save
            | QMessageBox.StandardButton.Discard
            | QMessageBox.StandardButton.Cancel,
            QMessageBox.StandardButton.Save,
        )
        if answer == QMessageBox.StandardButton.Save:
            self.save_file()
            return not self.editor.document().isModified()
        return answer == QMessageBox.StandardButton.Discard

    def new_document(self):
        if not self._confirm_discard():
            return
        self.file_path = None
        self.editor.clear()
        self.editor.document().setModified(False)
        self._update_title()

    def open_file_dialog(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "Open Text File", "", "Text Files (*);;All Files (*.*)"
        )
        if path:
            self.load_file(path)

    def load_file(self, path):
        if not self._confirm_discard():
            return
        try:
            content = Path(path).read_text(encoding="utf-8-sig")
        except (OSError, UnicodeError) as error:
            QMessageBox.critical(self, "OPEN ERROR", str(error))
            return

        self.file_path = str(Path(path))
        self.editor.setPlainText(content)
        self.editor.document().setModified(False)
        self._update_title()
        self._update_status()

    def save_file(self):
        if not self.file_path:
            self.save_file_as()
            return
        self._write_file(self.file_path)

    def save_file_as(self):
        path, _ = QFileDialog.getSaveFileName(
            self, "Save Text File", self.file_path or "", "Text Files (*);;All Files (*.*)"
        )
        if path:
            self._write_file(path)

    def _write_file(self, path):
        try:
            Path(path).write_text(self.editor.toPlainText(), encoding="utf-8")
        except OSError as error:
            QMessageBox.critical(self, "SAVE ERROR", str(error))
            return

        self.file_path = str(Path(path))
        self.editor.document().setModified(False)
        self._update_title()

    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dropEvent(self, event):
        urls = event.mimeData().urls()
        if urls and urls[0].isLocalFile():
            self.load_file(urls[0].toLocalFile())

    def mousePressEvent(self, event):
        if (
            event.button() == Qt.MouseButton.LeftButton
            and event.position().y() <= self.header.height()
        ):
            self._drag_pos = (
                event.globalPosition().toPoint() - self.frameGeometry().topLeft()
            )
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self._drag_pos is not None and (event.buttons() & Qt.MouseButton.LeftButton):
            self.move(event.globalPosition().toPoint() - self._drag_pos)
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        self._drag_pos = None
        super().mouseReleaseEvent(event)

    def closeEvent(self, event: QCloseEvent):
        if self._confirm_discard():
            event.accept()
        else:
            event.ignore()

    def run(self):
        if self._owns_app:
            sys.exit(self.app.exec())


if __name__ == "__main__":
    initial_file = sys.argv[1] if len(sys.argv) > 1 else None
    editor = TextEditor(file_path=initial_file)
    editor.run()
