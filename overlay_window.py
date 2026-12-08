"""Cửa sổ phụ đề nổi (Frameless Overlay) đè trên PowerPoint & Desktop."""

from __future__ import annotations

import ctypes
import os
import sys
from typing import Any

from PyQt5 import QtCore, QtGui, QtWidgets

from config import get_resource_path


class FramelessOverlay(QtWidgets.QWidget):
    """Overlay trong suốt luôn nằm trên cùng, hỗ trợ xuyên chuột Win32 và 2 chế độ phụ đề."""

    closed_signal = QtCore.pyqtSignal()
    style_changed_signal = QtCore.pyqtSignal(dict)

    MIN_HOLD_MS = 1800
    MS_PER_WORD = 340
    SCROLL_IDLE_MS = 4000

    def __init__(self) -> None:
        super().__init__()
        self.display_mode = "both"
        self.font_size = 24
        self.max_lines = 2
        self.trans_color = "#FFE600"
        self.source_color = "#FFFFFF"
        self.bg_opacity = 0.75
        self.text_align = "center"
        self.width_ratio = 0.75
        self.margin_bottom = 120
        self.target_screen_index = 0
        self.is_click_through = False
        self.show_border = True

        self.queue: list[tuple[str, str]] = []
        self.pages: list[tuple[str, str]] = []
        self.cur_trans = ""
        self.cur_src = ""
        self.live_src = ""
        self.live_trans = ""
        self.showing_live = False
        self.idle = True

        self.caption_style = "scroll"
        self.scroll_trans = ""
        self.scroll_src = ""

        self.scroll_timer = QtCore.QTimer(self)
        self.scroll_timer.setSingleShot(True)
        self.scroll_timer.timeout.connect(self.scroll_clear)

        self.page_timer = QtCore.QTimer(self)
        self.page_timer.setSingleShot(True)
        self.page_timer.timeout.connect(self.show_next)

        self.drag_pos = QtCore.QPoint()
        self.pinned_bottom_y = 0

        self.init_ui()

    def init_ui(self) -> None:
        self.setWindowTitle("LiveSub Studio - Overlay")
        self.setWindowFlags(
            QtCore.Qt.FramelessWindowHint
            | QtCore.Qt.WindowStaysOnTopHint
            | QtCore.Qt.Tool
        )
        self.setAttribute(QtCore.Qt.WA_TranslucentBackground, True)

        icon_path = get_resource_path("app_icon.ico")
        if icon_path and os.path.exists(icon_path):
            self.setWindowIcon(QtGui.QIcon(icon_path))

        root_layout = QtWidgets.QVBoxLayout(self)
        root_layout.setContentsMargins(10, 6, 10, 6)
        root_layout.setSpacing(0)

        self.container = QtWidgets.QFrame(self)
        self.container.setObjectName("overlayContainer")
        self.container_layout = QtWidgets.QVBoxLayout(self.container)
        self.container_layout.setContentsMargins(20, 10, 20, 10)
        self.container_layout.setSpacing(4)

        self.lbl_trans = QtWidgets.QLabel("", self.container)
        self.lbl_trans.setTextFormat(QtCore.Qt.PlainText)
        self.lbl_trans.setWordWrap(True)
        self.lbl_trans.setMinimumSize(1, 1)
        self.container_layout.addWidget(self.lbl_trans)

        self.lbl_source = QtWidgets.QLabel("", self.container)
        self.lbl_source.setTextFormat(QtCore.Qt.PlainText)
        self.lbl_source.setWordWrap(True)
        self.lbl_source.setMinimumSize(1, 1)
        self.container_layout.addWidget(self.lbl_source)

        root_layout.addWidget(self.container)
        self.container.installEventFilter(self)
        self.lbl_trans.installEventFilter(self)
        self.lbl_source.installEventFilter(self)

        self.reposition_center(self.width_ratio, self.margin_bottom)
        self.render()

    def set_click_through(self, enabled: bool) -> None:
        """Bật/tắt chế độ xuyên chuột để click đổi slide PowerPoint xuyên qua phụ đề."""
        self.is_click_through = bool(enabled)
        self.setAttribute(QtCore.Qt.WA_TransparentForMouseEvents, self.is_click_through)

        if sys.platform == "win32":
            try:
                hwnd = int(self.winId())
                gwl_exstyle = -20
                ws_ex_transparent = 0x00000020
                ex_style = ctypes.windll.user32.GetWindowLongW(hwnd, gwl_exstyle)
                if self.is_click_through:
                    ex_style |= ws_ex_transparent
                else:
                    ex_style &= ~ws_ex_transparent
                ctypes.windll.user32.SetWindowLongW(hwnd, gwl_exstyle, ex_style)
                ctypes.windll.user32.SetWindowPos(hwnd, 0, 0, 0, 0, 0, 0x0001 | 0x0002 | 0x0004 | 0x0020)
            except Exception as exc:
                print(f"Lỗi xuyên chuột Win32: {exc}")

        self.render()

    def get_target_screen(self) -> QtGui.QScreen:
        screens = QtWidgets.QApplication.screens()
        if 0 <= self.target_screen_index < len(screens):
            return screens[self.target_screen_index]
        return QtWidgets.QApplication.primaryScreen()

    def set_screen_index(self, index: int) -> None:
        self.target_screen_index = index
        self.reposition_center(self.width_ratio, self.margin_bottom)

    def reposition_center(self, width_ratio: float | None = None, margin_bottom: int | None = None) -> None:
        if width_ratio is not None:
            self.width_ratio = width_ratio
        if margin_bottom is not None:
            self.margin_bottom = margin_bottom

        screen = self.get_target_screen()
        geom = screen.geometry()
        target_w = max(350, min(geom.width() - 40, int(geom.width() * self.width_ratio)))
        target_h = max(70, self.height())
        x = geom.x() + (geom.width() - target_w) // 2
        y = geom.y() + geom.height() - target_h - self.margin_bottom
        self.setGeometry(x, y, target_w, target_h)
        self.pinned_bottom_y = y + target_h
        self.render()

    def set_width_ratio(self, ratio: float) -> None:
        self.width_ratio = ratio
        self.reposition_center(ratio, self.margin_bottom)

    def set_margin_bottom(self, margin: int) -> None:
        self.margin_bottom = margin
        self.reposition_center(self.width_ratio, margin)

    def resizeEvent(self, event: QtGui.QResizeEvent) -> None:
        super().resizeEvent(event)
        self.render()

    def _tail_lines(self, text: str, font: QtGui.QFont, n: int) -> str:
        """Ngắt chữ theo độ rộng khung và chỉ giữ n dòng cuối theo kiểu YouTube."""
        words = text.strip().split()
        if not words:
            return ""
        avail = self._avail_width()
        fm = QtGui.QFontMetrics(font)
        lines: list[str] = []
        current: list[str] = []

        for word in words:
            trial = " ".join(current + [word])
            if current and fm.horizontalAdvance(trial) > avail:
                lines.append(" ".join(current))
                current = [word]
            else:
                current.append(word)
        if current:
            lines.append(" ".join(current))

        return "\n".join(lines[-max(1, n):])

    def render_scroll(self) -> None:
        full_trans = " ".join(p for p in (self.scroll_trans, self.live_trans) if p).strip()
        full_src = " ".join(p for p in (self.scroll_src, self.live_src) if p).strip()

        trans_font = self._make_font(self.font_size, bold=True)
        src_font = self._make_font(max(12, int(self.font_size * 0.72)), bold=False)

        if self.display_mode == "source":
            self.cur_trans = ""
            self.cur_src = self._tail_lines(full_src, src_font, self.max_lines)
        elif self.display_mode == "trans":
            self.cur_trans = self._tail_lines(full_trans, trans_font, self.max_lines)
            self.cur_src = ""
        else:
            self.cur_trans = self._tail_lines(full_trans, trans_font, self.max_lines)
            self.cur_src = self._tail_lines(full_src, src_font, max(1, self.max_lines))

        self.render()
        self.scroll_timer.start(self.SCROLL_IDLE_MS)

    def scroll_clear(self) -> None:
        self.scroll_trans = ""
        self.scroll_src = ""
        self.live_src = ""
        self.live_trans = ""
        self.cur_trans = ""
        self.cur_src = ""
        self.render()

    def set_caption_style(self, style: str) -> None:
        if style not in ("page", "scroll") or style == self.caption_style:
            return
        self.caption_style = style
        self.page_timer.stop()
        self.scroll_timer.stop()
        self.queue.clear()
        self.pages.clear()
        self.idle = True
        self.showing_live = False
        self.scroll_trans = ""
        self.scroll_src = ""
        self.live_src = ""
        self.live_trans = ""
        self.cur_trans = ""
        self.cur_src = ""
        self.render()

    def on_active(self, source: str, trans: str) -> None:
        self.live_src = source.strip()
        self.live_trans = trans.strip()
        if self.caption_style == "scroll":
            self.render_scroll()
        elif self.idle:
            self.render_live()

    def render_live(self) -> None:
        src = self.live_src
        trans = self.live_trans
        if self.display_mode == "source":
            pages = self._paginate(src)
            self.cur_src = pages[-1] if pages else ""
            self.cur_trans = ""
        else:
            pages = self._paginate(trans)
            self.cur_trans = pages[-1] if pages else ""
            self.cur_src = src[-160:] if self.display_mode == "both" else ""
        self.showing_live = True
        self.render()

    def on_finalized(self, source: str, trans: str) -> None:
        src = source.strip()
        trn = trans.strip()
        if self.caption_style == "scroll":
            if trn:
                self.scroll_trans = f"{self.scroll_trans} {trn}".strip()[-800:]
            if src:
                self.scroll_src = f"{self.scroll_src} {src}".strip()[-800:]
            self.live_src = ""
            self.live_trans = ""
            self.render_scroll()
            return

        if src or trn:
            self.queue.append((src, trn))
        if self.idle:
            self.show_next()

    def clear_text(self) -> None:
        self.scroll_timer.stop()
        self.page_timer.stop()
        self.scroll_trans = ""
        self.scroll_src = ""
        self.queue.clear()
        self.pages.clear()
        self.cur_trans = ""
        self.cur_src = ""
        self.idle = True
        self.live_src = ""
        self.live_trans = ""
        self.showing_live = False
        self.render()

    def show_next(self) -> None:
        if not self.pages:
            if not self.queue:
                self.idle = True
                if self.live_src or self.live_trans:
                    self.render_live()
                return
            src, trn = self.queue.pop(0)
            if self.display_mode == "source":
                self.pages = [("", pg) for pg in self._paginate(src)]
            else:
                self.pages = [(pg, src) for pg in self._paginate(trn)]

        trans_pg, src_pg = self.pages.pop(0)
        self.cur_trans = trans_pg
        self.cur_src = src_pg
        self.showing_live = False
        self.idle = False
        self.render()

        words = len((trans_pg or src_pg).split())
        hold = max(self.MIN_HOLD_MS, int(words * self.MS_PER_WORD))
        self.page_timer.start(hold)

    def _make_font(self, px: int, bold: bool = True) -> QtGui.QFont:
        font = QtGui.QFont("Segoe UI")
        font.setPixelSize(px)
        font.setWeight(QtGui.QFont.Bold if bold else QtGui.QFont.DemiBold)
        return font

    def _avail_width(self) -> int:
        om = self.layout().contentsMargins()
        cm = self.container_layout.contentsMargins()
        return max(120, self.width() - om.left() - om.right() - cm.left() - cm.right() - 4)

    @staticmethod
    def _text_height(font: QtGui.QFont, width: int, text: str) -> int:
        fm = QtGui.QFontMetrics(font)
        rect = fm.boundingRect(QtCore.QRect(0, 0, width, 100000), QtCore.Qt.TextWordWrap, text)
        return rect.height()

    def _paginate(self, text: str) -> list[str]:
        cleaned = text.strip()
        if not cleaned:
            return [""]
        font = self._make_font(self.font_size, bold=True)
        avail = self._avail_width()
        max_h = QtGui.QFontMetrics(font).lineSpacing() * self.max_lines + 2
        words = cleaned.split()
        pages: list[str] = []
        idx = 0
        total = len(words)

        while idx < total:
            lo = idx + 1
            hi = total
            best = lo
            while lo <= hi:
                mid = (lo + hi) // 2
                candidate = " ".join(words[idx:mid])
                if self._text_height(font, avail, candidate) <= max_h:
                    best = mid
                    lo = mid + 1
                else:
                    hi = mid - 1

            if best < total and best - idx > 3:
                for back in range(best, max(idx + 2, best - 6), -1):
                    if words[back - 1].endswith((",", ";", ":", "，", "、")):
                        best = back
                        break

            pages.append(" ".join(words[idx:best]))
            idx = best
        return pages

    def render(self) -> None:
        show_trans = self.display_mode in ("trans", "both")
        show_src = self.display_mode in ("source", "both")
        self.lbl_trans.setVisible(show_trans)
        self.lbl_source.setVisible(show_src)

        align_flag = QtCore.Qt.AlignCenter
        if self.text_align == "left":
            align_flag = QtCore.Qt.AlignLeft | QtCore.Qt.AlignVCenter
        elif self.text_align == "right":
            align_flag = QtCore.Qt.AlignRight | QtCore.Qt.AlignVCenter

        self.lbl_trans.setAlignment(align_flag)
        self.lbl_source.setAlignment(align_flag)

        src_px = max(12, int(self.font_size * 0.75))
        t_font = self._make_font(self.font_size, bold=True)
        s_font = self._make_font(src_px, bold=False)

        self.lbl_trans.setFont(t_font)
        self.lbl_source.setFont(s_font)
        self.lbl_trans.setText(self.cur_trans if show_trans else "")
        self.lbl_source.setText(self.cur_src if show_src else "")

        font_family = "Segoe UI, 'Helvetica Neue', Arial, sans-serif"
        self.lbl_trans.setStyleSheet(
            f"color: {self.trans_color}; font-family: {font_family}; "
            f"font-size: {self.font_size}px; font-weight: bold; background: transparent; padding: 0; margin: 0;"
        )
        self.lbl_source.setStyleSheet(
            f"color: {self.source_color}; font-family: {font_family}; "
            f"font-size: {src_px}px; font-weight: 500; background: transparent; padding: 0; margin: 0; opacity: 0.85;"
        )

        alpha = int(max(0, min(255, round(self.bg_opacity * 255))))
        border_css = (
            "border: 1px solid rgba(255, 255, 255, 0.22);"
            if self.show_border and not self.is_click_through
            else "border: none;"
        )
        self.container.setStyleSheet(
            f"""
            QFrame#overlayContainer {{
                background-color: rgba(15, 23, 42, {alpha});
                {border_css}
                border-radius: 12px;
            }}
            """
        )

        # Tính chiều cao tối thiểu theo nội dung và giữ neo cạnh dưới ổn định
        om = self.layout().contentsMargins()
        cm = self.container_layout.contentsMargins()
        avail = self._avail_width()

        content_h = 0
        if show_trans and self.cur_trans:
            content_h += self._text_height(t_font, avail, self.cur_trans)
        elif show_trans:
            content_h += QtGui.QFontMetrics(t_font).lineSpacing()
        if show_src and self.cur_src:
            if show_trans:
                content_h += self.container_layout.spacing()
            content_h += self._text_height(s_font, avail, self.cur_src)

        total_h = max(
            70,
            content_h + om.top() + om.bottom() + cm.top() + cm.bottom() + 4,
        )
        if self.pinned_bottom_y > 0 and abs(total_h - self.height()) > 1:
            new_y = self.pinned_bottom_y - total_h
            self.setGeometry(self.x(), new_y, self.width(), total_h)
        self.update()

    def apply_style(self, style: dict[str, Any]) -> None:
        if "fontSize" in style:
            self.font_size = int(style["fontSize"])
        if "colorTrans" in style:
            self.trans_color = str(style["colorTrans"])
        if "colorSource" in style:
            self.source_color = str(style["colorSource"])
        if "mode" in style:
            self.display_mode = str(style["mode"])
        if "bgOpacity" in style:
            self.bg_opacity = float(style["bgOpacity"])
        if "lines" in style:
            self.max_lines = int(style["lines"])
        if "align" in style:
            self.text_align = str(style["align"])
        if "captionStyle" in style:
            self.set_caption_style(str(style["captionStyle"]))
        if "showBorder" in style:
            self.show_border = bool(style["showBorder"])
        self.render()

    def eventFilter(self, watched: QtCore.QObject, event: QtCore.QEvent) -> bool:
        if not self.is_click_through:
            etype = event.type()
            if etype == QtCore.QEvent.MouseButtonPress and isinstance(event, QtGui.QMouseEvent):
                if event.button() == QtCore.Qt.LeftButton:
                    self.drag_pos = event.globalPos() - self.frameGeometry().topLeft()
                    return True
            elif etype == QtCore.QEvent.MouseMove and isinstance(event, QtGui.QMouseEvent):
                if (event.buttons() & QtCore.Qt.LeftButton) and not self.drag_pos.isNull():
                    self.move(event.globalPos() - self.drag_pos)
                    return True
            elif etype == QtCore.QEvent.MouseButtonRelease:
                self.drag_pos = QtCore.QPoint()
                self.pinned_bottom_y = self.y() + self.height()
                return True
            elif etype == QtCore.QEvent.ContextMenu and isinstance(event, QtGui.QContextMenuEvent):
                self.show_context_menu(event.globalPos())
                return True
        return super().eventFilter(watched, event)

    def mousePressEvent(self, event: QtGui.QMouseEvent) -> None:
        if not self.is_click_through and event.button() == QtCore.Qt.LeftButton:
            self.drag_pos = event.globalPos() - self.frameGeometry().topLeft()
            event.accept()

    def mouseMoveEvent(self, event: QtGui.QMouseEvent) -> None:
        if not self.is_click_through and (event.buttons() & QtCore.Qt.LeftButton) and not self.drag_pos.isNull():
            self.move(event.globalPos() - self.drag_pos)
            event.accept()

    def mouseReleaseEvent(self, event: QtGui.QMouseEvent) -> None:
        self.drag_pos = QtCore.QPoint()
        self.pinned_bottom_y = self.y() + self.height()

    def contextMenuEvent(self, event: QtGui.QContextMenuEvent) -> None:
        if not self.is_click_through:
            self.show_context_menu(event.globalPos())

    def show_context_menu(self, global_pos: QtCore.QPoint) -> None:
        menu = QtWidgets.QMenu(self)
        menu.setStyleSheet(
            """
            QMenu { background: #0f172a; color: #f8fafc; border: 1px solid #334155; padding: 6px; border-radius: 8px; }
            QMenu::item { padding: 6px 20px; border-radius: 4px; }
            QMenu::item:selected { background: #0284c7; }
            """
        )

        m_mode = menu.addMenu("Chế độ hiển thị")
        for key, label in (("both", "Song ngữ"), ("trans", "Chỉ dịch"), ("source", "Chỉ bản gốc")):
            act = m_mode.addAction(label)
            act.setCheckable(True)
            act.setChecked(self.display_mode == key)
            act.triggered.connect(lambda _=False, v=key: self._emit_style({"mode": v}))

        m_style = menu.addMenu("Kiểu chạy phụ đề")
        for key, label in (("page", "Từng câu (theo trang)"), ("scroll", "Cuộn dòng liên tục (YouTube)")):
            act = m_style.addAction(label)
            act.setCheckable(True)
            act.setChecked(self.caption_style == key)
            act.triggered.connect(lambda _=False, v=key: self._emit_style({"captionStyle": v}))

        m_lines = menu.addMenu("Số dòng hiển thị")
        for n in (1, 2, 3, 4):
            act = m_lines.addAction(f"{n} dòng")
            act.setCheckable(True)
            act.setChecked(self.max_lines == n)
            act.triggered.connect(lambda _=False, v=n: self._emit_style({"lines": v}))

        m_width = menu.addMenu("Độ rộng khung")
        for ratio, label in (
            (0.5, "50% màn hình"),
            (0.65, "65%"),
            (0.75, "75% (mặc định)"),
            (0.9, "90%"),
            (1.0, "Toàn màn hình"),
        ):
            act = m_width.addAction(label)
            act.setCheckable(True)
            act.setChecked(abs(self.width_ratio - ratio) < 0.02)
            act.triggered.connect(lambda _=False, r=ratio: self.set_width_ratio(r))

        act_border = menu.addAction("Hiển thị viền khung")
        act_border.setCheckable(True)
        act_border.setChecked(self.show_border)
        act_border.triggered.connect(lambda checked: self._emit_style({"showBorder": checked}))

        menu.addSeparator()
        act_center = menu.addAction("Căn giữa màn hình")
        act_center.triggered.connect(lambda: self.reposition_center(self.width_ratio, self.margin_bottom))

        act_clear = menu.addAction("Xóa nội dung phụ đề")
        act_clear.triggered.connect(self.clear_text)

        act_hide = menu.addAction("Ẩn cửa sổ nổi (F9)")
        act_hide.triggered.connect(self._hide_from_menu)

        menu.exec_(global_pos)

    def _emit_style(self, patch: dict[str, Any]) -> None:
        self.apply_style(patch)
        self.style_changed_signal.emit(patch)

    def _hide_from_menu(self) -> None:
        self.hide()
        self.closed_signal.emit()
