"""Backend WebSocket Relay (tùy chọn) để kết nối tới server phiên dịch riêng qua ws:// hoặc wss://."""

from __future__ import annotations

import asyncio
import json
import time
from typing import Any

from PyQt5 import QtCore


class WSWorker(QtCore.QThread):
    """Worker kết nối WebSocket server riêng, dùng chung interface signal với GeminiWorker."""

    connected_signal = QtCore.pyqtSignal(bool)
    init_signal = QtCore.pyqtSignal(dict)
    status_signal = QtCore.pyqtSignal(dict)
    active_signal = QtCore.pyqtSignal(str, str)
    finalized_signal = QtCore.pyqtSignal(dict)
    style_signal = QtCore.pyqtSignal(dict)
    history_cleared_signal = QtCore.pyqtSignal()
    error_signal = QtCore.pyqtSignal(dict)

    def __init__(
        self,
        ws_url: str = "ws://127.0.0.1:8000/ws",
        target_language: str = "en",
    ) -> None:
        super().__init__()
        self.ws_url = ws_url.strip()
        self.target_language = target_language
        self.running = True
        self.session_running = False
        self.loop: asyncio.AbstractEventLoop | None = None
        self.send_q: asyncio.Queue[bytes | str] | None = None
        self.restart_evt: asyncio.Event | None = None

    def set_url(self, ws_url: str) -> None:
        cleaned = ws_url.strip()
        if cleaned and cleaned != self.ws_url:
            self.ws_url = cleaned
            self._call(lambda: self.restart_evt.set() if self.restart_evt else None)

    def _call(self, fn: Any) -> None:
        if self.loop is not None and self.loop.is_running():
            self.loop.call_soon_threadsafe(fn)

    def send_binary(self, raw_bytes: bytes) -> None:
        if not self.session_running or self.send_q is None:
            return

        def _put() -> None:
            if self.send_q is not None and self.send_q.qsize() < 100:
                self.send_q.put_nowait(raw_bytes)

        self._call(_put)

    def send_action(self, action: dict[str, Any]) -> None:
        if action.get("action") == "set_running":
            self.session_running = bool(action.get("running"))
        elif action.get("action") == "set_language":
            self.target_language = str(action.get("language", self.target_language))

        payload = json.dumps(action, ensure_ascii=False)
        self._call(lambda: self.send_q.put_nowait(payload) if self.send_q is not None else None)

    def stop(self) -> None:
        self.running = False
        self._call(lambda: self.restart_evt.set() if self.restart_evt else None)
        self.wait(3000)

    def run(self) -> None:
        self.loop = asyncio.new_event_loop()
        asyncio.set_event_loop(self.loop)
        try:
            self.loop.run_until_complete(self._main())
        except Exception as exc:
            self.error_signal.emit(
                {
                    "code": "WS_ERROR",
                    "title": "LỖI WEBSOCKET WORKER",
                    "message": str(exc),
                    "raw": str(exc),
                }
            )
        finally:
            self.loop.close()
            self.loop = None

    async def _main(self) -> None:
        self.send_q = asyncio.Queue()
        self.restart_evt = asyncio.Event()

        while self.running:
            self.restart_evt.clear()
            if not self.ws_url:
                self.connected_signal.emit(False)
                self.status_signal.emit({"ai_status": "Chưa cấu hình WebSocket URL"})
                await asyncio.sleep(2.0)
                continue

            try:
                import websockets
            except Exception as exc:
                self.error_signal.emit(
                    {
                        "code": "MISSING_DEP",
                        "title": "THIẾU THƯ VIỆN WEBSOCKETS",
                        "message": f"Không thể import websockets: {exc}",
                        "raw": str(exc),
                    }
                )
                await asyncio.sleep(3.0)
                continue

            self.status_signal.emit({"ai_status": f"Đang kết nối {self.ws_url}..."})
            try:
                async with websockets.connect(self.ws_url, ping_interval=20, ping_timeout=20) as ws:
                    self.connected_signal.emit(True)
                    self.status_signal.emit({"ai_status": "Đã kết nối WebSocket Server"})
                    await ws.send(
                        json.dumps(
                            {
                                "action": "set_language",
                                "language": self.target_language,
                            }
                        )
                    )

                    send_t = asyncio.ensure_future(self._send_loop(ws))
                    recv_t = asyncio.ensure_future(self._recv_loop(ws))
                    wait_t = asyncio.ensure_future(self.restart_evt.wait())

                    done, pending = await asyncio.wait(
                        [send_t, recv_t, wait_t],
                        return_when=asyncio.FIRST_COMPLETED,
                    )
                    for task in pending:
                        task.cancel()
                    await asyncio.gather(*pending, return_exceptions=True)

                    for task in done:
                        if task is not wait_t and not task.cancelled():
                            exc = task.exception()
                            if exc is not None:
                                raise exc
            except asyncio.CancelledError:
                break
            except Exception as exc:
                self.connected_signal.emit(False)
                self.status_signal.emit({"ai_status": f"Mất kết nối WS: {exc}"})
                self.error_signal.emit(
                    {
                        "code": "WS_CONN_ERR",
                        "title": "KHÔNG THỂ KẾT NỐI WEBSOCKET SERVER",
                        "message": f"URL: {self.ws_url}\nChi tiết: {exc}",
                        "raw": str(exc),
                    }
                )
                await asyncio.sleep(2.5)
                continue

            if self.running:
                self.connected_signal.emit(False)
                await asyncio.sleep(0.5)

    async def _send_loop(self, ws: Any) -> None:
        while self.running:
            assert self.send_q is not None
            item = await self.send_q.get()
            await ws.send(item)

    async def _recv_loop(self, ws: Any) -> None:
        async for raw in ws:
            if not isinstance(raw, str):
                continue
            try:
                msg = json.loads(raw)
            except Exception:
                continue

            mtype = msg.get("type", "")
            if mtype == "init":
                self.init_signal.emit(msg)
            elif mtype == "status":
                self.status_signal.emit(msg)
            elif mtype == "active":
                self.active_signal.emit(str(msg.get("source", "")), str(msg.get("translation", "")))
            elif mtype == "finalized":
                if "history_item" not in msg:
                    msg["history_item"] = {
                        "time": time.strftime("%H:%M:%S"),
                        "source": str(msg.get("source", "")),
                        "translation": str(msg.get("translation", "")),
                    }
                self.finalized_signal.emit(msg)
            elif mtype == "style":
                self.style_signal.emit(msg.get("style", msg))
            elif mtype == "history_cleared":
                self.history_cleared_signal.emit()
            elif mtype == "error":
                self.error_signal.emit(
                    {
                        "code": str(msg.get("code", "SERVER_ERR")),
                        "title": str(msg.get("title", "LỖI TỪ SERVER")),
                        "message": str(msg.get("message", "")),
                        "raw": raw,
                    }
                )
