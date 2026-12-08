"""Dịch vụ Google Cloud Translation API v2 kết hợp Từ điển PCCC và STT (Cloud Speech / Gemini)."""

from __future__ import annotations

import base64
import io
from typing import Any
import wave

import requests

from pccc_glossary import PcccGlossary

GOOGLE_TRANSLATE_V2_URL = "https://translation.googleapis.com/language/translate/v2"
GOOGLE_SPEECH_V1_URL = "https://speech.googleapis.com/v1/speech:recognize"

_TRANSLATE_LANG_MAP = {
    "auto": "",
    "vi": "vi",
    "en": "en",
    "zh": "zh-CN",
    "ja": "ja",
    "ko": "ko",
    "fr": "fr",
    "de": "de",
}

_SPEECH_LOCALE_MAP = {
    "vi": "vi-VN",
    "en": "en-US",
    "zh": "cmn-Hans-CN",
    "ja": "ja-JP",
    "ko": "ko-KR",
    "fr": "fr-FR",
    "de": "de-DE",
}


def map_translate_lang(lang: str) -> str:
    return _TRANSLATE_LANG_MAP.get(lang, lang)


def map_speech_locale(lang: str) -> str:
    return _SPEECH_LOCALE_MAP.get(lang, "vi-VN")


def parse_google_api_error(exc: Exception, service_name: str = "Google Translation API") -> dict[str, str]:
    raw = str(exc)
    low = raw.lower()

    if "403" in low or "permission" in low or "api key not valid" in low or "forbidden" in low:
        return {
            "code": "403 (Từ chối truy cập)",
            "title": f"API KEY KHÔNG HỢP LỆ HOẶC CHƯA BẬT {service_name.upper()}",
            "message": (
                f"Google trả về lỗi 403 cho {service_name}.\n"
                "Kiểm tra lại API Key và chắc chắn đã bật Cloud Translation API (và Cloud Speech-to-Text nếu dùng mic STT) "
                "trong Google Cloud Console."
            ),
            "raw": raw,
        }
    if "429" in low or "quota" in low or "rate" in low:
        return {
            "code": "429 (Vượt Quota)",
            "title": f"VƯỢT HẠN MỨC {service_name.upper()} (429)",
            "message": "Dự án Google Cloud đã chạm giới hạn ký tự/request. Vui lòng kiểm tra quota hoặc billing.",
            "raw": raw,
        }
    if "400" in low or "invalid" in low:
        return {
            "code": "400 (Tham số sai)",
            "title": f"LỖI THAM SỐ {service_name.upper()} (400)",
            "message": f"Yêu cầu không hợp lệ: {raw}",
            "raw": raw,
        }
    if any(t in low for t in ("connection", "timeout", "name or service", "getaddrinfo", "ssl")):
        return {
            "code": "MẤT KẾT NỐI",
            "title": f"KHÔNG KẾT NỐI ĐƯỢC {service_name.upper()}",
            "message": "Vui lòng kiểm tra lại kết nối mạng Internet.",
            "raw": raw,
        }
    return {
        "code": "LỖI API",
        "title": f"LỖI {service_name.upper()}",
        "message": raw,
        "raw": raw,
    }


def pcm16_to_wav_bytes(pcm_bytes: bytes, sample_rate: int = 16000) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(pcm_bytes)
    return buf.getvalue()


class GoogleTranslateClient:
    """Wrapper chính thức cho Google Cloud Translation API v2 với lớp bảo toàn thuật ngữ PCCC."""

    def __init__(self, api_key: str, glossary: PcccGlossary | None = None, timeout: float = 10.0) -> None:
        self.api_key = api_key.strip()
        self.glossary = glossary or PcccGlossary()
        self.timeout = timeout

    def translate(
        self,
        text: str,
        source_lang: str = "auto",
        target_lang: str = "en",
        use_pccc_glossary: bool = True,
    ) -> dict[str, Any]:
        cleaned = text.strip()
        if not cleaned:
            return {"source": "", "translation": "", "detected_lang": "", "matched_terms": []}
        if not self.api_key:
            raise ValueError("Thiếu Google Translation API Key")

        matched_terms: list[dict[str, str]] = []
        if use_pccc_glossary:
            query_text, matched_terms = self.glossary.protect_terms_html(
                cleaned,
                source_lang=source_lang,
                target_lang=target_lang,
            )
            fmt = "html"
        else:
            query_text = cleaned
            fmt = "text"

        payload: dict[str, Any] = {
            "q": query_text,
            "target": map_translate_lang(target_lang),
            "format": fmt,
        }
        src_code = map_translate_lang(source_lang)
        if src_code:
            payload["source"] = src_code

        resp = requests.post(
            GOOGLE_TRANSLATE_V2_URL,
            params={"key": self.api_key},
            json=payload,
            timeout=self.timeout,
        )
        if resp.status_code >= 400:
            raise RuntimeError(f"HTTP {resp.status_code}: {resp.text}")

        data = resp.json()
        translations = data.get("data", {}).get("translations", [])
        if not translations:
            raise RuntimeError(f"Phản hồi Google Translation API rỗng: {data}")

        raw_out = str(translations[0].get("translatedText", ""))
        detected = str(translations[0].get("detectedSourceLanguage", ""))
        final_text = (
            self.glossary.unprotect_terms_html(raw_out) if use_pccc_glossary else raw_out.strip()
        )
        return {
            "source": cleaned,
            "translation": final_text,
            "detected_lang": detected,
            "matched_terms": matched_terms,
        }

    def verify_connection(self) -> dict[str, Any]:
        """Kiểm tra nhanh API Key bằng một câu thử ngắn."""
        return self.translate("báo cháy", source_lang="vi", target_lang="en", use_pccc_glossary=True)


class GoogleCloudSttClient:
    """Chuyển âm thanh PCM16 16kHz sang văn bản qua Google Cloud Speech-to-Text REST v1."""

    def __init__(self, api_key: str, timeout: float = 12.0) -> None:
        self.api_key = api_key.strip()
        self.timeout = timeout

    def transcribe_pcm16(self, pcm_bytes: bytes, source_lang: str = "auto") -> str:
        if not pcm_bytes:
            return ""
        if not self.api_key:
            raise ValueError("Thiếu Google Cloud API Key cho Speech-to-Text")

        if source_lang == "auto":
            primary = "vi-VN"
            alts = ["en-US", "cmn-Hans-CN"]
        else:
            primary = map_speech_locale(source_lang)
            alts = []

        cfg: dict[str, Any] = {
            "encoding": "LINEAR16",
            "sampleRateHertz": 16000,
            "languageCode": primary,
            "enableAutomaticPunctuation": True,
        }
        if alts:
            cfg["alternativeLanguageCodes"] = alts

        body = {
            "config": cfg,
            "audio": {"content": base64.b64encode(pcm_bytes).decode("ascii")},
        }
        resp = requests.post(
            GOOGLE_SPEECH_V1_URL,
            params={"key": self.api_key},
            json=body,
            timeout=self.timeout,
        )
        if resp.status_code >= 400:
            raise RuntimeError(f"HTTP {resp.status_code}: {resp.text}")

        data = resp.json()
        parts: list[str] = []
        for result in data.get("results", []):
            alts_out = result.get("alternatives", [])
            if alts_out:
                tr = str(alts_out[0].get("transcript", "")).strip()
                if tr:
                    parts.append(tr)
        return " ".join(parts).strip()


class GeminiSttClient:
    """Nhận dạng giọng nói sang văn bản bằng Gemini API (dùng khi chỉ có Gemini API Key)."""

    def __init__(self, api_key: str, model: str = "gemini-2.5-flash") -> None:
        self.api_key = api_key.strip()
        self.model = model

    def transcribe_pcm16(self, pcm_bytes: bytes, source_lang: str = "auto") -> str:
        if not pcm_bytes:
            return ""
        if not self.api_key:
            raise ValueError("Thiếu Gemini API Key cho Gemini STT")

        from google import genai
        from google.genai import types

        wav_bytes = pcm16_to_wav_bytes(pcm_bytes, sample_rate=16000)
        lang_hint = (
            "Vietnamese, English, or Chinese (whichever is spoken)"
            if source_lang == "auto"
            else source_lang
        )
        client = genai.Client(api_key=self.api_key)
        response = client.models.generate_content(
            model=self.model,
            contents=[
                (
                    f"Transcribe the exact speech in this audio ({lang_hint}). "
                    "Pay close attention to fire protection (PCCC) terminology. "
                    "Return ONLY the verbatim transcript without commentary."
                ),
                types.Part.from_bytes(data=wav_bytes, mime_type="audio/wav"),
            ],
        )
        return str(getattr(response, "text", "") or "").strip()
