"""Quản lý thu âm micro và đo mức tín hiệu RMS cho VU Meter bằng sounddevice & numpy."""

from __future__ import annotations

import re
from typing import Any

from PyQt5 import QtCore
import numpy as np
import sounddevice as sd

_HOSTAPI_PRIORITY = ("wasapi", "directsound", "mme", "asio", "wdm-ks")
_IGNORED_DEVICE_NAMES = (
    "sound mapper",
    "primary sound capture",
    "stereo input",
    "speaker",
    "loopback",
)
_WEBCAM_RE = re.compile(r"^webcam\s*\d+\s*\((.*)\)$", re.IGNORECASE)

SAMPLE_RATE = 16000
CHANNELS = 1
BLOCK_SIZE = 1024


def _hostapi_rank(api_name: str) -> int:
    lowered = api_name.lower()
    for idx, token in enumerate(_HOSTAPI_PRIORITY):
        if token in lowered:
            return idx
    return len(_HOSTAPI_PRIORITY)


def _device_family(name: str) -> str:
    match = _WEBCAM_RE.match(name.strip())
    if match:
        return f"webcam:{match.group(1).strip().lower()}"
    cleaned = re.sub(r"[\s_-]*\d+\s*$", "", name.strip().lower())
    return " ".join(cleaned.split())


def get_input_devices() -> list[dict[str, Any]]:
    """Liệt kê danh sách micro hợp lệ (16kHz mono int16), lọc trùng và ưu tiên host API ổn định."""
    devices: list[dict[str, Any]] = [
        {
            "index": -1,
            "name": "Microphone Array (Mặc định hệ thống)",
            "channels": 1,
            "hostapi": "Default",
        }
    ]

    try:
        raw_devices = sd.query_devices()
        hostapis = sd.query_hostapis()
    except Exception as exc:
        print(f"Lỗi truy vấn danh sách micro: {exc}")
        return devices

    candidates: list[dict[str, Any]] = []
    for idx, dev in enumerate(raw_devices):
        if int(dev.get("max_input_channels", 0)) <= 0:
            continue
        name = str(dev.get("name", "")).strip()
        if not name:
            continue
        lower_name = name.lower()
        if any(ignored in lower_name for ignored in _IGNORED_DEVICE_NAMES):
            continue

        api_idx = int(dev.get("hostapi", -1))
        api_name = ""
        if 0 <= api_idx < len(hostapis):
            api_name = str(hostapis[api_idx].get("name", ""))

        try:
            sd.check_input_settings(
                device=idx,
                samplerate=SAMPLE_RATE,
                channels=CHANNELS,
                dtype="int16",
            )
        except Exception:
            continue

        candidates.append(
            {
                "index": idx,
                "name": name,
                "channels": int(dev.get("max_input_channels", 1)),
                "hostapi": api_name,
                "family": _device_family(name),
                "rank": _hostapi_rank(api_name),
            }
        )

    candidates.sort(key=lambda item: (item["rank"], item["index"]))

    seen_families: set[str] = set()
    for item in candidates:
        fam = item["family"]
        if fam in seen_families:
            continue
        seen_families.add(fam)
        display_name = item["name"]
        if len(display_name) > 52:
            display_name = f"{display_name[:49]}..."
        devices.append(
            {
                "index": item["index"],
                "name": f"{display_name} [{item['hostapi']}]" if item["hostapi"] else display_name,
                "channels": item["channels"],
                "hostapi": item["hostapi"],
            }
        )

    return devices


class AudioCaptureWorker(QtCore.QObject):
    """Worker thu âm micro liên tục, tính mức RMS cho VU Meter và đẩy PCM16 tới AI worker."""

    audio_level_signal = QtCore.pyqtSignal(int)
    device_status_signal = QtCore.pyqtSignal(bool, str)

    def __init__(self, backend_worker: Any) -> None:
        super().__init__()
        self.ws_worker = backend_worker
        self.device_index: int = -1
        self.is_running: bool = False
        self.is_muted: bool = False
        self.stream: sd.InputStream | None = None

    def set_backend_worker(self, backend_worker: Any) -> None:
        self.ws_worker = backend_worker

    def start_stream(self, device_index: int = -1) -> None:
        self.stop_stream()
        self.device_index = device_index
        dev_arg: int | None = None if device_index < 0 else device_index

        if dev_arg is None:
            try:
                default_in = sd.default.device[0]
                if default_in is None or int(default_in) < 0:
                    real_devs = [d for d in get_input_devices() if int(d.get("index", -1)) >= 0]
                    if real_devs:
                        dev_arg = int(real_devs[0]["index"])
                    else:
                        self.device_status_signal.emit(False, "Không tìm thấy micro khả dụng trên hệ thống")
                        return
            except Exception:
                pass

        try:
            self.stream = sd.InputStream(
                device=dev_arg,
                samplerate=SAMPLE_RATE,
                channels=CHANNELS,
                dtype="int16",
                blocksize=BLOCK_SIZE,
                callback=self.audio_callback,
            )
            self.stream.start()
            self.device_status_signal.emit(True, "Micro hoạt động bình thường")
        except Exception as exc:
            self.stream = None
            msg = f"Không thể mở micro: {exc}"
            print(msg)
            self.device_status_signal.emit(False, msg)

    def stop_stream(self) -> None:
        if self.stream is not None:
            try:
                self.stream.stop()
                self.stream.close()
            except Exception:
                pass
            finally:
                self.stream = None

    def audio_callback(self, indata: np.ndarray, frames: int, time_info: Any, status: Any) -> None:
        try:
            samples = indata.astype(np.float32) / 32768.0
            rms = float(np.sqrt(np.mean(samples ** 2))) if samples.size else 0.0
            if rms > 1e-7:
                db = 20.0 * float(np.log10(rms))
                level = int(max(0, min(100, (db + 55.0) * 2.2)))
            else:
                level = 0
            self.audio_level_signal.emit(level)
        except Exception:
            pass

        if self.is_running and not self.is_muted and self.ws_worker is not None:
            try:
                self.ws_worker.send_binary(indata.copy().tobytes())
            except Exception:
                pass
