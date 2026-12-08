"""Quản lý cấu hình, API key và đường dẫn tài nguyên cho LiveSub Studio."""

from __future__ import annotations

import ctypes
from datetime import datetime
import json
import os
import sys
import traceback
from typing import Any

APP_NAME = "LiveSub Studio"
ORG_NAME = "OpenStudio"
APP_USER_MODEL_ID = "OpenStudio.LiveSub.1.0"

if getattr(sys, "frozen", False):
    BASE_DIR = os.path.dirname(sys.executable)
else:
    BASE_DIR = os.path.dirname(os.path.abspath(__file__))

CONFIG_FILE = os.path.join(os.path.expanduser("~"), ".livesub_client_config.json")
LOCAL_CONFIG_FILE = os.path.join(BASE_DIR, "client_config.json")
ERROR_LOG_FILE = os.path.join(os.path.expanduser("~"), ".livesub_error.log")

DEFAULT_GEMINI_MODEL = "gemini-2.5-flash-native-audio-preview-12-2025"

DEFAULT_CONFIG: dict[str, Any] = {
    "backend": "google_translate",
    "stt_engine": "google_speech",
    "use_pccc_glossary": True,
    "ws_url": "ws://127.0.0.1:8000/ws",
    "gemini_model": DEFAULT_GEMINI_MODEL,
    "device_index": -1,
    "source_lang": "auto",
    "target_lang": "en",
    "display_mode": "both",
    "caption_style": "scroll",
    "font_size": 24,
    "bg_opacity": 0.75,
    "color_trans": "#FFE600",
    "color_source": "#FFFFFF",
    "lines": 2,
    "width_ratio": 0.75,
    "margin_bottom": 120,
    "click_through": False,
    "show_border": True,
    "screen_index": 0,
}

if sys.platform == "win32":
    try:
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(APP_USER_MODEL_ID)
    except Exception:
        pass


def global_excepthook(exc_type: type[BaseException], exc_value: BaseException, exc_tb: Any) -> None:
    """Ghi lỗi không bắt được vào log người dùng để hỗ trợ chẩn đoán."""
    tb_text = "".join(traceback.format_exception(exc_type, exc_value, exc_tb))
    print(f"CRITICAL ERROR:\n{tb_text}", file=sys.stderr)
    try:
        with open(ERROR_LOG_FILE, "a", encoding="utf-8") as fh:
            fh.write(f"\n[{datetime.now().isoformat()}] {tb_text}\n")
    except Exception:
        pass


sys.excepthook = global_excepthook


def get_resource_path(relative_path: str) -> str:
    """Lấy đường dẫn tài nguyên tương thích cả khi chạy Python và khi đóng gói .exe."""
    candidates = []
    if hasattr(sys, "_MEIPASS"):
        candidates.append(os.path.join(sys._MEIPASS, relative_path))
    candidates.append(os.path.join(BASE_DIR, relative_path))
    for path in candidates:
        if os.path.exists(path):
            return path
    return ""


def _load_dotenv_once() -> None:
    try:
        from dotenv import load_dotenv

        load_dotenv(os.path.join(BASE_DIR, ".env"))
    except Exception:
        pass


def _load_key_from_sources(env_name: str, filename: str) -> str:
    _load_dotenv_once()
    env_key = os.environ.get(env_name, "").strip()
    if env_key:
        return env_key

    for path in (
        os.path.join(BASE_DIR, filename),
        os.path.join(os.path.expanduser("~"), f".{filename}"),
    ):
        if os.path.exists(path):
            try:
                with open(path, "r", encoding="utf-8") as fh:
                    key = fh.read().strip()
                    if key:
                        return key
            except Exception:
                pass
    return ""


def _save_key_to_file(env_name: str, filename: str, api_key: str) -> str:
    cleaned = api_key.strip()
    os.environ[env_name] = cleaned
    for target in (
        os.path.join(BASE_DIR, filename),
        os.path.join(os.path.expanduser("~"), f".{filename}"),
    ):
        try:
            with open(target, "w", encoding="utf-8") as fh:
                fh.write(cleaned)
            return target
        except Exception:
            continue
    raise OSError(f"Không thể ghi file {filename} hoặc ~/.{filename}")


def get_api_key() -> str:
    """Tìm Gemini API key theo thứ tự ưu tiên: .env/biến môi trường -> livesub.key -> ~/.livesub.key."""
    return _load_key_from_sources("GEMINI_API_KEY", "livesub.key")


def save_api_key(api_key: str) -> str:
    """Lưu Gemini API key ra file cục bộ và cập nhật biến môi trường phiên hiện tại."""
    return _save_key_to_file("GEMINI_API_KEY", "livesub.key", api_key)


def get_google_translate_api_key() -> str:
    """Tìm Google Cloud Translation API key: GOOGLE_TRANSLATE_API_KEY -> google_translate.key."""
    return _load_key_from_sources("GOOGLE_TRANSLATE_API_KEY", "google_translate.key")


def save_google_translate_api_key(api_key: str) -> str:
    """Lưu Google Cloud Translation API key ra file cục bộ và biến môi trường phiên hiện tại."""
    return _save_key_to_file("GOOGLE_TRANSLATE_API_KEY", "google_translate.key", api_key)


def load_client_config() -> dict[str, Any]:
    """Đọc cấu hình client từ file người dùng và file mặc định cạnh app."""
    cfg = dict(DEFAULT_CONFIG)
    for path in (LOCAL_CONFIG_FILE, CONFIG_FILE):
        if os.path.exists(path):
            try:
                with open(path, "r", encoding="utf-8") as fh:
                    data = json.load(fh)
                if isinstance(data, dict):
                    cfg.update({k: v for k, v in data.items() if k in DEFAULT_CONFIG})
            except Exception:
                pass
    return cfg


def save_client_config(cfg: dict[str, Any]) -> None:
    """Lưu cấu hình client ra file người dùng (và đồng bộ file cạnh app nếu ghi được)."""
    clean_cfg = {k: cfg.get(k, v) for k, v in DEFAULT_CONFIG.items()}
    for path in (CONFIG_FILE, LOCAL_CONFIG_FILE):
        try:
            with open(path, "w", encoding="utf-8") as fh:
                json.dump(clean_cfg, fh, ensure_ascii=False, indent=2)
        except Exception:
            pass
