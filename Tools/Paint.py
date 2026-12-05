import base64
import binascii
from collections import deque
import html
import io
import json
import math
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

from PIL import Image as PillowImage
from PySide6.QtCore import QBuffer, QIODevice, QPoint, QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import (
    QAction,
    QBrush,
    QColor,
    QFont,
    QImage,
    QImageReader,
    QKeySequence,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QShortcut,
)
from PySide6.QtWidgets import (
    QApplication,
    QButtonGroup,
    QCheckBox,
    QColorDialog,
    QComboBox,
    QDockWidget,
    QFileDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSlider,
    QSpinBox,
    QToolBar,
    QToolButton,
    QVBoxLayout,
    QWidget,
)


_MAX_CANVAS_SIZE = 4096
_MAX_PROJECT_BYTES = 128 * 1024 * 1024
_MAX_PROJECT_OPERATIONS = 50000
_TOOLS = (
    ("BRUSH", "brush", "B", "Freehand smooth stroke (B)"),
    ("PIXEL", "pixel", "P", "Grid-snapped pixel brush (P)"),
    ("ERASER", "eraser", "E", "Erase to transparency (E)"),
    ("FILL", "fill", "G", "Flood-fill contiguous region (G)"),
    ("LINE", "line", "L", "Straight line segment (L)"),
    ("RECT", "rectangle", "R", "Rectangle outline or filled box (R)"),
    ("ELLIPSE", "ellipse", "O", "Ellipse / circle outline or filled (O)"),
    ("TEXT", "text", "T", "Place crisp text on canvas (T)"),
    ("TEXTURE", "texture", "X", "Fill region with pattern tile (X)"),
    ("PICKER", "picker", "I", "Sample color from canvas (I)"),
)
_TEXTURES = ("Dots", "Grid", "Diagonal", "Cross", "Checker")
_SWATCHES = (
    "#00FF41",
    "#00CC33",
    "#008F11",
    "#FFFFFF",
    "#B0B0B0",
    "#404040",
    "#000000",
    "#FF4141",
    "#FF9F1C",
    "#FFE600",
    "#00E5FF",
    "#3B82F6",
    "#A855F7",
    "#FF4DFF",
)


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
        "fill",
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
    if kind == "fill":
        try:
            x, y = float(operation["x"]), float(operation["y"])
        except (KeyError, TypeError, ValueError) as error:
            raise PaintError("The project contains invalid fill coordinates.") from error
        if not math.isfinite(x) or not math.isfinite(y):
            raise PaintError("The project contains invalid fill coordinates.")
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


def _flood_fill_image(image, start_x, start_y, fill_color):
    width = image.width()
    height = image.height()
    if width <= 0 or height <= 0:
        return
    sx = max(0, min(int(round(start_x)), width - 1))
    sy = max(0, min(int(round(start_y)), height - 1))

    target_rgba = image.pixel(sx, sy)
    replacement_rgba = QColor(fill_color).rgba()
    if target_rgba == replacement_rgba:
        return

    visited = bytearray(width * height)
    queue = deque([(sx, sy)])
    visited[sy * width + sx] = 1

    while queue:
        x, y = queue.popleft()
        image.setPixel(x, y, replacement_rgba)
        for nx, ny in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
            if 0 <= nx < width and 0 <= ny < height:
                idx = ny * width + nx
                if not visited[idx] and image.pixel(nx, ny) == target_rgba:
                    visited[idx] = 1
                    queue.append((nx, ny))


class PaintCanvas(QWidget):
    changed = Signal()
    text_requested = Signal(QPointF)
    color_picked = Signal(QColor)
    cursor_moved = Signal(int, int)
    zoom_changed = Signal(int)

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
        self.fill_shapes = False
        self.zoom = 1.0
        self._drawing = False
        self._panning = False
        self._pan_start = QPoint()
        self._start = QPointF()
        self._end = QPointF()
        self._points = []
        self.setMouseTracking(True)
        self.setCursor(Qt.CursorShape.CrossCursor)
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
        clamped = max(0.25, min(float(zoom), 4.0))
        if abs(clamped - self.zoom) < 1e-4:
            return
        self.zoom = clamped
        self._resize_to_image()
        self.zoom_changed.emit(round(self.zoom * 100))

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
            {
                "kind": "image",
                "data": base64.b64encode(_image_png_bytes(converted)).decode("ascii"),
            }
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
        self.update()
        self.changed.emit()

    def _render_operations(self):
        self.image.fill(Qt.GlobalColor.transparent)
        painter = QPainter(self.image)
        for operation in self.operations:
            self._paint_operation(painter, operation)
        painter.end()
        self.update()

    def _apply_operation(self, operation):
        if operation["kind"] == "fill":
            _flood_fill_image(
                self.image,
                float(operation["x"]),
                float(operation["y"]),
                _color_from_operation(operation),
            )
            return
        painter = QPainter(self.image)
        self._paint_operation(painter, operation)
        painter.end()

    def _paint_operation(self, painter, operation):
        kind = operation["kind"]
        if kind == "image":
            image = QImage.fromData(base64.b64decode(operation["data"]))
            painter.drawImage(QPointF(0, 0), image)
            return
        if kind == "fill":
            _flood_fill_image(
                self.image,
                float(operation["x"]),
                float(operation["y"]),
                _color_from_operation(operation),
            )
            return

        color = _color_from_operation(operation)
        if kind == "background":
            painter.fillRect(self.image.rect(), color)
            return

        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, kind != "pixel")
        if kind in {"eraser", "stroke"}:
            if kind == "eraser":
                painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_Clear)
                pen_color = Qt.GlobalColor.white
            else:
                pen_color = color
            pen = QPen(
                pen_color,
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
            stroke_width = max(1, int(operation.get("width", 1)))
            filled = bool(operation.get("filled", False))
            painter.setPen(
                QPen(
                    color,
                    stroke_width,
                    Qt.PenStyle.SolidLine,
                    Qt.PenCapStyle.RoundCap,
                    Qt.PenJoinStyle.RoundJoin,
                )
            )
            painter.setBrush(QBrush(color) if filled else Qt.BrushStyle.NoBrush)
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
            font = QFont("Consolas")
            font.setPixelSize(max(12, int(operation.get("size", 24))))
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

    def _scroll_area(self):
        parent = self.parentWidget()
        while parent is not None:
            if isinstance(parent, QScrollArea):
                return parent
            parent = parent.parentWidget()
        return None

    def wheelEvent(self, event):
        if event.modifiers() & Qt.KeyboardModifier.ControlModifier:
            delta = event.angleDelta().y()
            if delta > 0:
                self.set_zoom(self.zoom + 0.25)
            elif delta < 0:
                self.set_zoom(self.zoom - 0.25)
            event.accept()
            return
        super().wheelEvent(event)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.MiddleButton:
            self._panning = True
            self._pan_start = event.globalPosition().toPoint()
            self.setCursor(Qt.CursorShape.ClosedHandCursor)
            event.accept()
            return
        if event.button() != Qt.MouseButton.LeftButton:
            return
        point = self._image_point(event.position())
        self.cursor_moved.emit(int(round(point.x())), int(round(point.y())))
        if self.tool == "picker":
            self.color_picked.emit(
                self.image.pixelColor(round(point.x()), round(point.y()))
            )
            return
        if self.tool == "fill":
            self.add_operation(
                {
                    "kind": "fill",
                    "x": point.x(),
                    "y": point.y(),
                    "color": self.color.name(),
                    "alpha": self.color.alpha(),
                }
            )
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
        if self._panning:
            area = self._scroll_area()
            if area is not None:
                current = event.globalPosition().toPoint()
                delta = current - self._pan_start
                self._pan_start = current
                area.horizontalScrollBar().setValue(
                    area.horizontalScrollBar().value() - delta.x()
                )
                area.verticalScrollBar().setValue(
                    area.verticalScrollBar().value() - delta.y()
                )
            event.accept()
            return

        point = self._image_point(event.position())
        self.cursor_moved.emit(int(round(point.x())), int(round(point.y())))
        if not self._drawing:
            return
        self._end = point
        if self.tool in {"brush", "pixel", "eraser"}:
            self._record_point(point)
        self.update()

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.MiddleButton and self._panning:
            self._panning = False
            self.setCursor(Qt.CursorShape.CrossCursor)
            event.accept()
            return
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
            if self.tool in {"rectangle", "ellipse"}:
                operation["filled"] = bool(self.fill_shapes)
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
                shade = 44 if (x // tile_size + y // tile_size) % 2 else 28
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
                "filled": self.fill_shapes,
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

        border_pen = QPen(QColor("#00FF41"), max(1.0, 1.0 / self.zoom))
        border_pen.setCosmetic(True)
        painter.setPen(border_pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawRect(QRectF(0, 0, self.image.width(), self.image.height()))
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
        self._tool_buttons = {}
        self.setWindowTitle("Universal Vault Paint")
        self.resize(1220, 820)
        self.setMinimumSize(820, 560)
        self.setWindowFlag(Qt.WindowType.Window, True)
        self.setAcceptDrops(True)
        self.setStyleSheet(
            """
            QMainWindow, QWidget {
                background-color: #000000;
                color: #00FF41;
                font-family: Consolas, monospace;
            }
            QToolBar {
                background-color: #0a0a0a;
                border-bottom: 1px solid #162816;
                spacing: 4px;
                padding: 4px 6px;
            }
            QToolButton, QPushButton {
                background-color: #111111;
                color: #00FF41;
                border: 1px solid #1b2e1b;
                padding: 6px 10px;
                font-size: 11px;
                font-weight: bold;
            }
            QToolButton:hover, QPushButton:hover {
                background-color: #182618;
                border: 1px solid #00FF41;
            }
            QToolButton:pressed, QPushButton:pressed {
                background-color: #00FF41;
                color: #000000;
            }
            QToolButton:checked, QPushButton:checked {
                background-color: #003366;
                color: #00FF41;
                border: 1px solid #00FF41;
            }
            QDockWidget {
                background-color: #050505;
                color: #00FF41;
                font-weight: bold;
            }
            QDockWidget::title {
                background-color: #0a0a0a;
                color: #00FF41;
                padding: 7px 10px;
                border-bottom: 1px solid #162816;
                text-align: left;
            }
            QFrame#panelCard {
                background-color: #080808;
                border: 1px solid #162816;
            }
            QLabel#sectionTitle {
                color: #888888;
                font-size: 10px;
                font-weight: bold;
                letter-spacing: 1px;
                background: transparent;
            }
            QLabel#valueBadge {
                color: #00FF41;
                background-color: #0a0a0a;
                border: 1px solid #1b2e1b;
                padding: 2px 6px;
                font-size: 11px;
            }
            QSpinBox, QComboBox {
                background-color: #0a0a0a;
                color: #00FF41;
                border: 1px solid #1b2e1b;
                padding: 4px 6px;
                font-size: 11px;
            }
            QSpinBox:focus, QComboBox:focus {
                border: 1px solid #00FF41;
            }
            QComboBox QAbstractItemView {
                background-color: #0a0a0a;
                color: #00FF41;
                selection-background-color: #003366;
            }
            QSlider::groove:horizontal {
                height: 4px;
                background: #141f14;
            }
            QSlider::sub-page:horizontal {
                background: #00FF41;
            }
            QSlider::handle:horizontal {
                background: #00FF41;
                width: 10px;
                margin: -4px 0;
            }
            QCheckBox {
                color: #00FF41;
                spacing: 6px;
                font-size: 11px;
                background: transparent;
            }
            QCheckBox::indicator {
                width: 14px;
                height: 14px;
                border: 1px solid #00FF41;
                background: #0a0a0a;
            }
            QCheckBox::indicator:checked {
                background: #00FF41;
            }
            QScrollArea {
                border: none;
                background-color: #050505;
            }
            QScrollBar:vertical, QScrollBar:horizontal {
                background: #0a0a0a;
                width: 10px;
                height: 10px;
            }
            QScrollBar::handle:vertical, QScrollBar::handle:horizontal {
                background: #1b2e1b;
            }
            QScrollBar::handle:vertical:hover, QScrollBar::handle:horizontal:hover {
                background: #00FF41;
            }
            QStatusBar {
                background-color: #0a0a0a;
                color: #00FF41;
                border-top: 1px solid #162816;
                font-size: 11px;
            }
            """
        )

        self.canvas = PaintCanvas(self)
        self.canvas.changed.connect(self._on_canvas_changed)
        self.canvas.text_requested.connect(self._insert_text)
        self.canvas.color_picked.connect(self._set_color)
        self.canvas.cursor_moved.connect(self._update_cursor_status)
        self.canvas.zoom_changed.connect(self._sync_zoom_controls)

        self._create_top_toolbar()
        self._create_tools_dock()
        self._create_properties_dock()
        self._setup_shortcuts()

        scroll_area = QScrollArea(self)
        scroll_area.setWidgetResizable(False)
        scroll_area.setAlignment(Qt.AlignmentFlag.AlignCenter)
        scroll_area.setWidget(self.canvas)
        self.setCentralWidget(scroll_area)

        self._setup_status_bar()
        self._set_color(self.canvas.color)
        self._set_tool("brush")
        self._dirty = False
        self._update_title()
        self._update_history_actions()

    def _create_top_toolbar(self):
        file_toolbar = QToolBar("Studio Bar", self)
        file_toolbar.setMovable(False)
        self.addToolBar(Qt.ToolBarArea.TopToolBarArea, file_toolbar)

        actions = (
            ("NEW", self.new_canvas, "Ctrl+N", "Create a new transparent canvas"),
            ("OPEN", self.open_file, "Ctrl+O", "Open an image or Paint XML project"),
            ("SAVE", self.save_current, "Ctrl+S", "Save changes to current file"),
            ("SAVE XML", self.save_project, "Ctrl+Shift+S", "Save editable XML project"),
            ("EXPORT", self.export_artwork, "", "Export as PNG, JPEG, SVG, ICO, or XML"),
            ("UNDO", self.undo, "Ctrl+Z", "Undo last operation"),
            ("REDO", self.redo, "Ctrl+Y", "Redo undone operation"),
        )
        for label, callback, shortcut, tip in actions:
            action = QAction(label, self)
            if shortcut:
                action.setShortcut(shortcut)
            action.setToolTip(tip)
            action.triggered.connect(callback)
            file_toolbar.addAction(action)
            if label == "UNDO":
                self._undo_action = action
            elif label == "REDO":
                self._redo_action = action

        spacer = QWidget(self)
        spacer.setSizePolicy(
            spacer.sizePolicy().horizontalPolicy().Expanding,
            spacer.sizePolicy().verticalPolicy().Preferred,
        )
        file_toolbar.addWidget(spacer)

        zoom_out_btn = QToolButton(self)
        zoom_out_btn.setText("−")
        zoom_out_btn.setToolTip("Zoom Out (Ctrl+-)")
        zoom_out_btn.clicked.connect(lambda: self.canvas.set_zoom(self.canvas.zoom - 0.25))
        file_toolbar.addWidget(zoom_out_btn)

        self.zoom_input = QSpinBox(self)
        self.zoom_input.setRange(25, 400)
        self.zoom_input.setSingleStep(25)
        self.zoom_input.setValue(100)
        self.zoom_input.setSuffix("%")
        self.zoom_input.setToolTip("Canvas Zoom (Ctrl + Mouse Wheel)")
        self.zoom_input.valueChanged.connect(
            lambda value: self.canvas.set_zoom(value / 100)
        )
        file_toolbar.addWidget(self.zoom_input)

        zoom_in_btn = QToolButton(self)
        zoom_in_btn.setText("+")
        zoom_in_btn.setToolTip("Zoom In (Ctrl++)")
        zoom_in_btn.clicked.connect(lambda: self.canvas.set_zoom(self.canvas.zoom + 0.25))
        file_toolbar.addWidget(zoom_in_btn)

        reset_zoom_btn = QToolButton(self)
        reset_zoom_btn.setText("100%")
        reset_zoom_btn.setToolTip("Reset Zoom to 100% (Ctrl+0)")
        reset_zoom_btn.clicked.connect(lambda: self.canvas.set_zoom(1.0))
        file_toolbar.addWidget(reset_zoom_btn)

    def _create_tools_dock(self):
        dock = QDockWidget("TOOLS", self)
        dock.setAllowedAreas(
            Qt.DockWidgetArea.LeftDockWidgetArea | Qt.DockWidgetArea.RightDockWidgetArea
        )
        dock.setFeatures(
            QDockWidget.DockWidgetFeature.DockWidgetMovable
            | QDockWidget.DockWidgetFeature.DockWidgetFloatable
        )

        container = QWidget(dock)
        container.setFixedWidth(164)
        layout = QVBoxLayout(container)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(8)

        grid_card = QFrame(container)
        grid_card.setObjectName("panelCard")
        grid_layout = QGridLayout(grid_card)
        grid_layout.setContentsMargins(6, 6, 6, 6)
        grid_layout.setSpacing(5)

        self._tool_group = QButtonGroup(self)
        self._tool_group.setExclusive(True)

        for idx, (label, tool, key, tip) in enumerate(_TOOLS):
            btn = QToolButton(grid_card)
            btn.setText(f"{label}\n[{key}]")
            btn.setToolTip(tip)
            btn.setCheckable(True)
            btn.setMinimumSize(68, 46)
            btn.clicked.connect(
                lambda _checked=False, selected=tool: self._set_tool(selected)
            )
            self._tool_group.addButton(btn)
            self._tool_buttons[tool] = btn
            grid_layout.addWidget(btn, idx // 2, idx % 2)

        layout.addWidget(grid_card)

        hint_card = QFrame(container)
        hint_card.setObjectName("panelCard")
        hint_layout = QVBoxLayout(hint_card)
        hint_layout.setContentsMargins(8, 8, 8, 8)
        hint_layout.setSpacing(4)
        hint_title = QLabel("NAVIGATION")
        hint_title.setObjectName("sectionTitle")
        hint_layout.addWidget(hint_title)
        hint_body = QLabel("• Ctrl+Wheel: Zoom\n• Middle Drag: Pan\n• Ctrl+S: Save")
        hint_body.setStyleSheet("color: #888888; font-size: 10px; background: transparent;")
        hint_layout.addWidget(hint_body)
        layout.addWidget(hint_card)

        layout.addStretch(1)
        dock.setWidget(container)
        self.addDockWidget(Qt.DockWidgetArea.LeftDockWidgetArea, dock)

    def _create_properties_dock(self):
        dock = QDockWidget("INSPECTOR", self)
        dock.setAllowedAreas(
            Qt.DockWidgetArea.LeftDockWidgetArea | Qt.DockWidgetArea.RightDockWidgetArea
        )
        dock.setFeatures(
            QDockWidget.DockWidgetFeature.DockWidgetMovable
            | QDockWidget.DockWidgetFeature.DockWidgetFloatable
        )

        container = QWidget(dock)
        container.setFixedWidth(250)
        layout = QVBoxLayout(container)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(8)

        # Color Card
        color_card = QFrame(container)
        color_card.setObjectName("panelCard")
        color_layout = QVBoxLayout(color_card)
        color_layout.setContentsMargins(8, 8, 8, 8)
        color_layout.setSpacing(6)

        color_hdr = QHBoxLayout()
        color_title = QLabel("ACTIVE COLOR")
        color_title.setObjectName("sectionTitle")
        color_hdr.addWidget(color_title)
        color_hdr.addStretch()
        self.color_hex_lbl = QLabel("#00FF41")
        self.color_hex_lbl.setObjectName("valueBadge")
        color_hdr.addWidget(self.color_hex_lbl)
        color_layout.addLayout(color_hdr)

        self.color_preview_btn = QPushButton("PICK CUSTOM COLOR", color_card)
        self.color_preview_btn.setFixedHeight(32)
        self.color_preview_btn.clicked.connect(self._choose_color)
        color_layout.addWidget(self.color_preview_btn)

        swatch_grid = QGridLayout()
        swatch_grid.setSpacing(4)
        for idx, hex_code in enumerate(_SWATCHES):
            swatch = QPushButton(color_card)
            swatch.setFixedSize(28, 22)
            swatch.setToolTip(hex_code)
            swatch.setStyleSheet(
                f"background-color: {hex_code}; border: 1px solid #2b2b2b; padding: 0;"
            )
            swatch.clicked.connect(
                lambda _checked=False, c=hex_code: self._apply_swatch(c)
            )
            swatch_grid.addWidget(swatch, idx // 7, idx % 7)
        color_layout.addLayout(swatch_grid)
        layout.addWidget(color_card)

        # Stroke & Opacity Card
        stroke_card = QFrame(container)
        stroke_card.setObjectName("panelCard")
        stroke_layout = QVBoxLayout(stroke_card)
        stroke_layout.setContentsMargins(8, 8, 8, 8)
        stroke_layout.setSpacing(6)

        stroke_title = QLabel("BRUSH & OPACITY")
        stroke_title.setObjectName("sectionTitle")
        stroke_layout.addWidget(stroke_title)

        self.size_input, self.size_slider = self._add_slider_row(
            stroke_layout, "Size", 1, 200, 5, self._on_brush_size_changed
        )
        self.pixel_input, self.pixel_slider = self._add_slider_row(
            stroke_layout, "Pixel", 1, 64, 8, self._on_pixel_size_changed
        )
        self.alpha_input, self.alpha_slider = self._add_slider_row(
            stroke_layout, "Alpha", 0, 255, 255, self._on_alpha_changed
        )
        layout.addWidget(stroke_card)

        # Shape & Pattern Card
        options_card = QFrame(container)
        options_card.setObjectName("panelCard")
        options_layout = QVBoxLayout(options_card)
        options_layout.setContentsMargins(8, 8, 8, 8)
        options_layout.setSpacing(6)

        options_title = QLabel("SHAPE & PATTERN")
        options_title.setObjectName("sectionTitle")
        options_layout.addWidget(options_title)

        self.fill_checkbox = QCheckBox("Fill Rectangle / Ellipse", options_card)
        self.fill_checkbox.toggled.connect(
            lambda checked: setattr(self.canvas, "fill_shapes", checked)
        )
        options_layout.addWidget(self.fill_checkbox)

        tex_row = QHBoxLayout()
        tex_lbl = QLabel("Texture:")
        tex_lbl.setStyleSheet("font-size: 11px; background: transparent;")
        tex_row.addWidget(tex_lbl)
        self.texture_input = QComboBox(options_card)
        self.texture_input.addItems(_TEXTURES)
        self.texture_input.currentTextChanged.connect(
            lambda value: setattr(self.canvas, "texture", value)
        )
        tex_row.addWidget(self.texture_input, stretch=1)
        options_layout.addLayout(tex_row)
        layout.addWidget(options_card)

        layout.addStretch(1)
        dock.setWidget(container)
        self.addDockWidget(Qt.DockWidgetArea.RightDockWidgetArea, dock)

    def _add_slider_row(self, parent_layout, label_text, minimum, maximum, initial, callback):
        top_row = QHBoxLayout()
        lbl = QLabel(label_text)
        lbl.setStyleSheet("font-size: 11px; background: transparent;")
        top_row.addWidget(lbl)
        top_row.addStretch()

        spin = QSpinBox(self)
        spin.setRange(minimum, maximum)
        spin.setValue(initial)
        spin.setFixedWidth(64)
        top_row.addWidget(spin)
        parent_layout.addLayout(top_row)

        slider = QSlider(Qt.Orientation.Horizontal, self)
        slider.setRange(minimum, maximum)
        slider.setValue(initial)
        parent_layout.addWidget(slider)

        def sync_from_spin(val):
            slider.blockSignals(True)
            slider.setValue(val)
            slider.blockSignals(False)
            callback(val)

        def sync_from_slider(val):
            spin.blockSignals(True)
            spin.setValue(val)
            spin.blockSignals(False)
            callback(val)

        spin.valueChanged.connect(sync_from_spin)
        slider.valueChanged.connect(sync_from_slider)
        return spin, slider

    def _setup_shortcuts(self):
        for _label, tool, key, _tip in _TOOLS:
            QShortcut(QKeySequence(key), self).activated.connect(
                lambda selected=tool: self._set_tool(selected)
            )
        QShortcut(QKeySequence("Ctrl+="), self).activated.connect(
            lambda: self.canvas.set_zoom(self.canvas.zoom + 0.25)
        )
        QShortcut(QKeySequence("Ctrl+-"), self).activated.connect(
            lambda: self.canvas.set_zoom(self.canvas.zoom - 0.25)
        )
        QShortcut(QKeySequence("Ctrl+0"), self).activated.connect(
            lambda: self.canvas.set_zoom(1.0)
        )

    def _setup_status_bar(self):
        status = self.statusBar()
        self.status_msg_lbl = QLabel("READY")
        self.status_msg_lbl.setStyleSheet("background: transparent; padding-left: 6px;")
        status.addWidget(self.status_msg_lbl, stretch=1)

        self.coords_lbl = QLabel("X: 0  Y: 0")
        self.coords_lbl.setStyleSheet("background: transparent; padding: 0 10px;")
        status.addPermanentWidget(self.coords_lbl)

        self.dims_lbl = QLabel("512 × 512 px")
        self.dims_lbl.setStyleSheet("background: transparent; padding: 0 10px;")
        status.addPermanentWidget(self.dims_lbl)

    def _update_cursor_status(self, x, y):
        self.coords_lbl.setText(f"X: {x}  Y: {y}")

    def _sync_zoom_controls(self, pct):
        self.zoom_input.blockSignals(True)
        self.zoom_input.setValue(pct)
        self.zoom_input.blockSignals(False)

    def _on_brush_size_changed(self, value):
        self.canvas.brush_size = int(value)

    def _on_pixel_size_changed(self, value):
        self.canvas.pixel_size = int(value)

    def _on_alpha_changed(self, value):
        updated = QColor(self.canvas.color)
        updated.setAlpha(int(value))
        self.canvas.color = updated

    def _apply_swatch(self, hex_code):
        color = QColor(hex_code)
        color.setAlpha(self.canvas.color.alpha())
        self._set_color(color)

    def _set_tool(self, tool):
        self.canvas.tool = tool
        btn = self._tool_buttons.get(tool)
        if btn is not None and not btn.isChecked():
            btn.setChecked(True)
        self.status_msg_lbl.setText(f"TOOL: {tool.upper()}")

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
        hex_name = self.canvas.color.name().upper()
        self.color_hex_lbl.setText(hex_name)
        text_fg = "#000000" if self.canvas.color.lightness() > 130 else "#00FF41"
        self.color_preview_btn.setStyleSheet(
            f"background-color: {hex_name}; color: {text_fg}; "
            "border: 1px solid #00FF41; font-weight: bold;"
        )
        if hasattr(self, "alpha_input"):
            self.alpha_input.blockSignals(True)
            self.alpha_input.setValue(self.canvas.color.alpha())
            self.alpha_input.blockSignals(False)
        if hasattr(self, "alpha_slider"):
            self.alpha_slider.blockSignals(True)
            self.alpha_slider.setValue(self.canvas.color.alpha())
            self.alpha_slider.blockSignals(False)

    def _insert_text(self, point):
        text, accepted = QInputDialog.getText(self, "Add Text", "Text:")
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
                "size": max(12, self.canvas.brush_size * 5),
            }
        )

    def new_canvas(self):
        if not self._confirm_discard():
            return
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
        self.dims_lbl.setText(f"{width} × {height} px")
        self.status_msg_lbl.setText(f"NEW CANVAS ({width} × {height})")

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
            self.dims_lbl.setText(
                f"{self.canvas.image.width()} × {self.canvas.image.height()} px"
            )
            self.status_msg_lbl.setText(f"OPENED: {path.name}")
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
            self.status_msg_lbl.setText(f"SAVED XML: {path.name}")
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
            self.status_msg_lbl.setText(f"SAVED: {self.source_image_path.name}")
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
            self.status_msg_lbl.setText(f"EXPORTED: {path.name}")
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
    if kind == "fill":
        return (
            f'<rect width="100%" height="100%" fill="{color}" '
            f'fill-opacity="{opacity * 0.25:g}"/>'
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
        filled = bool(operation.get("filled", False))
        fill_attr = f'fill="{color}" fill-opacity="{opacity:g}"' if filled else 'fill="none"'
        if kind == "line":
            return (
                f'<path d="M {x:g} {y:g} L {x + width:g} {y + height:g}" '
                f'fill="none" stroke="{color}" stroke-opacity="{opacity:g}" '
                f'stroke-width="{stroke_width}" stroke-linecap="round"/>'
            )
        if kind == "rectangle":
            return (
                f'<rect x="{x:g}" y="{y:g}" width="{width:g}" height="{height:g}" '
                f'{fill_attr} stroke="{color}" stroke-opacity="{opacity:g}" '
                f'stroke-width="{stroke_width}"/>'
            )
        return (
            f'<ellipse cx="{x + width / 2:g}" cy="{y + height / 2:g}" '
            f'rx="{width / 2:g}" ry="{height / 2:g}" {fill_attr} '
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
            f'font-family="Consolas" font-size="{max(12, int(operation.get("size", 24)))}" '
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