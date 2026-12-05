import base64
import binascii
import html
import io
import json
import math
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

from PIL import Image as PillowImage
from PySide6.QtCore import QBuffer, QIODevice, QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import (
    QAction,
    QActionGroup,
    QBrush,
    QColor,
    QFont,
    QImage,
    QImageReader,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
)
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QColorDialog,
    QFileDialog,
    QLabel,
    QMainWindow,
    QMessageBox,
    QScrollArea,
    QSpinBox,
    QToolBar,
    QWidget,
)


_MAX_CANVAS_SIZE = 4096
_MAX_PROJECT_BYTES = 128 * 1024 * 1024
_MAX_PROJECT_OPERATIONS = 50000
_TOOLS = (
    ("Brush", "brush"),
    ("Pixel", "pixel"),
    ("Eraser", "eraser"),
    ("Line", "line"),
    ("Rectangle", "rectangle"),
    ("Ellipse", "ellipse"),
    ("Text", "text"),
    ("Texture", "texture"),
    ("Picker", "picker"),
)
_TEXTURES = ("Dots", "Grid", "Diagonal", "Cross", "Checker")


class PaintError(RuntimeError):
    """Raised when a paint project cannot be opened, saved, or exported."""


def _image_png_bytes(image):
    buffer = QBuffer()
    if not buffer.open(QIODevice.OpenModeFlag.WriteOnly):
        raise PaintError("Could not open a temporary image buffer.")
    if not image.save(buffer, "PNG"):
        buffer.close()
        raise PaintError("Could not encode the canvas as PNG.")
    data = bytes(buffer.data())
    buffer.close()
    return data


def _safe_canvas_size(width, height):
    try:
        width = int(width)
        height = int(height)
    except (TypeError, ValueError) as error:
        raise PaintError("Canvas dimensions must be whole numbers.") from error
    if not 1 <= width <= _MAX_CANVAS_SIZE or not 1 <= height <= _MAX_CANVAS_SIZE:
        raise PaintError(
            f"Canvas width and height must be between 1 and {_MAX_CANVAS_SIZE} pixels."
        )
    return width, height


def _color_from_operation(operation):
    color = QColor(operation.get("color", "#000000"))
    if not color.isValid():
        raise PaintError("The project contains an invalid color.")
    color.setAlpha(max(0, min(int(operation.get("alpha", 255)), 255)))
    return color


def _svg_opacity(operation):
    return max(0, min(int(operation.get("alpha", 255)), 255)) / 255


def _svg_points(points):
    if not points:
        return ""
    commands = [f"M {points[0][0]:g} {points[0][1]:g}"]
    commands.extend(f"L {x:g} {y:g}" for x, y in points[1:])
    if len(points) == 1:
        commands.append(f"L {points[0][0]:g} {points[0][1]:g}")
    return " ".join(commands)


def _texture_pixmap(color, texture):
    tile = QImage(16, 16, QImage.Format.Format_ARGB32_Premultiplied)
    tile.fill(Qt.GlobalColor.transparent)
    painter = QPainter(tile)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setPen(QPen(color, 2))
    if texture == "Dots":
        painter.drawPoint(4, 4)
        painter.drawPoint(12, 12)
    elif texture == "Grid":
        painter.drawLine(0, 0, 16, 0)
        painter.drawLine(0, 0, 0, 16)
    elif texture == "Diagonal":
        painter.drawLine(-4, 16, 16, -4)
        painter.drawLine(4, 20, 20, 4)
    elif texture == "Cross":
        painter.drawLine(8, 2, 8, 14)
        painter.drawLine(2, 8, 14, 8)
    else:
        painter.fillRect(0, 0, 8, 8, color)
        painter.fillRect(8, 8, 8, 8, color)
    painter.end()
    return QPixmap.fromImage(tile)


def _operation_points(operation):
    points = operation.get("points", [])
    if not isinstance(points, list) or len(points) > 200000:
        raise PaintError("The project contains an invalid drawing path.")
    validated = []
    for point in points:
        if not isinstance(point, list) or len(point) != 2:
            raise PaintError("The project contains an invalid drawing point.")
        x, y = float(point[0]), float(point[1])
        if not math.isfinite(x) or not math.isfinite(y):
            raise PaintError("The project contains an invalid drawing point.")
        validated.append([x, y])
    return validated


def _validate_operation(operation):
    if not isinstance(operation, dict):
        raise PaintError("The project contains an invalid drawing operation.")
    kind = operation.get("kind")
    allowed = {
        "background",
        "image",
        "stroke",
        "pixel",
        "eraser",
        "line",
        "rectangle",
        "ellipse",
        "texture",
        "text",
    }
    if kind not in allowed:
        raise PaintError("The project contains an unsupported drawing operation.")
    if kind not in {"image", "eraser"}:
        _color_from_operation(operation)
    if kind in {"stroke", "pixel", "eraser"}:
        if not _operation_points(operation):
            raise PaintError("The project contains an empty drawing path.")
    if kind in {"line", "rectangle", "ellipse", "texture"}:
        bounds = operation.get("bounds")
        if not isinstance(bounds, list) or len(bounds) != 4:
            raise PaintError("The project contains invalid shape dimensions.")
        if not all(math.isfinite(float(value)) for value in bounds):
            raise PaintError("The project contains invalid shape dimensions.")
    if kind == "text":
        try:
            x, y = float(operation["x"]), float(operation["y"])
        except (KeyError, TypeError, ValueError) as error:
            raise PaintError("The project contains invalid text positioning.") from error
        if not math.isfinite(x) or not math.isfinite(y):
            raise PaintError("The project contains invalid text positioning.")
        if not isinstance(operation.get("text"), str) or len(operation["text"]) > 10000:
            raise PaintError("The project contains invalid text.")
    if kind == "image":
        encoded = operation.get("data")
        if not isinstance(encoded, str) or len(encoded) > _MAX_PROJECT_BYTES:
            raise PaintError("The project contains invalid image data.")
        try:
            image_data = base64.b64decode(encoded, validate=True)
        except (ValueError, binascii.Error) as error:
            raise PaintError("The project contains invalid image data.") from error
        try:
            with PillowImage.open(io.BytesIO(image_data)) as source_image:
                _safe_canvas_size(*source_image.size)
                source_image.verify()
        except (OSError, ValueError) as error:
            raise PaintError("The project contains an unsupported embedded image.") from error
        image = QImage.fromData(image_data)
        if image.isNull():
            raise PaintError("The project contains an unsupported embedded image.")


class PaintCanvas(QWidget):
    changed = Signal()
    text_requested = Signal(QPointF)
    color_picked = Signal(QColor)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.image = QImage()
        self.operations = []
        self.redo_operations = []
        self.tool = "brush"
        self.color = QColor("#00FF41")
        self.brush_size = 5
        self.pixel_size = 8
        self.texture = "Dots"
        self.zoom = 1.0
        self._drawing = False
        self._start = QPointF()
        self._end = QPointF()
        self._points = []
        self.setMouseTracking(True)
        self.new_canvas(512, 512)

    def sizeHint(self):
        if self.image.isNull():
            return super().sizeHint()
        return QSize(
            max(1, round(self.image.width() * self.zoom)),
            max(1, round(self.image.height() * self.zoom)),
        )

    def _resize_to_image(self):
        self.resize(
            max(1, round(self.image.width() * self.zoom)),
            max(1, round(self.image.height() * self.zoom)),
        )
        self.updateGeometry()
        self.update()

    def set_zoom(self, zoom):
        self.zoom = max(0.25, min(float(zoom), 4.0))
        self._resize_to_image()

    def new_canvas(self, width, height, background=None):
        width, height = _safe_canvas_size(width, height)
        self.image = QImage(
            width,
            height,
            QImage.Format.Format_ARGB32_Premultiplied,
        )
        self.image.fill(Qt.GlobalColor.transparent)
        self.operations = []
        self.redo_operations = []
        if background is not None and QColor(background).alpha() > 0:
            operation = {
                "kind": "background",
                "color": QColor(background).name(),
                "alpha": QColor(background).alpha(),
            }
            self.operations.append(operation)
            self._apply_operation(operation)
        self._resize_to_image()
        self.changed.emit()

    def load_image(self, image):
        if image.isNull():
            raise PaintError("The selected file is not a supported image.")
        _safe_canvas_size(image.width(), image.height())
        converted = image.convertToFormat(
            QImage.Format.Format_ARGB32_Premultiplied
        )
        self.image = converted
        self.operations = [
            {"kind": "image", "data": base64.b64encode(_image_png_bytes(converted)).decode("ascii")}
        ]
        self.redo_operations = []
        self._resize_to_image()
        self.changed.emit()

    def load_operations(self, width, height, operations):
        width, height = _safe_canvas_size(width, height)
        if not isinstance(operations, list) or len(operations) > _MAX_PROJECT_OPERATIONS:
            raise PaintError("The project contains too many drawing operations.")
        for operation in operations:
            _validate_operation(operation)
        self.image = QImage(
            width,
            height,
            QImage.Format.Format_ARGB32_Premultiplied,
        )
        self.operations = [dict(operation) for operation in operations]
        self.redo_operations = []
        self._render_operations()
        self._resize_to_image()
        self.changed.emit()

    def add_operation(self, operation):
        if len(self.operations) >= _MAX_PROJECT_OPERATIONS:
            raise PaintError("The project has reached the drawing-operation limit.")
        _validate_operation(operation)
        self.operations.append(dict(operation))
        self.redo_operations.clear()
        self._apply_operation(operation)
        self.update()
        self.changed.emit()

    def undo(self):
        if not self.operations:
            return
        self.redo_operations.append(self.operations.pop())
        self._render_operations()
        self.changed.emit()

    def redo(self):
        if not self.redo_operations:
            return
        operation = self.redo_operations.pop()
        self.operations.append(operation)
        self._apply_operation(operation)
        self.changed.emit()

    def _render_operations(self):
        self.image.fill(Qt.GlobalColor.transparent)
        painter = QPainter(self.image)
        for operation in self.operations:
            self._paint_operation(painter, operation)
        painter.end()
        self.update()

    def _apply_operation(self, operation):
        painter = QPainter(self.image)
        self._paint_operation(painter, operation)
        painter.end()

    def _paint_operation(self, painter, operation):
        kind = operation["kind"]
        if kind == "image":
            image = QImage.fromData(base64.b64decode(operation["data"]))
            painter.drawImage(QPointF(0, 0), image)
            return

        color = _color_from_operation(operation)
        if kind == "background":
            painter.fillRect(self.image.rect(), color)
            return

        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, kind != "pixel")
        if kind == "eraser":
            painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_Clear)
            pen = QPen(
                Qt.GlobalColor.white,
                max(1, int(operation.get("width", 1))),
                Qt.PenStyle.SolidLine,
                Qt.PenCapStyle.RoundCap,
                Qt.PenJoinStyle.RoundJoin,
            )
            points = _operation_points(operation)
            painter.setPen(pen)
            path = QPainterPath(QPointF(*points[0]))
            for x, y in points[1:]:
                path.lineTo(x, y)
            if len(points) == 1:
                painter.drawPoint(QPointF(*points[0]))
            else:
                painter.drawPath(path)
        elif kind == "stroke":
            pen = QPen(
                color,
                max(1, int(operation.get("width", 1))),
                Qt.PenStyle.SolidLine,
                Qt.PenCapStyle.RoundCap,
                Qt.PenJoinStyle.RoundJoin,
            )
            points = _operation_points(operation)
            painter.setPen(pen)
            path = QPainterPath(QPointF(*points[0]))
            for x, y in points[1:]:
                path.lineTo(x, y)
            if len(points) == 1:
                painter.drawPoint(QPointF(*points[0]))
            else:
                painter.drawPath(path)
        elif kind == "pixel":
            size = max(1, int(operation.get("size", 1)))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(color)
            for x, y in _operation_points(operation):
                painter.drawRect(QRectF(x, y, size, size))
        elif kind in {"line", "rectangle", "ellipse"}:
            x, y, width, height = operation["bounds"]
            painter.setPen(
                QPen(
                    color,
                    max(1, int(operation.get("width", 1))),
                    Qt.PenStyle.SolidLine,
                    Qt.PenCapStyle.RoundCap,
                    Qt.PenJoinStyle.RoundJoin,
                )
            )
            painter.setBrush(Qt.BrushStyle.NoBrush)
            bounds = QRectF(x, y, width, height).normalized()
            if kind == "line":
                painter.drawLine(bounds.topLeft(), bounds.bottomRight())
            elif kind == "rectangle":
                painter.drawRect(bounds)
            else:
                painter.drawEllipse(bounds)
        elif kind == "texture":
            x, y, width, height = operation["bounds"]
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(
                QBrush(_texture_pixmap(color, operation.get("texture", "Dots")))
            )
            painter.drawRect(QRectF(x, y, width, height).normalized())
        elif kind == "text":
            font = QFont("Arial")
            font.setPixelSize(max(1, int(operation.get("size", 24))))
            painter.setFont(font)
            painter.setPen(color)
            painter.drawText(
                QPointF(float(operation["x"]), float(operation["y"])),
                str(operation.get("text", "")),
            )
        painter.restore()

    def _image_point(self, position):
        point = QPointF(position.x() / self.zoom, position.y() / self.zoom)
        return QPointF(
            max(0.0, min(point.x(), self.image.width() - 1)),
            max(0.0, min(point.y(), self.image.height() - 1)),
        )

    def _record_point(self, point):
        x, y = point.x(), point.y()
        if self.tool == "pixel":
            size = max(1, int(self.pixel_size))
            x = int(x // size) * size
            y = int(y // size) * size
        pair = [float(x), float(y)]
        if not self._points or self._points[-1] != pair:
            self._points.append(pair)

    def mousePressEvent(self, event):
        if event.button() != Qt.MouseButton.LeftButton:
            return
        point = self._image_point(event.position())
        if self.tool == "picker":
            self.color_picked.emit(self.image.pixelColor(round(point.x()), round(point.y())))
            return
        if self.tool == "text":
            self.text_requested.emit(point)
            return
        self._drawing = True
        self._start = point
        self._end = point
        self._points = []
        if self.tool in {"brush", "pixel", "eraser"}:
            self._record_point(point)
        self.update()

    def mouseMoveEvent(self, event):
        if not self._drawing:
            return
        point = self._image_point(event.position())
        self._end = point
        if self.tool in {"brush", "pixel", "eraser"}:
            self._record_point(point)
        self.update()

    def mouseReleaseEvent(self, event):
        if not self._drawing or event.button() != Qt.MouseButton.LeftButton:
            return
        self._end = self._image_point(event.position())
        color = self.color.name()
        alpha = self.color.alpha()
        width = max(1, int(self.brush_size))
        if self.tool == "brush":
            operation = {
                "kind": "stroke",
                "points": self._points,
                "color": color,
                "alpha": alpha,
                "width": width,
            }
        elif self.tool == "pixel":
            operation = {
                "kind": "pixel",
                "points": self._points,
                "color": color,
                "alpha": alpha,
                "size": max(1, int(self.pixel_size)),
            }
        elif self.tool == "eraser":
            operation = {
                "kind": "eraser",
                "points": self._points,
                "width": width,
            }
        elif self.tool in {"line", "rectangle", "ellipse", "texture"}:
            x1, y1 = self._start.x(), self._start.y()
            x2, y2 = self._end.x(), self._end.y()
            operation = {
                "kind": self.tool,
                "bounds": [min(x1, x2), min(y1, y2), abs(x2 - x1), abs(y2 - y1)],
                "color": color,
                "alpha": alpha,
                "width": width,
            }
            if self.tool == "texture":
                operation["texture"] = self.texture
        else:
            self._drawing = False
            self.update()
            return
        self._drawing = False
        self.add_operation(operation)

    def paintEvent(self, _event):
        if self.image.isNull():
            return
        painter = QPainter(self)
        painter.scale(self.zoom, self.zoom)
        tile_size = 16
        for y in range(0, self.image.height(), tile_size):
            for x in range(0, self.image.width(), tile_size):
                shade = 58 if (x // tile_size + y // tile_size) % 2 else 38
                painter.fillRect(
                    QRectF(x, y, tile_size, tile_size),
                    QColor(shade, shade, shade),
                )
        painter.drawImage(QPointF(0, 0), self.image)
        if self._drawing and self.tool in {
            "line",
            "rectangle",
            "ellipse",
            "texture",
        }:
            x1, y1 = self._start.x(), self._start.y()
            x2, y2 = self._end.x(), self._end.y()
            preview = {
                "kind": self.tool,
                "bounds": [min(x1, x2), min(y1, y2), abs(x2 - x1), abs(y2 - y1)],
                "color": self.color.name(),
                "alpha": self.color.alpha(),
                "width": self.brush_size,
                "texture": self.texture,
            }
            self._paint_operation(painter, preview)
        elif self._drawing and self.tool in {"brush", "pixel", "eraser"}:
            preview = {
                "kind": "stroke" if self.tool == "brush" else self.tool,
                "points": self._points,
                "color": self.color.name(),
                "alpha": self.color.alpha(),
                "width": self.brush_size,
                "size": self.pixel_size,
            }
            self._paint_operation(painter, preview)
        painter.end()

    def to_svg(self):
        return _canvas_to_svg(self)


class PaintWindow(QMainWindow):
    def __init__(self, working_directory=None, parent=None):
        super().__init__(parent)
        self.working_directory = Path(working_directory or Path.cwd()).resolve()
        self.project_path = None
        self.source_image_path = None
        self._dirty = False
        self._tool_actions = {}
        self.setWindowTitle("Universal Vault Paint")
        self.resize(1120, 780)
        self.setMinimumSize(720, 520)
        self.setWindowFlag(Qt.WindowType.Window, True)
        self.setAcceptDrops(True)
        self.setStyleSheet(
            "QMainWindow, QWidget { background: #000000; color: #00FF41; "
            "font-family: Consolas, monospace; }"
            "QToolBar { background: #0a0a0a; border: 0; spacing: 4px; }"
            "QToolButton, QPushButton { background: #111111; color: #00FF41; "
            "padding: 6px 9px; border: 0; }"
            "QToolButton:hover, QPushButton:hover { background: #1b1b1b; }"
            "QLineEdit, QSpinBox, QComboBox { background: #0a0a0a; "
            "color: #00FF41; border: 1px solid #1b1b1b; padding: 4px; }"
            "QScrollArea { border: 1px solid #1b1b1b; background: #080808; }"
            "QStatusBar { background: #0a0a0a; color: #00FF41; }"
        )

        self.canvas = PaintCanvas(self)
        self.canvas.changed.connect(self._on_canvas_changed)
        self.canvas.text_requested.connect(self._insert_text)
        self.canvas.color_picked.connect(self._set_color)
        self._create_actions()

        scroll_area = QScrollArea(self)
        scroll_area.setWidgetResizable(False)
        scroll_area.setAlignment(Qt.AlignmentFlag.AlignCenter)
        scroll_area.setWidget(self.canvas)
        self.setCentralWidget(scroll_area)
        self.statusBar().showMessage(
            "Transparent 512 x 512 canvas. Choose a tool and draw."
        )
        self._dirty = False
        self._update_title()

    def _create_actions(self):
        file_toolbar = QToolBar("Canvas", self)
        file_toolbar.setMovable(False)
        self.addToolBar(file_toolbar)
        actions = (
            ("NEW", self.new_canvas, "Ctrl+N"),
            ("OPEN", self.open_file, "Ctrl+O"),
            ("SAVE", self.save_current, "Ctrl+S"),
            ("SAVE XML", self.save_project, "Ctrl+Shift+S"),
            ("EXPORT", self.export_artwork, ""),
            ("UNDO", self.undo, "Ctrl+Z"),
            ("REDO", self.redo, "Ctrl+Y"),
        )
        for label, callback, shortcut in actions:
            action = QAction(label, self)
            action.setShortcut(shortcut)
            action.triggered.connect(callback)
            file_toolbar.addAction(action)
            if label == "UNDO":
                self._undo_action = action
            elif label == "REDO":
                self._redo_action = action

        tool_toolbar = QToolBar("Drawing Tools", self)
        tool_toolbar.setMovable(False)
        self.addToolBar(tool_toolbar)
        group = QActionGroup(self)
        group.setExclusive(True)
        for label, tool in _TOOLS:
            action = QAction(label, self)
            action.setCheckable(True)
            action.setActionGroup(group)
            action.triggered.connect(
                lambda _checked=False, selected=tool: self._set_tool(selected)
            )
            tool_toolbar.addAction(action)
            self._tool_actions[tool] = action
        self._tool_actions["brush"].setChecked(True)

        tool_toolbar.addSeparator()
        tool_toolbar.addWidget(QLabel(" Size "))
        self.size_input = QSpinBox(self)
        self.size_input.setRange(1, 200)
        self.size_input.setValue(5)
        self.size_input.setToolTip("Brush or shape outline size")
        self.size_input.valueChanged.connect(
            lambda value: setattr(self.canvas, "brush_size", value)
        )
        tool_toolbar.addWidget(self.size_input)

        tool_toolbar.addWidget(QLabel(" Pixel "))
        self.pixel_input = QSpinBox(self)
        self.pixel_input.setRange(1, 64)
        self.pixel_input.setValue(8)
        self.pixel_input.setToolTip("Pixel-art block size")
        self.pixel_input.valueChanged.connect(
            lambda value: setattr(self.canvas, "pixel_size", value)
        )
        tool_toolbar.addWidget(self.pixel_input)

        self.color_action = QAction("COLOR", self)
        self.color_action.triggered.connect(self._choose_color)
        tool_toolbar.addAction(self.color_action)
        self._set_color(self.canvas.color)

        tool_toolbar.addWidget(QLabel(" Texture "))
        self.texture_input = QComboBox(self)
        self.texture_input.addItems(_TEXTURES)
        self.texture_input.currentTextChanged.connect(
            lambda value: setattr(self.canvas, "texture", value)
        )
        tool_toolbar.addWidget(self.texture_input)

        tool_toolbar.addWidget(QLabel(" Zoom "))
        self.zoom_input = QSpinBox(self)
        self.zoom_input.setRange(25, 400)
        self.zoom_input.setValue(100)
        self.zoom_input.setSuffix("%")
        self.zoom_input.valueChanged.connect(
            lambda value: self.canvas.set_zoom(value / 100)
        )
        tool_toolbar.addWidget(self.zoom_input)
        self._update_history_actions()

    def _set_tool(self, tool):
        self.canvas.tool = tool
        self.statusBar().showMessage(f"{tool.title()} tool selected.")

    def _choose_color(self):
        color = QColorDialog.getColor(
            self.canvas.color,
            self,
            "Choose Drawing Color",
            QColorDialog.ColorDialogOption.ShowAlphaChannel,
        )
        if color.isValid():
            self._set_color(color)

    def _set_color(self, color):
        self.canvas.color = QColor(color)
        self.color_action.setText(f"COLOR {self.canvas.color.name().upper()}")

    def _insert_text(self, point):
        from PySide6.QtWidgets import QInputDialog

        text, accepted = QInputDialog.getText(self, "Add Logo Text", "Text:")
        if not accepted or not text:
            return
        self.canvas.add_operation(
            {
                "kind": "text",
                "x": point.x(),
                "y": point.y(),
                "text": text,
                "color": self.canvas.color.name(),
                "alpha": self.canvas.color.alpha(),
                "size": self.canvas.brush_size * 6,
            }
        )

    def new_canvas(self):
        if not self._confirm_discard():
            return
        from PySide6.QtWidgets import QInputDialog

        width, accepted = QInputDialog.getInt(
            self, "New Canvas", "Width (pixels):", 512, 1, _MAX_CANVAS_SIZE
        )
        if not accepted:
            return
        height, accepted = QInputDialog.getInt(
            self, "New Canvas", "Height (pixels):", 512, 1, _MAX_CANVAS_SIZE
        )
        if not accepted:
            return
        self.canvas.new_canvas(width, height)
        self.project_path = None
        self.source_image_path = None
        self._dirty = False
        self._update_title()
        self.statusBar().showMessage(f"New transparent canvas: {width} x {height}.")

    def open_file(self):
        if not self._confirm_discard():
            return
        path, _ = QFileDialog.getOpenFileName(
            self,
            "Open Image or Paint Project",
            str(self.working_directory),
            "Artwork (*.png *.jpg *.jpeg *.bmp *.gif *.tif *.tiff *.webp *.ico *.xml);;All Files (*.*)",
        )
        if path:
            self.open_path(path)

    def open_path(self, path):
        path = Path(path)
        try:
            if path.suffix.casefold() == ".xml":
                self._load_project(path)
                self.source_image_path = None
            else:
                reader = QImageReader(str(path))
                reader.setAutoTransform(True)
                size = reader.size()
                if size.width() > 0 and size.height() > 0:
                    _safe_canvas_size(size.width(), size.height())
                image = reader.read()
                if image.isNull():
                    raise PaintError(reader.errorString() or "Unsupported image.")
                self.canvas.load_image(image)
                self.project_path = None
                self.source_image_path = path.resolve()
                self._dirty = False
                self._update_title()
            self.statusBar().showMessage(f"Opened {path.name}.")
        except (OSError, PaintError, ET.ParseError) as error:
            QMessageBox.critical(self, "Open Artwork", str(error))

    def _load_project(self, path):
        try:
            if path.stat().st_size > _MAX_PROJECT_BYTES:
                raise PaintError("The project is too large to open.")
            root = ET.parse(path).getroot()
            if root.tag != "paint-project" or root.get("version") != "1":
                raise PaintError("This is not a supported Paint project.")
            width, height = _safe_canvas_size(root.get("width"), root.get("height"))
            operations = []
            for element in root.findall("operation"):
                try:
                    operation = json.loads(element.text or "{}")
                except json.JSONDecodeError as error:
                    raise PaintError("The project contains invalid drawing data.") from error
                _validate_operation(operation)
                operations.append(operation)
                if len(operations) > _MAX_PROJECT_OPERATIONS:
                    raise PaintError("The project contains too many drawing operations.")
            self.canvas.load_operations(width, height, operations)
            self.project_path = path
            self._dirty = False
            self._update_title()
        except (OSError, ValueError) as error:
            if isinstance(error, PaintError):
                raise
            raise PaintError(f"Could not read the paint project: {error}") from error

    def save_project(self):
        path = self.project_path
        if path is None:
            path, _ = QFileDialog.getSaveFileName(
                self,
                "Save Paint Project",
                str(self.working_directory / "artwork.xml"),
                "Paint project (*.xml)",
            )
            if not path:
                return
            path = Path(path)
            if path.suffix.casefold() != ".xml":
                path = path.with_suffix(".xml")
        try:
            self._write_project(path)
            self.project_path = path
            self._dirty = False
            self._update_title()
            self.statusBar().showMessage(f"Saved editable project: {path}")
        except (OSError, PaintError) as error:
            QMessageBox.critical(self, "Save Paint Project", str(error))

    def save_current(self):
        if self.source_image_path is None:
            self.save_project()
            return
        try:
            self._save_image_to(self.source_image_path)
            self._dirty = False
            self._update_title()
            self.statusBar().showMessage(f"Saved image: {self.source_image_path}")
        except (OSError, PaintError) as error:
            QMessageBox.critical(self, "Save Image", str(error))

    def _save_image_to(self, path):
        path = Path(path)
        suffix = path.suffix.casefold()
        formats = {
            ".png": "PNG",
            ".jpg": "JPEG",
            ".jpeg": "JPEG",
            ".bmp": "BMP",
            ".gif": "GIF",
            ".webp": "WEBP",
            ".tif": "TIFF",
            ".tiff": "TIFF",
        }
        temporary_path = path.with_name(path.name + ".tmp")
        try:
            if suffix == ".ico":
                self._write_icon(temporary_path)
            else:
                image_format = formats.get(suffix)
                if image_format is None:
                    raise PaintError(f"Saving this image format is not supported: {suffix}")
                image = self._export_image(suffix)
                if not image.save(str(temporary_path), image_format):
                    raise PaintError(f"Could not save image to {path}.")
            temporary_path.replace(path)
        except (OSError, PaintError) as error:
            try:
                temporary_path.unlink(missing_ok=True)
            except OSError as cleanup_error:
                raise PaintError(
                    f"Could not save the image ({error}); temporary-file cleanup failed: "
                    f"{cleanup_error}"
                ) from cleanup_error
            if isinstance(error, PaintError):
                raise
            raise PaintError(f"Could not save image to {path}: {error}") from error

    def _write_project(self, path):
        root = ET.Element(
            "paint-project",
            {
                "version": "1",
                "width": str(self.canvas.image.width()),
                "height": str(self.canvas.image.height()),
            },
        )
        for operation in self.canvas.operations:
            element = ET.SubElement(root, "operation")
            element.text = json.dumps(operation, ensure_ascii=True, separators=(",", ":"))
        temporary_path = path.with_name(path.name + ".tmp")
        try:
            ET.ElementTree(root).write(
                temporary_path,
                encoding="utf-8",
                xml_declaration=True,
            )
            if temporary_path.stat().st_size > _MAX_PROJECT_BYTES:
                raise PaintError("The project is too large to save.")
            temporary_path.replace(path)
        except (OSError, PaintError) as error:
            try:
                temporary_path.unlink(missing_ok=True)
            except OSError as cleanup_error:
                raise PaintError(
                    f"Could not save the project ({error}); temporary-file cleanup failed: "
                    f"{cleanup_error}"
                ) from cleanup_error
            if isinstance(error, PaintError):
                raise
            raise PaintError(f"Could not write the project file: {error}") from error

    def export_artwork(self):
        filters = (
            "PNG image (*.png)",
            "JPEG image (*.jpg *.jpeg)",
            "SVG vector artwork (*.svg)",
            "Windows icon (*.ico)",
            "Paint project XML (*.xml)",
        )
        path, selected_filter = QFileDialog.getSaveFileName(
            self,
            "Export Artwork",
            str(self.working_directory / "artwork.png"),
            ";;".join(filters),
        )
        if not path:
            return
        path = Path(path)
        if not path.suffix:
            extensions = (".png", ".jpg", ".svg", ".ico", ".xml")
            path = path.with_suffix(
                extensions[
                    next(
                        (i for i, item in enumerate(filters) if item == selected_filter),
                        0,
                    )
                ]
            )
        suffix = path.suffix.casefold()
        try:
            if suffix == ".xml":
                self._write_project(path)
            elif suffix == ".svg":
                path.write_text(self.canvas.to_svg(), encoding="utf-8")
            elif suffix == ".ico":
                self._write_icon(path)
            elif suffix in {".png", ".jpg", ".jpeg"}:
                image = self._export_image(suffix)
                if not image.save(str(path)):
                    raise PaintError(f"Could not export image to {path}.")
            else:
                raise PaintError("Choose PNG, JPEG, SVG, ICO, or XML output.")
            self.statusBar().showMessage(f"Exported artwork: {path}")
        except (OSError, PaintError) as error:
            QMessageBox.critical(self, "Export Artwork", str(error))

    def _export_image(self, suffix):
        if suffix not in {".jpg", ".jpeg"}:
            return self.canvas.image
        flattened = QImage(
            self.canvas.image.size(),
            QImage.Format.Format_RGB32,
        )
        flattened.fill(QColor("#ffffff"))
        painter = QPainter(flattened)
        painter.drawImage(QPointF(0, 0), self.canvas.image)
        painter.end()
        return flattened

    def _write_icon(self, path):
        try:
            image = PillowImage.open(io.BytesIO(_image_png_bytes(self.canvas.image))).convert(
                "RGBA"
            )
            image.save(
                str(path),
                format="ICO",
                sizes=[(16, 16), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)],
            )
        except (OSError, ValueError) as error:
            raise PaintError(f"Could not create the icon file: {error}") from error

    def undo(self):
        self.canvas.undo()
        self._update_history_actions()

    def redo(self):
        self.canvas.redo()
        self._update_history_actions()

    def _update_history_actions(self):
        if hasattr(self, "_undo_action"):
            self._undo_action.setEnabled(bool(self.canvas.operations))
            self._redo_action.setEnabled(bool(self.canvas.redo_operations))

    def _on_canvas_changed(self):
        self._dirty = True
        self._update_title()
        self._update_history_actions()

    def _update_title(self):
        if self.project_path:
            name = self.project_path.name
        elif self.source_image_path:
            name = self.source_image_path.name
        else:
            name = "Untitled"
        marker = " *" if self._dirty else ""
        self.setWindowTitle(f"{name}{marker} - Universal Vault Paint")

    def _confirm_discard(self):
        if not self._dirty:
            return True
        answer = QMessageBox.question(
            self,
            "Unsaved Artwork",
            "Discard unsaved artwork?",
            QMessageBox.StandardButton.Discard | QMessageBox.StandardButton.Cancel,
            QMessageBox.StandardButton.Cancel,
        )
        return answer == QMessageBox.StandardButton.Discard

    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dropEvent(self, event):
        urls = event.mimeData().urls()
        if urls and self._confirm_discard():
            path = urls[0].toLocalFile()
            if path:
                self.open_path(path)

    def closeEvent(self, event):
        if self._confirm_discard():
            event.accept()
        else:
            event.ignore()


def _svg_operation(operation, texture_ids):
    kind = operation["kind"]
    opacity = _svg_opacity(operation)
    color = html.escape(operation.get("color", "#000000"), quote=True)
    if kind == "background":
        return (
            f'<rect width="100%" height="100%" fill="{color}" '
            f'fill-opacity="{opacity:g}"/>'
        )
    if kind == "image":
        data = operation["data"]
        return (
            f'<image width="100%" height="100%" '
            f'href="data:image/png;base64,{data}"/>'
        )
    if kind in {"stroke", "pixel"}:
        points = _operation_points(operation)
        if kind == "pixel":
            size = max(1, int(operation.get("size", 1)))
            rectangles = []
            for x, y in points:
                rectangles.append(
                    f"M {x:g} {y:g} h {size} v {size} h {-size} Z"
                )
            return (
                f'<path d="{" ".join(rectangles)}" fill="{color}" '
                f'fill-opacity="{opacity:g}"/>'
            )
        return (
            f'<path d="{_svg_points(points)}" fill="none" stroke="{color}" '
            f'stroke-opacity="{opacity:g}" stroke-width="{max(1, int(operation.get("width", 1)))}" '
            'stroke-linecap="round" stroke-linejoin="round"/>'
        )
    if kind == "eraser":
        return (
            f'<path d="{_svg_points(_operation_points(operation))}" fill="none" '
            f'stroke="#000000" stroke-width="{max(1, int(operation.get("width", 1)))}" '
            'stroke-linecap="round" stroke-linejoin="round"/>'
        )
    if kind in {"line", "rectangle", "ellipse"}:
        x, y, width, height = operation["bounds"]
        stroke_width = max(1, int(operation.get("width", 1)))
        if kind == "line":
            return (
                f'<path d="M {x:g} {y:g} L {x + width:g} {y + height:g}" '
                f'fill="none" stroke="{color}" stroke-opacity="{opacity:g}" '
                f'stroke-width="{stroke_width}" stroke-linecap="round"/>'
            )
        if kind == "rectangle":
            return (
                f'<rect x="{x:g}" y="{y:g}" width="{width:g}" height="{height:g}" '
                f'fill="none" stroke="{color}" stroke-opacity="{opacity:g}" '
                f'stroke-width="{stroke_width}"/>'
            )
        return (
            f'<ellipse cx="{x + width / 2:g}" cy="{y + height / 2:g}" '
            f'rx="{width / 2:g}" ry="{height / 2:g}" fill="none" '
            f'stroke="{color}" stroke-opacity="{opacity:g}" stroke-width="{stroke_width}"/>'
        )
    if kind == "texture":
        x, y, width, height = operation["bounds"]
        pattern_id = texture_ids[id(operation)]
        return (
            f'<rect x="{x:g}" y="{y:g}" width="{width:g}" height="{height:g}" '
            f'fill="url(#{pattern_id})" fill-opacity="{opacity:g}"/>'
        )
    if kind == "text":
        text = html.escape(str(operation.get("text", "")))
        return (
            f'<text x="{float(operation["x"]):g}" y="{float(operation["y"]):g}" '
            f'font-family="Arial" font-size="{max(1, int(operation.get("size", 24)))}" '
            f'fill="{color}" fill-opacity="{opacity:g}">{text}</text>'
        )
    return ""


def _svg_texture_definition(pattern_id, texture, color):
    if texture == "Dots":
        shapes = (
            f'<circle cx="4" cy="4" r="1.5" fill="{color}"/>'
            f'<circle cx="12" cy="12" r="1.5" fill="{color}"/>'
        )
    elif texture == "Grid":
        shapes = f'<path d="M0 0H16M0 0V16" stroke="{color}" stroke-width="1"/>'
    elif texture == "Diagonal":
        shapes = f'<path d="M-4 16L16-4M4 20L20 4" stroke="{color}" stroke-width="2"/>'
    elif texture == "Cross":
        shapes = f'<path d="M8 2V14M2 8H14" stroke="{color}" stroke-width="2"/>'
    else:
        shapes = (
            f'<path d="M0 0H8V8H0ZM8 8H16V16H8Z" fill="{color}"/>'
        )
    return (
        f'<pattern id="{pattern_id}" width="16" height="16" '
        f'patternUnits="userSpaceOnUse">{shapes}</pattern>'
    )


def _canvas_to_svg(canvas):
    definitions = []
    texture_ids = {}
    erasers = {}
    for index, operation in enumerate(canvas.operations):
        if operation["kind"] == "texture":
            pattern_id = f"texture-{index}"
            texture_ids[id(operation)] = pattern_id
            color = operation.get("color", "#000000")
            definitions.append(
                _svg_texture_definition(pattern_id, operation.get("texture", "Dots"), color)
            )
        elif operation["kind"] == "eraser":
            mask_id = f"erase-{index}"
            erasers[index] = mask_id
            path = _svg_points(_operation_points(operation))
            definitions.append(
                f'<mask id="{mask_id}" maskUnits="userSpaceOnUse" x="0" y="0" '
                f'width="{canvas.image.width()}" height="{canvas.image.height()}">'
                f'<rect width="100%" height="100%" fill="#ffffff"/>'
                f'<path d="{path}" fill="none" stroke="#000000" '
                f'stroke-width="{max(1, int(operation.get("width", 1)))}" '
                'stroke-linecap="round" stroke-linejoin="round"/></mask>'
            )

    content = ""
    for index, operation in enumerate(canvas.operations):
        if operation["kind"] == "eraser":
            content = f'<g mask="url(#{erasers[index]})">{content}</g>'
        else:
            content += _svg_operation(operation, texture_ids)
    definitions_xml = f"<defs>{''.join(definitions)}</defs>" if definitions else ""
    return (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<svg xmlns="http://www.w3.org/2000/svg" '
        f'width="{canvas.image.width()}" height="{canvas.image.height()}" '
        f'viewBox="0 0 {canvas.image.width()} {canvas.image.height()}">'
        f"{definitions_xml}{content}</svg>"
    )


if __name__ == "__main__":
    application = QApplication.instance() or QApplication(sys.argv)
    if len(sys.argv) > 1 and sys.argv[1] == "--edit-image":
        if len(sys.argv) < 3:
            raise SystemExit("Usage: Paint.py --edit-image <image-path>")
        image_path = Path(sys.argv[2]).resolve()
        window = PaintWindow(image_path.parent)
        window.open_path(image_path)
    else:
        initial_directory = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else Path.cwd()
        window = PaintWindow(initial_directory)
    window.show()
    sys.exit(application.exec())
