"""Unit tests cho logic cốt lõi, từ điển PCCC và Google Translation API client."""

from __future__ import annotations

import json
import os
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from audio_worker import _device_family, _hostapi_rank
import config
from gemini_worker import parse_gemini_error, split_caption_buffer
from pccc_glossary import PcccGlossary
from translator_service import GoogleTranslateClient, parse_google_api_error


class _FakeResp:
    def __init__(self, status_code: int, payload: dict) -> None:
        self.status_code = status_code
        self._payload = payload
        self.text = json.dumps(payload)

    def json(self) -> dict:
        return self._payload


class TestCoreHelpers(unittest.TestCase):
    def test_hostapi_priority(self) -> None:
        self.assertLess(_hostapi_rank("Windows WASAPI"), _hostapi_rank("MME"))
        self.assertLess(_hostapi_rank("Windows DirectSound"), _hostapi_rank("MME"))

    def test_device_family_dedup(self) -> None:
        self.assertEqual(_device_family("Microphone (Realtek Audio) 2"), "microphone (realtek audio)")
        self.assertEqual(_device_family("Webcam 1 (Logitech BRIO)"), "webcam:logitech brio")

    def test_split_caption_sentence_boundary(self) -> None:
        done, rem_src, rem_trans = split_caption_buffer(
            "Xin chào mọi người.",
            "Hello everyone. Welcome to the talk",
            force_finalize=False,
        )
        self.assertEqual(done, [("Xin chào mọi người.", "Hello everyone.")])
        self.assertEqual(rem_src, "")
        self.assertEqual(rem_trans, "Welcome to the talk")

    def test_split_caption_force_finalize(self) -> None:
        done, rem_src, rem_trans = split_caption_buffer("Câu dở", "Partial phrase", force_finalize=True)
        self.assertEqual(done, [("Câu dở", "Partial phrase")])
        self.assertEqual(rem_src, "")
        self.assertEqual(rem_trans, "")

    def test_parse_gemini_error_codes(self) -> None:
        self.assertIn("429", parse_gemini_error(RuntimeError("429 RESOURCE_EXHAUSTED"))["code"])
        self.assertIn("403", parse_gemini_error(RuntimeError("API_KEY_INVALID 403"))["code"])
        err_404 = parse_gemini_error(RuntimeError("404 NOT_FOUND"), "test-model")
        self.assertIn("404", err_404["code"])
        self.assertIn("test-model", err_404["message"])

    def test_config_roundtrip(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            orig_cfg = config.CONFIG_FILE
            orig_local = config.LOCAL_CONFIG_FILE
            try:
                config.CONFIG_FILE = os.path.join(tmp, "user_cfg.json")
                config.LOCAL_CONFIG_FILE = os.path.join(tmp, "local_cfg.json")
                sample = dict(config.DEFAULT_CONFIG)
                sample["font_size"] = 32
                sample["target_lang"] = "zh"
                config.save_client_config(sample)
                loaded = config.load_client_config()
                self.assertEqual(loaded["font_size"], 32)
                self.assertEqual(loaded["target_lang"], "zh")
                with open(config.CONFIG_FILE, "r", encoding="utf-8") as fh:
                    self.assertEqual(json.load(fh)["font_size"], 32)
            finally:
                config.CONFIG_FILE = orig_cfg
                config.LOCAL_CONFIG_FILE = orig_local

    def test_pccc_glossary_multilingual_and_protect(self) -> None:
        gl = PcccGlossary()
        self.assertGreaterEqual(len(gl.terms), 70)

        # Việt -> Anh ưu tiên cụm dài ('van chặn lửa khói' trước 'van chặn lửa')
        html_en, matched_en = gl.protect_terms_html(
            "Kiểm tra bơm bù áp và van chặn lửa khói.",
            source_lang="vi",
            target_lang="en",
        )
        self.assertIn('<span class="notranslate" translate="no">jockey pump</span>', html_en)
        self.assertIn(
            '<span class="notranslate" translate="no">motorized smoke and fire damper (MFD)</span>',
            html_en,
        )
        self.assertEqual(len(matched_en), 2)
        self.assertEqual(
            gl.unprotect_terms_html(html_en),
            "Kiểm tra jockey pump và motorized smoke and fire damper (MFD).",
        )

        # Việt -> Trung
        html_zh, matched_zh = gl.protect_terms_html(
            "Thẩm duyệt thiết kế PCCC và tủ trung tâm báo cháy",
            source_lang="vi",
            target_lang="zh",
        )
        self.assertIn("消防设计审查", html_zh)
        self.assertIn("火灾报警控制器", html_zh)
        self.assertEqual(len(matched_zh), 2)

        # Trung -> Việt
        html_vi, matched_vi = gl.protect_terms_html(
            "检查稳压泵和防火阀",
            source_lang="zh",
            target_lang="vi",
        )
        self.assertIn("bơm bù áp", html_vi)
        self.assertIn("van chặn lửa", html_vi)
        self.assertEqual(len(matched_vi), 2)

    def test_google_translate_client_with_glossary_mock(self) -> None:
        captured: dict = {}

        def fake_post(url, params=None, json=None, timeout=10.0):
            captured["url"] = url
            captured["params"] = params
            captured["json"] = json
            return _FakeResp(
                200,
                {
                    "data": {
                        "translations": [
                            {
                                "translatedText": 'Check the <span class="notranslate" translate="no">jockey pump</span>.',
                                "detectedSourceLanguage": "vi",
                            }
                        ]
                    }
                },
            )

        with patch("translator_service.requests.post", side_effect=fake_post):
            client = GoogleTranslateClient("fake-key", glossary=PcccGlossary())
            res = client.translate("Kiểm tra bơm bù áp.", source_lang="auto", target_lang="en")

        self.assertEqual(captured["json"]["format"], "html")
        self.assertEqual(captured["json"]["target"], "en")
        self.assertEqual(res["translation"], "Check the jockey pump.")
        self.assertEqual(res["detected_lang"], "vi")
        self.assertEqual(len(res["matched_terms"]), 1)
        self.assertIn("403", parse_google_api_error(RuntimeError("HTTP 403 forbidden"))["code"])


if __name__ == "__main__":
    unittest.main()
