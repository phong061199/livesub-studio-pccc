"""Worker chạy nền thu âm theo đoạn nói (VAD), nhận dạng văn bản và dịch bằng Google Translation API + Từ điển PCCC."""

from __future__ import annotations

from collections import deque
import queue
import time
from typing import Any

import numpy as np
from PyQt5 import QtCore

from config import get_api_key, get_google_translate_api_key
from pccc_glossary import PcccGlossary
from translator_service import (
    GeminiSttClient,
    GoogleCloudSttClient,
    GoogleTranslateClient,
    parse_google_api_error,
)

SAMPLE_RATE = 16000
BYTES_PER_SAMPLE = 2
RMS_SPEECH_THRESHOLD = 450.0
SILENCE_COMMIT_SEC = 0.85
MAX_UTTERANCE_SEC = 8.0
MIN_SPEECH_SEC = 0.35


class GoogleTranslateWorker(QtCore.QThread):
    """Worker đồng nhất giao diện signal với GeminiWorker/WSWorker, dùng Google Translation API + Từ điển PCCC."""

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
        google_api_key: str = "",
        gemini_api_key: str = "",
        stt_engine: str = "google_speech",
        use_pccc_glossary: bool = True,
        glossary: PcccGlossary | None = None,
    ) -> None:
        super().__init__()
        self.google_api_key = google_api_key.strip() or get_google_translate_api_key()
        self.gemini_api_key = gemini_api_key.strip() or get_api_key()
        self.source_language = source_language
        self.target_language = target_language
        self.stt_engine = stt_engine
        self.use_pccc_glossary = use_pccc_glossary
        self.glossary = glossary or PcccGlossary()

        self.running = True
        self.session_running = False
        self._init_sent = False
        self._verify_requested = True
        self.audio_q: queue.Queue[bytes] = queue.Queue(maxsize=120)
        self.manual_q: queue.Queue[str] = queue.Queue(maxsize=32)
        self.history: list[dict[str, str]] = []

    def set_url(self, _url: str) -> None:
        """Giữ tương thích giao diện với WSWorker."""

    def configure(
        self,
        google_api_key: str | None = None,
        gemini_api_key: str | None = None,
        stt_engine: str | None = None,
        use_pccc_glossary: bool | None = None,
        source_language: str | None = None,
        target_language: str | None = None,
    ) -> None:
        if google_api_key is not None:
            cleaned = google_api_key.strip()
            if cleaned != self.google_api_key:
                self.google_api_key = cleaned
                self._verify_requested = True
        if gemini_api_key is not None:
            self.gemini_api_key = gemini_api_key.strip()
        if stt_engine is not None:
            self.stt_engine = stt_engine
        if use_pccc_glossary is not None:
            self.use_pccc_glossary = bool(use_pccc_glossary)
        if source_language is not None:
            self.source_language = source_language
        if target_language is not None:
            self.target_language = target_language

    def request_verify(self) -> None:
        self._verify_requested = True

    def send_binary(self, raw_bytes: bytes) -> None:
        if not self.session_running or self.stt_engine == "manual_only":
            return
        try:
            self.audio_q.put_nowait(raw_bytes)
        except queue.Full:
            pass

    def translate_text_manual(self, text: str) -> None:
        cleaned = text.strip()
        if cleaned:
            try:
                self.manual_q.put_nowait(cleaned)
            except queue.Full:
                pass

    def send_action(self, action: dict[str, Any]) -> None:
        act = action.get("action")
        if act == "set_language":
            if "source_language" in action:
                self.source_language = str(action["source_language"])
            self.target_language = str(action.get("language", self.target_language))
        elif act == "set_running":
            self.session_running = bool(action.get("running"))
            if not self.session_running:
                self._drain_audio_queue()
                self.active_signal.emit("", "")
        elif act == "clear_history":
            self.history.clear()
            self.active_signal.emit("", "")
            self.history_cleared_signal.emit()

    def stop(self) -> None:
        self.running = False
        self.wait(3000)

    def _drain_audio_queue(self) -> None:
        while not self.audio_q.empty():
            try:
                self.audio_q.get_nowait()
            except queue.Empty:
                break

    def _verify_translate_key(self) -> bool:
        key = self.google_api_key or get_google_translate_api_key()
        if not key:
            self.connected_signal.emit(False)
            self.status_signal.emit(
                {"ai_status": "Thiếu Google Translation API Key (nhập ở mục Kết Nối AI)"}
            )
            self.error_signal.emit(
                {
                    "code": "THIẾU KEY",
                    "title": "CHƯA CÓ GOOGLE TRANSLATION API KEY",
                    "message": (
                        "Hãy nhập Google Cloud API Key (có bật Cloud Translation API) vào mục '2. Kết Nối AI' "
                        "hoặc lưu vào file 'google_translate.key'."
                    ),
                    "raw": "Missing GOOGLE_TRANSLATE_API_KEY",
                }
            )
            return False

        self.status_signal.emit({"ai_status": "Đang kiểm tra Google Translation API..."})
        try:
            client = GoogleTranslateClient(key, glossary=self.glossary)
            client.verify_connection()
            self.connected_signal.emit(True)
            self.status_signal.emit(
                {"ai_status": "Google Translation API + Từ điển PCCC sẵn sàng"}
            )
            if not self._init_sent:
                self._init_sent = True
                self.init_signal.emit(
                    {
                        "target_language": self.target_language,
                        "history": list(self.history),
                    }
                )
            return True
        except Exception as exc:
            self.connected_signal.emit(False)
            err = parse_google_api_error(exc, "Google Translation API")
            self.error_signal.emit(err)
            self.status_signal.emit({"ai_status": f"Lỗi ({err['code']}): {err['title']}"})
            return False

    def _transcribe_pcm(self, pcm_bytes: bytes) -> str:
        if self.stt_engine == "gemini_stt":
            gem_key = self.gemini_api_key or get_api_key()
            client = GeminiSttClient(gem_key)
            return client.transcribe_pcm16(pcm_bytes, source_lang=self.source_language)
        key = self.google_api_key or get_google_translate_api_key()
        stt_client = GoogleCloudSttClient(key)
        return stt_client.transcribe_pcm16(pcm_bytes, source_lang=self.source_language)

    def _translate_and_emit(self, source_text: str) -> None:
        cleaned = source_text.strip()
        if not cleaned:
            return
        key = self.google_api_key or get_google_translate_api_key()
        if not key:
            return
        self.active_signal.emit(cleaned, "Đang dịch (Google Translate + Từ điển PCCC)...")
        try:
            tr_client = GoogleTranslateClient(key, glossary=self.glossary)
            res = tr_client.translate(
                cleaned,
                source_lang=self.source_language,
                target_lang=self.target_language,
                use_pccc_glossary=self.use_pccc_glossary,
            )
            trans = str(res["translation"]).strip()
            item = {
                "time": time.strftime("%H:%M:%S"),
                "source": cleaned,
                "translation": trans,
            }
            self.history.insert(0, item)
            if len(self.history) > 100:
                self.history.pop()
            self.active_signal.emit("", "")
            self.finalized_signal.emit(
                {
                    "history_item": item,
                    "source": cleaned,
                    "translation": trans,
                    "matched_terms": res.get("matched_terms", []),
                }
            )
        except Exception as exc:
            err = parse_google_api_error(exc, "Google Translation API")
            self.error_signal.emit(err)
            self.active_signal.emit("", "")

    def run(self) -> None:
        pre_roll: deque[bytes] = deque(maxlen=6)
        speech_buf = bytearray()
        in_speech = False
        speech_start = 0.0
        last_voice = 0.0

        while self.running:
            if self._verify_requested:
                self._verify_requested = False
                self._verify_translate_key()

            # Xử lý dịch văn bản thủ công (nếu người dùng gửi từ hộp thoại từ điển/test)
            try:
                while True:
                    manual_txt = self.manual_q.get_nowait()
                    self._translate_and_emit(manual_txt)
            except queue.Empty:
                pass

            if not self.session_running or self.stt_engine == "manual_only":
                if speech_buf:
                    speech_buf.clear()
                    in_speech = False
                self.msleep(60)
                continue

            try:
                chunk = self.audio_q.get(timeout=0.1)
            except queue.Empty:
                now = time.time()
                if in_speech and (now - last_voice >= SILENCE_COMMIT_SEC):
                    self._flush_utterance(speech_buf)
                    in_speech = False
                continue

            samples = np.frombuffer(chunk, dtype=np.int16).astype(np.float32)
            rms = float(np.sqrt(np.mean(samples ** 2))) if samples.size else 0.0
            now = time.time()

            if rms >= RMS_SPEECH_THRESHOLD:
                if not in_speech:
                    in_speech = True
                    speech_start = now
                    for prev in pre_roll:
                        speech_buf.extend(prev)
                    self.active_signal.emit("🎙 Đang nghe giọng nói...", "")
                speech_buf.extend(chunk)
                last_voice = now
            else:
                pre_roll.append(chunk)
                if in_speech:
                    speech_buf.extend(chunk)
                    if now - last_voice >= SILENCE_COMMIT_SEC:
                        self._flush_utterance(speech_buf)
                        in_speech = False

            if in_speech and (now - speech_start >= MAX_UTTERANCE_SEC):
                self._flush_utterance(speech_buf)
                in_speech = False

    def _flush_utterance(self, speech_buf: bytearray) -> None:
        pcm = bytes(speech_buf)
        speech_buf.clear()
        duration_sec = len(pcm) / (SAMPLE_RATE * BYTES_PER_SAMPLE)
        if duration_sec < MIN_SPEECH_SEC:
            self.active_signal.emit("", "")
            return

        self.active_signal.emit("⏳ Đang nhận dạng giọng nói...", "")
        try:
            transcript = self._transcribe_pcm(pcm)
        except Exception as exc:
            svc = "Gemini STT" if self.stt_engine == "gemini_stt" else "Google Cloud Speech-to-Text"
            err = parse_google_api_error(exc, svc)
            self.error_signal.emit(err)
            self.active_signal.emit("", "")
            return

        if transcript:
            self._translate_and_emit(transcript)
        else:
            self.active_signal.emit("", "")
