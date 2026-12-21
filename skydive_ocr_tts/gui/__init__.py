"""PySide6 desktop entry point. CLI users do not import Qt."""

import sys

from PySide6.QtWidgets import QApplication

from .theme import setup
from .window import Window


def main():
    app = QApplication(sys.argv[:1])
    app.setQuitOnLastWindowClosed(False)
    setup(app)
    window = Window()
    app.aboutToQuit.connect(window.shutdown)
    return app.exec()
