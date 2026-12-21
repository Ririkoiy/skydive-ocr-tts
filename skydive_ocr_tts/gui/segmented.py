"""A single tab stop with native checkable buttons and an animated selection."""

from PySide6.QtCore import (
    Property,
    QEasingCurve,
    QEvent,
    QPropertyAnimation,
    QRectF,
    Qt,
    Signal,
)
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import QButtonGroup, QSizePolicy, QWidget

from .theme import (
    SEGMENT_HEIGHT,
    SEGMENT_INSET,
    SEGMENT_MS,
    SEGMENT_RADIUS,
    SEGMENT_RAIL,
    SEGMENT_SHADOW,
    WELL,
    WHITE,
    button,
    layout,
)


class SegmentedControl(QWidget):
    currentChanged = Signal(int)

    def __init__(self, titles, parent=None):
        super().__init__(parent)
        if not titles:
            raise ValueError("At least one segment is required")
        self.setFixedHeight(SEGMENT_HEIGHT)
        self.group = QButtonGroup(self)
        box = layout(self, False, SEGMENT_INSET, 0)
        self._position = 0.0
        self.animation = QPropertyAnimation(self, b"position", self)
        self.animation.setDuration(SEGMENT_MS)
        self.animation.setEasingCurve(QEasingCurve.OutCubic)
        for index, title in enumerate(titles):
            item = button(title, style="segment")
            item.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Expanding)
            item.setCheckable(True)
            item.setAutoDefault(False)
            item.setFocusPolicy(Qt.TabFocus if index == 0 else Qt.NoFocus)
            item.installEventFilter(self)
            self.group.addButton(item, index)
            box.addWidget(item, 1)
        self.group.button(0).setChecked(True)
        self.group.idToggled.connect(self._selection_changed)

    @Property(float)
    def position(self):
        return self._position

    @position.setter
    def position(self, value):
        self._position = value
        self.update()

    def currentIndex(self):
        return self.group.checkedId()

    def setCurrentIndex(self, index):
        item = self.group.button(index)
        if item is not None:
            item.setChecked(True)

    def _selection_changed(self, index, checked):
        if not checked:
            return
        for item in self.group.buttons():
            item.setFocusPolicy(Qt.TabFocus if item.isChecked() else Qt.NoFocus)
        self.animation.stop()
        if self.isVisible():
            self.animation.setStartValue(self.position)
            self.animation.setEndValue(float(index))
            self.animation.start()
        else:
            self.position = float(index)
        self.currentChanged.emit(index)

    def eventFilter(self, watched, event):
        if event.type() == QEvent.KeyPress:
            index = self.group.id(watched)
            count = len(self.group.buttons())
            key = event.key()
            if key in (Qt.Key_Left, Qt.Key_Up):
                index = (index - 1) % count
            elif key in (Qt.Key_Right, Qt.Key_Down):
                index = (index + 1) % count
            elif key == Qt.Key_Home:
                index = 0
            elif key == Qt.Key_End:
                index = count - 1
            elif key in (Qt.Key_Return, Qt.Key_Enter):
                watched.click()
                return True
            else:
                return super().eventFilter(watched, event)
            self.setCurrentIndex(index)
            self.group.button(index).setFocus(Qt.TabFocusReason)
            return True
        return super().eventFilter(watched, event)

    def paintEvent(self, event):
        # Interpolate between actual button rectangles so fractional geometry
        # and resizing during a transition never leave a one-pixel drift.
        left = int(self.position)
        right = min(left + 1, len(self.group.buttons()) - 1)
        a = self.group.button(left).geometry()
        b = self.group.button(right).geometry()
        fraction = self.position - left
        selection = QRectF(
            a.x() + (b.x() - a.x()) * fraction,
            a.y(),
            a.width() + (b.width() - a.width()) * fraction,
            a.height(),
        )
        with QPainter(self) as p:
            p.setRenderHint(QPainter.Antialiasing)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(SEGMENT_RAIL))
            p.drawRoundedRect(QRectF(self.rect()), WELL, WELL)
            for spread, alpha in ((2, 7), (1, 12), (0, 16)):
                p.setBrush(QColor(*SEGMENT_SHADOW, alpha))
                shadow = selection.adjusted(
                    -spread, -spread, spread, spread
                ).translated(0, 1)
                p.drawRoundedRect(
                    shadow, SEGMENT_RADIUS + spread, SEGMENT_RADIUS + spread
                )
            p.setBrush(QColor(WHITE))
            p.drawRoundedRect(selection, SEGMENT_RADIUS, SEGMENT_RADIUS)
