"""Windows shell and Qt-thread orchestration."""

import ctypes
from copy import deepcopy
from ctypes import wintypes

from PySide6.QtCore import QSize, Qt, QTimer, Signal, Slot
from PySide6.QtGui import QActionGroup
from PySide6.QtWidgets import (
    QApplication,
    QButtonGroup,
    QMenu,
    QMessageBox,
    QSizePolicy,
    QSystemTrayIcon,
    QWidget,
)

from .. import config, speech
from . import i18n, runtime, voices
from .i18n import bind, diagnostic, tr
from .pages import BACKENDS, NAMES, Pages
from .theme import (
    BAR,
    BLUE,
    CARD_PAD,
    ERROR,
    GAP,
    GRID,
    ICON,
    INSET,
    MUTED,
    NAV,
    OK,
    SIDEBAR,
    SKY,
    SPACE,
    WARN,
    WHITE,
    button,
    frame,
    glyph,
    icon,
    label,
    layout,
)

STATES = {
    "starting": "正在启动",
    "waiting_process": "等待 Skydive 启动",
    "waiting_overlay": "等待回复气泡",
    "waiting_service": "等待本机语音服务",
    "running": "正在监听",
    "paused": "已暂停",
    "stopping": "正在停止",
    "stopped": "监听已停止",
    "failed": "监听异常",
    "degraded": "部分窗口捕获异常",
    "already_running": "另一个实例正在监听",
}
HINTS = {
    "already_running": "请退出原实例后重试",
    "waiting_service": "请启动本机服务，连接将自动重试",
    "failed": "请检查高级设置中的诊断信息",
    "degraded": "请检查高级设置中的诊断信息",
}


class Window(QWidget):
    done = Signal(str, object, str)
    state = Signal(str)
    error = Signal(str)

    def __init__(self, path=config.DEFAULT_PATH):
        super().__init__(
            None,
            Qt.Window
            | Qt.FramelessWindowHint
            | Qt.WindowMinMaxButtonsHint
            | Qt.WindowSystemMenuHint,
        )
        self.path = path
        self.setObjectName("window")
        self.setWindowTitle("Skydive OCR TTS")
        self.setMinimumSize(680, 460)
        self.resize(800, 560)
        self.reader = None
        self.pages = None
        self.duplicate = False
        self.closing = False
        self.busy = ""
        self.last_error = ""
        self.saved = {}
        self.tasks = runtime.Tasks(self.done)
        self.done.connect(self.finish, Qt.QueuedConnection)
        self.state.connect(self.changed, Qt.QueuedConnection)
        self.error.connect(self.problem, Qt.QueuedConnection)
        self.timer = QTimer(self, interval=160)
        self.timer.timeout.connect(self.refresh)
        self.toast_timer = QTimer(self, interval=5200, singleShot=True)
        self.build()
        self.build_tray()
        self.tasks.submit("load", runtime.initialize, path)

    def build(self):
        root = layout(self, True, 0, 0)
        title = layout(None, False, (SPACE, 0, GAP, 0), INSET)
        title.addWidget(glyph("mark", BLUE, CARD_PAD))
        brand = label("Skydive OCR TTS", "captionText")
        brand.setFixedHeight(BAR)
        title.addWidget(brand)
        title.addStretch()
        self.controls = QWidget()
        controls = layout(self.controls, False, 0, 0)
        self.caption_buttons = []
        for art, hint, callback in [
            ("min", "最小化", self.showMinimized),
            ("max", "最大化", self.maximize),
            ("close", "关闭", self.close),
        ]:
            b = button("", art, "exit" if art == "close" else "caption")
            b.setFixedSize(BAR, 2 * SPACE)
            bind(b, "accessibleName", hint)
            bind(b, "toolTip", hint)
            b.clicked.connect(callback)
            controls.addWidget(b)
            self.caption_buttons.append(b)
        title.addWidget(self.controls)
        root.addLayout(title)
        body = layout(None, False, (GAP, 0, GAP, GAP), INSET)
        root.addLayout(body, 1)
        side = frame("", True, (0, SPACE, GRID, GAP), GRID)
        side.setFixedWidth(SIDEBAR)
        self.navigation = QButtonGroup(self)
        for i, (text, name) in enumerate(
            zip(NAMES, ["wave", "read", "settings", "info"])
        ):
            if i == 3:
                side.layout().addStretch()
            b = button("  " + tr(text), name, "nav", MUTED)
            b.setIconSize(QSize(ICON, ICON))
            b.setFixedHeight(NAV)
            b.setCheckable(True)
            b.toggled.connect(
                lambda checked, n=name, w=b: w.setIcon(
                    icon(n, BLUE if checked else MUTED)
                )
            )
            side.layout().addWidget(b)
            self.navigation.addButton(b, i)
        body.addWidget(side)
        card = frame("card", True, (CARD_PAD, SPACE, CARD_PAD, SPACE), GAP)
        self.content = card.layout()
        body.addWidget(card, 1)
        header = layout(None)
        self.title = label(NAMES[0], "title")
        header.addWidget(self.title)
        header.addStretch()
        self.reload = button("刷新列表", "reset", "flat", MUTED)
        self.reload.clicked.connect(lambda: self.discover(self.pages.selected()))
        header.addWidget(self.reload)
        self.content.addLayout(header)
        self.message = label()
        self.message.setWordWrap(True)
        self.message.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.message.hide()
        self.toast_timer.timeout.connect(self.message.hide)
        self.content.addWidget(self.message)
        self.placeholder = label("正在读取配置…", "muted")
        self.placeholder.setWordWrap(True)
        self.content.addWidget(self.placeholder, 1)
        footer = frame("footer", False, (0, GAP, 0, 0), INSET)
        self.dot = label()
        self.dot.setFixedSize(INSET, INSET)
        footer.layout().addWidget(self.dot)
        self.status = label("正在启动")
        self.status_hint = label("", "muted")
        status_text = layout(None, True, 0, 0)
        for item in (self.status, self.status_hint):
            item.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
            status_text.addWidget(item)
        footer.layout().addLayout(status_text, 1)
        self.pause = button("暂停", "pause")
        self.pause.clicked.connect(self.toggle)
        self.save = button("保存设置", "save", "primary", WHITE)
        self.save.clicked.connect(lambda: self.apply())
        footer.layout().addWidget(self.pause)
        footer.layout().addWidget(self.save)
        self.content.addWidget(footer)
        self.save.setEnabled(False)
        self.pause.setEnabled(False)
        self.reload.setEnabled(False)

    def build_tray(self):
        self.tray = QSystemTrayIcon(icon("logo"), self)
        self.menu = QMenu(self)
        self.open_action = self.menu.addAction(
            icon("settings"), tr("打开设置"), self.reveal
        )
        bind(self.open_action, "text", "打开设置")
        self.tray_pause = self.menu.addAction(icon("pause"), tr("暂停"), self.toggle)
        self.backends = self.menu.addMenu(tr("切换后端"))
        bind(self.backends, "title", "切换后端")
        self.tray_group = QActionGroup(self)
        self.actions = {}
        for name, title in BACKENDS.items():
            action = self.backends.addAction(title)
            self.tray_group.addAction(action)
            action.setCheckable(True)
            action.triggered.connect(lambda _, n=name: self.apply(n))
            self.actions[name] = action
        self.menu.addSeparator()
        exit_action = self.menu.addAction(icon("start"), tr("退出"), self.shutdown)
        bind(exit_action, "text", "退出")
        self.tray.setContextMenu(self.menu)
        self.tray.activated.connect(self.activated)
        self.tray_pause.setEnabled(False)
        self.backends.setEnabled(False)

    def activated(self, reason):
        if reason in (QSystemTrayIcon.Trigger, QSystemTrayIcon.DoubleClick):
            self.reveal()

    def reveal(self):
        if self.isMinimized():
            self.showNormal()
        self.show()
        self.raise_()
        self.activateWindow()

    def loaded(self, value):
        self.saved, error, reader, self.auto = value
        self.pages = Pages(self.saved, self.auto)
        self.placeholder.hide()
        self.content.insertWidget(2, self.pages, 1)
        self.navigation.idClicked.connect(self.pages.setCurrentIndex)
        self.pages.currentChanged.connect(self.navigate)
        self.pages.preview.connect(self.preview)
        self.pages.test.connect(self.test)
        self.pages.discover.connect(self.discover)
        self.navigate(0)
        self.discover(self.pages.selected())
        self.reload.setEnabled(True)
        self.tray.show()
        if error:
            self.problem(error)
        else:
            self.start(reader)
        self.set_busy("")
        self.refresh()
        self.timer.start()
        if error or not (
            self.saved.get("gui", {}).get("start_hidden")
            and self.tray.isSystemTrayAvailable()
        ):
            self.show()

    def start(self, reader):
        self.reader = reader
        self.duplicate = False
        reader.on_state = self.state.emit
        reader.on_error = self.error.emit
        reader.start()

    def navigate(self, index):
        self.navigation.button(index).setChecked(True)
        self.title.setText("skydive-ocr-tts" if index == 3 else tr(NAMES[index]))
        self.reload.setVisible(
            index == 0 and self.pages.selected() not in ("console", "local")
        )
        QTimer.singleShot(0, self.pages.elide)

    def discover(self, name):
        self.reload.setVisible(
            self.pages.currentIndex() == 0 and name not in ("console", "local")
        )
        if name in ("sapi", "edge"):
            self.tasks.submit(name + ".voice", voices.catalog, name)
        if name not in ("console", "local"):
            self.tasks.submit(name + ".device", speech.list_devices, name)
        QTimer.singleShot(0, self.pages.elide)

    def set_busy(self, mode):
        self.busy = mode
        self.save.setEnabled(not mode)
        self.backends.setEnabled(not mode)
        self.pages.setEnabled(mode not in ("save", "tray", "test"))
        self.pages.testing(mode == "test")
        self.save.setText(tr("正在应用…" if mode in ("save", "tray") else "保存设置"))
        self.pages.play.playing(mode == "preview")
        self.refresh()

    def preview(self):
        if self.busy == "preview":
            self.tasks.cancel.set()
            return
        if self.busy:
            return
        try:
            c = self.pages.collect(self.pages.selected())
        except ValueError as error:
            self.problem(str(error))
            return
        self.tasks.cancel.clear()
        self.set_busy("preview")
        self.tasks.submit("preview", runtime.sample, c, self.tasks.cancel)

    def test(self, name):
        if self.busy:
            self.toast("请先停止试听")
            return
        try:
            c = self.pages.collect(name)
        except ValueError as error:
            self.problem(str(error))
            return
        self.tasks.cancel.clear()
        self.set_busy("test")
        self.toast(tr("正在测试 {}…").format(BACKENDS[name]))
        self.tasks.submit("test", runtime.probe, c, self.tasks.cancel)

    def apply(self, target=None):
        if self.busy or not self.pages:
            return
        self.refresh()
        if target:
            c = deepcopy(self.saved)
            c["backend"] = target
            auto = self.auto
        else:
            try:
                c = self.pages.collect()
            except ValueError as error:
                self.problem(str(error))
                return
            auto = self.pages.autorun.isChecked()
        name = c["backend"]
        verify = name in runtime.REMOTE and (
            name != self.saved["backend"]
            or c.get(name) != self.saved.get(name)
            or not self.reader
        )
        if verify:
            self.reveal()
            if (
                QMessageBox.question(
                    self,
                    tr("验证语音服务"),
                    tr("将向所选服务发送“你好”验证合成，可能计费。继续保存？"),
                )
                != QMessageBox.Yes
            ):
                return
        self.tasks.cancel.clear()
        self.proposed = c, auto
        self.set_busy("tray" if target else "save")
        self.tasks.submit(
            self.busy,
            runtime.apply,
            self.reader,
            c,
            self.path,
            auto,
            self.tasks.cancel,
            verify,
        )

    @Slot(str, object, str)
    def finish(self, key, value, error):
        self.tasks.pending.discard(key)
        if self.closing:
            return
        if key == "load":
            if error:
                self.load_error(error)
                self.reload.setEnabled(True)
                self.reload.clicked.disconnect()
                self.reload.clicked.connect(self.retry_load)
                self.show()
            else:
                self.loaded(value)
            return
        if "." in key:
            name, field = key.split(".")
            if not error:
                self.pages.populate(name, field, value)
            elif name == self.pages.selected():
                self.problem("刷新列表失败 · " + error)
            return
        self.set_busy("")
        if error:
            self.problem(error)
            if key == "test" or error.startswith(
                ("合成或解码失败", "Cannot reach local TTS")
            ):
                self.toast(
                    tr("连接失败，请检查服务地址和认证信息")
                    + " · "
                    + diagnostic(error),
                    True,
                )
            if not self.isVisible():
                self.tray.showMessage(tr("操作失败"), diagnostic(error))
            return
        if key == "test":
            self.toast("连接测试通过")
        if key in ("save", "tray"):
            self.saved, self.auto = self.proposed
            self.pages.config = self.saved
            if key == "tray":
                combo = self.pages.backend
                combo.setCurrentIndex(combo.findData(self.saved["backend"]))
            if value is not self.reader:
                self.start(value)
            self.toast(
                "设置已保存"
                if key == "save"
                else tr("已切换至 {}").format(BACKENDS[self.saved["backend"]])
            )
            self.refresh()

    def load_error(self, error):
        self.read_error = error
        self.placeholder.setText(
            tr("配置读取失败。请修正 config.local.toml 后重试。原文件已保留。")
            + "\n"
            + diagnostic(error)
        )
        self.reload.setText(tr("重新读取"))

    def retry_load(self):
        self.reload.setEnabled(False)
        self.reload.setText(tr("刷新列表"))
        self.reload.clicked.disconnect()
        self.reload.clicked.connect(lambda: self.discover(self.pages.selected()))
        self.tasks.submit("load", runtime.initialize, self.path)

    def toggle(self):
        if self.reader and self.reader.join(0):
            self.start(self.reader)
        elif self.reader:
            if self.reader.paused.is_set():
                self.reader.resume()
            else:
                self.reader.pause()
        self.refresh()

    @Slot(str)
    def changed(self, state):
        if state == "already_running":
            self.duplicate = True
        self.refresh()

    def toast(self, text, bad=False):
        self.message.setText(tr(text))
        self.message.setStyleSheet(f"color:{ERROR if bad else BLUE};padding:4px 8px")
        self.message.show()
        self.toast_timer.start()

    @Slot(str)
    def problem(self, error):
        self.last_error = error
        self.toast(diagnostic(error), True)

    def refresh(self):
        if not self.pages or self.closing:
            return
        snap = self.reader.snapshot() if self.reader else {}
        state = snap.get("state", "failed")
        paused = self.reader and self.reader.paused.is_set()
        if self.duplicate:
            state = "already_running"
        elif paused and state not in ("failed", "stopped"):
            state = "paused"
        stopped = state in ("failed", "stopped", "already_running")
        color = (
            ERROR
            if state in ("failed", "degraded", "stopped")
            else WARN
            if paused or state in ("already_running", "waiting_service")
            else OK
            if state == "running"
            else SKY
        )
        self.dot.setStyleSheet(f"background:{color};border-radius:{GRID}px")
        title = tr(STATES[state])
        name = self.saved["backend"]
        if name == "http":
            name = "local"
        hint = tr(HINTS.get(state, ""))
        self.status_hint.setVisible(bool(hint))
        for item, text in ((self.status, title), (self.status_hint, hint)):
            item.setToolTip(text)
            item.setText(
                item.fontMetrics().elidedText(text, Qt.ElideRight, item.width())
            )
        self.actions[name].setChecked(True)
        self.tray.setToolTip("Skydive OCR TTS · " + title + " · " + BACKENDS[name])
        for action in (self.pause, self.tray_pause):
            action.setText(tr("重试" if stopped else "恢复" if paused else "暂停"))
            action.setIcon(icon("reset" if stopped else "play" if paused else "pause"))
            action.setEnabled(
                bool(self.reader)
                and state not in ("starting", "stopping")
                and self.busy not in ("save", "tray")
            )
        self.pages.wave.playing(self.busy == "preview" or snap.get("busy", False))
        self.pages.update_metrics(snap, diagnostic(self.last_error))

    def maximize(self):
        self.showNormal() if self.isMaximized() else self.showMaximized()

    def sync_language(self):
        language = i18n.system_language()
        if language == i18n.language or self.closing:
            return
        i18n.apply_language(QApplication.instance(), language)
        i18n.retranslate(self)
        for i, text in enumerate(NAMES):
            self.navigation.button(i).setText("  " + tr(text))
        self.message.hide()
        if self.pages:
            self.pages.retranslate()
            self.navigate(self.pages.currentIndex())
            self.set_busy(self.busy)
        elif self.reload.isEnabled():
            self.load_error(self.read_error)

    def changeEvent(self, event):
        super().changeEvent(event)
        if event.type() == event.Type.WindowStateChange:
            maximized = self.isMaximized()
            b = self.caption_buttons[1]
            b.setIcon(icon("restore" if maximized else "max"))
            hint = "还原" if maximized else "最大化"
            bind(b, "toolTip", hint)
            bind(b, "accessibleName", hint)
        elif event.type() == event.Type.LocaleChange and hasattr(self, "controls"):
            QTimer.singleShot(0, self.sync_language)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if self.pages:
            QTimer.singleShot(0, self.pages.elide)

    def nativeEvent(self, kind, message):
        # WM_NCHITTEST returns Win32 hit codes, preserving native drag, snap,
        # double click and border resize even at fractional scaling.
        msg = wintypes.MSG.from_address(int(message))
        if msg.message == 0x1A and hasattr(self, "controls"):  # WM_SETTINGCHANGE
            QTimer.singleShot(0, self.sync_language)
        if msg.message == 0x84 and hasattr(self, "controls"):
            rect = wintypes.RECT()
            ctypes.windll.user32.GetWindowRect(
                wintypes.HWND(msg.hWnd), ctypes.byref(rect)
            )
            scale = self.devicePixelRatioF()
            x = (ctypes.c_short(msg.lParam).value - rect.left) / scale
            y = (ctypes.c_short(msg.lParam >> 16).value - rect.top) / scale
            if not self.isMaximized():
                col = 0 if x < 6 else 2 if x >= self.width() - 6 else 1
                line = 0 if y < 6 else 2 if y >= self.height() - 6 else 1
                code = ((13, 12, 14), (10, 0, 11), (16, 15, 17))[line][col]
                if code:
                    return True, code
            if y < BAR and x < self.controls.x():
                return True, 2
        return super().nativeEvent(kind, message)

    def closeEvent(self, event):
        event.ignore()
        if self.tray.isVisible() and self.tray.isSystemTrayAvailable():
            self.hide()
        else:
            self.shutdown()

    def shutdown(self):
        if self.closing:
            return
        self.closing = True
        self.timer.stop()
        self.tray.hide()
        self.hide()
        self.tasks.cancel.set()
        if self.reader:
            self.reader.stop()
        self.await_shutdown()

    def await_shutdown(self):
        if self.tasks.pending or (self.reader and not self.reader.join(0)):
            QTimer.singleShot(50, self.await_shutdown)
            return
        self.tasks.pool.shutdown()
        QApplication.quit()
