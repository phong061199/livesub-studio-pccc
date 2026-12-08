"""Phím tắt toàn cục trên Windows để bật/tắt overlay ngay cả khi cửa sổ không được focus."""

from __future__ import annotations

import ctypes
from ctypes import wintypes
import sys
from typing import Callable

from PyQt5 import QtCore

WM_HOTKEY = 0x0312
MOD_NOREPEAT = 0x4000
VK_F9 = 0x78


class _HotkeyFilter(QtCore.QAbstractNativeEventFilter):
    def __init__(self, hotkey_id: int, callback: Callable[[], None]) -> None:
        super().__init__()
        self._hotkey_id = hotkey_id
        self._callback = callback

    def nativeEventFilter(self, event_type: bytes | bytearray, message: int) -> tuple[bool, int]:
        if bytes(event_type) == b"windows_generic_MSG":
            msg = wintypes.MSG.from_address(int(message))
            if msg.message == WM_HOTKEY and msg.wParam == self._hotkey_id:
                self._callback()
                return True, 0
        return False, 0


class GlobalHotkey(QtCore.QObject):
    """Đăng ký phím tắt toàn cục Win32 (mặc định F9) phát tín hiệu Qt khi được nhấn."""

    triggered = QtCore.pyqtSignal()
    _next_id = 0xA000

    def __init__(
        self,
        vk: int = VK_F9,
        modifiers: int = 0,
        parent: QtCore.QObject | None = None,
    ) -> None:
        super().__init__(parent)
        GlobalHotkey._next_id += 1
        self._id = GlobalHotkey._next_id
        self._registered = False
        self._filter: _HotkeyFilter | None = None

        if sys.platform == "win32":
            ok = bool(ctypes.windll.user32.RegisterHotKey(None, self._id, modifiers | MOD_NOREPEAT, vk))
            if ok:
                self._registered = True
                self._filter = _HotkeyFilter(self._id, self.triggered.emit)
                app = QtCore.QCoreApplication.instance()
                if app is not None:
                    app.installNativeEventFilter(self._filter)

    @property
    def registered(self) -> bool:
        return self._registered

    def unregister(self) -> None:
        if self._registered and sys.platform == "win32":
            ctypes.windll.user32.UnregisterHotKey(None, self._id)
            self._registered = False
        if self._filter is not None:
            app = QtCore.QCoreApplication.instance()
            if app is not None:
                app.removeNativeEventFilter(self._filter)
            self._filter = None
