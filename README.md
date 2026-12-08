# LiveSub Studio

Ứng dụng phụ đề & dịch trực tiếp đè lên PowerPoint/Desktop (xây dựng lại theo kiến trúc của `PVoice` dùng Python + PyQt5 + SoundDevice), tích hợp **Google Cloud Translation API**, **Gemini Live API**, **WebSocket Relay** và **Từ điển chuyên ngành PCCC (Việt ↔ Anh ↔ Trung)**.

## Tính năng chính
- **3 chế độ AI linh hoạt**:
  - **Google Translation API + Từ điển PCCC**: gọi chính thức Google Cloud Translation API v2 (`format="html"`), bảo toàn chính xác các thuật ngữ PCCC bằng thẻ `notranslate`, hỗ trợ **Google Cloud Speech-to-Text**, **Gemini Flash STT** hoặc **Dịch nhanh văn bản**.
  - **Gemini Live API** (`google-genai`): dịch giọng nói trực tiếp, tự chèn danh sách thuật ngữ PCCC vào `system_instruction`.
  - **WebSocket Server riêng** (`ws://` / `wss://`): tương thích giao thức `init`, `status`, `active`, `finalized`, `style`, `history_cleared`, `error`.
- **Từ điển chuyên ngành PCCC (`glossaries/pccc_terms.json`)**:
  - Hỗ trợ đa ngôn ngữ **Tiếng Việt ↔ English ↔ 中文** (hơn 80 thuật ngữ PCCC chia 6 nhóm: Báo cháy tự động, Chữa cháy bằng nước, Bơm & Van, Chữa cháy khí & Foam, Hút khói & Ngăn cháy, Tiêu chuẩn & Pháp lý PCCC).
  - Hộp thoại **Từ điển & Dịch thử PCCC** (`pccc_dialog.py`) cho phép tra cứu, thêm/xóa thuật ngữ tùy chỉnh (`glossaries/pccc_custom.json`), dịch thử và đẩy trực tiếp lên cửa sổ phụ đề nổi.
- **Thu âm & Overlay PowerPoint**:
  - Thu âm micro 16 kHz mono (`sounddevice` + `numpy`), lọc thiết bị trùng và hiển thị VU Meter mượt mà.
  - Cửa sổ phụ đề nổi (`FramelessOverlay`) luôn trên cùng, **xuyên chuột Win32 (`WS_EX_TRANSPARENT`)**, 2 kiểu chạy (`scroll` YouTube / `page` từng câu), phím tắt toàn cục **F9**, khay hệ thống.

## Chạy ứng dụng
```bat
run.bat
```
Hoặc chạy trực tiếp bằng venv:
```powershell
.\.venv\Scripts\python.exe desktop_app.py
```

## Cấu hình API Key
- **Google Translation API**: Nhập Google Cloud API Key vào ô **Google API Key** ở mục **2. Kết Nối AI** (tự lưu vào `google_translate.key`) hoặc đặt `GOOGLE_TRANSLATE_API_KEY` trong `.env`.
- **Gemini API**: Nhập vào ô **Gemini API Key** khi chọn chế độ Gemini (tự lưu vào `livesub.key`) hoặc đặt `GEMINI_API_KEY` trong `.env`.
