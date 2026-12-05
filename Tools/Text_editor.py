import sys
from pathlib import Path

from PySide6.QtCore import QRegularExpression, Qt, Signal
from PySide6.QtGui import (
    QColor,
    QCloseEvent,
    QKeySequence,
    QShortcut,
    QSyntaxHighlighter,
    QTextCharFormat,
)
from PySide6.QtWidgets import (
    QApplication,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QPlainTextEdit,
    QSizePolicy,
    QSizeGrip,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)


class _CodeSyntaxHighlighter(QSyntaxHighlighter):
    _CODE_EXTENSIONS = {
        ".py", ".pyi", ".pyw", ".js", ".jsx", ".ts", ".tsx", ".html", ".htm",
        ".css", ".json", ".yaml", ".yml", ".toml", ".sql", ".sh", ".bat",
        ".ps1", ".c", ".h", ".cpp", ".java", ".cs", ".go", ".rs", ".php",
        ".rb", ".swift", ".kt", ".kts",
    }
    _HASH_COMMENT_EXTENSIONS = {
        ".py", ".pyi", ".pyw", ".yaml", ".yml", ".toml", ".ini", ".sh",
        ".bat", ".ps1", ".rb",
    }
    _SLASH_COMMENT_EXTENSIONS = {
        ".js", ".jsx", ".ts", ".tsx", ".css", ".c", ".h", ".cpp", ".java",
        ".cs", ".go", ".rs", ".php", ".swift", ".kt", ".kts",
    }
    _PYTHON_EXTENSIONS = {".py", ".pyi", ".pyw"}
    _BLOCK_COMMENT_STATE = 3
    _HTML_COMMENT_STATE = 4
    _TRIPLE_SINGLE_STATE = 5
    _TRIPLE_DOUBLE_STATE = 6

    def __init__(self, document, extension):
        super().__init__(document)
        self.extension = extension.lower()
        self._formats = {}
        self._add_format("keyword", "#ff79c6", bold=True)
        self._add_format("literal", "#569cd6", bold=True)
        self._add_format("number", "#b5cea8")
        self._add_format("function", "#dcdcaa")
        self._add_format("type", "#4ec9b0")
        self._add_format("string", "#ce9178")
        self._add_format("comment", "#6a9955", italic=True)
        self._rules = [
            (
                r"\b(?:and|as|assert|async|await|break|case|catch|class|const|"
                r"continue|def|delete|do|elif|else|except|export|extends|finally|"
                r"for|from|func|function|global|if|implements|import|in|interface|"
                r"is|lambda|let|match|namespace|new|nonlocal|not|or|package|"
                r"pass|private|protected|public|raise|return|self|static|struct|"
                r"super|switch|this|throw|try|type|var|while|with|yield)\b",
                "keyword",
            ),
            (
                r"\b(?:False|None|NULL|True|false|null|true|undefined|NaN)\b",
                "literal",
            ),
            (r"\b(?:0[xX][0-9A-Fa-f]+|\d+(?:\.\d+)?)\b", "number"),
            (r"\b[A-Za-z_]\w*(?=\s*\()", "function"),
            (r"\b[A-Z][A-Za-z_0-9]*\b", "type"),
        ]

    def _add_format(self, name, color, bold=False, italic=False):
        text_format = QTextCharFormat()
        text_format.setForeground(QColor(color))
        if bold:
            text_format.setFontWeight(700)
        if italic:
            text_format.setFontItalic(True)
        self._formats[name] = text_format

    def _apply_pattern(self, text, pattern, name):
        matches = QRegularExpression(pattern).globalMatch(text)
        while matches.hasNext():
            match = matches.next()
            self.setFormat(match.capturedStart(), match.capturedLength(), self._formats[name])

    def highlightBlock(self, text):
        for pattern, name in self._rules:
            self._apply_pattern(text, pattern, name)

        self.setCurrentBlockState(0)
        index = 0
        previous_state = self.previousBlockState()
        if previous_state in {
            self._BLOCK_COMMENT_STATE,
            self._HTML_COMMENT_STATE,
            self._TRIPLE_SINGLE_STATE,
            self._TRIPLE_DOUBLE_STATE,
        }:
            delimiter, format_name = {
                self._BLOCK_COMMENT_STATE: ("*/", "comment"),
                self._HTML_COMMENT_STATE: ("-->", "comment"),
                self._TRIPLE_SINGLE_STATE: ("'''", "string"),
                self._TRIPLE_DOUBLE_STATE: ('"""', "string"),
            }[previous_state]
            close = text.find(delimiter)
            if close < 0:
                self.setFormat(0, len(text), self._formats[format_name])
                self.setCurrentBlockState(previous_state)
                return
            index = close + len(delimiter)
            self.setFormat(0, index, self._formats[format_name])

        while index < len(text):
            if self.extension in self._SLASH_COMMENT_EXTENSIONS and text.startswith("/*", index):
                close = text.find("*/", index + 2)
                if close < 0:
                    self.setFormat(index, len(text) - index, self._formats["comment"])
                    self.setCurrentBlockState(self._BLOCK_COMMENT_STATE)
                    return
                end = close + 2
                self.setFormat(index, end - index, self._formats["comment"])
                index = end
                continue

            if self.extension in {".html", ".htm"} and text.startswith("<!--", index):
                close = text.find("-->", index + 4)
                if close < 0:
                    self.setFormat(index, len(text) - index, self._formats["comment"])
                    self.setCurrentBlockState(self._HTML_COMMENT_STATE)
                    return
                end = close + 3
                self.setFormat(index, end - index, self._formats["comment"])
                index = end
                continue

            quote = text[index]
            if quote in {"'", '"', "`"}:
                delimiter = quote
                if (
                    self.extension in self._PYTHON_EXTENSIONS
                    and quote in {"'", '"'}
                    and text.startswith(quote * 3, index)
                ):
                    delimiter = quote * 3
                end = index + len(delimiter)
                closed = False
                while end < len(text):
                    if text.startswith(delimiter, end) and (
                        end == 0 or text[end - 1] != "\\"
                    ):
                        end += len(delimiter)
                        closed = True
                        break
                    if len(delimiter) == 1 and text[end] == "\\":
                        end += 2
                    else:
                        end += 1
                self.setFormat(index, min(end, len(text)) - index, self._formats["string"])
                if len(delimiter) == 3 and not closed:
                    state = (
                        self._TRIPLE_SINGLE_STATE
                        if delimiter == "'''"
                        else self._TRIPLE_DOUBLE_STATE
                    )
                    self.setCurrentBlockState(state)
                    return
                index = end
                continue

            if self.extension in self._HASH_COMMENT_EXTENSIONS and quote == "#":
                self.setFormat(index, len(text) - index, self._formats["comment"])
                return
            if self.extension in self._SLASH_COMMENT_EXTENSIONS and text.startswith("//", index):
                self.setFormat(index, len(text) - index, self._formats["comment"])
                return
            if self.extension == ".sql" and text.startswith("--", index):
                self.setFormat(index, len(text) - index, self._formats["comment"])
                return
            index += 1


class TextEditor(QWidget):
    currentDocumentChanged = Signal()
    documentStateChanged = Signal()

    def __init__(self, file_path=None, master=None, syntax_highlighting=False):
        self._owns_app = QApplication.instance() is None
        if self._owns_app:
            self.app = QApplication(sys.argv)
        else:
            self.app = QApplication.instance()

        self._master = master
        super().__init__(master)

        self.file_path = None
        self.editor = None
        self.syntax_highlighting = syntax_highlighting
        self._document_paths = {}
        self._highlighters = {}
        self._untitled_names = {}
        self._next_untitled_number = 1
        self._drag_pos = None
        self.setWindowTitle("Universal Vault Text Editor")
        if master is None:
            self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.Window)
        self.resize(900, 600)
        if master is None:
            self.setMinimumSize(480, 320)
        else:
            self.setMinimumSize(360, 220)
        self.setAcceptDrops(True)
        self._setup_ui()
        self._setup_shortcuts()

        if file_path:
            initial_editor = self.editor
            self.load_file(file_path)
            if self.file_path:
                self._close_tab(self.tabs.indexOf(initial_editor))
                self._next_untitled_number = 1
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
            QTabWidget::pane {
                background-color: #000000;
                border: 1px solid #0a0a0a;
            }
            QTabBar::tab {
                background-color: #0a0a0a;
                color: #888888;
                padding: 8px 14px;
                border: 0;
                border-right: 1px solid #000000;
            }
            QTabBar::tab:selected {
                background-color: #000000;
                color: #00FF41;
                border-top: 2px solid #00FF41;
            }
            QTabBar::tab:hover:!selected {
                background-color: #111111;
                color: #00FF41;
            }
            QTabBar::close-button {
                subcontrol-position: right;
            }
            QScrollBar:vertical, QScrollBar:horizontal {
                background: #0a0a0a;
            }
            """
        )

        root_layout = QVBoxLayout(self)
        margin = 0 if self._master is not None else 1
        root_layout.setContentsMargins(margin, margin, margin, margin)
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
        self.title_label.setSizePolicy(
            QSizePolicy.Policy.Ignored,
            QSizePolicy.Policy.Preferred,
        )
        header_layout.addWidget(self.title_label, stretch=1)

        self.open_btn = QPushButton("OPEN FILE")
        self.open_btn.clicked.connect(self.open_file_dialog)
        header_layout.addWidget(self.open_btn)

        self.save_btn = QPushButton("SAVE")
        self.save_btn.clicked.connect(self.save_file)
        header_layout.addWidget(self.save_btn)

        self.exit_btn = QPushButton("✕")
        self.exit_btn.setObjectName("exitBtn")
        if self._master is not None:
            self.exit_btn.clicked.connect(self._master.close)
        else:
            self.exit_btn.clicked.connect(self.close)
        header_layout.addWidget(self.exit_btn)
        root_layout.addWidget(self.header)

        self.tabs = QTabWidget(self)
        self.tabs.setTabsClosable(True)
        self.tabs.setMovable(True)
        self.tabs.currentChanged.connect(self._on_current_changed)
        self.tabs.tabCloseRequested.connect(self._close_tab)
        root_layout.addWidget(self.tabs, stretch=1)

        status_panel = QFrame(self)
        status_panel.setObjectName("panel")
        status_layout = QHBoxLayout(status_panel)
        status_layout.setContentsMargins(10, 5, 6, 5)

        self.status_lbl = QLabel("[ UNSAVED DOCUMENT ]")
        self.status_lbl.setStyleSheet("background: transparent; font-size: 11px;")
        self.status_lbl.setSizePolicy(
            QSizePolicy.Policy.Ignored,
            QSizePolicy.Policy.Preferred,
        )
        status_layout.addWidget(self.status_lbl)
        status_layout.addStretch()

        self.cursor_lbl = QLabel("[ LINE 1, COL 1 ]")
        self.cursor_lbl.setStyleSheet(
            "color: #888888; background: transparent; font-size: 11px;"
        )
        status_layout.addWidget(self.cursor_lbl)
        self.size_grip = QSizeGrip(self)
        self.size_grip.setVisible(self._master is None)
        status_layout.addWidget(self.size_grip)
        root_layout.addWidget(status_panel)
        self._create_document()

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
        if self.editor is None:
            return
        name = (
            Path(self.file_path).name
            if self.file_path
            else self._untitled_names[self.editor]
        )
        marker = " *" if self.editor.document().isModified() else ""
        self.title_label.setText(f" ▣ UNIVERSAL VAULT // {name.upper()}{marker}")
        self.setWindowTitle(f"{name}{marker} - Universal Vault Text Editor")
        self.status_lbl.setText(
            f"[ {'UNSAVED' if marker else 'READY'} ] {self.file_path or 'NEW DOCUMENT'}"
        )
        self.status_lbl.setToolTip(self.file_path or "NEW DOCUMENT")
        self.documentStateChanged.emit()

    def _update_status(self, editor=None):
        editor = editor or self.editor
        if editor is None:
            return
        cursor = editor.textCursor()
        self.cursor_lbl.setText(
            f"[ LINE {cursor.blockNumber() + 1}, COL {cursor.positionInBlock() + 1} ]"
        )

    def _create_document(self, file_path=None, content=""):
        editor = QPlainTextEdit(self.tabs)
        editor.setPlaceholderText("[ BEGIN TYPING ]")
        editor.setPlainText(content)
        editor.document().setModified(False)
        self._document_paths[editor] = file_path
        self._update_highlighter(editor)
        if file_path:
            self._untitled_names[editor] = ""
        else:
            self._untitled_names[editor] = (
                "UNTITLED"
                if self._next_untitled_number == 1
                else f"UNTITLED {self._next_untitled_number}"
            )
            self._next_untitled_number += 1
        editor.cursorPositionChanged.connect(
            lambda editor=editor: self._update_status(editor)
        )
        editor.document().modificationChanged.connect(
            lambda *_args, editor=editor: self._update_tab(editor)
        )
        self.tabs.addTab(editor, self._tab_label(editor))
        self.tabs.setCurrentWidget(editor)
        return editor

    def _tab_label(self, editor):
        path = self._document_paths[editor]
        name = Path(path).name if path else self._untitled_names[editor]
        marker = " *" if editor.document().isModified() else ""
        return f"{name}{marker}"

    def _update_highlighter(self, editor):
        path = self._document_paths[editor]
        extension = Path(path).suffix.lower() if path else ""
        should_highlight = (
            self.syntax_highlighting
            and extension in _CodeSyntaxHighlighter._CODE_EXTENSIONS
        )
        highlighter = self._highlighters.get(editor)
        if should_highlight and highlighter is None:
            self._highlighters[editor] = _CodeSyntaxHighlighter(
                editor.document(),
                extension,
            )
        elif not should_highlight and highlighter is not None:
            highlighter.setDocument(None)
            del self._highlighters[editor]

    def _update_tab(self, editor):
        index = self.tabs.indexOf(editor)
        if index < 0:
            return
        self.tabs.setTabText(index, self._tab_label(editor))
        if editor is self.editor:
            self._update_title()

    def _on_current_changed(self, index):
        if index < 0:
            self.editor = None
            self.file_path = None
            self.currentDocumentChanged.emit()
            return
        self.editor = self.tabs.widget(index)
        self.file_path = self._document_paths[self.editor]
        self._update_title()
        self._update_status(self.editor)
        self.currentDocumentChanged.emit()

    def _confirm_document_discard(self, editor):
        if not editor.document().isModified():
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
            self.save_file(editor)
            return not editor.document().isModified()
        return answer == QMessageBox.StandardButton.Discard

    def _confirm_discard(self):
        for index in range(self.tabs.count()):
            if not self._confirm_document_discard(self.tabs.widget(index)):
                return False
        return True

    def new_document(self):
        self._create_document()

    def open_file_dialog(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "Open Text File", "", "Text Files (*);;All Files (*.*)"
        )
        if path:
            self.load_file(path)

    def load_file(self, path):
        normalized_path = str(Path(path).resolve()).casefold()
        for editor, open_path in self._document_paths.items():
            if open_path and str(Path(open_path).resolve()).casefold() == normalized_path:
                self.tabs.setCurrentWidget(editor)
                return
        try:
            content = Path(path).read_text(encoding="utf-8-sig")
        except (OSError, UnicodeError) as error:
            QMessageBox.critical(self, "OPEN ERROR", str(error))
            return

        self._create_document(str(Path(path)), content)

    def save_file(self, editor=None):
        editor = editor or self.editor
        if editor is None:
            return
        file_path = self._document_paths[editor]
        if not file_path:
            self.save_file_as(editor)
            return
        self._write_file(file_path, editor)

    def save_file_as(self, editor=None):
        editor = editor or self.editor
        if editor is None:
            return
        path, _ = QFileDialog.getSaveFileName(
            self,
            "Save Text File",
            self._document_paths[editor] or "",
            "Text Files (*);;All Files (*.*)",
        )
        if path:
            self._write_file(path, editor)

    def _write_file(self, path, editor=None):
        editor = editor or self.editor
        if editor is None:
            return
        normalized_path = str(Path(path).resolve()).casefold()
        if any(
            other is not editor
            and open_path
            and str(Path(open_path).resolve()).casefold() == normalized_path
            for other, open_path in self._document_paths.items()
        ):
            QMessageBox.warning(
                self,
                "SAVE ERROR",
                "That file is already open in another tab.",
            )
            return
        try:
            Path(path).write_text(editor.toPlainText(), encoding="utf-8")
        except OSError as error:
            QMessageBox.critical(self, "SAVE ERROR", str(error))
            return

        self._document_paths[editor] = str(Path(path))
        self._update_highlighter(editor)
        editor.document().setModified(False)
        self._update_tab(editor)
        if editor is self.editor:
            self.file_path = self._document_paths[editor]

    def _close_tab(self, index):
        editor = self.tabs.widget(index)
        if not self._confirm_document_discard(editor):
            return
        self.tabs.removeTab(index)
        self._document_paths.pop(editor, None)
        self._untitled_names.pop(editor, None)
        highlighter = self._highlighters.pop(editor, None)
        if highlighter is not None:
            highlighter.setDocument(None)
        editor.deleteLater()
        if self.tabs.count() == 0:
            self._create_document()
        else:
            self._on_current_changed(self.tabs.currentIndex())

    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dropEvent(self, event):
        urls = event.mimeData().urls()
        if urls and urls[0].isLocalFile():
            self.load_file(urls[0].toLocalFile())

    def mousePressEvent(self, event):
        if self._master is not None:
            super().mousePressEvent(event)
            return
        if (
            event.button() == Qt.MouseButton.LeftButton
            and event.position().y() <= self.header.height()
        ):
            self._drag_pos = (
                event.globalPosition().toPoint() - self.frameGeometry().topLeft()
            )
            self.grabMouse()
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
        if QWidget.mouseGrabber() is self:
            self.releaseMouse()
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
