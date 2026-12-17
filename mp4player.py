# -*- coding: utf-8 -*-
"""
MP4 플레이어 (Windows용 / PySide6)

실행           : python mp4player.py [동영상파일]
확장자 연결     : python mp4player.py --register [.mp4 .mkv ...]
연결 해제       : python mp4player.py --unregister

단축키
  Space        재생 / 일시정지
  F11, F       전체화면 <-> 창 모드   (영상 더블클릭도 동일)
  Esc          전체화면 해제
  좌 / 우      5초 뒤로 / 앞으로
  상 / 하      볼륨 +5 / -5   (영상 위 마우스 휠도 동일)
  M            음소거
  A / S        음성 트랙 / 자막 트랙 순환 (mkv 등 여러 트랙이 있을 때)
  Ctrl+O       파일 열기
"""
import os
import re
import sys

from PySide6.QtCore import QSettings, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QActionGroup, QKeySequence, QShortcut
from PySide6.QtMultimedia import QAudio, QAudioOutput, QMediaMetaData, QMediaPlayer
from PySide6.QtMultimediaWidgets import QVideoWidget
from PySide6.QtWidgets import (
    QApplication,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMenu,
    QMessageBox,
    QSlider,
    QStyle,
    QStyleOptionSlider,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

APP_NAME = "MP4 플레이어"
ORG = "MP4Player"
PROG_ID = "MP4Player.File"
DEFAULT_EXTS = [".mp4", ".mkv"]
VIDEO_EXTS = {".mp4", ".m4v", ".mkv", ".avi", ".mov", ".wmv", ".webm"}
VIDEO_FILTER = "동영상 (*.mp4 *.m4v *.mkv *.avi *.mov *.wmv *.webm);;모든 파일 (*.*)"

STYLE = """
QMainWindow { background: #000000; }
QWidget#controls { background: #1b1b1f; }
QWidget#controls QLabel { color: #e8e8ec; font-size: 13px; }
QToolButton { background: transparent; border: none; color: #e8e8ec;
              padding: 4px 8px; border-radius: 4px; font-size: 16px; }
QToolButton:hover { background: #34343c; }
QToolButton::menu-indicator { image: none; }
QLabel#subtitle { background: #000000; color: #ffffff; font-size: 20px; padding: 4px 16px; }
QSlider::groove:horizontal { height: 4px; background: #4a4a54; border-radius: 2px; }
QSlider::sub-page:horizontal { background: #4c8dff; border-radius: 2px; }
QSlider::handle:horizontal { width: 12px; height: 12px; margin: -4px 0;
                             background: #ffffff; border-radius: 6px; }
"""


# --------------------------------------------------------------------------
# 윈도우 확장자 연결 (HKEY_CURRENT_USER 만 사용 -> 관리자 권한 불필요)
# --------------------------------------------------------------------------
CLASSES = r"Software\Classes"
CAPS = r"Software\MP4Player\Capabilities"


def _launch_command():
    if getattr(sys, "frozen", False):  # PyInstaller 로 만든 exe
        return f'"{sys.executable}" "%1"'
    pyw = os.path.join(os.path.dirname(sys.executable), "pythonw.exe")
    if not os.path.exists(pyw):
        pyw = sys.executable
    return f'"{pyw}" "{os.path.abspath(__file__)}" "%1"'


def _reg_set(path, name, value, kind=None):
    import winreg

    with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, path, 0, winreg.KEY_SET_VALUE) as key:
        winreg.SetValueEx(key, name, 0, winreg.REG_SZ if kind is None else kind, value)


def _reg_delete_tree(path):
    import winreg

    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, path, 0, winreg.KEY_ALL_ACCESS) as key:
            while True:
                try:
                    sub = winreg.EnumKey(key, 0)
                except OSError:
                    break
                _reg_delete_tree(path + "\\" + sub)
        winreg.DeleteKey(winreg.HKEY_CURRENT_USER, path)
    except OSError:
        pass


def _notify_shell():
    import ctypes

    ctypes.windll.shell32.SHChangeNotify(0x08000000, 0, None, None)  # SHCNE_ASSOCCHANGED


def register_file_types(exts):
    import winreg

    prog = f"{CLASSES}\\{PROG_ID}"
    _reg_set(prog, "", f"{APP_NAME} 동영상")
    _reg_set(prog + r"\shell\open\command", "", _launch_command())
    if getattr(sys, "frozen", False):
        _reg_set(prog + r"\DefaultIcon", "", f'"{sys.executable}",0')

    _reg_set(CAPS, "ApplicationName", APP_NAME)
    _reg_set(CAPS, "ApplicationDescription", "동영상 플레이어")
    for ext in exts:
        _reg_set(f"{CLASSES}\\{ext}", "", PROG_ID)
        _reg_set(f"{CLASSES}\\{ext}\\OpenWithProgids", PROG_ID, b"", winreg.REG_NONE)
        _reg_set(CAPS + r"\FileAssociations", ext, PROG_ID)
    _reg_set(r"Software\RegisteredApplications", ORG, CAPS)
    _notify_shell()


def unregister_file_types():
    import winreg

    hkcu = winreg.HKEY_CURRENT_USER
    for ext in VIDEO_EXTS:
        try:
            with winreg.OpenKey(hkcu, f"{CLASSES}\\{ext}", 0,
                                winreg.KEY_SET_VALUE | winreg.KEY_QUERY_VALUE) as key:
                if winreg.QueryValueEx(key, "")[0] == PROG_ID:
                    winreg.DeleteValue(key, "")
        except OSError:
            pass
        try:
            with winreg.OpenKey(hkcu, f"{CLASSES}\\{ext}\\OpenWithProgids", 0,
                                winreg.KEY_SET_VALUE) as key:
                winreg.DeleteValue(key, PROG_ID)
        except OSError:
            pass
    _reg_delete_tree(f"{CLASSES}\\{PROG_ID}")
    _reg_delete_tree(r"Software\MP4Player")
    try:
        with winreg.OpenKey(hkcu, r"Software\RegisteredApplications", 0,
                            winreg.KEY_SET_VALUE) as key:
            winreg.DeleteValue(key, ORG)
    except OSError:
        pass
    _notify_shell()


def do_register(parent=None, exts=None):
    if sys.platform != "win32":
        QMessageBox.warning(parent, APP_NAME, "확장자 연결은 Windows에서만 지원합니다.")
        return
    try:
        register_file_types(exts or DEFAULT_EXTS)
    except Exception as ex:  # noqa: BLE001
        QMessageBox.critical(parent, APP_NAME, f"등록에 실패했습니다.\n{ex}")
        return
    QMessageBox.information(
        parent,
        APP_NAME,
        "확장자 등록이 끝났습니다.\n\n"
        "Windows 10/11은 보안상 프로그램이 '기본 앱'을 직접 바꿀 수 없습니다.\n"
        "열리는 '기본 앱' 설정에서 이 플레이어를 선택하거나,\n"
        "mp4 파일 우클릭 > 연결 프로그램 > 다른 앱 선택 > "
        f"'{APP_NAME}' > '항상 사용'을 한 번만 눌러 주세요.\n\n"
        "※ exe 파일을 다른 폴더로 옮기면 다시 등록해야 합니다.",
    )
    try:
        os.startfile("ms-settings:defaultapps")  # type: ignore[attr-defined]
    except Exception:  # noqa: BLE001
        pass


def do_unregister(parent=None):
    if sys.platform != "win32":
        return
    try:
        unregister_file_types()
    except Exception as ex:  # noqa: BLE001
        QMessageBox.critical(parent, APP_NAME, f"해제에 실패했습니다.\n{ex}")
        return
    QMessageBox.information(parent, APP_NAME, "확장자 연결을 해제했습니다.")


# --------------------------------------------------------------------------
# 위젯
# --------------------------------------------------------------------------
class ClickSlider(QSlider):
    """클릭한 지점으로 바로 이동하고, 그대로 드래그도 되는 슬라이더."""

    seeking = Signal(int)  # 사용자가 직접 바꾼 값

    def __init__(self, orientation=Qt.Orientation.Horizontal, parent=None):
        super().__init__(orientation, parent)
        self._pressed = False
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def is_dragging(self):
        return self._pressed

    def _value_at(self, x):
        opt = QStyleOptionSlider()
        self.initStyleOption(opt)
        groove = self.style().subControlRect(
            QStyle.ComplexControl.CC_Slider, opt, QStyle.SubControl.SC_SliderGroove, self)
        handle = self.style().subControlRect(
            QStyle.ComplexControl.CC_Slider, opt, QStyle.SubControl.SC_SliderHandle, self)
        span = max(1, groove.width() - handle.width())
        pos = int(x) - groove.x() - handle.width() // 2
        pos = max(0, min(pos, span))
        return QStyle.sliderValueFromPosition(self.minimum(), self.maximum(), pos, span)

    def _apply(self, event):
        value = self._value_at(event.position().x())
        self.setValue(value)
        self.seeking.emit(value)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self._pressed = True
            self._apply(event)
            event.accept()

    def mouseMoveEvent(self, event):
        if self._pressed:
            self._apply(event)
            event.accept()

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self._pressed = False
            event.accept()

    def wheelEvent(self, event):
        step = self.singleStep() * (1 if event.angleDelta().y() > 0 else -1)
        value = max(self.minimum(), min(self.maximum(), self.value() + step))
        self.setValue(value)
        self.seeking.emit(value)
        event.accept()


class VideoView(QVideoWidget):
    clicked = Signal()
    doubleClicked = Signal()
    moved = Signal()
    wheeled = Signal(int)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMouseTracking(True)
        self._last = None

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit()

    def mouseDoubleClickEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.doubleClicked.emit()

    def mouseMoveEvent(self, event):
        pos = event.globalPosition().toPoint()
        # 레이아웃이 바뀔 때 생기는 가짜 마우스 이동은 무시
        if self._last is None or (pos - self._last).manhattanLength() > 3:
            self._last = pos
            self.moved.emit()

    def wheelEvent(self, event):
        self.wheeled.emit(1 if event.angleDelta().y() > 0 else -1)


def fmt_time(ms):
    seconds = max(0, int(ms) // 1000)
    hours, rest = divmod(seconds, 3600)
    minutes, seconds = divmod(rest, 60)
    if hours:
        return f"{hours}:{minutes:02d}:{seconds:02d}"
    return f"{minutes:02d}:{seconds:02d}"


# --------------------------------------------------------------------------
# 메인 창
# --------------------------------------------------------------------------
class Player(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(APP_NAME)
        self.resize(1000, 620)
        self.setMinimumSize(520, 320)
        self.setAcceptDrops(True)
        self.settings = QSettings(ORG, "settings")
        self._maximized_before_fs = False

        # 재생 엔진
        self.player = QMediaPlayer(self)
        self.audio = QAudioOutput(self)
        self.player.setAudioOutput(self.audio)
        self.video = VideoView()
        self.player.setVideoOutput(self.video)

        # 자막 표시줄 (자막 트랙을 켰을 때만 보임)
        self.sub_label = QLabel("")
        self.sub_label.setObjectName("subtitle")
        self.sub_label.setTextFormat(Qt.TextFormat.PlainText)
        self.sub_label.setWordWrap(True)
        self.sub_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.sub_label.setMinimumHeight(60)
        self.sub_label.hide()

        # 컨트롤 바
        self.controls = QWidget()
        self.controls.setObjectName("controls")
        self.controls.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)

        self.btn_open = self._button("📂", "열기 (Ctrl+O)")
        self.btn_play = self._button("▶", "재생 / 일시정지 (Space)")
        self.btn_tracks = self._button("💬", "음성 / 자막 선택 (A / S)")
        self.btn_mute = self._button("🔊", "음소거 (M)")
        self.btn_full = self._button("⛶", "전체화면 (F11)")

        self.cur_label = QLabel("00:00")
        self.total_label = QLabel("00:00")
        self.cur_label.setMinimumWidth(52)
        self.total_label.setMinimumWidth(52)
        self.cur_label.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)

        self.seek = ClickSlider()
        self.seek.setRange(0, 0)
        self.seek.setSingleStep(5000)  # 휠 한 칸 = 5초

        self.vol = ClickSlider()
        self.vol.setRange(0, 100)
        self.vol.setSingleStep(5)
        self.vol.setFixedWidth(110)
        self.vol_label = QLabel("")
        self.vol_label.setMinimumWidth(40)

        row = QHBoxLayout(self.controls)
        row.setContentsMargins(10, 6, 10, 6)
        row.setSpacing(8)
        for w in (self.btn_open, self.btn_play, self.cur_label):
            row.addWidget(w)
        row.addWidget(self.seek, 1)
        for w in (self.total_label, self.btn_tracks, self.btn_mute, self.vol, self.vol_label, self.btn_full):
            row.addWidget(w)

        central = QWidget()
        col = QVBoxLayout(central)
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(0)
        col.addWidget(self.video, 1)
        col.addWidget(self.sub_label)
        col.addWidget(self.controls)
        self.setCentralWidget(central)

        # 시그널 연결
        self.btn_open.clicked.connect(self.open_dialog)
        self.btn_play.clicked.connect(self.toggle_play)
        self.btn_mute.clicked.connect(self.toggle_mute)
        self.btn_full.clicked.connect(lambda: self.toggle_fullscreen())

        self.player.positionChanged.connect(self._on_position)
        self.player.durationChanged.connect(self._on_duration)
        self.player.playbackStateChanged.connect(self._on_state)
        self.player.errorOccurred.connect(self._on_error)

        self.track_menu = QMenu(self)
        self.track_menu.aboutToShow.connect(self._build_track_menu)
        self.btn_tracks.setMenu(self.track_menu)
        self.btn_tracks.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        self.video.videoSink().subtitleTextChanged.connect(self._on_subtitle_text)

        self.seek.seeking.connect(self._on_seek_user)
        self.vol.valueChanged.connect(self._apply_volume)
        self.vol.seeking.connect(self._on_volume_user)

        self.video.clicked.connect(self._on_video_click)
        self.video.doubleClicked.connect(self._on_video_double_click)
        self.video.moved.connect(self._poke_controls)
        self.video.wheeled.connect(lambda d: self.nudge_volume(d * 5))
        self.video.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.video.customContextMenuRequested.connect(self._context_menu)

        # 단일 클릭(재생/정지)과 더블클릭(전체화면) 구분용
        self.click_timer = QTimer(self, singleShot=True)
        self.click_timer.timeout.connect(self.toggle_play)
        # 전체화면에서 컨트롤/커서 자동 숨김
        self.idle_timer = QTimer(self, singleShot=True)
        self.idle_timer.timeout.connect(self._hide_idle)

        # 단축키
        for key, fn in (
            ("Space", self.toggle_play),
            ("F11", lambda: self.toggle_fullscreen()),
            ("F", lambda: self.toggle_fullscreen()),
            ("Esc", lambda: self.toggle_fullscreen(False) if self.isFullScreen() else None),
            ("Left", lambda: self.seek_by(-5000)),
            ("Right", lambda: self.seek_by(5000)),
            ("Up", lambda: self.nudge_volume(5)),
            ("Down", lambda: self.nudge_volume(-5)),
            ("M", self.toggle_mute),
            ("A", self.cycle_audio),
            ("S", self.cycle_subtitle),
            ("Ctrl+O", self.open_dialog),
        ):
            QShortcut(QKeySequence(key), self, activated=fn)

        saved = self.settings.value("volume", 70)
        try:
            saved = int(saved)
        except (TypeError, ValueError):
            saved = 70
        self.vol.setValue(max(0, min(100, saved)))
        self._apply_volume(self.vol.value())

    # ---- 구성 보조 ----
    def _button(self, text, tip):
        btn = QToolButton()
        btn.setText(text)
        btn.setToolTip(tip)
        btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        btn.setCursor(Qt.CursorShape.PointingHandCursor)
        return btn

    # ---- 파일 열기 ----
    def open_dialog(self):
        start = self.settings.value("last_dir", "") or ""
        path, _ = QFileDialog.getOpenFileName(self, "동영상 열기", str(start), VIDEO_FILTER)
        if path:
            self.open_path(path)

    def open_path(self, path):
        path = os.path.abspath(path)
        if not os.path.isfile(path):
            QMessageBox.warning(self, APP_NAME, f"파일을 찾을 수 없습니다.\n{path}")
            return
        self.settings.setValue("last_dir", os.path.dirname(path))
        self.sub_label.clear()
        self.sub_label.hide()
        self.player.setSource(QUrl.fromLocalFile(path))
        self.setWindowTitle(f"{os.path.basename(path)} - {APP_NAME}")
        self.player.play()

    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dropEvent(self, event):
        for url in event.mimeData().urls():
            if url.isLocalFile():
                self.open_path(url.toLocalFile())
                break

    # ---- 재생 제어 ----
    def toggle_play(self):
        state = self.player.playbackState()
        if state == QMediaPlayer.PlaybackState.PlayingState:
            self.player.pause()
            return
        if self.player.source().isEmpty():
            self.open_dialog()
            return
        if self.player.mediaStatus() == QMediaPlayer.MediaStatus.EndOfMedia:
            self.player.setPosition(0)
        self.player.play()

    def seek_by(self, delta_ms):
        duration = self.player.duration()
        target = self.player.position() + delta_ms
        self.player.setPosition(max(0, min(duration, target) if duration > 0 else target))
        self._poke_controls()

    def _on_seek_user(self, value):
        self.player.setPosition(value)
        self.cur_label.setText(fmt_time(value))

    def _on_position(self, ms):
        if not self.seek.is_dragging():
            self.seek.setValue(ms)
            self.cur_label.setText(fmt_time(ms))

    def _on_duration(self, ms):
        self.seek.setRange(0, ms)
        self.total_label.setText(fmt_time(ms))

    def _on_state(self, state):
        playing = state == QMediaPlayer.PlaybackState.PlayingState
        self.btn_play.setText("⏸" if playing else "▶")

    def _on_error(self, error, message):
        if error != QMediaPlayer.Error.NoError:
            QMessageBox.warning(self, APP_NAME, f"재생할 수 없습니다.\n{message}\n\n"
                                "(mkv 안의 영상/음성 코덱이 지원되지 않는 경우일 수 있습니다)")

    # ---- 음성 / 자막 트랙 ----
    @staticmethod
    def _track_label(meta, index):
        parts = [meta.stringValue(QMediaMetaData.Key.Language),
                 meta.stringValue(QMediaMetaData.Key.Title)]
        text = " - ".join(p for p in parts if p)
        return f"{index + 1}. {text}" if text else f"트랙 {index + 1}"

    def _build_track_menu(self):
        menu = self.track_menu
        for group in menu.findChildren(QActionGroup):
            group.deleteLater()
        menu.clear()
        audio = self.player.audioTracks()
        subs = self.player.subtitleTracks()
        if not audio and not subs:
            menu.addAction("(선택할 수 있는 트랙이 없습니다)").setEnabled(False)
            return
        if audio:
            menu.addSection("음성")
            group = QActionGroup(menu)
            current = self.player.activeAudioTrack()
            for i, meta in enumerate(audio):
                act = menu.addAction(self._track_label(meta, i))
                act.setCheckable(True)
                act.setChecked(i == current)
                group.addAction(act)
                act.triggered.connect(lambda _=False, i=i: self.player.setActiveAudioTrack(i))
        if subs:
            menu.addSection("자막")
            group = QActionGroup(menu)
            current = self.player.activeSubtitleTrack()
            off = menu.addAction("끄기")
            off.setCheckable(True)
            off.setChecked(current < 0)
            group.addAction(off)
            off.triggered.connect(lambda _=False: self._set_subtitle(-1))
            for i, meta in enumerate(subs):
                act = menu.addAction(self._track_label(meta, i))
                act.setCheckable(True)
                act.setChecked(i == current)
                group.addAction(act)
                act.triggered.connect(lambda _=False, i=i: self._set_subtitle(i))

    def _set_subtitle(self, index):
        self.player.setActiveSubtitleTrack(index)
        self.sub_label.clear()
        self.sub_label.setVisible(index >= 0)

    def cycle_audio(self):
        count = len(self.player.audioTracks())
        if count > 1:
            self.player.setActiveAudioTrack((self.player.activeAudioTrack() + 1) % count)

    def cycle_subtitle(self):
        count = len(self.player.subtitleTracks())
        if count:
            nxt = self.player.activeSubtitleTrack() + 1
            self._set_subtitle(nxt if nxt < count else -1)

    def _on_subtitle_text(self, text):
        text = re.sub(r"\{[^}]*\}", "", text)  # ASS 효과 코드
        text = re.sub(r"<[^>]+>", "", text)      # <i> 같은 태그
        self.sub_label.setText(text.strip())

    # ---- 볼륨 ----
    def _apply_volume(self, value):
        linear = QAudio.convertVolume(
            value / 100.0,
            QAudio.VolumeScale.LogarithmicVolumeScale,
            QAudio.VolumeScale.LinearVolumeScale,
        )
        self.audio.setVolume(linear)
        self.vol_label.setText(f"{value}%")
        self.settings.setValue("volume", value)
        self._refresh_mute_icon()

    def _on_volume_user(self, _value):
        self.audio.setMuted(False)
        self._refresh_mute_icon()

    def nudge_volume(self, delta):
        self.audio.setMuted(False)
        self.vol.setValue(max(0, min(100, self.vol.value() + delta)))
        self._refresh_mute_icon()
        self._poke_controls()

    def toggle_mute(self):
        self.audio.setMuted(not self.audio.isMuted())
        self._refresh_mute_icon()
        self._poke_controls()

    def _refresh_mute_icon(self):
        silent = self.audio.isMuted() or self.vol.value() == 0
        self.btn_mute.setText("🔇" if silent else "🔊")

    # ---- 전체화면 ----
    def toggle_fullscreen(self, on=None):
        if on is None:
            on = not self.isFullScreen()
        if on == self.isFullScreen():
            return
        if on:
            self._maximized_before_fs = self.isMaximized()
            self.showFullScreen()
            self.idle_timer.start(2500)
        else:
            self.idle_timer.stop()
            self.controls.show()
            self.video.unsetCursor()
            if self._maximized_before_fs:
                self.showMaximized()
            else:
                self.showNormal()

    def _poke_controls(self):
        if not self.isFullScreen():
            return
        self.controls.show()
        self.video.unsetCursor()
        self.idle_timer.start(2500)

    def _hide_idle(self):
        if not self.isFullScreen():
            return
        if self.controls.underMouse() or QApplication.activePopupWidget():  # 컨트롤/메뉴 사용 중이면 유지
            self.idle_timer.start(2500)
            return
        self.controls.hide()
        self.video.setCursor(Qt.CursorShape.BlankCursor)

    # ---- 영상 클릭 ----
    def _on_video_click(self):
        self.click_timer.start(QApplication.doubleClickInterval())

    def _on_video_double_click(self):
        self.click_timer.stop()
        self.toggle_fullscreen()

    def _context_menu(self, pos):
        menu = QMenu(self)
        menu.addAction("열기").triggered.connect(self.open_dialog)
        menu.addAction("전체화면 / 창 모드").triggered.connect(lambda: self.toggle_fullscreen())
        menu.addSeparator()
        menu.addAction("확장자 연결 등록 (.mp4 .mkv)").triggered.connect(lambda: do_register(self))
        menu.addAction("확장자 연결 해제").triggered.connect(lambda: do_unregister(self))
        menu.exec(self.video.mapToGlobal(pos))


def main():
    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setStyle("Fusion")
    app.setStyleSheet(STYLE)

    args = sys.argv[1:]
    if args and args[0] == "--register":
        exts = [a if a.startswith(".") else "." + a for a in args[1:]] or DEFAULT_EXTS
        do_register(None, [e.lower() for e in exts])
        return 0
    if args and args[0] == "--unregister":
        do_unregister(None)
        return 0

    win = Player()
    win.show()
    if args:
        win.open_path(args[0])
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
