import os
from pathlib import Path
import shlex
import sys

from PySide6.QtCore import QDir, Qt, QProcess
from PySide6.QtGui import QAction, QCloseEvent
from PySide6.QtWidgets import (
    QApplication,
    QFileDialog,
    QFileSystemModel,
    QMainWindow,
    QLabel,
    QMessageBox,
    QSplitter,
    QSplitterHandle,
    QTreeView,
    QToolBar,
    QVBoxLayout,
    QWidget,
)

if __package__:
    from .Terminal import Terminal
    from .Text_editor import TextEditor
else:
    from Terminal import Terminal
    from Text_editor import TextEditor


class _SnappingSplitter(QSplitter):
    def __init__(self, orientation, default_ratio, parent=None, snap_threshold=18):
        self.default_ratio = default_ratio
        self.snap_threshold = snap_threshold
        super().__init__(orientation, parent)
        self.setChildrenCollapsible(False)
        self.setOpaqueResize(False)

    def createHandle(self):
        return _SnappingSplitterHandle(self.orientation(), self)

    def snap_after_drag(self):
        if self.count() != 2:
            return
        extent = self.width() if self.orientation() == Qt.Orientation.Horizontal else self.height()
        available = extent - self.handleWidth()
        if self.orientation() == Qt.Orientation.Horizontal:
            first_minimum = max(
                self.widget(0).minimumWidth(),
                self.widget(0).minimumSizeHint().width(),
            )
            second_minimum = max(
                self.widget(1).minimumWidth(),
                self.widget(1).minimumSizeHint().width(),
            )
        else:
            first_minimum = max(
                self.widget(0).minimumHeight(),
                self.widget(0).minimumSizeHint().height(),
            )
            second_minimum = max(
                self.widget(1).minimumHeight(),
                self.widget(1).minimumSizeHint().height(),
            )
        minimum_position = first_minimum
        maximum_position = available - second_minimum
        target = min(
            max(round(available * self.default_ratio), minimum_position),
            maximum_position,
        )
        sizes = self.sizes()
        if len(sizes) != 2:
            return
        snap_points = (minimum_position, target, maximum_position)
        nearest = min(snap_points, key=lambda point: abs(sizes[0] - point))
        if abs(sizes[0] - nearest) <= self.snap_threshold:
            self.setSizes([nearest, available - nearest])


class _SnappingSplitterHandle(QSplitterHandle):
    def mouseReleaseEvent(self, event):
        super().mouseReleaseEvent(event)
        if event.button() == Qt.MouseButton.LeftButton:
            self.splitter().snap_after_drag()


class IDE(QMainWindow):
    def __init__(self, working_directory=None, file_path=None):
        self._owns_app = QApplication.instance() is None
        if self._owns_app:
            self.app = QApplication(sys.argv)
        else:
            self.app = QApplication.instance()

        super().__init__()
        self.working_directory = Path(working_directory or Path.cwd()).resolve()
        if not self.working_directory.is_dir():
            raise NotADirectoryError(str(self.working_directory))

        self._close_confirmed = False
        self._closing_for_terminal = False
        self.setWindowTitle("Universal Vault IDE")
        self.resize(1100, 850)
        self.setMinimumSize(720, 600)
        self.setStyleSheet(
            "QMainWindow, QWidget { background: #000000; color: #00FF41; "
            "font-family: Consolas, monospace; }"
            "QTreeView { background: #000000; color: #00FF41; border: 0; "
            "selection-background-color: #003366; }"
            "QTreeView::item:hover { background: #111111; }"
            "QSplitter::handle { background: #0a0a0a; }"
            "QSplitter::handle:horizontal { width: 5px; }"
            "QSplitter::handle:vertical { height: 5px; }"
            "QSplitter::handle:hover { background: #00FF41; }"
            "QStatusBar { background: #0a0a0a; color: #00FF41; "
            "border-top: 1px solid #00FF41; }"
            "QToolBar { background: #0a0a0a; border: 0; spacing: 4px; }"
            "QToolButton { color: #00FF41; background: #111111; padding: 6px; "
            "border: 0; }"
            "QToolButton:hover { background: #1b1b1b; }"
            "QMessageBox { background: #000000; color: #00FF41; }"
        )

        self.editor = TextEditor(
            file_path=file_path,
            master=self,
            syntax_highlighting=True,
        )
        self.terminal = Terminal(
            working_directory=self.working_directory,
            display_path=str(self.working_directory),
            master=self,
        )
        self.terminal.process.finished.connect(self._on_terminal_finished)
        self.editor.currentDocumentChanged.connect(self._update_window_title)
        self.editor.documentStateChanged.connect(self._update_window_title)

        self._setup_toolbar()
        self._setup_explorer()
        self.workspace_splitter = _SnappingSplitter(
            Qt.Orientation.Vertical,
            default_ratio=0.5,
            parent=self,
        )
        self.workspace_splitter.addWidget(self.editor)
        self.workspace_splitter.addWidget(self.terminal)
        self.workspace_splitter.setSizes([1, 1])

        self.main_splitter = QSplitter(Qt.Orientation.Horizontal, self)
        self.main_splitter.addWidget(self.explorer)
        self.main_splitter.addWidget(self.workspace_splitter)
        self.main_splitter.setSizes([250, 850])
        self.main_splitter.setStretchFactor(1, 1)
        self.main_splitter.setChildrenCollapsible(False)
        self.main_splitter.handle(1).setEnabled(False)
        self.setCentralWidget(self.main_splitter)
        self.statusBar().showMessage(f"READY  •  {self.working_directory}")
        self._update_window_title()
        self.show()

    def _setup_toolbar(self):
        toolbar = QToolBar("IDE", self)
        toolbar.setMovable(False)
        toolbar.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextOnly)
        toolbar.setStyleSheet(
            "QToolBar { background: #0a0a0a; border: 0; spacing: 4px; }"
            "QToolButton { color: #00FF41; background: #111111; padding: 6px; }"
            "QToolButton:hover { background: #1b1b1b; }"
        )
        self.addToolBar(Qt.ToolBarArea.TopToolBarArea, toolbar)

        open_folder_action = QAction("OPEN FOLDER", self)
        open_folder_action.triggered.connect(self.open_folder)
        toolbar.addAction(open_folder_action)

        self.restart_shell_action = QAction("RESTART SHELL", self)
        self.restart_shell_action.triggered.connect(self.restart_shell)
        self.restart_shell_action.setEnabled(
            self.terminal.process.state() == QProcess.ProcessState.NotRunning
        )
        toolbar.addAction(self.restart_shell_action)

        self.terminal.process.started.connect(
            lambda: self.restart_shell_action.setEnabled(False)
        )
        self.terminal.process.finished.connect(
            lambda *_: self.restart_shell_action.setEnabled(True)
        )
        self.terminal.process.errorOccurred.connect(
            lambda *_: self.restart_shell_action.setEnabled(True)
        )

    def _setup_explorer(self):
        self.explorer = QWidget(self)
        self.explorer.setFixedWidth(250)
        explorer_layout = QVBoxLayout(self.explorer)
        explorer_layout.setContentsMargins(0, 0, 0, 0)
        explorer_layout.setSpacing(0)

        heading = QLabel("  EXPLORER")
        heading.setStyleSheet(
            "background: #0a0a0a; color: #00FF41; font-weight: bold; "
            "padding: 10px 6px; border-bottom: 1px solid #003366;"
        )
        explorer_layout.addWidget(heading)

        self.file_model = QFileSystemModel(self)
        self.file_model.setFilter(
            QDir.Filter.AllEntries | QDir.Filter.NoDotAndDotDot | QDir.Filter.Hidden
        )
        root_index = self.file_model.setRootPath(str(self.working_directory))
        self.file_tree = QTreeView(self.explorer)
        self.file_tree.setModel(self.file_model)
        self.file_tree.setRootIndex(root_index)
        self.file_tree.setHeaderHidden(True)
        for column in range(1, self.file_model.columnCount()):
            self.file_tree.setColumnHidden(column, True)
        self.file_tree.setIndentation(14)
        self.file_tree.doubleClicked.connect(self.open_explorer_file)
        explorer_layout.addWidget(self.file_tree, stretch=1)

    def open_explorer_file(self, index):
        path = Path(self.file_model.filePath(index))
        if not path.is_file():
            return
        self.editor.load_file(str(path))
        self.editor.editor.setFocus()
        self._update_window_title()

    def _update_window_title(self, *_):
        name = Path(self.editor.file_path).name if self.editor.file_path else "UNTITLED"
        marker = " *" if self.editor.editor.document().isModified() else ""
        self.setWindowTitle(f"{name}{marker} - Universal Vault IDE")

    def open_folder(self):
        path = QFileDialog.getExistingDirectory(
            self,
            "Select Workspace Folder",
            str(self.working_directory),
        )
        if not path:
            return

        self.working_directory = Path(path).resolve()
        root_index = self.file_model.setRootPath(str(self.working_directory))
        self.file_tree.setRootIndex(root_index)
        self.terminal.working_directory = self.working_directory
        self.terminal.set_display_path(str(self.working_directory))
        self.statusBar().showMessage(f"READY  •  {self.working_directory}")

        process_state = self.terminal.process.state()
        if process_state == QProcess.ProcessState.Running:
            self._change_shell_directory()
        elif process_state == QProcess.ProcessState.Starting:
            self.terminal.process.started.connect(
                self._change_shell_directory,
                Qt.ConnectionType.SingleShotConnection,
            )
        else:
            self.terminal.process.setWorkingDirectory(str(self.working_directory))
            self.terminal.restart_shell()

    def _change_shell_directory(self):
        if os.name == "nt":
            command = f'cd /d "{self.working_directory}"'
        else:
            command = f"cd {shlex.quote(str(self.working_directory))}"
        self.terminal.command_line.setText(command)
        self.terminal.execute_command()

    def restart_shell(self):
        self.terminal.restart_shell()

    def _on_terminal_finished(self, *_):
        if self._closing_for_terminal:
            self.close()

    def closeEvent(self, event: QCloseEvent):
        if not self._close_confirmed:
            if not self.editor._confirm_discard():
                event.ignore()
                return
            self._close_confirmed = True

        if self.terminal.process.state() != QProcess.ProcessState.NotRunning:
            self._closing_for_terminal = True
            self.terminal.request_shell_exit()
            event.ignore()
            return

        event.accept()

    def run(self):
        if self._owns_app:
            sys.exit(self.app.exec())


if __name__ == "__main__":
    working_directory = (
        Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else Path.cwd()
    )
    file_path = sys.argv[2] if len(sys.argv) > 2 else None
    try:
        ide = IDE(working_directory=working_directory, file_path=file_path)
    except NotADirectoryError as error:
        app = QApplication.instance() or QApplication(sys.argv)
        QMessageBox.critical(None, "IDE ERROR", f"Not a folder:\n{error}")
        sys.exit(1)
    ide.run()
