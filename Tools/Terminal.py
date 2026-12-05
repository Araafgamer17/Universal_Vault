import locale
import os
from pathlib import Path
import sys

from PySide6.QtCore import Qt, QProcess, Signal
from PySide6.QtGui import QCloseEvent, QFontMetrics, QKeySequence, QShortcut, QTextCursor
from PySide6.QtWidgets import (
    QApplication,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QPlainTextEdit,
    QSizePolicy,
    QSizeGrip,
    QVBoxLayout,
    QWidget,
)


class CommandLine(QLineEdit):
    history_requested = Signal(int)

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Up:
            self.history_requested.emit(-1)
            return
        if event.key() == Qt.Key.Key_Down:
            self.history_requested.emit(1)
            return
        super().keyPressEvent(event)


class _ElidedPathLabel(QLabel):
    def __init__(self, text, parent=None):
        super().__init__(text, parent)
        self._full_text = text
        self.setToolTip(text)

    def set_full_text(self, text):
        self._full_text = text
        self.setToolTip(text)
        self._update_elided_text()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._update_elided_text()

    def _update_elided_text(self):
        if self.width() <= 0:
            self.setText(self._full_text)
            return
        self.setText(
            QFontMetrics(self.font()).elidedText(
                self._full_text,
                Qt.TextElideMode.ElideMiddle,
                self.width(),
            )
        )


class Terminal(QWidget):
    def __init__(
        self,
        working_directory=None,
        display_root=None,
        display_path=None,
        master=None,
    ):
        self._owns_app = QApplication.instance() is None
        if self._owns_app:
            self.app = QApplication(sys.argv)
        else:
            self.app = QApplication.instance()

        super().__init__(master)
        self._embedded = master is not None
        self.working_directory = Path(working_directory or Path.cwd()).resolve()
        self.display_root = (
            str(Path(display_root).resolve()).rstrip("\\/")
            if display_root
            else ""
        )
        self.display_path = display_path or str(self.working_directory)
        if not self.working_directory.is_dir():
            raise NotADirectoryError(str(self.working_directory))

        self._drag_pos = None
        self._close_requested = False
        self._output_pending = ""
        self._strip_root_separator = False
        self._history = []
        self._history_index = 0
        self.setWindowTitle("Universal Vault Terminal")
        if not self._embedded:
            self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.Window)
        self.resize(900, 600)
        if self._embedded:
            self.setMinimumSize(360, 180)
        else:
            self.setMinimumSize(480, 320)
        self._setup_ui()

        self.process = QProcess(self)
        self.process.setWorkingDirectory(str(self.working_directory))
        self.process.setProcessChannelMode(QProcess.ProcessChannelMode.MergedChannels)
        self.process.readyReadStandardOutput.connect(self._read_output)
        self.process.started.connect(self._shell_started)
        self.process.finished.connect(self._shell_finished)
        self.process.errorOccurred.connect(self._process_error)
        self._setup_shortcuts()

        self.show()
        self._start_shell()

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
                padding: 8px;
                font-size: 12px;
            }
            QLineEdit {
                background-color: #0a0a0a;
                color: #00FF41;
                border: 1px solid #1b1b1b;
                padding: 8px;
                selection-background-color: #003366;
                font-size: 12px;
            }
            QLineEdit:focus {
                border: 1px solid #00FF41;
            }
            """
        )

        root_layout = QVBoxLayout(self)
        margin = 0 if self._embedded else 1
        root_layout.setContentsMargins(margin, margin, margin, margin)
        root_layout.setSpacing(0)

        self.header = QFrame(self)
        self.header.setObjectName("panel")
        self.header.setFixedHeight(36)
        header_layout = QHBoxLayout(self.header)
        header_layout.setContentsMargins(10, 0, 4, 0)

        self.title_label = QLabel(" ▣ UNIVERSAL VAULT // TERMINAL")
        self.title_label.setStyleSheet(
            "font-weight: bold; font-size: 12px; background: transparent;"
        )
        self.title_label.setSizePolicy(
            QSizePolicy.Policy.Ignored,
            QSizePolicy.Policy.Preferred,
        )
        header_layout.addWidget(self.title_label, stretch=2)

        self.path_label = _ElidedPathLabel(self.display_path)
        self.path_label.setStyleSheet(
            "color: #888888; font-size: 11px; background: transparent;"
        )
        self.path_label.setSizePolicy(
            QSizePolicy.Policy.Ignored,
            QSizePolicy.Policy.Preferred,
        )
        self.path_label.setAlignment(
            Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
        )
        self.path_label.setToolTip(self.display_path)
        header_layout.addWidget(self.path_label, stretch=1)

        self.exit_btn = QPushButton("✕")
        self.exit_btn.setObjectName("exitBtn")
        self.exit_btn.clicked.connect(self.close)
        self.exit_btn.setVisible(not self._embedded)
        header_layout.addWidget(self.exit_btn)
        root_layout.addWidget(self.header)

        self.output = QPlainTextEdit(self)
        self.output.setReadOnly(True)
        root_layout.addWidget(self.output, stretch=1)

        input_panel = QFrame(self)
        input_panel.setObjectName("panel")
        input_layout = QHBoxLayout(input_panel)
        input_layout.setContentsMargins(8, 6, 8, 6)
        self.prompt_label = QLabel(">")
        self.prompt_label.setStyleSheet(
            "font-weight: bold; background: transparent; padding: 0 4px;"
        )
        input_layout.addWidget(self.prompt_label)
        self.command_line = CommandLine(self)
        self.command_line.setPlaceholderText("Enter a command and press Enter")
        self.command_line.setEnabled(False)
        self.command_line.returnPressed.connect(self.execute_command)
        self.command_line.history_requested.connect(self._move_history)
        input_layout.addWidget(self.command_line, stretch=1)
        self.size_grip = QSizeGrip(self)
        self.size_grip.setVisible(not self._embedded)
        input_layout.addWidget(self.size_grip)
        root_layout.addWidget(input_panel)
        self.refresh_path_label()

    def refresh_path_label(self):
        if not hasattr(self, "path_label"):
            return
        self.path_label.set_full_text(self.display_path)

    def set_display_path(self, path):
        self.display_path = path
        self.refresh_path_label()

    def _setup_shortcuts(self):
        QShortcut(QKeySequence("Ctrl+L"), self).activated.connect(self.output.clear)

    def _start_shell(self):
        if os.name == "nt":
            self.process.setProgram(os.environ.get("COMSPEC", "cmd.exe"))
            self.process.setArguments(["/Q", "/D"])
        elif sys.platform == "darwin":
            self.process.setProgram(os.environ.get("SHELL", "/bin/zsh"))
            self.process.setArguments(["-i"])
        else:
            self.process.setProgram(os.environ.get("SHELL", "/bin/bash"))
            self.process.setArguments(["-i"])
        self.process.start()

    def _shell_started(self):
        self.command_line.setEnabled(True)
        self.command_line.setFocus()

    def _append_output(self, text):
        self.output.moveCursor(QTextCursor.MoveOperation.End)
        self.output.insertPlainText(text)
        self.output.ensureCursorVisible()

    def _read_output(self):
        encoding = locale.getpreferredencoding(False)
        data = bytes(self.process.readAllStandardOutput())
        self._append_shell_output(data.decode(encoding, errors="replace"))

    def _append_shell_output(self, text):
        if not self.display_root:
            self._append_output(text)
            return

        if self._strip_root_separator:
            if text.startswith(("\\", "/")):
                text = text[1:]
            self._strip_root_separator = False
        self._output_pending += text
        root_folded = self.display_root.casefold()

        while self._output_pending:
            pending_folded = self._output_pending.casefold()
            match = pending_folded.find(root_folded)
            if match < 0:
                max_overlap = min(len(self.display_root) - 1, len(self._output_pending))
                overlap = 0
                for size in range(max_overlap, 0, -1):
                    if pending_folded.endswith(root_folded[:size]):
                        overlap = size
                        break
                safe_end = len(self._output_pending) - overlap
                if safe_end:
                    self._append_output(self._output_pending[:safe_end])
                    self._output_pending = self._output_pending[safe_end:]
                break

            end = match + len(self.display_root)
            if end < len(self._output_pending):
                following = self._output_pending[end]
                if following.isalnum() or following in "_-":
                    self._append_output(self._output_pending[:end])
                    self._output_pending = self._output_pending[end:]
                    continue
                if following in "\\/":
                    end += 1
            else:
                self._strip_root_separator = True

            self._append_output(self._output_pending[:match])
            self._output_pending = self._output_pending[end:]

    def _process_error(self, error):
        self._append_output(f"\n[ SHELL ERROR: {self.process.errorString()} ]\n")
        if error == QProcess.ProcessError.FailedToStart:
            self.command_line.setEnabled(False)
            if not self._embedded:
                self.close()

    def execute_command(self):
        command = self.command_line.text().strip()
        if not command or self.process.state() != QProcess.ProcessState.Running:
            return
        self.command_line.clear()
        self._history.append(command)
        self._history_index = len(self._history)

        if command.casefold() in {"cls", "clear"}:
            self.output.clear()
            return

        self._append_output(f"\n> {command}\n")
        line_ending = "\r\n" if os.name == "nt" else "\n"
        encoding = locale.getpreferredencoding(False)
        self.process.write((command + line_ending).encode(encoding, errors="replace"))

    def _move_history(self, direction):
        if not self._history:
            return
        self._history_index = max(
            0, min(len(self._history), self._history_index + direction)
        )
        command = (
            self._history[self._history_index]
            if self._history_index < len(self._history)
            else ""
        )
        self.command_line.setText(command)
        self.command_line.setCursorPosition(len(command))

    def _shell_finished(self, exit_code, exit_status):
        self.command_line.setEnabled(False)
        if self._output_pending:
            self._append_output(self._output_pending)
            self._output_pending = ""
        exit_reason = (
            "NORMAL"
            if exit_status == QProcess.ExitStatus.NormalExit
            else "CRASHED"
        )
        self._append_output(f"\n[ SHELL EXITED: {exit_code} - {exit_reason} ]\n")
        if not self._embedded:
            self.close()

    def restart_shell(self):
        if self.process.state() != QProcess.ProcessState.NotRunning:
            return
        self._close_requested = False
        self._output_pending = ""
        self._strip_root_separator = False
        self._start_shell()

    def request_shell_exit(self):
        if self.process.state() == QProcess.ProcessState.NotRunning:
            return
        if not self._close_requested:
            self._close_requested = True
            self.command_line.setEnabled(False)
            self._append_output("\n[ EXIT REQUESTED ]\n")
            encoding = locale.getpreferredencoding(False)
            line_ending = "\r\n" if os.name == "nt" else "\n"
            self.process.write(("exit" + line_ending).encode(encoding, errors="replace"))

    def mousePressEvent(self, event):
        if self._embedded:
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
        if self.process.state() == QProcess.ProcessState.NotRunning:
            event.accept()
            return

        self.request_shell_exit()
        event.ignore()

    def run(self):
        if self._owns_app:
            sys.exit(self.app.exec())


if __name__ == "__main__":
    directory = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else Path.cwd()
    display_root = Path(sys.argv[2]).resolve() if len(sys.argv) > 2 else None
    display_path = sys.argv[3] if len(sys.argv) > 3 else None
    if not directory.is_dir():
        app = QApplication(sys.argv)
        QMessageBox.critical(None, "TERMINAL ERROR", f"Not a folder:\n{directory}")
        sys.exit(1)
    terminal = Terminal(
        working_directory=directory,
        display_root=display_root,
        display_path=display_path,
    )
    terminal.run()
