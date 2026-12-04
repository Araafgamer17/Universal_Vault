import atexit
import os
import shutil
import signal
import sys
import tempfile
import uuid

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDragEnterEvent, QDropEvent, QKeySequence, QShortcut
from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer
from PySide6.QtMultimediaWidgets import QVideoWidget
from PySide6.QtWidgets import (
    QApplication,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSizeGrip,
    QSlider,
    QVBoxLayout,
    QWidget,
)

TEMP_TRACKER = []


def cleanup_all_temps(*args):
    """Forcefully removes all tracked temporary files and directories."""
    for path in TEMP_TRACKER:
        try:
            if os.path.exists(path):
                if os.path.isdir(path):
                    shutil.rmtree(path, ignore_errors=True)
                else:
                    os.remove(path)
        except OSError:
            pass
    if args:
        sys.exit(0)


atexit.register(cleanup_all_temps)
if sys.platform != "win32":
    signal.signal(signal.SIGTERM, cleanup_all_temps)
    signal.signal(signal.SIGHUP, cleanup_all_temps)
signal.signal(signal.SIGINT, cleanup_all_temps)


def get_temp_path(ext=".mp4"):
    """Generates a tracked temporary file path."""
    if ext and not ext.startswith("."):
        ext = f".{ext}"
    temp_file = os.path.join(tempfile.gettempdir(), f"{uuid.uuid4()}{ext}")
    TEMP_TRACKER.append(temp_file)
    return temp_file


def format_time(ms: int) -> str:
    """Formats milliseconds into MM:SS or HH:MM:SS."""
    if not ms or ms < 0:
        ms = 0
    total_sec = int(ms // 1000)
    hrs = total_sec // 3600
    mins = (total_sec % 3600) // 60
    secs = total_sec % 60
    if hrs > 0:
        return f"{hrs:02d}:{mins:02d}:{secs:02d}"
    return f"{mins:02d}:{secs:02d}"


class VideoPlayer(QWidget):
    SPEEDS = [0.5, 1.0, 1.25, 1.5, 2.0]

    def __init__(self, video_path=None, master=None):
        self._owns_app = QApplication.instance() is None
        if self._owns_app:
            self.app = QApplication(sys.argv)
        else:
            self.app = QApplication.instance()

        super().__init__(master)

        self.setWindowTitle("Universal Vault Media Player")
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.Window)
        self.resize(900, 560)
        self.setMinimumSize(600, 360)
        self.setAcceptDrops(True)

        self._drag_pos = None
        self._is_seeking = False
        self._volume_level = 0.75
        self._speed_idx = 1  # 1.0x

        # Qt Multimedia setup
        self.player = QMediaPlayer(self)
        self.audio_output = QAudioOutput(self)
        self.audio_output.setVolume(self._volume_level)
        self.player.setAudioOutput(self.audio_output)

        self._setup_ui()
        self.player.setVideoOutput(self.video_widget)
        self._connect_signals()
        self._setup_shortcuts()

        self.show()
        if video_path:
            self.load_video(video_path)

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
            QSlider::groove:horizontal {
                height: 6px;
                background: #151515;
            }
            QSlider::handle:horizontal {
                background: #00FF41;
                width: 12px;
                margin: -3px 0;
            }
            QSlider::sub-page:horizontal {
                background: #00FF41;
            }
            """
        )

        root_layout = QVBoxLayout(self)
        root_layout.setContentsMargins(1, 1, 1, 1)
        root_layout.setSpacing(0)

        # Header Bar
        self.header = QFrame(self)
        self.header.setObjectName("panel")
        self.header.setFixedHeight(36)
        header_layout = QHBoxLayout(self.header)
        header_layout.setContentsMargins(10, 0, 4, 0)

        self.title_label = QLabel(" ▶ UNIVERSAL VAULT // MEDIA PLAYER")
        self.title_label.setStyleSheet("font-weight: bold; font-size: 12px; background: transparent;")
        header_layout.addWidget(self.title_label)
        header_layout.addStretch()

        self.open_btn = QPushButton("OPEN FILE")
        self.open_btn.clicked.connect(self.open_file_dialog)
        header_layout.addWidget(self.open_btn)

        self.fs_btn = QPushButton("[F11]")
        self.fs_btn.clicked.connect(self.toggle_fullscreen)
        header_layout.addWidget(self.fs_btn)

        self.exit_btn = QPushButton("✕")
        self.exit_btn.setObjectName("exitBtn")
        self.exit_btn.clicked.connect(self.close)
        header_layout.addWidget(self.exit_btn)

        root_layout.addWidget(self.header)

        # Video Display
        self.video_widget = QVideoWidget(self)
        self.video_widget.setStyleSheet("background-color: #000000;")
        root_layout.addWidget(self.video_widget, stretch=1)

        # Seek Row
        seek_panel = QFrame(self)
        seek_panel.setObjectName("panel")
        seek_layout = QHBoxLayout(seek_panel)
        seek_layout.setContentsMargins(10, 4, 10, 4)

        self.time_current_lbl = QLabel("00:00")
        self.time_current_lbl.setStyleSheet("background: transparent; font-weight: bold;")
        seek_layout.addWidget(self.time_current_lbl)

        self.seek_slider = QSlider(Qt.Orientation.Horizontal, seek_panel)
        self.seek_slider.setRange(0, 0)
        seek_layout.addWidget(self.seek_slider, stretch=1)

        self.time_total_lbl = QLabel("00:00")
        self.time_total_lbl.setStyleSheet("color: #888888; background: transparent; font-weight: bold;")
        seek_layout.addWidget(self.time_total_lbl)

        root_layout.addWidget(seek_panel)

        # Bottom Controls
        controls_panel = QFrame(self)
        controls_panel.setObjectName("panel")
        controls_layout = QHBoxLayout(controls_panel)
        controls_layout.setContentsMargins(10, 6, 10, 6)

        self.play_btn = QPushButton("▶ PLAY")
        self.play_btn.clicked.connect(self.toggle_play_pause)
        controls_layout.addWidget(self.play_btn)

        self.stop_btn = QPushButton("■ STOP")
        self.stop_btn.clicked.connect(self.stop_playback)
        controls_layout.addWidget(self.stop_btn)

        self.speed_btn = QPushButton("1.0x")
        self.speed_btn.clicked.connect(self.cycle_speed)
        controls_layout.addWidget(self.speed_btn)

        self.status_lbl = QLabel("[ STANDBY ]")
        self.status_lbl.setStyleSheet("background: transparent; font-size: 11px;")
        controls_layout.addWidget(self.status_lbl)

        controls_layout.addStretch()

        self.vol_pct_lbl = QLabel("75%")
        self.vol_pct_lbl.setStyleSheet("color: #888888; background: transparent; font-weight: bold;")
        controls_layout.addWidget(self.vol_pct_lbl)

        self.vol_slider = QSlider(Qt.Orientation.Horizontal, controls_panel)
        self.vol_slider.setRange(0, 100)
        self.vol_slider.setValue(int(self._volume_level * 100))
        self.vol_slider.setFixedWidth(110)
        self.vol_slider.valueChanged.connect(self.on_volume_change)
        controls_layout.addWidget(self.vol_slider)

        self.mute_btn = QPushButton("VOL")
        self.mute_btn.clicked.connect(self.toggle_mute)
        controls_layout.addWidget(self.mute_btn)
        controls_layout.addWidget(QSizeGrip(self))

        root_layout.addWidget(controls_panel)

    def _connect_signals(self):
        self.player.positionChanged.connect(self._on_position_changed)
        self.player.durationChanged.connect(self._on_duration_changed)
        self.player.playbackStateChanged.connect(self._on_state_changed)
        self.player.errorOccurred.connect(self._on_error)

        self.seek_slider.sliderPressed.connect(self._on_seek_start)
        self.seek_slider.sliderReleased.connect(self._on_seek_end)

    def _setup_shortcuts(self):
        QShortcut(QKeySequence(Qt.Key.Key_Space), self).activated.connect(self.toggle_play_pause)
        QShortcut(QKeySequence(Qt.Key.Key_F11), self).activated.connect(self.toggle_fullscreen)
        QShortcut(QKeySequence(Qt.Key.Key_Escape), self).activated.connect(self._exit_fullscreen)
        QShortcut(QKeySequence(Qt.Key.Key_Left), self).activated.connect(lambda: self.seek_relative(-5000))
        QShortcut(QKeySequence(Qt.Key.Key_Right), self).activated.connect(lambda: self.seek_relative(5000))

    # Window dragging
    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and event.position().y() <= self.header.height():
            self._drag_pos = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self._drag_pos is not None and (event.buttons() & Qt.MouseButton.LeftButton):
            if not self.isFullScreen():
                self.move(event.globalPosition().toPoint() - self._drag_pos)
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        self._drag_pos = None
        super().mouseReleaseEvent(event)

    # Drag & drop
    def dragEnterEvent(self, event: QDragEnterEvent):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dropEvent(self, event: QDropEvent):
        urls = event.mimeData().urls()
        if urls:
            local_path = urls[0].toLocalFile()
            if os.path.isfile(local_path):
                self.load_video(local_path)

    def toggle_fullscreen(self):
        if self.isFullScreen():
            self.showNormal()
        else:
            self.showFullScreen()

    def _exit_fullscreen(self):
        if self.isFullScreen():
            self.showNormal()

    def open_file_dialog(self):
        path, _ = QFileDialog.getOpenFileName(
            self,
            "Select Video File",
            "",
            "Video Files (*.mp4 *.avi *.mkv *.mov *.wmv *.flv *.webm);;All Files (*.*)",
        )
        if path:
            self.load_video(path)

    def load_video(self, path: str):
        self.title_label.setText(f" ▶ {os.path.basename(path).upper()}")
        self.status_lbl.setText("[ LOADING ]")
        self.player.setSource(QUrl.fromLocalFile(os.path.abspath(path)))
        self.player.setPlaybackRate(self.SPEEDS[self._speed_idx])
        self.player.play()

    def toggle_play_pause(self):
        if self.player.source().isEmpty():
            self.open_file_dialog()
            return
        if self.player.playbackState() == QMediaPlayer.PlaybackState.PlayingState:
            self.player.pause()
        else:
            self.player.play()

    def stop_playback(self):
        self.player.stop()
        self.seek_slider.setValue(0)
        self.time_current_lbl.setText("00:00")

    def cycle_speed(self):
        self._speed_idx = (self._speed_idx + 1) % len(self.SPEEDS)
        rate = self.SPEEDS[self._speed_idx]
        self.speed_btn.setText(f"{rate:.2g}x")
        self.player.setPlaybackRate(rate)

    def seek_relative(self, delta_ms: int):
        target = max(0, min(self.player.duration(), self.player.position() + delta_ms))
        self.player.setPosition(target)

    def _on_seek_start(self):
        self._is_seeking = True

    def _on_seek_end(self):
        self._is_seeking = False
        self.player.setPosition(self.seek_slider.value())

    def _on_position_changed(self, pos_ms: int):
        self.time_current_lbl.setText(format_time(pos_ms))
        if not self._is_seeking:
            self.seek_slider.setValue(pos_ms)

    def _on_duration_changed(self, dur_ms: int):
        self.seek_slider.setRange(0, max(0, dur_ms))
        self.time_total_lbl.setText(format_time(dur_ms))

    def _on_state_changed(self, state: QMediaPlayer.PlaybackState):
        if state == QMediaPlayer.PlaybackState.PlayingState:
            self.play_btn.setText("❚❚ PAUSE")
            self.status_lbl.setText("[ PLAYING ]")
        elif state == QMediaPlayer.PlaybackState.PausedState:
            self.play_btn.setText("▶ PLAY")
            self.status_lbl.setText("[ PAUSED ]")
        else:
            self.play_btn.setText("▶ PLAY")
            self.status_lbl.setText("[ STOPPED ]")

    def _on_error(self, error, error_string: str):
        if error != QMediaPlayer.Error.NoError:
            self.status_lbl.setText("[ ERROR ]")
            self.title_label.setText(f" ⚠ MEDIA ERROR: {error_string}")

    def on_volume_change(self, val: int):
        self._volume_level = max(0.0, min(1.0, val / 100.0))
        self.vol_pct_lbl.setText(f"{val}%")
        if val > 0 and self.audio_output.isMuted():
            self.audio_output.setMuted(False)
            self.mute_btn.setText("VOL")
        self.audio_output.setVolume(self._volume_level)

    def toggle_mute(self):
        muted = not self.audio_output.isMuted()
        self.audio_output.setMuted(muted)
        self.mute_btn.setText("MUTE" if muted else "VOL")

    def closeEvent(self, event):
        self.player.stop()
        if self._owns_app:
            cleanup_all_temps()
        super().closeEvent(event)

    def run(self):
        if self._owns_app:
            sys.exit(self.app.exec())


if __name__ == "__main__":
    initial_file = sys.argv[1] if len(sys.argv) > 1 else None
    player = VideoPlayer(video_path=initial_file)
    player.run()