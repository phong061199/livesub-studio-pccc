"""Backend tích hợp Gemini Live API chạy trên QThread với event loop asyncio riêng."""

from __future__ import annotations

import asyncio
import re
import time
from typing import Any

from PyQt5 import QtCore

from config import DEFAULT_GEMINI_MODEL, get_api_key
from pccc_glossary import PcccGlossary

_SENTENCE_END_RE = re.compile(r"(?:[.!?…]+(?=\s|$))|[。！？\n]")
_CLAUSE_END_RE = re.compile(r"[,;:，、；：](?=\s|$)")

_LANG_NAMES = {
    "auto": "Auto-detected",
    "vi": "Vietnamese",
    "en": "English",
    "ja": "Japanese",
    "ko": "Korean",
    "zh": "Chinese",
    "fr": "French",
    "de": "German",
}


def parse_gemini_error(exc: Exception, model: str = DEFAULT_GEMINI_MODEL) -> dict[str, str]:
    """Chuyển lỗi thô từ Gemini SDK/network thành thông báo có cấu trúc dễ hiểu."""
    raw = str(exc)
    low = raw.lower()

    if any(tok in low for tok in ("429", "resource_exhausted", "quota", "rate limit")):
        return {
            "code": "429 (Hết Quota/Token)",
            "title": "HẾT HẠN MỨC TOKEN HOẶC THỜI LƯỢNG PHIÊN (MÃ LỖI: 429)",
            "message": (
                "Tài khoản Gemini đã chạm hạn mức token/phút hoặc hết thời lượng phiên Live.\n"
                "Cách xử lý: Kiểm tra quota trên Google AI Studio hoặc đổi API Key khác."
            ),
            "raw": raw,
        }
    if any(tok in low for tok in ("403", "permission_denied", "api_key_invalid", "api key not valid")):
        return {
            "code": "403 (Bị Từ Chối)",
            "title": "API KEY KHÔNG HỢP LỆ HOẶC BỊ TỪ CHỐI (MÃ LỖI: 403)",
            "message": "Google từ chối API Key hiện tại. Vui lòng kiểm tra lại key trong ô Kết nối AI hoặc file livesub.key.",
            "raw": raw,
        }
    if any(tok in low for tok in ("400", "bad_request", "invalid_argument")):
        return {
            "code": "400 (Yêu Cầu Không Hợp Lệ)",
            "title": "LỖI THAM SỐ GỬI ĐẾN GEMINI (MÃ LỖI: 400)",
            "message": f"Dữ liệu hoặc cấu hình model không hợp lệ. Chi tiết: {raw}",
            "raw": raw,
        }
    if any(tok in low for tok in ("404", "not_found")):
        return {
            "code": "404 (Không Tìm Thấy)",
            "title": "MODEL AI KHÔNG KHẢ DỤNG (MÃ LỖI: 404)",
            "message": f"Model '{model}' không khả dụng hoặc chưa được hỗ trợ cho API key này.",
            "raw": raw,
        }
    if any(tok in low for tok in ("getaddrinfo", "connect", "network", "timeout", "ssl")):
        return {
            "code": "MẤT KẾT NỐI",
            "title": "KHÔNG CÓ KẾT NỐI MẠNG TỚI GEMINI",
            "message": "Không thể kết nối đến máy chủ Google. Vui lòng kiểm tra lại kết nối Internet.",
            "raw": raw,
        }
    return {
        "code": "LỖI KẾT NỐI",
        "title": "LỖI TRUYỀN DỮ LIỆU GEMINI LIVE",
        "message": f"Chi tiết: {raw}",
        "raw": raw,
    }


def split_caption_buffer(
    source_text: str,
    trans_text: str,
    force_finalize: bool = False,
) -> tuple[list[tuple[str, str]], str, str]:
    """Tách câu hoàn chỉnh hoặc cụm dài khỏi buffer live; giữ lại phần đang nói dở."""
    src = source_text.strip()
    trans = trans_text.strip()
    completed: list[tuple[str, str]] = []

    if force_finalize:
        if src or trans:
            completed.append((src, trans))
        return completed, "", ""

    if not trans:
        return completed, src, ""

    sentence_matches = list(_SENTENCE_END_RE.finditer(trans))
    if sentence_matches:
        cut = sentence_matches[-1].end()
        done_trans = trans[:cut].strip()
        rem_trans = trans[cut:].strip()
        if done_trans or src:
            completed.append((src, done_trans))
        return completed, "", rem_trans

    words = trans.split()
    if len(words) >= 28 or len(trans) >= 140:
        clause_matches = [m for m in _CLAUSE_END_RE.finditer(trans) if m.end() >= 24]
        if clause_matches:
            cut = clause_matches[-1].end()
            done_trans = trans[:cut].strip()
            rem_trans = trans[cut:].strip()
            completed.append((src, done_trans))
            return completed, "", rem_trans

        head = " ".join(words[:20]).strip()
        tail = " ".join(words[20:]).strip()
        completed.append((src, head))
        return completed, "", tail

    return completed, src, trans


class GeminiWorker(QtCore.QThread):
    """Worker kết nối trực tiếp Gemini Live API, giữ giao diện signal đồng nhất với WSWorker."""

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
        source_language: str = "auto",
        target_language: str = "en",
        model: str = DEFAULT_GEMINI_MODEL,
        api_key: str = "",
        use_pccc_glossary: bool = True,
        glossary: PcccGlossary | None = None,
    ) -> None:
        super().__init__()
        self.api_key = api_key.strip() or get_api_key()
        self.source_language = source_language
        self.target_language = target_language
        self.model = model.strip() or DEFAULT_GEMINI_MODEL
        self.use_pccc_glossary = use_pccc_glossary
        self.glossary = glossary or PcccGlossary()
        self.session_running = False
        self.running = True
        self._init_sent = False
        self.loop: asyncio.AbstractEventLoop | None = None
        self.audio_q: asyncio.Queue[bytes] | None = None
        self.restart_evt: asyncio.Event | None = None
        self.active_src = ""
        self.active_trans = ""
        self.last_chunk_time = 0.0
        self.history: list[dict[str, str]] = []

    def set_url(self, _url: str) -> None:
        """Giữ tương thích giao diện với WSWorker."""

    def configure(
        self,
        api_key: str | None = None,
        model: str | None = None,
        source_language: str | None = None,
        target_language: str | None = None,
        use_pccc_glossary: bool | None = None,
    ) -> None:
        need_restart = False
        if api_key is not None and api_key.strip() != self.api_key:
            self.api_key = api_key.strip()
            need_restart = True
        if model is not None and model.strip() != self.model:
            self.model = model.strip() or DEFAULT_GEMINI_MODEL
            need_restart = True
        if source_language is not None and source_language != self.source_language:
            self.source_language = source_language
            need_restart = True
        if target_language is not None and target_language != self.target_language:
            self.target_language = target_language
            need_restart = True
        if use_pccc_glossary is not None and bool(use_pccc_glossary) != self.use_pccc_glossary:
            self.use_pccc_glossary = bool(use_pccc_glossary)
            need_restart = True
        if need_restart:
            self._call(lambda: self.restart_evt.set() if self.restart_evt else None)

    def _call(self, fn: Any) -> None:
        if self.loop is not None and self.loop.is_running():
            self.loop.call_soon_threadsafe(fn)

    def send_binary(self, raw_bytes: bytes) -> None:
        if not self.session_running or self.audio_q is None:
            return

        def _put() -> None:
            if self.audio_q is not None and self.audio_q.qsize() < 100:
                self.audio_q.put_nowait(raw_bytes)

        self._call(_put)

    def send_action(self, action: dict[str, Any]) -> None:
        act = action.get("action")
        if act == "set_language":
            changed = False
            if "source_language" in action and action["source_language"] != self.source_language:
                self.source_language = str(action["source_language"])
                changed = True
            new_tgt = str(action.get("language", self.target_language))
            if new_tgt != self.target_language:
                self.target_language = new_tgt
                changed = True
            if changed:
                self._call(lambda: self.restart_evt.set() if self.restart_evt else None)
        elif act == "set_running":
            self.session_running = bool(action.get("running"))
            if not self.session_running:
                self._call(lambda: asyncio.ensure_future(self._on_stopped()))
        elif act == "clear_history":
            self._call(self._clear_history)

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
            err = parse_gemini_error(exc, self.model)
            self.error_signal.emit(err)
            self.status_signal.emit({"ai_status": f"Lỗi ({err['code']}): {err['title']}"})
        finally:
            self.loop.close()
            self.loop = None

    def _build_live_config(self, types: Any) -> Any:
        tgt_name = _LANG_NAMES.get(self.target_language, self.target_language)
        src_name = _LANG_NAMES.get(self.source_language, self.source_language)

        kwargs: dict[str, Any] = {
            "response_modalities": [types.Modality.AUDIO],
            "input_audio_transcription": types.AudioTranscriptionConfig(),
            "output_audio_transcription": types.AudioTranscriptionConfig(),
        }

        if hasattr(types, "TranslationConfig") and "translate" in self.model.lower():
            kwargs["translation_config"] = types.TranslationConfig(
                echo_target_language=True,
                target_language_code=self.target_language,
            )
        else:
            src_hint = "any spoken language" if self.source_language == "auto" else src_name
            glossary_hint = (
                self.glossary.build_gemini_glossary_hint(self.source_language, self.target_language)
                if self.use_pccc_glossary
                else ""
            )
            instruction = (
                f"You are a real-time simultaneous subtitle translator specializing in Fire Protection (PCCC). "
                f"Listen to the speaker ({src_hint}) and immediately translate everything spoken "
                f"into natural, concise {tgt_name} subtitle text. "
                f"Do not converse, do not answer questions, and do not add commentary—only output the translation."
            )
            if glossary_hint:
                instruction = f"{instruction}\n\n{glossary_hint}"
            kwargs["system_instruction"] = instruction
        return types.LiveConnectConfig(**kwargs)

    async def _main(self) -> None:
        self.audio_q = asyncio.Queue()
        self.restart_evt = asyncio.Event()

        while self.running:
            key = self.api_key or get_api_key()
            if not key:
                self.connected_signal.emit(False)
                self.error_signal.emit(
                    {
                        "code": "THIẾU KEY",
                        "title": "CHƯA CÓ GEMINI API KEY",
                        "message": (
                            "Không tìm thấy Gemini API Key.\n"
                            "Cách xử lý: Nhập API Key ngay tại mục '2. Kết Nối AI' rồi bấm Kết Nối, "
                            "hoặc tạo file 'livesub.key' cạnh ứng dụng."
                        ),
                        "raw": "Missing GEMINI_API_KEY",
                    }
                )
                self.status_signal.emit({"ai_status": "Thiếu API Key (nhập key ở mục Kết Nối AI)"})
                await asyncio.sleep(2.0)
                if self.restart_evt.is_set():
                    self.restart_evt.clear()
                continue

            try:
                from google import genai
                from google.genai import types
            except Exception as exc:
                self.connected_signal.emit(False)
                self.error_signal.emit(parse_gemini_error(exc, self.model))
                await asyncio.sleep(3.0)
                continue

            client = genai.Client(api_key=key)
            self.restart_evt.clear()
            config = self._build_live_config(types)
            self.status_signal.emit({"ai_status": "Đang kết nối Gemini..."})

            try:
                async with client.aio.live.connect(model=self.model, config=config) as session:
                    self.connected_signal.emit(True)
                    if not self._init_sent:
                        self._init_sent = True
                        self.init_signal.emit(
                            {
                                "target_language": self.target_language,
                                "history": list(self.history),
                            }
                        )
                    self.status_signal.emit({"ai_status": f"Gemini sẵn sàng ({self.model})"})

                    send_t = asyncio.ensure_future(self._send_loop(session, types))
                    recv_t = asyncio.ensure_future(self._receive_loop(session))
                    sil_t = asyncio.ensure_future(self._silence_loop())
                    wait_t = asyncio.ensure_future(self.restart_evt.wait())

                    tasks = [send_t, recv_t, sil_t, wait_t]
                    done, pending = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
                    for task in pending:
                        task.cancel()
                    await asyncio.gather(*pending, return_exceptions=True)

                    for task in done:
                        if task is not wait_t and not task.cancelled():
                            exc = task.exception()
                            if exc is not None:
                                raise exc

                    self._finalize_current()
            except asyncio.CancelledError:
                break
            except Exception as exc:
                self.connected_signal.emit(False)
                err = parse_gemini_error(exc, self.model)
                self.error_signal.emit(err)
                self.status_signal.emit({"ai_status": f"Lỗi ({err['code']}): {err['title']}"})
                await asyncio.sleep(3.0)
                continue

            if self.running:
                self.connected_signal.emit(False)
                await asyncio.sleep(0.5)

    async def _send_loop(self, session: Any, types: Any) -> None:
        while self.running:
            assert self.audio_q is not None
            chunk = await self.audio_q.get()
            if self.session_running:
                await session.send_realtime_input(
                    audio=types.Blob(data=chunk, mime_type="audio/pcm;rate=16000")
                )

    async def _receive_loop(self, session: Any) -> None:
        async for response in session.receive():
            content = getattr(response, "server_content", None)
            if content is None:
                continue

            in_t = getattr(content, "input_transcription", None)
            if in_t and getattr(in_t, "text", None):
                self.active_src = f"{self.active_src} {in_t.text}".strip()
                self.last_chunk_time = time.time()

            out_t = getattr(content, "output_transcription", None)
            if out_t and getattr(out_t, "text", None):
                self.active_trans = f"{self.active_trans} {out_t.text}".strip()
                self.last_chunk_time = time.time()

            turn_done = bool(getattr(content, "turn_complete", False))
            self._segment(force_finalize=turn_done)

    async def _silence_loop(self) -> None:
        while self.running:
            await asyncio.sleep(0.25)
            if (self.active_trans or self.active_src) and self.last_chunk_time > 0:
                if time.time() - self.last_chunk_time >= 1.3:
                    self._finalize_current()

    def _segment(self, force_finalize: bool = False) -> None:
        completed, rem_src, rem_trans = split_caption_buffer(
            self.active_src,
            self.active_trans,
            force_finalize=force_finalize,
        )
        self.active_src = rem_src
        self.active_trans = rem_trans

        for src, trans in completed:
            self._record(src, trans)

        self.active_signal.emit(self.active_src, self.active_trans)

    def _record(self, source: str, translation: str) -> None:
        item = {
            "time": time.strftime("%H:%M:%S"),
            "source": source,
            "translation": translation,
        }
        self.history.insert(0, item)
        if len(self.history) > 100:
            self.history.pop()
        self.finalized_signal.emit(
            {
                "history_item": item,
                "source": source,
                "translation": translation,
            }
        )

    def _finalize_current(self) -> None:
        src = self.active_src.strip()
        trans = self.active_trans.strip()
        self.active_src = ""
        self.active_trans = ""
        if src or trans:
            self._record(src, trans)
        self.active_signal.emit("", "")

    async def _on_stopped(self) -> None:
        self._finalize_current()
        if self.audio_q is not None:
            while not self.audio_q.empty():
                try:
                    self.audio_q.get_nowait()
                except Exception:
                    break

    def _clear_history(self) -> None:
        self.history.clear()
        self.active_src = ""
        self.active_trans = ""
        self.history_cleared_signal.emit()
