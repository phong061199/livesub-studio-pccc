"""Hộp thoại tra cứu, quản lý Từ điển PCCC (Việt - Anh - Trung) và dịch thử qua Google Translation API."""

from __future__ import annotations

from PyQt5 import QtCore, QtWidgets

from config import get_google_translate_api_key
from pccc_glossary import PcccGlossary
from translator_service import GoogleTranslateClient, parse_google_api_error


class PcccDictionaryDialog(QtWidgets.QDialog):
    """Cửa sổ quản lý thuật ngữ PCCC đa ngôn ngữ và kiểm thử dịch bằng Google Translation API."""

    push_subtitle_signal = QtCore.pyqtSignal(str, str)

    def __init__(
        self,
        glossary: PcccGlossary,
        source_lang: str = "auto",
        target_lang: str = "en",
        google_api_key: str = "",
        parent: QtWidgets.QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.glossary = glossary
        self.source_lang = source_lang
        self.target_lang = target_lang
        self.google_api_key = google_api_key.strip() or get_google_translate_api_key()
        self.last_source = ""
        self.last_translation = ""

        self.setWindowTitle("Từ Điển Chuyên Ngành PCCC (Việt ↔ Anh ↔ Trung)")
        self.resize(920, 660)
        self.setMinimumSize(760, 520)
        self._init_ui()
        self._refresh_table()

    def _init_ui(self) -> None:
        layout = QtWidgets.QVBoxLayout(self)
        layout.setContentsMargins(14, 14, 14, 14)
        layout.setSpacing(10)

        # Bộ lọc & tìm kiếm từ điển
        filter_row = QtWidgets.QHBoxLayout()
        self.edit_search = QtWidgets.QLineEdit()
        self.edit_search.setPlaceholderText("Tìm thuật ngữ PCCC (Tiếng Việt / English / 中文 / TCVN)...")
        self.edit_search.textChanged.connect(self._refresh_table)

        self.combo_cat = QtWidgets.QComboBox()
        self.combo_cat.addItem("Tất cả")
        for cat in self.glossary.categories():
            self.combo_cat.addItem(cat)
        self.combo_cat.currentTextChanged.connect(self._refresh_table)

        self.lbl_count = QtWidgets.QLabel("")
        self.lbl_count.setStyleSheet("color: #475569; font-weight: 600;")

        filter_row.addWidget(self.edit_search, 2)
        filter_row.addWidget(self.combo_cat, 1)
        filter_row.addWidget(self.lbl_count)
        layout.addLayout(filter_row)

        # Bảng từ điển
        self.table = QtWidgets.QTableWidget(0, 5)
        self.table.setHorizontalHeaderLabels(["Nhóm", "Tiếng Việt", "English", "中文 (Tiếng Trung)", "Ghi chú"])
        self.table.setSelectionBehavior(QtWidgets.QAbstractItemView.SelectRows)
        self.table.setEditTriggers(QtWidgets.QAbstractItemView.NoEditTriggers)
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.horizontalHeader().setSectionResizeMode(0, QtWidgets.QHeaderView.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(1, QtWidgets.QHeaderView.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(2, QtWidgets.QHeaderView.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(3, QtWidgets.QHeaderView.Stretch)
        layout.addWidget(self.table, 2)

        # Thêm từ điển tùy chỉnh
        add_box = QtWidgets.QGroupBox("Thêm thuật ngữ PCCC tùy chỉnh")
        add_grid = QtWidgets.QGridLayout(add_box)
        self.edit_new_cat = QtWidgets.QLineEdit("Tùy chỉnh")
        self.edit_new_vi = QtWidgets.QLineEdit()
        self.edit_new_vi.setPlaceholderText("Tiếng Việt")
        self.edit_new_en = QtWidgets.QLineEdit()
        self.edit_new_en.setPlaceholderText("English")
        self.edit_new_zh = QtWidgets.QLineEdit()
        self.edit_new_zh.setPlaceholderText("中文")
        self.edit_new_note = QtWidgets.QLineEdit()
        self.edit_new_note.setPlaceholderText("Ghi chú / TCVN")

        btn_add = QtWidgets.QPushButton("➕ Thêm vào từ điển")
        btn_add.clicked.connect(self._on_add_term)
        btn_del = QtWidgets.QPushButton("🗑 Xóa mục tùy chỉnh đang chọn")
        btn_del.clicked.connect(self._on_remove_selected)

        add_grid.addWidget(self.edit_new_cat, 0, 0)
        add_grid.addWidget(self.edit_new_vi, 0, 1)
        add_grid.addWidget(self.edit_new_en, 0, 2)
        add_grid.addWidget(self.edit_new_zh, 0, 3)
        add_grid.addWidget(self.edit_new_note, 1, 0, 1, 2)
        add_grid.addWidget(btn_add, 1, 2)
        add_grid.addWidget(btn_del, 1, 3)
        layout.addWidget(add_box)

        # Khu vực dịch thử với Google Translation API + Từ điển PCCC
        test_box = QtWidgets.QGroupBox("Dịch thử văn bản với Google Translation API + Từ điển PCCC")
        test_layout = QtWidgets.QVBoxLayout(test_box)

        lang_row = QtWidgets.QHBoxLayout()
        self.combo_test_src = QtWidgets.QComboBox()
        self.combo_test_tgt = QtWidgets.QComboBox()
        for code, lbl in (("auto", "Tự động"), ("vi", "Tiếng Việt"), ("en", "English"), ("zh", "中文 (Tiếng Trung)")):
            self.combo_test_src.addItem(lbl, code)
            if code != "auto":
                self.combo_test_tgt.addItem(lbl, code)
        self._select_data(self.combo_test_src, self.source_lang)
        self._select_data(self.combo_test_tgt, self.target_lang if self.target_lang in ("vi", "en", "zh") else "en")

        self.chk_test_glossary = QtWidgets.QCheckBox("Bảo toàn thuật ngữ từ điển PCCC")
        self.chk_test_glossary.setChecked(True)

        btn_translate = QtWidgets.QPushButton("Dịch thử ngay")
        btn_translate.setStyleSheet("background: #0078d7; color: #fff; font-weight: 600; padding: 6px 14px;")
        btn_translate.clicked.connect(self._on_test_translate)

        self.btn_push_overlay = QtWidgets.QPushButton("Đẩy lên Phụ Đề Nổi")
        self.btn_push_overlay.setEnabled(False)
        self.btn_push_overlay.clicked.connect(self._on_push_overlay)

        lang_row.addWidget(QtWidgets.QLabel("Từ:"))
        lang_row.addWidget(self.combo_test_src)
        lang_row.addWidget(QtWidgets.QLabel("Sang:"))
        lang_row.addWidget(self.combo_test_tgt)
        lang_row.addWidget(self.chk_test_glossary)
        lang_row.addStretch(1)
        lang_row.addWidget(btn_translate)
        lang_row.addWidget(self.btn_push_overlay)
        test_layout.addLayout(lang_row)

        self.edit_test_input = QtWidgets.QPlainTextEdit()
        self.edit_test_input.setMaximumHeight(68)
        self.edit_test_input.setPlainText(
            "Kiểm tra áp lực bơm bù áp, van chặn lửa và tủ trung tâm báo cháy trước khi nghiệm thu PCCC."
        )
        test_layout.addWidget(self.edit_test_input)

        self.lbl_test_result = QtWidgets.QLabel("Kết quả dịch sẽ hiển thị ở đây.")
        self.lbl_test_result.setWordWrap(True)
        self.lbl_test_result.setStyleSheet(
            "background: #0f172a; color: #fde047; padding: 8px; border-radius: 6px; font-weight: 600;"
        )
        test_layout.addWidget(self.lbl_test_result)

        self.lbl_matched_terms = QtWidgets.QLabel("")
        self.lbl_matched_terms.setWordWrap(True)
        self.lbl_matched_terms.setStyleSheet("color: #0369a1; font-size: 12px;")
        test_layout.addWidget(self.lbl_matched_terms)
        layout.addWidget(test_box)

    @staticmethod
    def _select_data(combo: QtWidgets.QComboBox, val: str) -> None:
        for i in range(combo.count()):
            if combo.itemData(i) == val:
                combo.setCurrentIndex(i)
                return

    def _refresh_table(self) -> None:
        matches = self.glossary.search(self.edit_search.text(), self.combo_cat.currentText())
        self.table.setRowCount(len(matches))
        for r, term in enumerate(matches):
            cat_label = f"{term.category} ★" if term.custom else term.category
            for c, txt in enumerate((cat_label, term.vi, term.en, term.zh, term.note)):
                item = QtWidgets.QTableWidgetItem(txt)
                item.setData(QtCore.Qt.UserRole, term)
                self.table.setItem(r, c, item)
        self.lbl_count.setText(f"{len(matches)}/{len(self.glossary.terms)} mục")

    def _on_add_term(self) -> None:
        try:
            self.glossary.add_custom_term(
                self.edit_new_cat.text(),
                self.edit_new_vi.text(),
                self.edit_new_en.text(),
                self.edit_new_zh.text(),
                self.edit_new_note.text(),
            )
        except Exception as exc:
            QtWidgets.QMessageBox.warning(self, "Lỗi thêm thuật ngữ", str(exc))
            return

        if self.combo_cat.findText(self.edit_new_cat.text().strip() or "Tùy chỉnh") < 0:
            self.combo_cat.addItem(self.edit_new_cat.text().strip() or "Tùy chỉnh")
        self.edit_new_vi.clear()
        self.edit_new_en.clear()
        self.edit_new_zh.clear()
        self.edit_new_note.clear()
        self._refresh_table()

    def _on_remove_selected(self) -> None:
        row = self.table.currentRow()
        if row < 0:
            return
        item = self.table.item(row, 0)
        term = item.data(QtCore.Qt.UserRole) if item else None
        if term is None or not term.custom:
            QtWidgets.QMessageBox.information(
                self,
                "Thông báo",
                "Chỉ có thể xóa các thuật ngữ tùy chỉnh (đánh dấu ★).",
            )
            return
        if self.glossary.remove_custom_term(term.vi, term.en, term.zh):
            self._refresh_table()

    def _on_test_translate(self) -> None:
        key = self.google_api_key or get_google_translate_api_key()
        if not key:
            QtWidgets.QMessageBox.warning(
                self,
                "Thiếu Google Translation API Key",
                "Vui lòng nhập Google Cloud API Key ở cửa sổ chính trước khi dịch thử.",
            )
            return
        text = self.edit_test_input.toPlainText().strip()
        if not text:
            return
        src = str(self.combo_test_src.currentData() or "auto")
        tgt = str(self.combo_test_tgt.currentData() or "en")
        use_gl = self.chk_test_glossary.isChecked()

        try:
            client = GoogleTranslateClient(key, glossary=self.glossary)
            res = client.translate(text, source_lang=src, target_lang=tgt, use_pccc_glossary=use_gl)
        except Exception as exc:
            err = parse_google_api_error(exc, "Google Translation API")
            QtWidgets.QMessageBox.critical(self, err["title"], err["message"])
            return

        self.last_source = res["source"]
        self.last_translation = res["translation"]
        self.lbl_test_result.setText(self.last_translation)
        matched = res.get("matched_terms", [])
        if matched:
            summary = ", ".join(f"{m['source']} → {m['target']}" for m in matched)
            self.lbl_matched_terms.setText(f"Thuật ngữ PCCC đã áp dụng ({len(matched)}): {summary}")
        else:
            self.lbl_matched_terms.setText("Không có cụm từ điển PCCC nào khớp trong câu này.")
        self.btn_push_overlay.setEnabled(bool(self.last_translation))

    def _on_push_overlay(self) -> None:
        if self.last_translation:
            self.push_subtitle_signal.emit(self.last_source, self.last_translation)
