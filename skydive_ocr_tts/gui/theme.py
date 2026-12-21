"""Concentric Blue • logical pixels throughout. No external artwork required."""

from functools import lru_cache
from math import sin

from PySide6.QtCore import QPointF, QSize, Qt, QTimer
from PySide6.QtGui import (
    QColor,
    QFont,
    QIcon,
    QLinearGradient,
    QPainter,
    QPen,
    QPixmap,
)
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import (
    QComboBox,
    QFrame,
    QGraphicsDropShadowEffect,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from .i18n import apply_language, bind, system_language

GRID = 4
INSET = GRID * 2
GAP = GRID * 3
SPACE = GRID * 4
PANEL = GRID * 5
WELL = PANEL - INSET
CONTROL = WELL - GRID
BAR = GRID * 11
CARD_PAD = GRID * 6
FIELD = GRID * 9
PLAY = GRID * 11
ICON = GRID * 5
NAV = GRID * 11
SIDEBAR = GRID * 39
VALUE_WIDTH = GRID * 16
PREVIEW_HEIGHT = GRID * 22
PREVIEW_COMPACT = GRID * 18
PREVIEW_MAX = GRID * 28
ROW = FIELD + INSET
ROW_HINT = GRID * 14
THUMB = GRID * 4
TRACK = GRID
SEGMENT_INSET = 3
SEGMENT_HEIGHT = 2 * SPACE + 2 * SEGMENT_INSET
SEGMENT_RADIUS = WELL - SEGMENT_INSET
SEGMENT_MS = 150
SEGMENT_GAP = 5 * GRID
COMPACT_FIELD = 2 * SPACE
SEGMENT_RAIL = "#F0F2F6"
SEGMENT_HOVER = "rgba(255,255,255,135)"
VOICE_FIELD = "#FAFBFD"
SKY_HOVER, SKY_PRESSED = "#22B1F0", "#0999D7"
HANDLE_SHADOW = (31, 57, 102, 37)
SEGMENT_SHADOW = (32, 53, 86)
CANVAS, WHITE, SUNKEN = "#F3F5F8", "#FFFFFF", "#F5F7FA"
INK, MUTED, LINE = "#1A1D23", "#687385", "#E4E9F0"
ICE, SKY, BLUE = "#B8E8FF", "#38BDF8", "#3155D9"
TINT, HOVER, DOWN = "#E5F1FF", "#4169EA", "#2444BC"
PREVIEW, RAIL, OUTLINE = "#EFF8FF", "#E2E8F0", "#B7CBE8"
NAV_INK, SOFT, CLOSE_HOVER = "#3D485A", "#E9EDF4", "#FBCBD1"
DISABLED, FADED = "#99A5B5", "#EDF0F6"
OK, WARN, ERROR = "#18A670", "#DC920D", "#CC364A"
FONTS = ["Segoe UI", "Microsoft YaHei UI"]
SMALL, BODY, MEDIUM, HERO, TITLE = 12, 14, 16, 18, 22
WEIGHT_MEDIUM, SEMIBOLD = 500, 600
SHADOW = (30, 51, 91, 15)


PATHS = {
    "check": "M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0M7 12l3.5 3.5L17 9",
    "wave": "M3 10v4m4-8v12m5-16v20m5-15v10m4-7v4",
    "read": "M3 4h18M3 10h9M3 16h6m6-3 6 4-6 4z",
    "settings": "M3 6h4m4 0h10M3 12h10m4 0h4M3 18h5m4 0h9 M7 6a2 2 0 1 0 4 0 2 2 0 1 0-4 0M13 12a2 2 0 1 0 4 0 2 2 0 1 0-4 0M8 18a2 2 0 1 0 4 0 2 2 0 1 0-4 0",
    "info": "M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0M11 11h1v6m0-10v.3",
    "play": "M6 4l13 8-13 8z",
    "pause": "M8 5v14M16 5v14",
    "stop": "M5 5h14v14H5z",
    "save": "M4 3h12l5 5v12a1 1 0 0 1-1 1H4a1 1 0 0 1-1-1V4a1 1 0 0 1 1-1M8 3v6h7V3M7 21v-7h10v7",
    "volume": "M3 9h4l5-5v16l-5-5H3zM16 9q3 3 0 6m3-9q6 6 0 12",
    "pitch": "M9 17V5l12-2v12M9 9l12-2M9 18a3 2.5 0 1 1-6 0 3 2.5 0 1 1 6 0M21 16a3 2.5 0 1 1-6 0 3 2.5 0 1 1 6 0",
    "speed": "M3 18a10 10 0 1 1 18 0H3zM12 14l5-6M6 12h1m5-6v1",
    "backend": "M12 2 2 7l10 5 10-5zM2 12l10 5 10-5M2 17l10 5 10-5",
    "voice": "M8 6a4 4 0 0 1 8 0v5a4 4 0 0 1-8 0zM4 10v1a8 8 0 0 0 16 0v-1M12 19v3",
    "device": "M3 15v-3a9 9 0 1 1 18 0v3M3 13h4v8H5q-2 0-2-2zM21 13h-4v8h2q2 0 2-2z",
    "down": "M6 9l6 6 6-6",
    "up": "M6 15l6-6 6 6",
    "eye": "M2 12Q12-4 22 12Q12 28 2 12M15 12a3 3 0 1 1-6 0 3 3 0 1 1 6 0",
    "reset": "M3 4v6h6M3 10a9 9 0 1 1 1 7",
    "min": "M5 12h14",
    "max": "M5 5h14v14H5z",
    "restore": "M5 9h10v10H5zM9 6V4h10v11h-1",
    "close": "M5 5l14 14M19 5 5 19",
    "external": "M14 3h7v7M21 3 10 14M10 5H5q-2 0-2 2v12q0 2 2 2h12q2 0 2-2v-5",
    "ocr": "M3 8V3h5m8 0h5v5M3 16v5h5m8 0h5v-5M8 9h8m-4 0v7",
    "activity": "M2 12h5l3-9 4 18 3-9h5",
    "start": "M12 2v10M6 5a9 9 0 1 0 12 0",
    "clock": "M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0M12 6v6l4 2",
    "code": "M7 6l-6 6 6 6M17 6l6 6-6 6M14 3l-4 18",
    "tray": "M3 14l3-10h12l3 10v6H3zM3 14h5l2 3h4l2-3h5",
}


@lru_cache(None)
def icon(name, color=INK):
    if name == "mark":
        shape = f'<g stroke-width="2.8" stroke-linecap="round"><path stroke="{SKY}" d="M3 10v4m18-4v4"/><path stroke="{HOVER}" d="M7.5 6v12m9-10v8"/><path stroke="{BLUE}" d="M12 3v18"/></g>'
    elif name == "logo":
        shape = f'<rect width="24" height="24" rx="7" fill="{BLUE}"/><g stroke-width="2.2" stroke-linecap="round"><path stroke="{ICE}" d="M4 10v4m16-4v4"/><path stroke="{SKY}" d="M8 6v12m8-10v8"/><path stroke="white" d="M12 4v16"/></g>'
    else:
        fill = color if name in ("play", "stop") else "none"
        shape = f'<path d="{PATHS[name]}" stroke="{color}" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round" fill="{fill}"/>'
    svg = QSvgRenderer(
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24">{shape}</svg>'.encode()
    )
    result = QIcon()
    for size in (16, 20, 24, 32, 48, 64, 128):
        pm = QPixmap(size, size)
        pm.fill(Qt.transparent)
        with QPainter(pm) as painter:
            svg.render(painter)
        result.addPixmap(pm)
    return result


def setup(app):
    apply_language(app, system_language())
    app.setStyle("Fusion")
    font = QFont(FONTS)
    font.setPixelSize(BODY)
    app.setFont(font)
    app.setWindowIcon(icon("logo"))
    families = ", ".join(f'"{family}"' for family in FONTS)
    app.setStyleSheet(f"""
    QWidget {{color:{INK};font-family:{families};font-size:{BODY}px;selection-background-color:{BLUE};selection-color:{WHITE}}}
    QWidget#window {{background:{CANVAS};border:1px solid {LINE}}}
    QLabel,QScrollArea,QWidget#sheet,QWidget#qt_scrollarea_viewport {{background:transparent;border:none}}
    QLabel#muted,QLabel#subhero {{color:{MUTED};font-size:{SMALL}px}}
    QLabel#title {{font-size:{TITLE}px;font-weight:{SEMIBOLD}}}
    QLabel#captionText,QLabel#strong {{font-weight:{SEMIBOLD}}}
    QLabel#brand {{font-size:{MEDIUM}px;font-weight:{SEMIBOLD}}}
    QLabel#badge {{color:{BLUE};background:{TINT};font-size:{SMALL}px;border-radius:{CONTROL}px;padding:{GRID}px {INSET}px}}
    QLabel#value {{font-weight:{SEMIBOLD}}}
    QLabel#hero {{font-size:{HERO}px;font-weight:{SEMIBOLD}}}
    QFrame#card {{background:{WHITE};border-radius:{PANEL}px}}
    QFrame#preview {{background:{PREVIEW};border-radius:{WELL}px}}
    QFrame#footer {{border-top:1px solid {LINE}}}
    QPushButton,QComboBox,QLineEdit,QDoubleSpinBox {{
        background:{SUNKEN};border:1px solid {LINE};border-radius:{CONTROL}px;padding:0 {GAP}px;min-height:{FIELD - 2}px}}
    QPushButton {{background:{WHITE};font-weight:{WEIGHT_MEDIUM}}}
    QPushButton:hover,QComboBox:hover,QLineEdit:hover,QDoubleSpinBox:hover {{background:{CANVAS};border-color:{OUTLINE}}}
    QPushButton:pressed,QComboBox:on {{background:{TINT};border-color:{SKY}}}
    QPushButton:focus,QComboBox:focus,QLineEdit:focus,QDoubleSpinBox:focus {{border-color:{BLUE};background:{WHITE}}}
    QPushButton#primary {{background:{BLUE};color:{WHITE};border-color:{BLUE};font-weight:{SEMIBOLD}}}
    QPushButton#primary:hover {{background:{HOVER}}}
    QPushButton#primary:pressed {{background:{DOWN}}}
    QPushButton#listen {{border-radius:{PLAY // 2}px;padding:0;background:{SKY};border-color:{SKY};color:{WHITE}}}
    QPushButton#listen:hover {{background:{SKY_HOVER}}}
    QPushButton#listen:pressed {{background:{SKY_PRESSED}}}
    QPushButton#listen:focus {{border:2px solid {SKY_PRESSED}}}
    QComboBox#voiceField:enabled:!hover:!focus:!on {{background:{VOICE_FIELD}}}
    QPushButton#nav,QPushButton#flat,QPushButton#caption,QPushButton#exit {{
        background:transparent;border:0;color:{MUTED};padding:0 {INSET}px;min-height:{2 * SPACE}px}}
    QPushButton#nav {{text-align:left;padding:0 {GAP}px;border-radius:{WELL}px;font-weight:{WEIGHT_MEDIUM};color:{NAV_INK};min-height:{NAV}px}}
    QPushButton#caption,QPushButton#exit {{border-radius:{CONTROL}px}}
    QPushButton#nav:hover,QPushButton#flat:hover,QPushButton#caption:hover {{background:{SOFT};color:{INK}}}
    QPushButton#exit:hover {{background:{CLOSE_HOVER}}}
    QPushButton#nav:pressed,QPushButton#caption:pressed,QPushButton#flat:pressed {{background:{LINE}}}
    QPushButton#nav:checked {{background:{TINT};color:{BLUE};font-weight:{SEMIBOLD}}}
    QPushButton#segment {{
        background:transparent;border:1px solid transparent;border-radius:{SEGMENT_RADIUS}px;
        min-height:0;padding:0;color:{NAV_INK}}}
    QPushButton#segment:!checked:hover {{background:{SEGMENT_HOVER}}}
    QPushButton#segment:checked {{color:{BLUE};font-weight:{SEMIBOLD}}}
    QPushButton#segment:focus {{border-color:{SKY}}}
    QFrame#metrics {{background:{SUNKEN};border-radius:{WELL}px}}
    QFrame#metricRule {{background:{LINE}}}
    QLabel#metric {{font-size:{HERO}px;font-weight:{SEMIBOLD}}}
    QPushButton#probe {{min-height:{COMPACT_FIELD - 2}px;color:{BLUE};border-color:{LINE};padding:0 {GAP}px}}
    QPushButton#probe:hover {{background:{TINT};border-color:{OUTLINE}}}
    QPushButton#probe:pressed {{background:{ICE};border-color:{SKY}}}
    QPushButton#probe:focus {{border-color:{BLUE}}}
    QPushButton#probe:disabled {{color:{MUTED};background:{SUNKEN}}}
    QFrame#serviceForm > QLineEdit,QFrame#serviceForm > QComboBox,QFrame#serviceForm > QDoubleSpinBox {{
        min-height:{COMPACT_FIELD - 2}px;max-height:{COMPACT_FIELD - 2}px}}
    QPushButton:disabled {{color:{DISABLED};background:{FADED};border:none}}
    QComboBox {{padding-right:{CARD_PAD}px}}
    QComboBox::drop-down {{width:{CARD_PAD}px;border:none}}
    QComboBox QLineEdit {{border:none;padding:0;min-height:{CARD_PAD}px;background:transparent}}
    QDoubleSpinBox {{padding-right:{CARD_PAD}px}}
    QDoubleSpinBox::up-button,QDoubleSpinBox::down-button {{width:{CARD_PAD}px;border:none}}
    QDoubleSpinBox::up-arrow,QDoubleSpinBox::down-arrow {{image:none}}
    QAbstractItemView,QMenu {{background:{WHITE};border:1px solid {LINE};padding:{GRID}px;outline:0}}
    QAbstractItemView::item,QMenu::item {{min-height:26px;padding:{GRID}px {GAP}px;border-radius:{CONTROL}px}}
    QMenu::item {{padding:6px {CARD_PAD}px}}
    QAbstractItemView::item:selected,QMenu::item:selected {{background:{TINT};color:{BLUE}}}
    QMenu::separator {{height:1px;background:{LINE};margin:{GRID}px}}
    QSlider:horizontal {{min-height:{CARD_PAD}px}}
    QSlider::groove:horizontal {{height:{TRACK}px;border-radius:{TRACK // 2}px;background:{RAIL}}}
    QSlider::sub-page:horizontal {{background:{BLUE};border-radius:{TRACK // 2}px}}
    QSlider::handle:horizontal {{width:{THUMB - 4}px;margin:{(TRACK - THUMB) // 2}px 0;border-radius:{THUMB // 2}px;background:{WHITE};border:2px solid {BLUE}}}
    QSlider::handle:horizontal:hover,QSlider::handle:horizontal:focus {{background:{TINT};border-color:{HOVER}}}
    QSlider::handle:horizontal:pressed {{background:{ICE};border-color:{DOWN}}}
    QScrollBar:vertical {{background:transparent;width:{GAP}px;margin-left:{GRID}px}}
    QScrollBar::handle:vertical {{background:{OUTLINE};min-height:{CARD_PAD}px;border-radius:{GRID}px}}
    QScrollBar::add-line:vertical,QScrollBar::sub-line:vertical {{height:0}}
    QScrollBar::add-page:vertical,QScrollBar::sub-page:vertical {{background:transparent}}
    QToolTip {{background:{WHITE};border:1px solid {LINE};padding:{GRID}px;color:{INK}}}
    """)


def layout(parent, vertical=False, pad=0, gap=INSET):
    box = (QVBoxLayout if vertical else QHBoxLayout)(parent)
    box.setContentsMargins(*((pad,) * 4 if isinstance(pad, int) else pad))
    box.setSpacing(gap)
    return box


def frame(name="", vertical=True, pad=0, gap=GRID):
    widget = QFrame()
    widget.setObjectName(name)
    layout(widget, vertical, pad, gap)
    if name == "card":
        shadow = QGraphicsDropShadowEffect(widget)
        shadow.setBlurRadius(SPACE)
        shadow.setOffset(0, GRID)
        shadow.setColor(QColor(*SHADOW))
        widget.setGraphicsEffect(shadow)
    return widget


def label(text="", style=""):
    w = QLabel()
    w.setTextFormat(Qt.PlainText)
    bind(w, "text", text)
    w.setObjectName(style)
    return w


def glyph(name, color=MUTED, size=18):
    w = label()
    w.setFixedSize(size, size)
    w.setPixmap(icon(name, color).pixmap(QSize(size, size), 2.0))
    return w


def button(text, name="", style="", color=INK):
    w = QPushButton()
    bind(w, "text", text)
    w.setObjectName(style)
    if name:
        w.setIcon(icon(name, color))
    w.setCursor(Qt.PointingHandCursor)
    return w


class Combo(QComboBox):
    def __init__(self, items=()):
        super().__init__()
        self.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
        self.setSizeAdjustPolicy(
            self.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon
        )
        self.setInsertPolicy(self.InsertPolicy.NoInsert)
        self.addItems(items)
        self.setMaxVisibleItems(10)
        self.setCursor(Qt.PointingHandCursor)

    def paintEvent(self, event):
        super().paintEvent(event)
        with QPainter(self) as p:
            icon("down", MUTED).paint(
                p, self.width() - 25, (self.height() - 16) // 2, 16, 16
            )

    def wheelEvent(self, event):
        event.ignore()


class PreviewButton(QPushButton):
    """Keep translated button text for accessibility while painting only the SVG."""

    def __init__(self):
        super().__init__()
        self.setObjectName("listen")
        self.setCursor(Qt.PointingHandCursor)
        self.setFixedSize(PLAY, PLAY)
        self.setIconSize(QSize(ICON, ICON))

    def initStyleOption(self, option):
        super().initStyleOption(option)
        option.text = ""

    def playing(self, on):
        title = "停止" if on else "试听"
        for prop in ("text", "accessibleName", "toolTip"):
            bind(self, prop, title)
        self.setIcon(icon("stop" if on else "play", WHITE))


class Wave(QWidget):
    """The bars have their own layout space. No repaints at rest."""

    heights = (
        8,
        14,
        22,
        12,
        19,
        32,
        43,
        26,
        15,
        24,
        39,
        54,
        43,
        27,
        18,
        29,
        48,
        60,
        44,
        30,
        21,
        34,
        46,
        29,
        14,
        20,
        32,
        39,
        24,
        12,
        19,
        29,
        16,
        11,
        6,
    )

    def __init__(self):
        super().__init__()
        self.setMinimumWidth(32 * GRID)
        self.setMaximumWidth(len(self.heights) * INSET)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.phase = 0
        self.timer = QTimer(self, interval=40)
        self.timer.timeout.connect(self.advance)

    def playing(self, on):
        active = bool(on and self.isVisible())
        if active != self.timer.isActive():
            if active:
                self.timer.start()
            else:
                self.timer.stop()
                self.phase = 0
                self.update()

    def hideEvent(self, event):
        self.playing(False)
        super().hideEvent(event)

    def advance(self):
        self.phase += 0.17
        self.update()

    def paintEvent(self, event):
        w, h = self.width(), self.height()
        step = w / len(self.heights)
        stroke = min(GRID, step * 0.55)
        palette = QLinearGradient(0, 0, w, 0)
        for x, color in ((0, ICE), (0.28, SKY), (0.5, BLUE), (0.72, SKY), (1, ICE)):
            palette.setColorAt(x, QColor(color))
        with QPainter(self) as p:
            p.setRenderHint(QPainter.Antialiasing)
            p.setPen(QPen(palette, stroke, Qt.SolidLine, Qt.RoundCap))
            for i, peak in enumerate(self.heights):
                x = (i + 0.5) * step
                motion = (
                    0.78 + 0.22 * sin(self.phase + i * 0.7)
                    if self.timer.isActive()
                    else 1
                )
                half = max(0.5, (peak / 64 * h * motion - stroke) * 0.5)
                p.drawLine(QPointF(x, h * 0.5 - half), QPointF(x, h * 0.5 + half))
