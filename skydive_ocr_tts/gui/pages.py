"""Widgets own draft values. Workers only receive plain snapshots."""

import json
import os
from copy import deepcopy

from PySide6.QtCore import QRectF, Qt, QUrl, Signal
from PySide6.QtGui import QColor, QDesktopServices, QPainter, QRadialGradient
from PySide6.QtWidgets import (
    QAbstractButton,
    QDoubleSpinBox,
    QLineEdit,
    QScrollArea,
    QSizePolicy,
    QSlider,
    QStackedWidget,
    QStyle,
    QStyleOptionSlider,
    QWidget,
)

from .i18n import bind, tr
from .segmented import SegmentedControl
from .theme import (
    BLUE,
    CARD_PAD,
    COMPACT_FIELD,
    FIELD,
    GAP,
    GRID,
    HANDLE_SHADOW,
    ICON,
    INSET,
    LINE,
    MUTED,
    PREVIEW_COMPACT,
    PREVIEW_HEIGHT,
    PREVIEW_MAX,
    ROW,
    ROW_HINT,
    SEGMENT_GAP,
    SPACE,
    THUMB,
    VALUE_WIDTH,
    WHITE,
    Combo,
    PreviewButton,
    Wave,
    button,
    frame,
    glyph,
    icon,
    label,
    layout,
)

BACKENDS = {
    "sapi": "Windows SAPI",
    "edge": "Microsoft Edge",
    "openai": "OpenAI Compatible",
    "custom": "Custom HTTP",
    "local": "Local HTTP",
    "console": "Console",
}
NAMES = ["语音设置", "朗读行为", "高级设置", "关于"]
REPO = "https://github.com/Ririkoiy/skydive-ocr-tts"
VERSION = "0.1.0"
DEFAULT = "系统默认"
FORMATS = ["mp3", "wav", "aac", "flac", "ogg", "opus", "pcm", "auto"]


class Switch(QAbstractButton):
    def __init__(self):
        super().__init__()
        self.setCheckable(True)
        self.setFixedSize(40, 24)
        self.setCursor(Qt.PointingHandCursor)

    def paintEvent(self, event):
        with QPainter(self) as p:
            p.setRenderHint(QPainter.Antialiasing)
            color = QColor(BLUE if self.isChecked() else LINE)
            p.setBrush(color.darker(110) if self.underMouse() else color)
            p.setPen(QColor(BLUE) if self.hasFocus() else Qt.NoPen)
            p.drawRoundedRect(1, 1, 38, 22, 11, 11)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(WHITE))
            p.drawEllipse(19 if self.isChecked() else 3, 3, 18, 18)


class Number(QDoubleSpinBox):
    def __init__(self, low, high, decimals=0, suffix="", *, width=5 * CARD_PAD):
        super().__init__()
        self.setDecimals(decimals)
        self.setRange(low, high)
        self.setSingleStep(0.05 if decimals else 1)
        bind(self, "suffix", suffix)
        self.setFixedHeight(FIELD)
        if width is not None:
            self.setFixedWidth(width)

    def paintEvent(self, event):
        super().paintEvent(event)
        with QPainter(self) as p:
            for n, art in enumerate(("up", "down")):
                icon(art, MUTED).paint(
                    p, self.width() - 22, self.height() * (2 * n + 1) // 4 - 7, 14, 14
                )

    def wheelEvent(self, event):
        event.ignore()


class Slider(QSlider):
    def paintEvent(self, event):
        option = QStyleOptionSlider()
        self.initStyleOption(option)
        handle = self.style().subControlRect(
            QStyle.CC_Slider, option, QStyle.SC_SliderHandle, self
        )
        center = QRectF(handle).center()
        center.setY(center.y() + 1)
        radius = THUMB / 2 + GRID
        shadow = QRadialGradient(center, radius)
        shadow.setColorAt(0.58, QColor(*HANDLE_SHADOW))
        shadow.setColorAt(1, Qt.transparent)
        with QPainter(self) as painter:
            painter.setPen(Qt.NoPen)
            painter.setBrush(shadow)
            painter.drawEllipse(center, radius, radius)
        super().paintEvent(event)

    def wheelEvent(self, event):
        event.ignore()


def heading(parent, title, name, action=None):
    row = frame("", False, (0, GRID, 0, GRID), INSET)
    row.layout().addWidget(glyph(name, BLUE, ICON))
    row.layout().addWidget(label(title, "brand"), 1)
    if action:
        row.layout().addWidget(action)
    parent.layout().addWidget(row)


def advanced_heading(parent, title, name, action=None):
    header = layout(None, False, 0, INSET)
    header.addWidget(glyph(name, BLUE, ICON))
    header.addWidget(label(title, "brand"), 1)
    if action:
        header.addWidget(action)
    parent.layout().addLayout(header)


def row(panel, title, widget, hint="", stretch=False):
    line = frame("", False, (0, GRID, 0, GRID), GAP)
    line.setMinimumHeight(ROW if not hint else ROW_HINT)
    box = line.layout()
    text = layout(None, True, 0, 0)
    field_name = label(title, "strong" if hint else "")
    field_name.setWordWrap(True)
    text.addWidget(field_name)
    if hint:
        explanation = label(hint, "muted")
        explanation.setWordWrap(True)
        text.addWidget(explanation)
    box.addLayout(text, 1 if not stretch else 2)
    bind(widget, "accessibleName", title)
    box.addWidget(widget, 5 if stretch else 0)
    panel.layout().addWidget(line)
    return line


def page(gap=SPACE):
    scroll = QScrollArea()
    scroll.setWidgetResizable(True)
    scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
    content = QWidget()
    content.setObjectName("sheet")
    layout(content, True, 0, gap)
    scroll.setWidget(content)
    return scroll, content.layout()


def reset_button(callback):
    w = button("恢复默认", "reset", "flat", MUTED)
    w.clicked.connect(callback)
    return w


def set_choice(combo, value):
    if combo.findText(value) < 0:
        combo.addItem(value)
    combo.setCurrentText(value)


class Pages(QStackedWidget):
    discover = Signal(str)
    preview = Signal()
    test = Signal(str)

    def __init__(self, config, autorun):
        super().__init__()
        self.config = config
        self.fields = {}
        self.build_voice()
        self.build_behavior()
        self.build_advanced(autorun)
        self.build_about()
        self.backend.currentIndexChanged.connect(self.change_backend)
        self.change_backend()

    def field(self, key, widget, default):
        section, _, name = key.rpartition(".")
        value = (self.config.get(section, {}) if section else self.config).get(
            name, default
        )
        if isinstance(widget, Number):
            widget.setMaximum(max(widget.maximum(), value))
            if widget.decimals() and round(value, widget.decimals()) != value:
                widget.setDecimals(6)
            widget.setValue(value)
        elif isinstance(widget, Switch):
            widget.setChecked(value)
        elif isinstance(widget, Combo):
            if not value and (name == "device" or key == "sapi.voice"):
                value = tr(DEFAULT)
            set_choice(widget, value)
        else:
            widget.setText(
                json.dumps(value, ensure_ascii=False)
                if isinstance(default, dict)
                else value
            )
        self.fields[key] = (widget, default)
        return widget

    def collect(self, only=None):
        result = deepcopy(self.config)
        result["backend"] = only or self.selected()
        for key, (w, default) in self.fields.items():
            section, _, name = key.rpartition(".")
            if only and section != only:
                continue
            if isinstance(w, Number):
                value = w.value() if w.decimals() else int(w.value())
            elif isinstance(w, Switch):
                value = w.isChecked()
            elif isinstance(w, Combo):
                value = w.currentText()
                if (
                    (key == "sapi.voice" or name == "device")
                    and w.currentIndex() == 0
                    and value == w.itemText(0)
                ):
                    value = ""
            elif isinstance(w, Slider):
                value = w.value()
                if section == "edge":
                    value = f"{value:+d}" + ("Hz" if name == "pitch" else "%")
            elif isinstance(default, dict):
                try:
                    value = json.loads(w.text())
                except ValueError:
                    raise ValueError(f"{key} 需要有效的 JSON") from None
            else:
                value = w.text()
            target = result.setdefault(section, {}) if section else result
            if (
                value != default
                or name in target
                or (key == "local.port" and "port" in result)
            ):
                target[name] = value
            if section and not target:
                del result[section]
        return result

    def selected(self):
        return self.backend.currentData()

    def retranslate(self):
        # Replace only the synthetic default item. Preserve a typed SAPI
        # name even when the editable combo still has index zero.
        for key, (combo, _) in self.fields.items():
            if key.endswith(".device") or key == "sapi.voice":
                value = combo.currentText()
                custom = value != combo.itemText(0)
                combo.setItemText(0, tr(DEFAULT))
                if custom:
                    combo.setCurrentText(value)
        self.update_title()

    def build_voice(self):
        scroll, box = page()
        self.addWidget(scroll)
        self.catalogs = {}
        self.voice_layout = box
        self.preview_card = frame("preview", False, (SPACE, GAP, SPACE, GAP), GAP)
        self.preview_card.setMaximumHeight(PREVIEW_MAX)
        banner = self.preview_card.layout()
        self.play = PreviewButton()
        self.play.playing(False)
        self.play.clicked.connect(self.preview)
        banner.addWidget(self.play)
        text = layout(None, True, 0, GRID)
        text.setAlignment(Qt.AlignVCenter)
        self.current = label("", "hero")
        self.caption = label("", "subhero")
        for item in (self.current, self.caption):
            item.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
            text.addWidget(item)
        banner.addLayout(text, 3)
        self.wave = Wave()
        banner.addWidget(self.wave, 2)
        box.addWidget(self.preview_card, 1)

        def form_field(title, control):
            container = frame("", True, 0, GRID)
            control.setObjectName("voiceField")
            caption = label(title)
            caption.setBuddy(control)
            bind(control, "accessibleName", title)
            control.setFixedHeight(FIELD)
            container.layout().addWidget(caption)
            container.layout().addWidget(control)
            return container

        choices = layout(None, False, 0, SPACE)
        box.addLayout(choices)
        self.backend = Combo()
        for name, title in BACKENDS.items():
            self.backend.addItem(title, name)
        name = self.config["backend"]
        self.backend.setCurrentIndex(
            self.backend.findData("local" if name == "http" else name)
        )
        choices.addWidget(form_field("语音后端", self.backend), 1)
        self.rows = {}
        self.scales = frame("", True, (0, INSET, 0, 0), GRID)
        for name, backend_label in BACKENDS.items():
            group = self.rows[name] = []
            if name in ("sapi", "edge", "openai"):
                default = {
                    "sapi": "",
                    "edge": "zh-CN-XiaoxiaoNeural",
                    "openai": "alloy",
                }[name]
                voices = Combo([tr(DEFAULT)] if name == "sapi" else [default])
                voices.setEditable(True)
                self.field(name + ".voice", voices, default)
                voices.currentTextChanged.connect(self.update_title)
                field = form_field("音色", voices)
                choices.addWidget(field, 1)
                group.append(field)
            if name not in ("local", "console"):
                devices = Combo([tr(DEFAULT)])
                self.field(name + ".device", devices, "")
                field = form_field("输出设备", devices)
                box.addWidget(field)
                group.append(field)
            if name in ("sapi", "edge"):
                for key, title in [
                    ("rate", "语速"),
                    ("volume", "音量"),
                    ("pitch", "音调"),
                ]:
                    if name == "sapi" and key == "pitch":
                        continue
                    group.append(self.scale(name, key, title))
            if name in ("local", "custom", "openai", "console"):
                info = frame()
                go = button("服务配置", "settings", "", BLUE)
                go.clicked.connect(self.open_service)
                if name == "console":
                    go.hide()
                desc = {
                    "local": "音色与输出设备由本机服务管理。",
                    "custom": "在请求体中配置服务支持的音色。",
                    "openai": "在服务配置中填写模型和 API Key。",
                    "console": "仅向终端输出文字，无音频播放。",
                }[name]
                row(info, backend_label, go, desc)
                box.addWidget(info)
                group.append(info)
        box.addWidget(self.scales)
        self.notice = label(
            "切换或修改在线服务后保存，将发送“你好”验证合成，可能计费。", "muted"
        )
        self.notice.setWordWrap(True)
        box.addWidget(self.notice)
        box.addStretch(1)

    def scale(self, name, key, title):
        group = QWidget()
        group.setMinimumHeight(FIELD)
        bar = layout(group, False, 0, GAP)
        caption = label(title)
        caption.setFixedWidth(VALUE_WIDTH)
        bar.addWidget(caption)
        slider = Slider(Qt.Horizontal)
        caption.setBuddy(slider)
        bind(slider, "accessibleName", title)
        number = label("", "value")
        number.setFixedWidth(VALUE_WIDTH)
        number.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        bar.addWidget(slider, 1)
        bar.addWidget(number)
        edge = name == "edge"
        default = (
            ("+0Hz" if key == "pitch" else "+0%")
            if edge
            else (100 if key == "volume" else 0)
        )
        value = self.config.get(name, {}).get(key, default)
        n = int(value.rstrip("%Hz")) if edge else value
        lo, hi = (-100, 100) if edge else ((0, 100) if key == "volume" else (-10, 10))
        slider.setRange(min(lo, n), max(hi, n))

        def display(v):
            number.setText(
                (f"{v:+d}" if edge else str(v))
                + (" Hz" if key == "pitch" else "%" if edge or key == "volume" else "")
            )

        slider.valueChanged.connect(display)
        slider.setValue(n)
        display(n)
        self.fields[name + "." + key] = (slider, default)
        self.scales.layout().addWidget(group)
        return group

    def change_backend(self):
        name = self.selected()
        self.preview_card.setMinimumHeight(
            PREVIEW_COMPACT if name == "edge" else PREVIEW_HEIGHT
        )
        self.voice_layout.setSpacing(GAP if name == "edge" else SPACE)
        for group, widgets in self.rows.items():
            for widget in widgets:
                widget.setVisible(group == name)
        self.scales.setVisible(name in ("edge", "sapi"))
        self.play.setVisible(name != "console")
        self.wave.setVisible(name != "console")
        self.notice.setVisible(name in ("edge", "openai", "custom"))
        self.update_title()
        self.discover.emit(name)

    def update_title(self):
        name = self.selected()
        title = BACKENDS[name]
        details = []
        if name + ".voice" in self.fields:
            combo = self.fields[name + ".voice"][0]
            selected = combo.currentText()
            if name == "sapi" and selected == tr(DEFAULT):
                selected = ""
            voice = self.catalogs.get(name, {}).get(selected)
            title = voice.name if voice else selected or tr("系统默认音色")
            if voice:
                details.extend(voice.details())
            details.append(BACKENDS[name])
        else:
            details.append(tr("当前后端"))
        self.voice_text = title
        self.current.setToolTip(title)
        self.caption.setToolTip("   ·   ".join(details))
        self.elide()

    def elide(self):
        for item in (self.current, self.caption):
            item.setText(
                item.fontMetrics().elidedText(
                    item.toolTip(), Qt.ElideRight, item.width()
                )
            )

    def populate(self, name, field, choices):
        combo = self.fields[name + "." + field][0]
        current = combo.currentText()
        items = [tr(DEFAULT)] if field == "device" or name == "sapi" else []
        if field == "voice" and isinstance(choices, dict):
            self.catalogs[name] = choices
            choices = [item for item in choices if item]
        items.extend(choices)
        combo.blockSignals(True)
        combo.clear()
        combo.addItems(items)
        set_choice(combo, current)
        combo.blockSignals(False)
        self.update_title()
        combo.view().setMinimumWidth(
            min(
                540,
                max(
                    combo.width(),
                    max(
                        (
                            combo.fontMetrics().horizontalAdvance(c) + 56
                            for c in choices
                        ),
                        default=0,
                    ),
                ),
            )
        )

    def build_behavior(self):
        scroll, box = page()
        self.addWidget(scroll)
        for title, art, fields in [
            (
                "增量朗读",
                "read",
                [
                    (
                        "timeout",
                        "未完句等待时间",
                        "完整句立即朗读。文字停止变化后，等待这段时间再读余下内容。",
                        Number(0, 3600, 2, " 秒"),
                        0.65,
                    ),
                    (
                        "dedup_seconds",
                        "重复抑制时间",
                        "气泡重新出现时，跳过近期读过的同一句。设为 0 关闭。",
                        Number(0, 600, 2, " 秒"),
                        10,
                    ),
                ],
            ),
            (
                "语音队列",
                "backend",
                [
                    (
                        "queue_limit",
                        "队列长度",
                        "达到上限时，移除等待最久的一句。",
                        Number(1, 1000, 0, " 句"),
                        16,
                    ),
                    (
                        "interrupt",
                        "新消息打断朗读",
                        "开启后，新一批文字会中止当前播放并清空等待队列。",
                        Switch(),
                        False,
                    ),
                ],
            ),
        ]:
            panel = frame()

            def reset(_, items=fields):
                for *_, w, value in items:
                    (w.setChecked if isinstance(w, Switch) else w.setValue)(value)

            heading(panel, title, art, reset_button(reset))
            for key, title, hint, w, default in fields:
                row(panel, title, self.field(key, w, default), hint)
            box.addWidget(panel)
        box.addStretch()

    def open_service(self):
        self.tabs.button(
            ["general", "openai", "custom", "local"].index(self.selected())
        ).click()
        self.setCurrentIndex(2)

    def build_advanced(self, autorun):
        widget = QWidget()
        self.addWidget(widget)
        box = layout(widget, True, 0, SEGMENT_GAP)
        self.segmented = SegmentedControl(
            ["常规与诊断", "OpenAI", "Custom HTTP", "Local HTTP"]
        )
        self.tabs = self.segmented.group
        box.addWidget(self.segmented)
        self.sections = QStackedWidget()
        box.addWidget(self.sections, 1)
        self.probes = []
        for name in ("general", "openai", "custom", "local"):
            scroll, sub = page(SEGMENT_GAP)
            self.sections.addWidget(scroll)
            if name == "general":
                self.general(sub, autorun)
            else:
                self.service(sub, name)
            sub.addStretch()
        self.segmented.currentChanged.connect(self.sections.setCurrentIndex)
        self.sections.currentChanged.connect(self.segmented.setCurrentIndex)

    def probe_button(self, name=None):
        test = button("测试连接", "activity", "probe", BLUE)
        test.setFixedHeight(COMPACT_FIELD)
        if name is None:
            bind(
                test,
                "toolTip",
                "测试语音设置中选定的后端。在线服务会合成“你好”，可能计费。",
            )
        test.clicked.connect(lambda: self.test.emit(name or self.selected()))
        self.probes.append(test)
        return test

    def testing(self, active):
        for i, probe in enumerate(self.probes):
            busy = active and i == self.sections.currentIndex()
            bind(probe, "text", "测试中…" if busy else "测试连接")
            probe.setIcon(
                icon("clock" if busy else "activity", MUTED if busy else BLUE)
            )

    def general(self, box, autorun):
        columns = layout(None, False, 0, 2 * SEGMENT_GAP)
        box.addLayout(columns)
        startup = frame()
        advanced_heading(startup, "启动选项", "start")
        self.autorun = Switch()
        self.autorun.setChecked(autorun)
        row(startup, "登录时自动启动", self.autorun)
        row(
            startup,
            "启动时最小化到托盘",
            self.field("gui.start_hidden", Switch(), False),
        )
        columns.addWidget(startup, 1)
        threads = frame()
        advanced_heading(threads, "OCR 线程", "ocr")
        maximum = os.cpu_count() or 1
        for key, title, default in [
            ("intra", "算子内线程数", min(maximum, 2)),
            ("inter", "算子间线程数", 1),
        ]:
            count = Number(1, maximum)
            count.setFixedWidth(5 * SPACE)
            row(
                threads,
                title,
                self.field("ocr." + key + "_op_num_threads", count, default),
            )
        columns.addWidget(threads, 1)

        diagnostics = frame(gap=GAP)
        advanced_heading(diagnostics, "运行统计与诊断", "activity", self.probe_button())
        self.metrics = []
        strip = frame("metrics", False, (GRID, GAP, GRID, GAP), 0)
        for title in ("轮询", "捕获帧", "OCR", "待播", "丢弃", "播放失败"):
            if self.metrics:
                rule = frame("metricRule")
                rule.setFixedSize(1, 2 * SPACE)
                strip.layout().addWidget(rule)
            cell = layout(None, True, 0, GRID)
            number = label("0", "metric")
            number.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
            number.setAlignment(Qt.AlignCenter)
            caption = label(title, "muted")
            caption.setAlignment(Qt.AlignCenter)
            cell.addWidget(number)
            cell.addWidget(caption)
            self.metrics.append(number)
            strip.layout().addLayout(cell, 1)
        diagnostics.layout().addWidget(strip)
        self.stats = label("", "muted")
        self.stats.setWordWrap(True)
        self.stats.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.stats.hide()
        diagnostics.layout().addWidget(self.stats)
        box.addWidget(diagnostics)

    def update_metrics(self, snapshot, error):
        keys = (
            "polls",
            "frames",
            "ocr_calls",
            "pending",
            "dropped",
            "playback_failures",
        )
        for metric, key in zip(self.metrics, keys):
            value = snapshot.get(key, 0)
            text = str(value)
            metric.setToolTip(text)
            if (
                metric.fontMetrics().horizontalAdvance(text) > metric.width()
                and value >= 1000
            ):
                for factor, suffix in ((10**9, "B"), (10**6, "M"), (1000, "K")):
                    if value >= factor:
                        text = f"{value / factor:.1f}{suffix}"
                        break
            metric.setText(text)
        self.stats.setVisible(bool(error))
        self.stats.setText(tr("最近错误") + "  " + error if error else "")

    def service(self, box, name):
        panel = frame(gap=GRID)
        advanced_heading(panel, BACKENDS[name], "backend", self.probe_button(name))
        fields = []
        if name == "openai":
            fields = [
                ("base_url", "服务地址", "https://api.openai.com/v1"),
                ("api_key", "API Key", "${OPENAI_API_KEY}"),
                ("model", "模型", "tts-1"),
                ("extra_body", "附加参数 · JSON", {}),
            ]
        elif name == "custom":
            fields = [
                ("url", "请求地址", ""),
                ("method", "请求方法", "POST"),
                ("headers", "请求头 · JSON", {}),
                ("body", "请求体 · JSON", {"text": "{text}"}),
                ("response", "返回类型", "binary"),
                ("field", "音频字段", "audio"),
            ]
        if name != "local":
            fields.extend(
                [
                    ("format", "音频格式", "mp3" if name == "openai" else "auto"),
                    ("sample_rate", "PCM 采样率", 24000),
                    ("timeout", "请求超时", 60),
                ]
            )
        else:
            fields = [("port", "本机端口", self.config.get("port", 19881))]
        form = frame("serviceForm", True, 0, INSET)
        controls = {}
        for key, title, default in fields:
            match key:
                case "format":
                    w = Combo(FORMATS)
                case "response":
                    w = Combo(["binary", "base64", "hex"])
                case "timeout":
                    w = Number(0.01, 3600, 2, " 秒", width=None)
                case "sample_rate":
                    w = Number(8000, 384000, 0, " Hz", width=None)
                case "port":
                    w = Number(1, 65535, width=None)
                case _:
                    w = QLineEdit()
                    if key in ("api_key", "headers"):
                        w.setEchoMode(QLineEdit.Password)
                        show = w.addAction(
                            icon("eye", MUTED), QLineEdit.TrailingPosition
                        )
                        bind(show, "toolTip", "显示或隐藏内容")
                        show.triggered.connect(
                            lambda _, edit=w: edit.setEchoMode(
                                QLineEdit.Normal
                                if edit.echoMode() == QLineEdit.Password
                                else QLineEdit.Password
                            )
                        )
            control = self.field(name + "." + key, w, default)
            bind(control, "accessibleName", title)
            control.setFixedHeight(COMPACT_FIELD)
            control.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
            field = layout(None, True, 0, GRID)
            caption = label(title, "muted")
            caption.setBuddy(control)
            field.addWidget(caption)
            field.addWidget(control)
            controls[key] = field

        groups = {
            "openai": [("base_url",), ("api_key", "model"), ("extra_body",)],
            "custom": [("url", "method"), ("headers", "body"), ("response", "field")],
            "local": [("port",)],
        }[name]
        if name != "local":
            groups.append(("format", "sample_rate", "timeout"))
        for keys in groups:
            line = layout(None, False, 0, SPACE)
            for key in keys:
                line.addLayout(controls[key], 2 if key == "url" else 1)
            if name == "local":
                line.addStretch(1)
            form.layout().addLayout(line)
        hint = {
            "openai": "API Key 支持 ${OPENAI_API_KEY}。明文将原样写入配置。",
            "custom": "请求头支持 ${TTS_API_KEY}。请求体用 {text} 引用朗读文字。",
            "local": "仅连接 127.0.0.1。测试将请求 /health，播放由本机服务负责。",
        }[name]
        note = label(
            hint + (" 测试会发送“你好”，可能计费。" if name != "local" else ""), "muted"
        )
        note.setWordWrap(True)
        panel.layout().addWidget(note)
        panel.layout().addSpacing(GRID)
        panel.layout().addWidget(form)
        box.addWidget(panel)

    def build_about(self):
        scroll, box = page()
        self.addWidget(scroll)
        box.addWidget(label("Skydive 气泡识别与语音朗读", "strong"))
        meta = layout(None, False, 0, GAP)
        meta.addWidget(label("v" + VERSION))
        meta.addWidget(label("MITNC", "badge"))
        link = button("GitHub 仓库", "external", "flat", BLUE)
        link.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(REPO)))
        link.setToolTip(REPO)
        meta.addWidget(link)
        meta.addStretch()
        box.addLayout(meta)
        panel = frame("", True, (0, GAP, 0, 0), SPACE)
        panel.layout().addWidget(label("第三方依赖声明", "brand"))
        for title, detail in [
            ("桌面界面", "PySide6 Essentials · Shiboken6  /  LGPLv3 或 GPL"),
            (
                "图像识别",
                "RapidOCR · OpenCV  /  Apache 2.0     ONNX Runtime · WinRT  /  MIT",
            ),
            (
                "语音与播放",
                "edge-tts  /  LGPLv3 与 MIT     PyAV  /  BSD-3-Clause     sounddevice · comtypes  /  MIT",
            ),
        ]:
            line = layout(None, False, 0, INSET)
            line.addWidget(glyph("check", BLUE, 16), 0, Qt.AlignTop)
            info = layout(None, True, 0, GRID)
            info.addWidget(label(title, "strong"))
            note = label(detail, "muted")
            note.setWordWrap(True)
            info.addWidget(note)
            line.addLayout(info, 1)
            panel.layout().addLayout(line)
        box.addWidget(panel)
        box.addStretch()
