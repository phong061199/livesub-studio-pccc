"""Entry point chính của LiveSub Studio - Bộ Điều Khiển Phụ Đề Trực Tiếp."""

from __future__ import annotations

import os
import sys

from PyQt5 import QtCore, QtGui, QtWidgets

from config import APP_NAME, ORG_NAME, get_resource_path
from main_window import LiveCaptionStudio


def main() -> None:
    if hasattr(QtCore.Qt, "AA_EnableHighDpiScaling"):
        QtWidgets.QApplication.setAttribute(QtCore.Qt.AA_EnableHighDpiScaling, True)
    if hasattr(QtCore.Qt, "AA_UseHighDpiPixmaps"):
        QtWidgets.QApplication.setAttribute(QtCore.Qt.AA_UseHighDpiPixmaps, True)

    app = QtWidgets.QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setOrganizationName(ORG_NAME)
    app.setQuitOnLastWindowClosed(False)

    icon_path = get_resource_path("app_icon.ico")
    if icon_path and os.path.exists(icon_path):
        app.setWindowIcon(QtGui.QIcon(icon_path))

    window = LiveCaptionStudio()
    window.show()
    sys.exit(app.exec_())


if __name__ == "__main__":
    main()
