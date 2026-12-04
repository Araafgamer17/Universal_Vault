import os
import sys

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDragEnterEvent, QDropEvent, QKeySequence, QShortcut
from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer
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


class AudioPlayer(QWidget):
    def __init__(self, audio_path=None, master=None):
        self._owns_app = QApplication.instance() is None
        if self._owns_app:
            self.app = QApplication(sys.argv)
        else:
            self.app = QApplication.instance()

        super().__init__(master)

        self.setWindowTitle("Universal Vault Audio Player")
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.Window)
        self.resize(680, 300)
        self.setMinimumSize(480, 240)
        self.setAcceptDrops(True)

        self._drag_pos = None
        self._is_seeking = False
        self._volume_level = 0.75

        self.player = QMediaPlayer(self)
        self.audio_output = QAudioOutput(self)
        self.audio_output.setVolume(self._volume_level)
        self.player.setAudioOutput(self.audio_output)

        self._setup_ui()
        self._connect_signals()
        self._setup_shortcuts()

        self.show()
        if audio_path:
            self.load_audio(audio_path)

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

        self.header = QFrame(self)
        self.header.setObjectName("panel")
        self.header.setFixedHeight(36)
        header_layout = QHBoxLayout(self.header)
        header_layout.setContentsMargins(10, 0, 4, 0)

        self.title_label = QLabel(" ♪ UNIVERSAL VAULT // AUDIO PLAYER")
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

        display_panel = QFrame(self)
        display_panel.setObjectName("panel")
        display_layout = QVBoxLayout(display_panel)
        display_layout.addStretch()

        self.note_label = QLabel("♫")
        self.note_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.note_label.setStyleSheet(
            "color: #00FF41; font-size: 64px; background: transparent;"
        )
        display_layout.addWidget(self.note_label)

        self.status_lbl = QLabel("[ STANDBY ]")
        self.status_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.status_lbl.setStyleSheet("background: transparent; font-size: 11px;")
        display_layout.addWidget(self.status_lbl)
        display_layout.addStretch()
        root_layout.addWidget(display_panel, stretch=1)

        seek_panel = QFrame(self)
        seek_panel.setObjectName("panel")
        seek_layout = QHBoxLayout(seek_panel)
        seek_layout.setContentsMargins(10, 4, 10, 4)

        self.time_current_lbl = QLabel("00:00")
        self.time_current_lbl.setStyleSheet(
            "background: transparent; font-weight: bold;"
        )
        seek_layout.addWidget(self.time_current_lbl)

        self.seek_slider = QSlider(Qt.Orientation.Horizontal, seek_panel)
        self.seek_slider.setRange(0, 0)
        seek_layout.addWidget(self.seek_slider, stretch=1)

        self.time_total_lbl = QLabel("00:00")
        self.time_total_lbl.setStyleSheet(
            "color: #888888; background: transparent; font-weight: bold;"
        )
        seek_layout.addWidget(self.time_total_lbl)
        root_layout.addWidget(seek_panel)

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
        controls_layout.addStretch()

        self.vol_pct_lbl = QLabel("75%")
        self.vol_pct_lbl.setStyleSheet(
            "color: #888888; background: transparent; font-weight: bold;"
        )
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
        QShortcut(QKeySequence(Qt.Key.Key_Space), self).activated.connect(
            self.toggle_play_pause
        )
        QShortcut(QKeySequence(Qt.Key.Key_Left), self).activated.connect(
            lambda: self.seek_relative(-5000)
        )
        QShortcut(QKeySequence(Qt.Key.Key_Right), self).activated.connect(
            lambda: self.seek_relative(5000)
        )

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
            local_path = urls[0].toLocalFile()
            if os.path.isfile(local_path):
                self.load_audio(local_path)

    def open_file_dialog(self):
        path, _ = QFileDialog.getOpenFileName(
            self,
            "Select Audio File",
            "",
            "Audio Files (*.mp3 *.wav *.ogg *.flac *.m4a *.aac *.wma *.opus);;All Files (*.*)",
        )
        if path:
            self.load_audio(path)

    def load_audio(self, path: str):
        self.title_label.setText(f" ♪ {os.path.basename(path).upper()}")
        self.status_lbl.setText("[ LOADING ]")
        self.player.setSource(QUrl.fromLocalFile(os.path.abspath(path)))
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

    def seek_relative(self, delta_ms: int):
        target = max(0, min(self.player.duration(), self.player.position() + delta_ms))
        self.player.setPosition(target)

    def _on_seek_start(self):
        self._is_seeking = True

    def _on_seek_end(self):
        self._is_seeking = False
        self.player.setPosition(self.seek_slider.value())

    def _on_position_changed(self, pos_ms: int):
        self.time_current_lbl.setText(self._format_time(pos_ms))
        if not self._is_seeking:
            self.seek_slider.setValue(pos_ms)

    def _on_duration_changed(self, dur_ms: int):
        self.seek_slider.setRange(0, max(0, dur_ms))
        self.time_total_lbl.setText(self._format_time(dur_ms))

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

    @staticmethod
    def _format_time(ms: int) -> str:
        total_sec = max(0, int(ms // 1000))
        hrs = total_sec // 3600
        mins = (total_sec % 3600) // 60
        secs = total_sec % 60
        if hrs > 0:
            return f"{hrs:02d}:{mins:02d}:{secs:02d}"
        return f"{mins:02d}:{secs:02d}"

    def closeEvent(self, event):
        self.player.stop()
        super().closeEvent(event)

    def run(self):
        if self._owns_app:
            sys.exit(self.app.exec())


if __name__ == "__main__":
    initial_file = sys.argv[1] if len(sys.argv) > 1 else None
    player = AudioPlayer(audio_path=initial_file)
    player.run()
