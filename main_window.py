"""Cửa sổ điều khiển chính LiveSub Studio (PyQt5)."""

from __future__ import annotations

from datetime import datetime
import os
from typing import Any

from PyQt5 import QtCore, QtGui, QtWidgets

from audio_worker import AudioCaptureWorker, get_input_devices
from config import (
    APP_NAME,
    DEFAULT_GEMINI_MODEL,
    get_api_key,
    get_google_translate_api_key,
    get_resource_path,
    load_client_config,
    save_api_key,
    save_client_config,
    save_google_translate_api_key,
)
from gemini_worker import GeminiWorker
from global_hotkey import GlobalHotkey, VK_F9
from google_translate_worker import GoogleTranslateWorker
from overlay_window import FramelessOverlay
from pccc_dialog import PcccDictionaryDialog
from pccc_glossary import PcccGlossary
from translator_service import GoogleTranslateClient, parse_google_api_error
from ws_worker import WSWorker

APP_QSS = """
QMainWindow, QWidget#root {
    background-color: #f1f3f5;
    font-family: 'Segoe UI', Arial, sans-serif;
    color: #1e293b;
    font-size: 13px;
}
QLabel {
    color: #1e293b;
    font-size: 13px;
}
QLabel#sectionTitle {
    font-weight: 700;
    font-size: 13px;
    color: #0f172a;
    padding-top: 4px;
    padding-bottom: 2px;
}
QLabel#fieldLabel {
    font-size: 13px;
    color: #334155;
    font-weight: 500;
}
QLabel#hintStatus {
    font-size: 12px;
    color: #64748b;
    font-style: italic;
}
QLineEdit {
    background-color: #ffffff;
    border: 1px solid #cbd5e1;
    border-radius: 4px;
    padding: 6px 10px;
    color: #0f172a;
    font-size: 13px;
    min-height: 20px;
}
QLineEdit:focus {
    border-color: #0078d7;
}
QComboBox {
    background-color: #ffffff;
    border: 1px solid #cbd5e1;
    border-radius: 4px;
    padding: 5px 10px;
    color: #0f172a;
    font-size: 13px;
    min-height: 24px;
}
QComboBox:hover {
    border-color: #94a3b8;
}
QComboBox:focus {
    border-color: #0078d7;
}
QComboBox::drop-down {
    border: none;
    width: 22px;
}
QComboBox QAbstractItemView {
    background-color: #ffffff;
    color: #0f172a;
    selection-background-color: #0078d7;
    selection-color: #ffffff;
    border: 1px solid #cbd5e1;
    padding: 4px;
}
QPushButton#btnConnect {
    background-color: #0078d7;
    color: #ffffff;
    font-weight: 600;
    font-size: 13px;
    border-radius: 4px;
    border: none;
    padding: 6px 14px;
    min-height: 22px;
}
QPushButton#btnConnect:hover {
    background-color: #0063b1;
}
QPushButton#btnConnect:pressed {
    background-color: #004e8c;
}
QCheckBox {
    font-size: 13px;
    color: #1e293b;
    spacing: 8px;
}
QCheckBox::indicator {
    width: 16px;
    height: 16px;
    border: 1px solid #94a3b8;
    border-radius: 3px;
    background: #ffffff;
}
QCheckBox::indicator:hover {
    border-color: #0078d7;
}
QCheckBox::indicator:checked {
    background-color: #0078d7;
    border-color: #0078d7;
}
QSlider::groove:horizontal {
    height: 5px;
    background: #cbd5e1;
    border-radius: 2px;
}
QSlider::sub-page:horizontal {
    background: #0078d7;
    border-radius: 2px;
}
QSlider::handle:horizontal {
    background: #ffffff;
    border: 2px solid #0078d7;
    width: 16px;
    height: 16px;
    margin: -6px 0;
    border-radius: 8px;
}
QSlider::handle:horizontal:hover {
    background: #e0f2fe;
}
QProgressBar#vuMeter {
    background-color: #1e293b;
    border: 1px solid #334155;
    border-radius: 10px;
    height: 20px;
    text-align: center;
}
QProgressBar#vuMeter::chunk {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
                                stop:0 #10b981, stop:0.7 #22c55e, stop:0.9 #eab308, stop:1 #ef4444);
    border-radius: 9px;
}
QPushButton#btnStart {
    background-color: #2e7d32;
    color: #ffffff;
    font-weight: 700;
    font-size: 15px;
    border-radius: 6px;
    border: none;
    height: 42px;
}
QPushButton#btnStart:hover {
    background-color: #1b5e20;
}
QPushButton#btnStart:pressed {
    background-color: #14532d;
}
QPushButton#btnStop {
    background-color: #c2410c;
    color: #ffffff;
    font-weight: 700;
    font-size: 15px;
    border-radius: 6px;
    border: none;
    height: 42px;
}
QPushButton#btnStop:hover {
    background-color: #9a3412;
}
QPushButton#btnClear {
    background-color: #374151;
    color: #ffffff;
    font-weight: 600;
    font-size: 14px;
    border-radius: 6px;
    border: none;
    height: 42px;
}
QPushButton#btnClear:hover {
    background-color: #4b5563;
}
QPushButton#btnClear:pressed {
    background-color: #1f2937;
}
QPushButton#btnAdvanced {
    background: #e2e8f0;
    color: #334155;
    border: 1px solid #cbd5e1;
    border-radius: 4px;
    padding: 6px 10px;
    font-size: 12px;
    font-weight: 600;
    text-align: left;
}
QPushButton#btnAdvanced:hover {
    background: #cbd5e1;
}
QFrame#advancedFrame {
    background: #e2e8f0;
    border: 1px solid #cbd5e1;
    border-radius: 6px;
}
QPushButton#btnTool {
    background: #ffffff;
    color: #1e293b;
    border: 1px solid #cbd5e1;
    border-radius: 4px;
    padding: 5px 10px;
    font-size: 12px;
    font-weight: 600;
}
QPushButton#btnTool:hover {
    background: #f8fafc;
    border-color: #94a3b8;
}
QListWidget#historyList {
    background-color: #111827;
    border: 1px solid #334155;
    border-radius: 8px;
    color: #f8fafc;
    font-size: 13px;
    padding: 8px;
}
QListWidget#historyList::item {
    padding: 8px 10px;
    border-bottom: 1px solid #1f2937;
}
"""

LANGUAGES: tuple[tuple[str, str], ...] = (
    ("vi", "Tiếng Việt"),
    ("en", "English (Tiếng Anh)"),
    ("ja", "日本語 (Tiếng Nhật)"),
    ("ko", "한국어 (Tiếng Hàn)"),
    ("zh", "中文 (Tiếng Trung)"),
    ("fr", "Français (Tiếng Pháp)"),
    ("de", "Deutsch (Tiếng Đức)"),
)


class NoWheelComboBox(QtWidgets.QComboBox):
    """QComboBox chặn sự kiện lăn chuột khi chưa mở popup để tránh nhảy lựa chọn khi cuộn trang."""

    def wheelEvent(self, event: QtGui.QWheelEvent) -> None:
        if self.view().isVisible():
            super().wheelEvent(event)
        else:
            event.ignore()


class LiveCaptionStudio(QtWidgets.QMainWindow):
    """Cửa sổ điều khiển trung tâm cho thu âm, AI dịch thuật, phụ đề nổi và khay hệ thống."""

    def __init__(self) -> None:
        super().__init__()
        self.cfg = load_client_config()
        self.backend_mode = str(self.cfg.get("backend", "google_translate"))
        self.stt_engine = str(self.cfg.get("stt_engine", "google_speech"))
        self.use_pccc_glossary = bool(self.cfg.get("use_pccc_glossary", True))
        self.ws_url = str(self.cfg.get("ws_url", "ws://127.0.0.1:8000/ws"))
        self.gemini_model = str(self.cfg.get("gemini_model", DEFAULT_GEMINI_MODEL))
        self.glossary = PcccGlossary()
        self.selected_device_index = int(self.cfg.get("device_index", -1))
        self.source_lang = str(self.cfg.get("source_lang", "auto"))
        self.target_lang = str(self.cfg.get("target_lang", "en"))
        self.display_mode = str(self.cfg.get("display_mode", "both"))
        self.caption_style = str(self.cfg.get("caption_style", "scroll"))
        self.font_size = int(self.cfg.get("font_size", 24))
        self.bg_opacity = float(self.cfg.get("bg_opacity", 0.75))
        self.is_click_through = bool(self.cfg.get("click_through", False))
        self.show_border = bool(self.cfg.get("show_border", True))
        self.screen_index = int(self.cfg.get("screen_index", 0))
        self.color_trans = str(self.cfg.get("color_trans", "#FFE600"))
        self.color_source = str(self.cfg.get("color_source", "#FFFFFF"))
        self.lines = int(self.cfg.get("lines", 2))
        self.margin_bottom = int(self.cfg.get("margin_bottom", 120))
        self.width_ratio = float(self.cfg.get("width_ratio", 0.75))

        self.is_running_session = False
        self.history_items: list[dict[str, str]] = []
        self.current_meter_val = 0
        self.target_meter_val = 0

        self.meter_timer = QtCore.QTimer(self)
        self.meter_timer.setInterval(30)
        self.meter_timer.timeout.connect(self._on_meter_tick)
        self.meter_timer.start()

        self.overlay: FramelessOverlay | None = None
        self.worker: GeminiWorker | WSWorker | GoogleTranslateWorker | None = None
        self.audio_worker: AudioCaptureWorker | None = None
        self.tray_icon: QtWidgets.QSystemTrayIcon | None = None
        self.hotkey_f9: GlobalHotkey | None = None
        self.shortcut_f9: QtWidgets.QShortcut | None = None

        self.init_overlay()
        self.init_ui()
        self.init_tray_icon()
        self.init_worker()

    def init_overlay(self) -> None:
        self.overlay = FramelessOverlay()
        self.overlay.apply_style(
            {
                "fontSize": self.font_size,
                "bgOpacity": self.bg_opacity,
                "mode": self.display_mode,
                "colorTrans": self.color_trans,
                "colorSource": self.color_source,
                "lines": self.lines,
                "captionStyle": self.caption_style,
                "showBorder": self.show_border,
            }
        )
        self.overlay.set_width_ratio(self.width_ratio)
        self.overlay.set_margin_bottom(self.margin_bottom)
        self.overlay.set_screen_index(self.screen_index)
        self.overlay.style_changed_signal.connect(self.on_overlay_style_changed)
        self.overlay.closed_signal.connect(self.on_overlay_closed)
        self.overlay.set_click_through(self.is_click_through)
        self.overlay.show()

    def init_ui(self) -> None:
        self.setWindowTitle(f"{APP_NAME} (Live Presentation Subtitle)")
        self.resize(660, 880)
        self.setMinimumSize(520, 720)
        self.setStyleSheet(APP_QSS)

        icon_path = get_resource_path("app_icon.ico")
        if icon_path and os.path.exists(icon_path):
            self.setWindowIcon(QtGui.QIcon(icon_path))

        central = QtWidgets.QWidget(self)
        central.setObjectName("root")
        self.setCentralWidget(central)

        outer_layout = QtWidgets.QVBoxLayout(central)
        outer_layout.setContentsMargins(0, 0, 0, 0)
        outer_layout.setSpacing(0)

        scroll = QtWidgets.QScrollArea(central)
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QtWidgets.QFrame.NoFrame)
        scroll.setHorizontalScrollBarPolicy(QtCore.Qt.ScrollBarAlwaysOff)
        scroll.setStyleSheet("QScrollArea { background-color: #f1f3f5; border: none; }")

        content = QtWidgets.QWidget()
        content.setObjectName("root")
        layout = QtWidgets.QVBoxLayout(content)
        layout.setContentsMargins(20, 14, 20, 16)
        layout.setSpacing(10)

        # Floating error banner (positioned over top of central widget)
        self.error_banner = QtWidgets.QFrame(central)
        self.error_banner.setObjectName("floatingErrorBanner")
        self.error_banner.setStyleSheet(
            """
            QFrame#floatingErrorBanner {
                background-color: #fef2f2;
                border: 1.5px solid #ef4444;
                border-radius: 8px;
            }
            QLabel#errTitle {
                color: #991b1b;
                font-size: 13px;
                font-weight: 700;
            }
            QLabel#errDesc {
                color: #7f1d1d;
                font-size: 11px;
                line-height: 1.4;
            }
            QPushButton#btnCloseErr {
                background: transparent;
                color: #991b1b;
                font-size: 14px;
                font-weight: 700;
                border: none;
                padding: 2px 6px;
            }
            QPushButton#btnCloseErr:hover {
                color: #450a0a;
                background-color: #fee2e2;
                border-radius: 4px;
            }
            """
        )
        shadow = QtWidgets.QGraphicsDropShadowEffect(self.error_banner)
        shadow.setBlurRadius(16)
        shadow.setColor(QtGui.QColor(0, 0, 0, 80))
        shadow.setOffset(0, 4)
        self.error_banner.setGraphicsEffect(shadow)

        err_row = QtWidgets.QHBoxLayout(self.error_banner)
        err_row.setContentsMargins(12, 10, 10, 10)
        err_row.setSpacing(10)

        lbl_warn = QtWidgets.QLabel("⚠")
        lbl_warn.setStyleSheet("font-size: 20px; color: #b91c1c;")
        lbl_warn.setAlignment(QtCore.Qt.AlignTop | QtCore.Qt.AlignHCenter)
        err_row.addWidget(lbl_warn)

        err_col = QtWidgets.QVBoxLayout()
        err_col.setSpacing(2)
        self.lbl_error_title = QtWidgets.QLabel("")
        self.lbl_error_title.setObjectName("errTitle")
        self.lbl_error_title.setWordWrap(True)
        self.lbl_error_desc = QtWidgets.QLabel("")
        self.lbl_error_desc.setObjectName("errDesc")
        self.lbl_error_desc.setWordWrap(True)
        err_col.addWidget(self.lbl_error_title)
        err_col.addWidget(self.lbl_error_desc)
        err_row.addLayout(err_col, 1)

        btn_close_err = QtWidgets.QPushButton("✕")
        btn_close_err.setObjectName("btnCloseErr")
        btn_close_err.setCursor(QtCore.Qt.PointingHandCursor)
        btn_close_err.clicked.connect(lambda: self.error_banner.hide())
        err_row.addWidget(btn_close_err, 0, QtCore.Qt.AlignTop)
        self.error_banner.hide()

        # 1. Thiết bị & Màn hình
        sec1 = QtWidgets.QLabel("1. Thiết Bị & Màn Hình Chiếu")
        sec1.setObjectName("sectionTitle")
        layout.addWidget(sec1)

        grid1 = QtWidgets.QGridLayout()
        grid1.setHorizontalSpacing(10)
        grid1.setVerticalSpacing(8)
        grid1.setColumnStretch(1, 1)

        lbl_mic = QtWidgets.QLabel("Microphone:")
        lbl_mic.setObjectName("fieldLabel")
        self.combo_device = NoWheelComboBox()
        self.populate_local_devices()
        self.combo_device.currentIndexChanged.connect(self.on_device_changed)
        grid1.addWidget(lbl_mic, 0, 0)
        grid1.addWidget(self.combo_device, 0, 1)

        lbl_scr = QtWidgets.QLabel("Màn hình chiếu phụ đề:")
        lbl_scr.setObjectName("fieldLabel")
        self.combo_screen = NoWheelComboBox()
        self.populate_screens()
        self.combo_screen.currentIndexChanged.connect(self.on_screen_changed)
        grid1.addWidget(lbl_scr, 1, 0)
        grid1.addWidget(self.combo_screen, 1, 1)
        layout.addLayout(grid1)

        # 2. Kết nối AI
        sec2 = QtWidgets.QLabel("2. Kết Nối AI")
        sec2.setObjectName("sectionTitle")
        layout.addWidget(sec2)

        grid2 = QtWidgets.QGridLayout()
        grid2.setHorizontalSpacing(10)
        grid2.setVerticalSpacing(8)
        grid2.setColumnStretch(1, 1)

        lbl_backend = QtWidgets.QLabel("Chế độ AI:")
        lbl_backend.setObjectName("fieldLabel")
        self.combo_backend = NoWheelComboBox()
        self.combo_backend.addItem("Google Translation API + Từ điển PCCC", "google_translate")
        self.combo_backend.addItem("Gemini Live API (Giọng nói trực tiếp)", "gemini")
        self.combo_backend.addItem("WebSocket Server riêng (ws:// / wss://)", "websocket")
        b_idx = self.combo_backend.findData(self.backend_mode)
        if b_idx >= 0:
            self.combo_backend.setCurrentIndex(b_idx)
        self.combo_backend.currentIndexChanged.connect(self.on_backend_changed)
        grid2.addWidget(lbl_backend, 0, 0)
        grid2.addWidget(self.combo_backend, 0, 1)

        self.lbl_cred_field = QtWidgets.QLabel("Google API Key:")
        self.lbl_cred_field.setObjectName("fieldLabel")
        cred_row = QtWidgets.QHBoxLayout()
        cred_row.setSpacing(6)
        self.edit_cred = QtWidgets.QLineEdit()
        self.btn_connect = QtWidgets.QPushButton("Kết Nối")
        self.btn_connect.setObjectName("btnConnect")
        self.btn_connect.setCursor(QtCore.Qt.PointingHandCursor)
        self.btn_connect.clicked.connect(self.on_connect_clicked)
        cred_row.addWidget(self.edit_cred, 1)
        cred_row.addWidget(self.btn_connect)
        grid2.addWidget(self.lbl_cred_field, 1, 0)
        grid2.addLayout(cred_row, 1, 1)

        self.lbl_model_field = QtWidgets.QLabel("Model Gemini:")
        self.lbl_model_field.setObjectName("fieldLabel")
        self.edit_model = QtWidgets.QLineEdit(self.gemini_model)
        self.edit_model.setPlaceholderText(DEFAULT_GEMINI_MODEL)
        grid2.addWidget(self.lbl_model_field, 2, 0)
        grid2.addWidget(self.edit_model, 2, 1)

        self.lbl_stt_field = QtWidgets.QLabel("Nhận dạng giọng nói:")
        self.lbl_stt_field.setObjectName("fieldLabel")
        self.combo_stt = NoWheelComboBox()
        self.combo_stt.addItem("Google Cloud Speech-to-Text (dùng Google Key)", "google_speech")
        self.combo_stt.addItem("Gemini Flash STT (dùng Gemini Key) + Google Translate", "gemini_stt")
        self.combo_stt.addItem("Chỉ dịch văn bản / Kiểm thử từ điển (không cần mic)", "manual_only")
        self._select_combo_data(self.combo_stt, self.stt_engine)
        self.combo_stt.currentIndexChanged.connect(self.on_stt_changed)
        grid2.addWidget(self.lbl_stt_field, 3, 0)
        grid2.addWidget(self.combo_stt, 3, 1)
        layout.addLayout(grid2)

        self.lbl_server_status = QtWidgets.QLabel("🟡 Đang kết nối...")
        self.lbl_server_status.setStyleSheet("font-size: 12px; color: #475569; padding-left: 2px;")
        layout.addWidget(self.lbl_server_status)
        self._sync_backend_inputs()

        # 3. Chế độ dịch thuật & Từ điển PCCC
        sec3 = QtWidgets.QLabel("3. Chế Độ Dịch Thuật & Từ Điển PCCC")
        sec3.setObjectName("sectionTitle")
        layout.addWidget(sec3)

        grid3 = QtWidgets.QGridLayout()
        grid3.setHorizontalSpacing(10)
        grid3.setVerticalSpacing(8)
        grid3.setColumnStretch(1, 1)

        lbl_src = QtWidgets.QLabel("Ngôn ngữ gốc:")
        lbl_src.setObjectName("fieldLabel")
        self.combo_src_lang = NoWheelComboBox()
        self.combo_src_lang.addItem("Tự động nhận diện (khuyên dùng)", "auto")
        for code, label in LANGUAGES:
            self.combo_src_lang.addItem(label, code)
        s_idx = self.combo_src_lang.findData(self.source_lang)
        if s_idx >= 0:
            self.combo_src_lang.setCurrentIndex(s_idx)
        self.combo_src_lang.currentIndexChanged.connect(self.on_source_lang_changed)
        grid3.addWidget(lbl_src, 0, 0)
        grid3.addWidget(self.combo_src_lang, 0, 1)

        lbl_tgt = QtWidgets.QLabel("Ngôn ngữ dịch:")
        lbl_tgt.setObjectName("fieldLabel")
        self.combo_tgt_lang = NoWheelComboBox()
        for code, label in LANGUAGES:
            self.combo_tgt_lang.addItem(label, code)
        t_idx = self.combo_tgt_lang.findData(self.target_lang)
        if t_idx >= 0:
            self.combo_tgt_lang.setCurrentIndex(t_idx)
        self.combo_tgt_lang.currentIndexChanged.connect(self.on_target_lang_changed)
        grid3.addWidget(lbl_tgt, 1, 0)
        grid3.addWidget(self.combo_tgt_lang, 1, 1)
        layout.addLayout(grid3)

        pccc_row = QtWidgets.QHBoxLayout()
        self.chk_use_pccc = QtWidgets.QCheckBox(
            f"Áp dụng Từ điển PCCC Việt ↔ Anh ↔ Trung ({len(self.glossary.terms)} thuật ngữ)"
        )
        self.chk_use_pccc.setChecked(self.use_pccc_glossary)
        self.chk_use_pccc.toggled.connect(self.on_use_pccc_toggled)
        self.btn_open_pccc = QtWidgets.QPushButton("📚 Từ điển & Dịch thử PCCC")
        self.btn_open_pccc.setObjectName("btnTool")
        self.btn_open_pccc.setCursor(QtCore.Qt.PointingHandCursor)
        self.btn_open_pccc.clicked.connect(self.open_pccc_dialog)
        pccc_row.addWidget(self.chk_use_pccc, 1)
        pccc_row.addWidget(self.btn_open_pccc)
        layout.addLayout(pccc_row)

        # 4. Cài đặt phụ đề đè PowerPoint
        sec4 = QtWidgets.QLabel("4. Cài Đặt Phụ Đề Đè PowerPoint")
        sec4.setObjectName("sectionTitle")
        layout.addWidget(sec4)

        font_row = QtWidgets.QHBoxLayout()
        font_row.setSpacing(10)
        lbl_fs = QtWidgets.QLabel("Cỡ chữ phụ đề:")
        lbl_fs.setObjectName("fieldLabel")
        self.slider_font_size = QtWidgets.QSlider(QtCore.Qt.Horizontal)
        self.slider_font_size.setRange(12, 52)
        self.slider_font_size.setValue(self.font_size)
        self.slider_font_size.valueChanged.connect(self.on_font_size_slider_changed)
        self.lbl_font_size_val = QtWidgets.QLabel(f"{self.font_size} px")
        self.lbl_font_size_val.setFixedWidth(48)
        self.lbl_font_size_val.setAlignment(QtCore.Qt.AlignRight | QtCore.Qt.AlignVCenter)
        self.lbl_font_size_val.setStyleSheet("font-weight: 700; color: #0284c7;")
        font_row.addWidget(lbl_fs)
        font_row.addWidget(self.slider_font_size, 1)
        font_row.addWidget(self.lbl_font_size_val)
        layout.addLayout(font_row)

        self.btn_toggle_advanced = QtWidgets.QPushButton(
            "⚙ Tùy chỉnh nâng cao (Độ mờ, màu chữ, viền, vị trí...)"
        )
        self.btn_toggle_advanced.setObjectName("btnAdvanced")
        self.btn_toggle_advanced.setCursor(QtCore.Qt.PointingHandCursor)
        self.btn_toggle_advanced.clicked.connect(self.toggle_advanced_settings)
        layout.addWidget(self.btn_toggle_advanced)

        self.frame_advanced = QtWidgets.QFrame()
        self.frame_advanced.setObjectName("advancedFrame")
        self.frame_advanced.setVisible(False)
        adv_grid = QtWidgets.QGridLayout(self.frame_advanced)
        adv_grid.setContentsMargins(12, 10, 12, 10)
        adv_grid.setHorizontalSpacing(10)
        adv_grid.setVerticalSpacing(8)
        adv_grid.setColumnStretch(1, 1)

        adv_grid.addWidget(QtWidgets.QLabel("Độ mờ nền:"), 0, 0)
        op_row = QtWidgets.QHBoxLayout()
        self.slider_bg_opacity = QtWidgets.QSlider(QtCore.Qt.Horizontal)
        self.slider_bg_opacity.setRange(0, 100)
        self.slider_bg_opacity.setValue(int(round(self.bg_opacity * 100)))
        self.slider_bg_opacity.valueChanged.connect(self.on_bg_opacity_slider_changed)
        self.lbl_bg_opacity_val = QtWidgets.QLabel(f"{int(round(self.bg_opacity * 100))}%")
        self.lbl_bg_opacity_val.setFixedWidth(45)
        self.lbl_bg_opacity_val.setAlignment(QtCore.Qt.AlignRight | QtCore.Qt.AlignVCenter)
        op_row.addWidget(self.slider_bg_opacity, 1)
        op_row.addWidget(self.lbl_bg_opacity_val)
        adv_grid.addLayout(op_row, 0, 1)

        adv_grid.addWidget(QtWidgets.QLabel("Hiển thị:"), 1, 0)
        self.combo_disp_mode = NoWheelComboBox()
        self.combo_disp_mode.addItem("Song ngữ (Bản gốc + Bản dịch)", "both")
        self.combo_disp_mode.addItem("Chỉ hiển thị Bản dịch", "trans")
        self.combo_disp_mode.addItem("Chỉ hiển thị Bản gốc", "source")
        self._select_combo_data(self.combo_disp_mode, self.display_mode)
        self.combo_disp_mode.currentIndexChanged.connect(self.on_display_mode_changed)
        adv_grid.addWidget(self.combo_disp_mode, 1, 1)

        adv_grid.addWidget(QtWidgets.QLabel("Kiểu chạy:"), 2, 0)
        self.combo_caption_style = NoWheelComboBox()
        self.combo_caption_style.addItem("Cuộn dòng liên tục (kiểu YouTube)", "scroll")
        self.combo_caption_style.addItem("Từng câu (hiện theo trang)", "page")
        self._select_combo_data(self.combo_caption_style, self.caption_style)
        self.combo_caption_style.currentIndexChanged.connect(self.on_caption_style_changed)
        adv_grid.addWidget(self.combo_caption_style, 2, 1)

        color_row = QtWidgets.QHBoxLayout()
        self.btn_pick_trans = QtWidgets.QPushButton(f"🎨 Màu dịch: {self.color_trans}")
        self.btn_pick_trans.setObjectName("btnTool")
        self.btn_pick_trans.setCursor(QtCore.Qt.PointingHandCursor)
        self.btn_pick_trans.clicked.connect(self.pick_trans_color)
        self.btn_pick_source = QtWidgets.QPushButton(f"🎨 Màu gốc: {self.color_source}")
        self.btn_pick_source.setObjectName("btnTool")
        self.btn_pick_source.setCursor(QtCore.Qt.PointingHandCursor)
        self.btn_pick_source.clicked.connect(self.pick_source_color)
        color_row.addWidget(self.btn_pick_trans)
        color_row.addWidget(self.btn_pick_source)
        adv_grid.addWidget(QtWidgets.QLabel("Màu chữ:"), 3, 0)
        adv_grid.addLayout(color_row, 3, 1)

        adv_grid.addWidget(QtWidgets.QLabel("Số dòng:"), 4, 0)
        lines_row = QtWidgets.QHBoxLayout()
        self.combo_lines = NoWheelComboBox()
        for n in (1, 2, 3, 4):
            self.combo_lines.addItem(f"{n} dòng", n)
        self._select_combo_data(self.combo_lines, self.lines)
        self.combo_lines.currentIndexChanged.connect(self.on_lines_changed)
        self.btn_recenter = QtWidgets.QPushButton("Căn giữa màn hình")
        self.btn_recenter.setObjectName("btnTool")
        self.btn_recenter.setCursor(QtCore.Qt.PointingHandCursor)
        self.btn_recenter.clicked.connect(self.on_recenter_clicked)
        lines_row.addWidget(self.combo_lines, 1)
        lines_row.addWidget(self.btn_recenter)
        adv_grid.addLayout(lines_row, 4, 1)
        layout.addWidget(self.frame_advanced)

        self.chk_click_through = QtWidgets.QCheckBox(
            "Xuyên chuột (Bấm xuyên qua để đổi slide PowerPoint)"
        )
        self.chk_click_through.setChecked(self.is_click_through)
        self.chk_click_through.toggled.connect(self.on_click_through_toggled)
        layout.addWidget(self.chk_click_through)

        self.chk_show_border = QtWidgets.QCheckBox("Hiển thị đường viền quanh khung phụ đề")
        self.chk_show_border.setChecked(self.show_border)
        self.chk_show_border.toggled.connect(self.on_show_border_toggled)
        layout.addWidget(self.chk_show_border)

        self.chk_overlay_visible = QtWidgets.QCheckBox(
            "Hiển thị khung phụ đề nổi trên màn hình (F9)"
        )
        self.chk_overlay_visible.setChecked(True)
        self.chk_overlay_visible.toggled.connect(self.toggle_overlay)
        layout.addWidget(self.chk_overlay_visible)

        # 5. Trạng thái âm thanh mic & điều khiển phiên
        sec5 = QtWidgets.QLabel("5. Trạng Thái Âm Thanh Mic")
        sec5.setObjectName("sectionTitle")
        layout.addWidget(sec5)

        self.vu_meter = QtWidgets.QProgressBar()
        self.vu_meter.setObjectName("vuMeter")
        self.vu_meter.setRange(0, 100)
        self.vu_meter.setValue(0)
        self.vu_meter.setFixedHeight(22)
        self.vu_meter.setTextVisible(False)
        layout.addWidget(self.vu_meter)

        self.lbl_mic_status = QtWidgets.QLabel("Đang chờ kích hoạt...")
        self.lbl_mic_status.setObjectName("hintStatus")
        layout.addWidget(self.lbl_mic_status)

        btn_row = QtWidgets.QHBoxLayout()
        btn_row.setSpacing(10)
        self.btn_toggle_start = QtWidgets.QPushButton("Bắt Đầu Nhận Diện")
        self.btn_toggle_start.setObjectName("btnStart")
        self.btn_toggle_start.setCursor(QtCore.Qt.PointingHandCursor)
        self.btn_toggle_start.clicked.connect(self.toggle_session)

        self.btn_clear_subtitle = QtWidgets.QPushButton("Xóa Phụ Đề")
        self.btn_clear_subtitle.setObjectName("btnClear")
        self.btn_clear_subtitle.setCursor(QtCore.Qt.PointingHandCursor)
        self.btn_clear_subtitle.clicked.connect(self.clear_subtitles)
        btn_row.addWidget(self.btn_toggle_start, 2)
        btn_row.addWidget(self.btn_clear_subtitle, 1)
        layout.addLayout(btn_row)

        quick_row = QtWidgets.QHBoxLayout()
        quick_row.setSpacing(6)
        self.edit_quick_translate = QtWidgets.QLineEdit()
        self.edit_quick_translate.setPlaceholderText(
            "Dịch nhanh câu PCCC (Google Translation API + Từ điển PCCC) lên phụ đề..."
        )
        self.edit_quick_translate.returnPressed.connect(self.on_quick_translate_clicked)
        self.btn_quick_translate = QtWidgets.QPushButton("Dịch lên Phụ Đề")
        self.btn_quick_translate.setObjectName("btnConnect")
        self.btn_quick_translate.setCursor(QtCore.Qt.PointingHandCursor)
        self.btn_quick_translate.clicked.connect(self.on_quick_translate_clicked)
        quick_row.addWidget(self.edit_quick_translate, 1)
        quick_row.addWidget(self.btn_quick_translate)
        layout.addLayout(quick_row)

        lbl_hist = QtWidgets.QLabel("Lịch sử phụ đề vừa nói:")
        lbl_hist.setStyleSheet("font-weight: 600; color: #1e293b; margin-top: 2px;")
        layout.addWidget(lbl_hist)

        self.list_history = QtWidgets.QListWidget()
        self.list_history.setObjectName("historyList")
        self.list_history.setMinimumHeight(150)
        self.list_history.setWordWrap(True)
        self.list_history.setContextMenuPolicy(QtCore.Qt.CustomContextMenu)
        self.list_history.customContextMenuRequested.connect(self.history_context_menu)
        layout.addWidget(self.list_history, 1)

        scroll.setWidget(content)
        outer_layout.addWidget(scroll)

        self.hotkey_f9 = GlobalHotkey(VK_F9, 0, parent=self)
        if self.hotkey_f9.registered:
            self.hotkey_f9.triggered.connect(self._toggle_overlay_hotkey)
        else:
            self.shortcut_f9 = QtWidgets.QShortcut(QtGui.QKeySequence("F9"), self)
            self.shortcut_f9.activated.connect(self._toggle_overlay_hotkey)

    @staticmethod
    def _select_combo_data(combo: QtWidgets.QComboBox, target: Any) -> None:
        for i in range(combo.count()):
            if combo.itemData(i) == target:
                combo.setCurrentIndex(i)
                return

    def _sync_backend_inputs(self) -> None:
        is_google = self.backend_mode == "google_translate"
        is_gemini = self.backend_mode == "gemini"

        if is_google:
            self.lbl_cred_field.setText("Google API Key:")
            self.edit_cred.setEchoMode(QtWidgets.QLineEdit.Password)
            self.edit_cred.setPlaceholderText(
                "Nhập GOOGLE_TRANSLATE_API_KEY (hoặc file google_translate.key)"
            )
            self.edit_cred.setText(get_google_translate_api_key())
        elif is_gemini:
            self.lbl_cred_field.setText("Gemini API Key:")
            self.edit_cred.setEchoMode(QtWidgets.QLineEdit.Password)
            self.edit_cred.setPlaceholderText("Nhập GEMINI_API_KEY (hoặc dùng file livesub.key)")
            self.edit_cred.setText(get_api_key())
        else:
            self.lbl_cred_field.setText("WebSocket URL:")
            self.edit_cred.setEchoMode(QtWidgets.QLineEdit.Normal)
            self.edit_cred.setPlaceholderText("ws://127.0.0.1:8000/ws")
            self.edit_cred.setText(self.ws_url)

        self.lbl_model_field.setVisible(is_gemini)
        self.edit_model.setVisible(is_gemini)
        self.lbl_stt_field.setVisible(is_google)
        self.combo_stt.setVisible(is_google)

    def populate_local_devices(self) -> None:
        self.combo_device.blockSignals(True)
        self.combo_device.clear()
        for dev in get_input_devices():
            self.combo_device.addItem(dev.get("name", "Microphone"), dev.get("index", -1))
        self._select_combo_data(self.combo_device, self.selected_device_index)
        self.combo_device.blockSignals(False)

    def populate_screens(self) -> None:
        self.combo_screen.blockSignals(True)
        self.combo_screen.clear()
        screens = QtWidgets.QApplication.screens()
        primary = QtWidgets.QApplication.primaryScreen()
        for idx, scr in enumerate(screens):
            geom = scr.geometry()
            tag = " [Chính/Laptop]" if scr == primary else " [Máy chiếu/Mở rộng]"
            self.combo_screen.addItem(
                f"Màn hình {idx + 1} ({geom.width()}x{geom.height()}){tag}",
                idx,
            )
        if 0 <= self.screen_index < self.combo_screen.count():
            self.combo_screen.setCurrentIndex(self.screen_index)
        self.combo_screen.blockSignals(False)

    def on_device_changed(self) -> None:
        idx = self.combo_device.currentData()
        if idx is None:
            return
        self.selected_device_index = int(idx)
        self.cfg["device_index"] = self.selected_device_index
        save_client_config(self.cfg)
        if self.audio_worker is not None:
            self.audio_worker.start_stream(self.selected_device_index)

    def on_screen_changed(self) -> None:
        idx = self.combo_screen.currentData()
        if idx is None:
            return
        self.screen_index = int(idx)
        self.cfg["screen_index"] = self.screen_index
        save_client_config(self.cfg)
        if self.overlay is not None:
            self.overlay.set_screen_index(self.screen_index)

    def on_backend_changed(self) -> None:
        mode = str(self.combo_backend.currentData() or "gemini")
        if mode == self.backend_mode:
            return
        self.backend_mode = mode
        self.cfg["backend"] = mode
        save_client_config(self.cfg)
        self._sync_backend_inputs()
        self.restart_worker()

    def on_connect_clicked(self) -> None:
        self.error_banner.hide()
        if self.backend_mode == "google_translate":
            new_key = self.edit_cred.text().strip()
            if new_key:
                try:
                    save_google_translate_api_key(new_key)
                except Exception as exc:
                    self.on_error_received({"title": "LỖI LƯU GOOGLE API KEY", "message": str(exc)})
            if isinstance(self.worker, GoogleTranslateWorker):
                self.worker.configure(
                    google_api_key=new_key,
                    stt_engine=self.stt_engine,
                    use_pccc_glossary=self.use_pccc_glossary,
                    source_language=self.source_lang,
                    target_language=self.target_lang,
                )
                self.worker.request_verify()
        elif self.backend_mode == "gemini":
            new_key = self.edit_cred.text().strip()
            new_model = self.edit_model.text().strip() or DEFAULT_GEMINI_MODEL
            self.gemini_model = new_model
            self.cfg["gemini_model"] = new_model
            save_client_config(self.cfg)
            if new_key:
                try:
                    save_api_key(new_key)
                except Exception as exc:
                    self.on_error_received(
                        {"title": "LỖI LƯU API KEY", "message": str(exc)}
                    )
            if isinstance(self.worker, GeminiWorker):
                self.worker.configure(
                    api_key=new_key,
                    model=new_model,
                    source_language=self.source_lang,
                    target_language=self.target_lang,
                    use_pccc_glossary=self.use_pccc_glossary,
                )
        else:
            new_url = self.edit_cred.text().strip()
            if new_url:
                self.ws_url = new_url
                self.cfg["ws_url"] = new_url
                save_client_config(self.cfg)
                if isinstance(self.worker, WSWorker):
                    self.worker.set_url(new_url)

    def on_stt_changed(self) -> None:
        stt = str(self.combo_stt.currentData() or "google_speech")
        self.stt_engine = stt
        self.cfg["stt_engine"] = stt
        save_client_config(self.cfg)
        if isinstance(self.worker, GoogleTranslateWorker):
            self.worker.configure(stt_engine=stt)

    def on_use_pccc_toggled(self, checked: bool) -> None:
        self.use_pccc_glossary = checked
        self.cfg["use_pccc_glossary"] = checked
        save_client_config(self.cfg)
        if isinstance(self.worker, (GoogleTranslateWorker, GeminiWorker)):
            self.worker.configure(use_pccc_glossary=checked)

    def open_pccc_dialog(self) -> None:
        cur_google_key = (
            self.edit_cred.text().strip()
            if self.backend_mode == "google_translate"
            else get_google_translate_api_key()
        )
        dlg = PcccDictionaryDialog(
            glossary=self.glossary,
            source_lang=self.source_lang,
            target_lang=self.target_lang,
            google_api_key=cur_google_key,
            parent=self,
        )
        dlg.push_subtitle_signal.connect(
            lambda src, trn: self.on_ws_finalized({"source": src, "translation": trn})
        )
        dlg.exec_()
        self.chk_use_pccc.setText(
            f"Áp dụng Từ điển PCCC Việt ↔ Anh ↔ Trung ({len(self.glossary.terms)} thuật ngữ)"
        )

    def on_quick_translate_clicked(self) -> None:
        text = self.edit_quick_translate.text().strip()
        if not text:
            return
        if isinstance(self.worker, GoogleTranslateWorker):
            self.worker.translate_text_manual(text)
            self.edit_quick_translate.clear()
            return
        key = get_google_translate_api_key()
        if not key:
            self.on_error_received(
                {
                    "title": "CHƯA CÓ GOOGLE TRANSLATION API KEY",
                    "message": "Chuyển sang 'Google Translation API + Từ điển PCCC' và nhập Google Cloud API Key để dịch nhanh.",
                }
            )
            return
        try:
            res = GoogleTranslateClient(key, glossary=self.glossary).translate(
                text,
                source_lang=self.source_lang,
                target_lang=self.target_lang,
                use_pccc_glossary=self.use_pccc_glossary,
            )
            self.on_ws_finalized({"source": res["source"], "translation": res["translation"]})
            self.edit_quick_translate.clear()
        except Exception as exc:
            self.on_error_received(parse_google_api_error(exc, "Google Translation API"))

    def _create_worker(self) -> GeminiWorker | WSWorker | GoogleTranslateWorker:
        if self.backend_mode == "google_translate":
            worker: GeminiWorker | WSWorker | GoogleTranslateWorker = GoogleTranslateWorker(
                source_language=self.source_lang,
                target_language=self.target_lang,
                google_api_key=get_google_translate_api_key(),
                gemini_api_key=get_api_key(),
                stt_engine=self.stt_engine,
                use_pccc_glossary=self.use_pccc_glossary,
                glossary=self.glossary,
            )
        elif self.backend_mode == "websocket":
            worker = WSWorker(
                ws_url=self.ws_url,
                target_language=self.target_lang,
            )
        else:
            worker = GeminiWorker(
                source_language=self.source_lang,
                target_language=self.target_lang,
                model=self.gemini_model,
                api_key=get_api_key(),
                use_pccc_glossary=self.use_pccc_glossary,
                glossary=self.glossary,
            )

        worker.connected_signal.connect(self.on_connection_changed)
        worker.init_signal.connect(self.on_ws_init)
        worker.status_signal.connect(self.on_ws_status)
        if self.overlay is not None:
            worker.active_signal.connect(self.overlay.on_active)
        worker.finalized_signal.connect(self.on_ws_finalized)
        worker.style_signal.connect(self.on_ws_style)
        worker.history_cleared_signal.connect(self.on_ws_history_cleared)
        worker.error_signal.connect(self.on_error_received)
        return worker

    def init_worker(self) -> None:
        self.worker = self._create_worker()
        self.worker.start()

        self.audio_worker = AudioCaptureWorker(self.worker)
        self.audio_worker.audio_level_signal.connect(self.on_audio_level_received)
        self.audio_worker.device_status_signal.connect(self.on_device_status_received)
        self.audio_worker.start_stream(self.selected_device_index)

    def restart_worker(self) -> None:
        if self.is_running_session:
            self.toggle_session()
        if self.worker is not None:
            self.worker.stop()
        self.lbl_server_status.setText("🟡 Đang kết nối...")
        self.lbl_server_status.setStyleSheet("font-size: 12px; color: #475569; padding-left: 2px;")
        self.worker = self._create_worker()
        if self.audio_worker is not None:
            self.audio_worker.set_backend_worker(self.worker)
        self.worker.start()

    def on_connection_changed(self, connected: bool) -> None:
        if connected:
            self.lbl_server_status.setText("🟢 Đã kết nối AI")
            self.lbl_server_status.setStyleSheet(
                "font-size: 12px; color: #15803d; font-weight: 600; padding-left: 2px;"
            )
            self.error_banner.hide()
        else:
            self.lbl_server_status.setText("🔴 Chưa kết nối được AI")
            self.lbl_server_status.setStyleSheet(
                "font-size: 12px; color: #b91c1c; font-weight: 600; padding-left: 2px;"
            )

    def on_error_received(self, err: dict[str, Any]) -> None:
        title = str(err.get("title", "LỖI KẾT NỐI AI"))
        msg = str(err.get("message", ""))
        self.lbl_error_title.setText(f"⚠ {title}")
        self.lbl_error_desc.setText(msg)
        self.reposition_error_banner()
        self.error_banner.show()
        self.error_banner.raise_()

    def reposition_error_banner(self) -> None:
        if not hasattr(self, "error_banner"):
            return
        w = max(340, min(600, self.centralWidget().width() - 32))
        self.error_banner.setFixedWidth(w)
        self.error_banner.adjustSize()
        x = (self.centralWidget().width() - w) // 2
        self.error_banner.move(x, 10)
        self.error_banner.raise_()

    def resizeEvent(self, event: QtGui.QResizeEvent) -> None:
        super().resizeEvent(event)
        if hasattr(self, "error_banner") and self.error_banner.isVisible():
            self.reposition_error_banner()

    def on_audio_level_received(self, level: int) -> None:
        self.target_meter_val = max(self.target_meter_val, level)

    def _on_meter_tick(self) -> None:
        if self.target_meter_val > self.current_meter_val:
            self.current_meter_val = self.target_meter_val
        else:
            self.current_meter_val = max(0, self.current_meter_val - 4)
        self.target_meter_val = max(0, self.target_meter_val - 10)
        self.vu_meter.setValue(self.current_meter_val)

        if not self.is_running_session:
            if self.current_meter_val > 5:
                self.lbl_mic_status.setText(
                    f"Tín hiệu micro tốt (Mức âm: {self.current_meter_val}%) • Đang chờ bắt đầu..."
                )
                self.lbl_mic_status.setStyleSheet(
                    "font-size: 12px; color: #15803d; font-weight: 500;"
                )
            else:
                self.lbl_mic_status.setText("Đang chờ kích hoạt...")
                self.lbl_mic_status.setStyleSheet(
                    "font-size: 12px; color: #64748b; font-style: italic;"
                )
        else:
            if self.current_meter_val > 5:
                self.lbl_mic_status.setText(
                    f"🟢 Đang nhận diện trực tiếp từ micro... (Mức: {self.current_meter_val}%)"
                )
                self.lbl_mic_status.setStyleSheet(
                    "font-size: 12px; color: #15803d; font-weight: 600;"
                )
            else:
                self.lbl_mic_status.setText("🟢 Đang lắng nghe giọng nói...")
                self.lbl_mic_status.setStyleSheet(
                    "font-size: 12px; color: #0284c7; font-weight: 500;"
                )

    def on_device_status_received(self, ok: bool, msg: str) -> None:
        if not ok:
            self.lbl_mic_status.setText(f"⚠ {msg}")
            self.lbl_mic_status.setStyleSheet("font-size: 12px; color: #dc2626;")

    def toggle_session(self) -> None:
        self.is_running_session = not self.is_running_session
        if self.audio_worker is not None:
            self.audio_worker.is_running = self.is_running_session

        if self.is_running_session:
            self.btn_toggle_start.setText("⏹ Dừng Nhận Diện")
            self.btn_toggle_start.setObjectName("btnStop")
        else:
            self.btn_toggle_start.setText("Bắt Đầu Nhận Diện")
            self.btn_toggle_start.setObjectName("btnStart")

        self.btn_toggle_start.style().unpolish(self.btn_toggle_start)
        self.btn_toggle_start.style().polish(self.btn_toggle_start)

        if self.worker is not None:
            self.worker.send_action({"action": "set_running", "running": self.is_running_session})

    def clear_subtitles(self) -> None:
        if self.overlay is not None:
            self.overlay.clear_text()
        self.list_history.clear()
        self.history_items.clear()
        if self.worker is not None:
            self.worker.send_action({"action": "clear_history"})

    def on_source_lang_changed(self) -> None:
        src = str(self.combo_src_lang.currentData() or "auto")
        self.source_lang = src
        self.cfg["source_lang"] = src

        if src in ("vi", "en") and self.target_lang == src:
            new_tgt = "en" if src == "vi" else "vi"
            self.target_lang = new_tgt
            self.cfg["target_lang"] = new_tgt
            self.combo_tgt_lang.blockSignals(True)
            self._select_combo_data(self.combo_tgt_lang, new_tgt)
            self.combo_tgt_lang.blockSignals(False)

        save_client_config(self.cfg)
        if self.worker is not None:
            self.worker.send_action(
                {
                    "action": "set_language",
                    "source_language": self.source_lang,
                    "language": self.target_lang,
                }
            )

    def on_target_lang_changed(self) -> None:
        tgt = str(self.combo_tgt_lang.currentData() or "en")
        self.target_lang = tgt
        self.cfg["target_lang"] = tgt
        save_client_config(self.cfg)
        if self.worker is not None:
            self.worker.send_action(
                {
                    "action": "set_language",
                    "source_language": self.source_lang,
                    "language": self.target_lang,
                }
            )

    def on_display_mode_changed(self) -> None:
        mode = str(self.combo_disp_mode.currentData() or "both")
        self.display_mode = mode
        self.cfg["display_mode"] = mode
        save_client_config(self.cfg)
        if self.overlay is not None:
            self.overlay.apply_style({"mode": mode})

    def on_caption_style_changed(self) -> None:
        style = str(self.combo_caption_style.currentData() or "scroll")
        self.caption_style = style
        self.cfg["caption_style"] = style
        save_client_config(self.cfg)
        if self.overlay is not None:
            self.overlay.apply_style({"captionStyle": style})

    def on_overlay_style_changed(self, style: dict[str, Any]) -> None:
        """Đồng bộ ngược tùy chọn từ menu chuột phải trên overlay về cửa sổ chính."""
        if "mode" in style:
            self.display_mode = str(style["mode"])
            self.cfg["display_mode"] = self.display_mode
            self.combo_disp_mode.blockSignals(True)
            self._select_combo_data(self.combo_disp_mode, self.display_mode)
            self.combo_disp_mode.blockSignals(False)
        if "captionStyle" in style:
            self.caption_style = str(style["captionStyle"])
            self.cfg["caption_style"] = self.caption_style
            self.combo_caption_style.blockSignals(True)
            self._select_combo_data(self.combo_caption_style, self.caption_style)
            self.combo_caption_style.blockSignals(False)
        if "lines" in style:
            self.lines = int(style["lines"])
            self.cfg["lines"] = self.lines
            self.combo_lines.blockSignals(True)
            self._select_combo_data(self.combo_lines, self.lines)
            self.combo_lines.blockSignals(False)
        if "showBorder" in style:
            self.show_border = bool(style["showBorder"])
            self.cfg["show_border"] = self.show_border
            self.chk_show_border.blockSignals(True)
            self.chk_show_border.setChecked(self.show_border)
            self.chk_show_border.blockSignals(False)
        save_client_config(self.cfg)

    def on_overlay_closed(self) -> None:
        self.chk_overlay_visible.blockSignals(True)
        self.chk_overlay_visible.setChecked(False)
        self.chk_overlay_visible.blockSignals(False)

    def on_click_through_toggled(self, checked: bool) -> None:
        self.is_click_through = checked
        self.cfg["click_through"] = checked
        save_client_config(self.cfg)
        if self.overlay is not None:
            self.overlay.set_click_through(checked)

    def on_show_border_toggled(self, checked: bool) -> None:
        self.show_border = checked
        self.cfg["show_border"] = checked
        save_client_config(self.cfg)
        if self.overlay is not None:
            self.overlay.apply_style({"showBorder": checked})

    def on_font_size_slider_changed(self, val: int) -> None:
        self.font_size = val
        self.lbl_font_size_val.setText(f"{val} px")
        self.cfg["font_size"] = val
        save_client_config(self.cfg)
        if self.overlay is not None:
            self.overlay.apply_style({"fontSize": val})

    def on_bg_opacity_slider_changed(self, val: int) -> None:
        self.bg_opacity = val / 100.0
        self.lbl_bg_opacity_val.setText(f"{val}%")
        self.cfg["bg_opacity"] = self.bg_opacity
        save_client_config(self.cfg)
        if self.overlay is not None:
            self.overlay.apply_style({"bgOpacity": self.bg_opacity})

    def toggle_advanced_settings(self) -> None:
        vis = not self.frame_advanced.isVisible()
        self.frame_advanced.setVisible(vis)
        self.btn_toggle_advanced.setText(
            "▲ Thu gọn tùy chỉnh nâng cao"
            if vis
            else "⚙ Tùy chỉnh nâng cao (Độ mờ, màu chữ, viền, vị trí...)"
        )

    def pick_trans_color(self) -> None:
        dlg = QtWidgets.QColorDialog(QtGui.QColor(self.color_trans), self)
        dlg.setWindowTitle("Chọn màu chữ bản dịch")
        if dlg.exec_() == QtWidgets.QDialog.Accepted:
            col = dlg.selectedColor()
            if col.isValid():
                self.color_trans = col.name().upper()
                self.cfg["color_trans"] = self.color_trans
                save_client_config(self.cfg)
                self.btn_pick_trans.setText(f"🎨 Màu dịch: {self.color_trans}")
                if self.overlay is not None:
                    self.overlay.apply_style({"colorTrans": self.color_trans})

    def pick_source_color(self) -> None:
        dlg = QtWidgets.QColorDialog(QtGui.QColor(self.color_source), self)
        dlg.setWindowTitle("Chọn màu chữ bản gốc")
        if dlg.exec_() == QtWidgets.QDialog.Accepted:
            col = dlg.selectedColor()
            if col.isValid():
                self.color_source = col.name().upper()
                self.cfg["color_source"] = self.color_source
                save_client_config(self.cfg)
                self.btn_pick_source.setText(f"🎨 Màu gốc: {self.color_source}")
                if self.overlay is not None:
                    self.overlay.apply_style({"colorSource": self.color_source})

    def on_lines_changed(self) -> None:
        val = int(self.combo_lines.currentData() or 2)
        self.lines = val
        self.cfg["lines"] = val
        save_client_config(self.cfg)
        if self.overlay is not None:
            self.overlay.apply_style({"lines": val})

    def on_recenter_clicked(self) -> None:
        if self.overlay is not None:
            self.overlay.reposition_center()

    def _toggle_overlay_hotkey(self) -> None:
        if self.overlay is None:
            return
        self.toggle_overlay(not self.overlay.isVisible())

    def toggle_overlay(self, checked: bool | None = None) -> None:
        if self.overlay is None:
            return
        target = (not self.overlay.isVisible()) if checked is None else bool(checked)
        self.overlay.setVisible(target)
        self.chk_overlay_visible.blockSignals(True)
        self.chk_overlay_visible.setChecked(target)
        self.chk_overlay_visible.blockSignals(False)

    def on_ws_init(self, data: dict[str, Any]) -> None:
        tgt = str(data.get("target_language", self.target_lang))
        self.combo_tgt_lang.blockSignals(True)
        self._select_combo_data(self.combo_tgt_lang, tgt)
        self.combo_tgt_lang.blockSignals(False)

        self.history_items.clear()
        self.list_history.clear()
        for item in reversed(data.get("history", [])):
            self.append_history_item(item)

    def on_ws_status(self, data: dict[str, Any]) -> None:
        st = str(data.get("ai_status", ""))
        if not st:
            return
        if st.startswith("Gemini sẵn sàng") or st.startswith("Đã kết nối") or st.startswith("Google Translation API"):
            self.lbl_server_status.setText(f"🟢 {st}")
            self.lbl_server_status.setStyleSheet(
                "font-size: 12px; color: #15803d; font-weight: 600; padding-left: 2px;"
            )
        else:
            self.lbl_server_status.setText(f"🟡 {st}")
            self.lbl_server_status.setStyleSheet(
                "font-size: 12px; color: #b45309; padding-left: 2px;"
            )

    def on_ws_finalized(self, msg: dict[str, Any]) -> None:
        src = str(msg.get("source", "")).strip()
        trn = str(msg.get("translation", "")).strip()
        if self.overlay is not None:
            self.overlay.on_finalized(src, trn)
        item = msg.get("history_item") or {
            "time": datetime.now().strftime("%H:%M:%S"),
            "source": src,
            "translation": trn,
        }
        self.append_history_item(item)

    def on_ws_style(self, style: dict[str, Any]) -> None:
        if self.overlay is not None:
            self.overlay.apply_style(style)

    def on_ws_history_cleared(self) -> None:
        self.history_items.clear()
        self.list_history.clear()
        if self.overlay is not None:
            self.overlay.clear_text()

    def append_history_item(self, item: dict[str, str]) -> None:
        self.history_items.insert(0, item)
        t_str = item.get("time", "")
        trn = item.get("translation", "")
        src = item.get("source", "")
        text = f"[{t_str}] {trn}"
        if src:
            text += f"\n     Gốc: {src}"
        self.list_history.insertItem(0, text)

    def history_context_menu(self, pos: QtCore.QPoint) -> None:
        menu = QtWidgets.QMenu(self)
        clicked_item = self.list_history.itemAt(pos)
        row = self.list_history.row(clicked_item) if clicked_item is not None else -1

        act_copy_one = menu.addAction("📋 Sao chép câu này")
        act_copy_all = menu.addAction("📋 Sao chép toàn bộ lịch sử")
        menu.addSeparator()
        act_clear = menu.addAction("🗑 Xóa lịch sử")

        chosen = menu.exec_(self.list_history.mapToGlobal(pos))
        if chosen == act_copy_one and 0 <= row < len(self.history_items):
            item = self.history_items[row]
            QtWidgets.QApplication.clipboard().setText(item.get("translation", ""))
        elif chosen == act_copy_all and self.history_items:
            all_text = "\n".join(
                f"[{it.get('time', '')}] {it.get('translation', '')}"
                for it in reversed(self.history_items)
            )
            QtWidgets.QApplication.clipboard().setText(all_text)
        elif chosen == act_clear:
            self.clear_subtitles()

    def init_tray_icon(self) -> None:
        self.tray_icon = QtWidgets.QSystemTrayIcon(self)
        icon_path = get_resource_path("app_icon.ico")
        if icon_path and os.path.exists(icon_path):
            self.tray_icon.setIcon(QtGui.QIcon(icon_path))
        else:
            pix = QtGui.QPixmap(32, 32)
            pix.fill(QtGui.QColor("#0078d7"))
            self.tray_icon.setIcon(QtGui.QIcon(pix))

        self.tray_icon.setToolTip(f"{APP_NAME} (Live Presentation Subtitle)")
        tray_menu = QtWidgets.QMenu(self)
        act_open = tray_menu.addAction("Mở Bảng Điều Khiển")
        act_open.triggered.connect(self.restore_window)
        act_ovl = tray_menu.addAction("Bật/Tắt Phụ Đề Nổi (F9)")
        act_ovl.triggered.connect(lambda: self.toggle_overlay())
        tray_menu.addSeparator()
        act_quit = tray_menu.addAction("Thoát Hoàn Toàn")
        act_quit.triggered.connect(self.quit_app)

        self.tray_icon.setContextMenu(tray_menu)
        self.tray_icon.activated.connect(
            lambda reason: self.restore_window()
            if reason == QtWidgets.QSystemTrayIcon.Trigger
            else None
        )
        self.tray_icon.show()

    def restore_window(self) -> None:
        self.show()
        self.setWindowState((self.windowState() & ~QtCore.Qt.WindowMinimized) | QtCore.Qt.WindowActive)
        self.activateWindow()

    def closeEvent(self, event: QtGui.QCloseEvent) -> None:
        ans = QtWidgets.QMessageBox.question(
            self,
            "Đóng Ứng Dụng",
            "Bạn muốn thu nhỏ xuống khay hệ thống (phụ đề vẫn hoạt động)?\n\n"
            "- Yes: Thu nhỏ xuống khay\n"
            "- No: Thoát hoàn toàn ứng dụng",
            QtWidgets.QMessageBox.Yes | QtWidgets.QMessageBox.No | QtWidgets.QMessageBox.Cancel,
        )
        if ans == QtWidgets.QMessageBox.Cancel:
            event.ignore()
        elif ans == QtWidgets.QMessageBox.Yes:
            event.ignore()
            self.hide()
        else:
            event.accept()
            self.quit_app()

    def quit_app(self) -> None:
        if getattr(self, "hotkey_f9", None) is not None:
            self.hotkey_f9.unregister()
        if self.audio_worker is not None:
            self.audio_worker.stop_stream()
        if self.worker is not None:
            self.worker.stop()
        if self.overlay is not None:
            self.overlay.close()
        if self.tray_icon is not None:
            self.tray_icon.hide()
        QtWidgets.QApplication.quit()
