import os
import sys

from PySide6.QtCore import Qt, QSize
from PySide6.QtGui import QDragEnterEvent, QDropEvent, QKeySequence, QPixmap, QShortcut
from PySide6.QtWidgets import (
    QApplication,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QSizeGrip,
    QVBoxLayout,
    QWidget,
)


class PictureViewer(QWidget):
    def __init__(self, image_path=None, master=None):
        self._owns_app = QApplication.instance() is None
        if self._owns_app:
            self.app = QApplication(sys.argv)
        else:
            self.app = QApplication.instance()

        super().__init__(master)

        self.setWindowTitle("Universal Vault Picture Viewer")
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.Window)
        self.resize(900, 600)
        self.setMinimumSize(480, 320)
        self.setAcceptDrops(True)

        self._drag_pos = None
        self._zoom = 1.0
        self._fit_to_window = True
        self._original_pixmap = QPixmap()

        self._setup_ui()
        self._setup_shortcuts()

        self.show()
        if image_path:
            self.load_image(image_path)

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
            QScrollArea {
                border: none;
                background-color: #000000;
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

        self.title_label = QLabel(" ▣ UNIVERSAL VAULT // PICTURE VIEWER")
        self.title_label.setStyleSheet(
            "font-weight: bold; font-size: 12px; background: transparent;"
        )
        header_layout.addWidget(self.title_label)
        header_layout.addStretch()

        self.open_btn = QPushButton("OPEN FILE")
        self.open_btn.clicked.connect(self.open_file_dialog)
        header_layout.addWidget(self.open_btn)

        self.exit_btn = QPushButton("✕")
        self.exit_btn.setObjectName("exitBtn")
        self.exit_btn.clicked.connect(self.close)
        header_layout.addWidget(self.exit_btn)
        root_layout.addWidget(self.header)

        self.image_area = QScrollArea(self)
        self.image_area.setWidgetResizable(False)
        self.image_area.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.image_label = QLabel("[ SELECT IMAGE ]")
        self.image_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.image_label.setStyleSheet(
            "color: #00FF41; font-size: 12px; background: #000000;"
        )
        self.image_area.setWidget(self.image_label)
        root_layout.addWidget(self.image_area, stretch=1)

        controls_panel = QFrame(self)
        controls_panel.setObjectName("panel")
        controls_layout = QHBoxLayout(controls_panel)
        controls_layout.setContentsMargins(10, 6, 6, 6)

        self.zoom_out_btn = QPushButton("−")
        self.zoom_out_btn.setToolTip("Zoom out")
        self.zoom_out_btn.clicked.connect(lambda: self.change_zoom(0.8))
        controls_layout.addWidget(self.zoom_out_btn)

        self.zoom_label = QLabel("FIT")
        self.zoom_label.setMinimumWidth(55)
        self.zoom_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.zoom_label.setStyleSheet("color: #888888; background: transparent;")
        controls_layout.addWidget(self.zoom_label)

        self.zoom_in_btn = QPushButton("+")
        self.zoom_in_btn.setToolTip("Zoom in")
        self.zoom_in_btn.clicked.connect(lambda: self.change_zoom(1.25))
        controls_layout.addWidget(self.zoom_in_btn)

        self.fit_btn = QPushButton("FIT")
        self.fit_btn.clicked.connect(self.fit_image)
        controls_layout.addWidget(self.fit_btn)

        self.status_lbl = QLabel("[ STANDBY ]")
        self.status_lbl.setStyleSheet("background: transparent; font-size: 11px;")
        controls_layout.addStretch()
        controls_layout.addWidget(self.status_lbl)
        controls_layout.addWidget(QSizeGrip(self))
        root_layout.addWidget(controls_panel)

    def _setup_shortcuts(self):
        QShortcut(QKeySequence("Ctrl+O"), self).activated.connect(self.open_file_dialog)
        QShortcut(QKeySequence("+"), self).activated.connect(
            lambda: self.change_zoom(1.25)
        )
        QShortcut(QKeySequence("-"), self).activated.connect(
            lambda: self.change_zoom(0.8)
        )
        QShortcut(QKeySequence("F"), self).activated.connect(self.fit_image)

    def mousePressEvent(self, event):
        if (
            event.button() == Qt.MouseButton.LeftButton
            and event.position().y() <= self.header.height()
        ):
            self._drag_pos = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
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

    def dragEnterEvent(self, event: QDragEnterEvent):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dropEvent(self, event: QDropEvent):
        urls = event.mimeData().urls()
        if urls:
            path = urls[0].toLocalFile()
            if os.path.isfile(path):
                self.load_image(path)

    def open_file_dialog(self):
        path, _ = QFileDialog.getOpenFileName(
            self,
            "Select Picture",
            "",
            "Image Files (*.png *.jpg *.jpeg *.gif *.bmp *.webp *.tif *.tiff *.ico);;All Files (*.*)",
        )
        if path:
            self.load_image(path)

    def load_image(self, path: str):
        pixmap = QPixmap(path)
        if pixmap.isNull():
            self.status_lbl.setText("[ ERROR: UNSUPPORTED OR INVALID IMAGE ]")
            return

        self._original_pixmap = pixmap
        self._zoom = 1.0
        self._fit_to_window = True
        self.title_label.setText(f" ▣ {os.path.basename(path).upper()}")
        self.status_lbl.setText(
            f"[ {pixmap.width()} × {pixmap.height()} ] {os.path.basename(path)}"
        )
        self._refresh_image()

    def _refresh_image(self):
        if self._original_pixmap.isNull():
            return

        if self._fit_to_window:
            available_size = self.image_area.viewport().size() - QSize(16, 16)
            if available_size.width() <= 0 or available_size.height() <= 0:
                return
            display_pixmap = self._original_pixmap.scaled(
                available_size,
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
            self.zoom_label.setText("FIT")
        else:
            display_size = QSize(
                max(1, round(self._original_pixmap.width() * self._zoom)),
                max(1, round(self._original_pixmap.height() * self._zoom)),
            )
            display_pixmap = self._original_pixmap.scaled(
                display_size,
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
            self.zoom_label.setText(f"{round(self._zoom * 100)}%")

        self.image_label.setText("")
        self.image_label.setPixmap(display_pixmap)
        self.image_label.resize(display_pixmap.size())

    def change_zoom(self, factor: float):
        if self._original_pixmap.isNull():
            return
        self._fit_to_window = False
        self._zoom = max(0.1, min(5.0, self._zoom * factor))
        self._refresh_image()

    def fit_image(self):
        if self._original_pixmap.isNull():
            return
        self._fit_to_window = True
        self._refresh_image()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._refresh_image()

    def run(self):
        if self._owns_app:
            sys.exit(self.app.exec())


if __name__ == "__main__":
    initial_file = sys.argv[1] if len(sys.argv) > 1 else None
    viewer = PictureViewer(image_path=initial_file)
    viewer.run()
