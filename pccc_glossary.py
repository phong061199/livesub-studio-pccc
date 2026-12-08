"""Từ điển thuật ngữ chuyên ngành PCCC (Việt - Anh - Trung) và bộ bảo vệ thuật ngữ khi dịch."""

from __future__ import annotations

from dataclasses import asdict, dataclass
import html
import json
import os
import re
from typing import Any

from config import BASE_DIR, get_resource_path

SUPPORTED_GLOSSARY_LANGS = ("vi", "en", "zh")
_SPAN_RE = re.compile(r'<span\b[^>]*class=["\']?notranslate["\']?[^>]*>(.*?)</span>', re.IGNORECASE | re.DOTALL)


@dataclass(frozen=True)
class PcccTerm:
    category: str
    vi: str
    en: str
    zh: str
    note: str = ""
    custom: bool = False


class PcccGlossary:
    """Quản lý từ điển PCCC chuẩn + tùy chỉnh và bảo toàn thuật ngữ khi gọi Google Translation API."""

    def __init__(self) -> None:
        self.default_path = (
            get_resource_path(os.path.join("glossaries", "pccc_terms.json"))
            or os.path.join(BASE_DIR, "glossaries", "pccc_terms.json")
        )
        self.custom_path = os.path.join(BASE_DIR, "glossaries", "pccc_custom.json")
        self.terms: list[PcccTerm] = []
        self.reload()

    def reload(self) -> None:
        loaded: list[PcccTerm] = []
        for path, is_custom in ((self.default_path, False), (self.custom_path, True)):
            if not path or not os.path.exists(path):
                continue
            try:
                with open(path, "r", encoding="utf-8") as fh:
                    raw_list = json.load(fh)
                if not isinstance(raw_list, list):
                    continue
                for row in raw_list:
                    if not isinstance(row, dict):
                        continue
                    vi = str(row.get("vi", "")).strip()
                    en = str(row.get("en", "")).strip()
                    zh = str(row.get("zh", "")).strip()
                    if not (vi or en or zh):
                        continue
                    loaded.append(
                        PcccTerm(
                            category=str(row.get("category", "Chung")).strip() or "Chung",
                            vi=vi,
                            en=en,
                            zh=zh,
                            note=str(row.get("note", "")).strip(),
                            custom=is_custom,
                        )
                    )
            except Exception as exc:
                print(f"Không thể đọc từ điển PCCC ({path}): {exc}")
        self.terms = loaded

    def categories(self) -> list[str]:
        seen: list[str] = []
        for term in self.terms:
            if term.category not in seen:
                seen.append(term.category)
        return seen

    def search(self, query: str = "", category: str = "Tất cả") -> list[PcccTerm]:
        q = query.strip().lower()
        res: list[PcccTerm] = []
        for term in self.terms:
            if category and category != "Tất cả" and term.category != category:
                continue
            if q:
                haystack = f"{term.vi} {term.en} {term.zh} {term.category} {term.note}".lower()
                if q not in haystack:
                    continue
            res.append(term)
        return res

    def add_custom_term(self, category: str, vi: str, en: str, zh: str, note: str = "") -> PcccTerm:
        term = PcccTerm(
            category=category.strip() or "Tùy chỉnh",
            vi=vi.strip(),
            en=en.strip(),
            zh=zh.strip(),
            note=note.strip(),
            custom=True,
        )
        if not (term.vi or term.en or term.zh):
            raise ValueError("Cần nhập ít nhất một thuật ngữ.")
        custom_rows = [asdict(t) for t in self.terms if t.custom]
        custom_rows.append(
            {
                "category": term.category,
                "vi": term.vi,
                "en": term.en,
                "zh": term.zh,
                "note": term.note,
            }
        )
        self._save_custom_rows(custom_rows)
        self.reload()
        return term

    def remove_custom_term(self, vi: str, en: str, zh: str) -> bool:
        before = [t for t in self.terms if t.custom]
        after = [t for t in before if not (t.vi == vi and t.en == en and t.zh == zh)]
        if len(after) == len(before):
            return False
        self._save_custom_rows(
            [
                {
                    "category": t.category,
                    "vi": t.vi,
                    "en": t.en,
                    "zh": t.zh,
                    "note": t.note,
                }
                for t in after
            ]
        )
        self.reload()
        return True

    def _save_custom_rows(self, rows: list[dict[str, Any]]) -> None:
        os.makedirs(os.path.dirname(self.custom_path), exist_ok=True)
        with open(self.custom_path, "w", encoding="utf-8") as fh:
            json.dump(rows, fh, ensure_ascii=False, indent=2)

    @staticmethod
    def _term_text(term: PcccTerm, lang: str) -> str:
        if lang == "vi":
            return term.vi
        if lang == "en":
            return term.en
        if lang in ("zh", "zh-CN", "zh-TW"):
            return term.zh
        return ""

    @staticmethod
    def _build_pattern(src_phrase: str, src_lang: str) -> re.Pattern[str]:
        escaped = re.escape(src_phrase)
        if src_lang.startswith("zh"):
            return re.compile(escaped)
        # Dùng ranh giới chữ cái/số Unicode để khớp cụm tiếng Việt và tiếng Anh chính xác
        return re.compile(rf"(?<!\w){escaped}(?!\w)", re.IGNORECASE)

    def protect_terms_html(
        self,
        text: str,
        source_lang: str,
        target_lang: str,
    ) -> tuple[str, list[dict[str, str]]]:
        """Thay các cụm thuật ngữ PCCC khớp dài nhất bằng thẻ <span class='notranslate' translate='no'>."""
        if not text.strip():
            return text, []

        tgt = "zh" if target_lang.startswith("zh") else target_lang
        if tgt not in SUPPORTED_GLOSSARY_LANGS:
            return html.escape(text), []

        if source_lang == "auto":
            src_langs = list(SUPPORTED_GLOSSARY_LANGS)
        else:
            norm_src = "zh" if source_lang.startswith("zh") else source_lang
            if norm_src not in SUPPORTED_GLOSSARY_LANGS or norm_src == tgt:
                return html.escape(text), []
            src_langs = [norm_src]

        candidates: list[tuple[str, str, str]] = []
        for term in self.terms:
            tgt_val = self._term_text(term, tgt)
            if not tgt_val:
                continue
            for s_lang in src_langs:
                if s_lang == tgt:
                    continue
                src_val = self._term_text(term, s_lang)
                if src_val and len(src_val) >= 2:
                    candidates.append((src_val, tgt_val, s_lang))

        # Ưu tiên cụm dài hơn trước để tránh tách nhỏ cụm ghép
        candidates.sort(key=lambda item: len(item[0]), reverse=True)

        occupied = [False] * len(text)
        replacements: list[tuple[int, int, str, str, str]] = []

        for src_val, tgt_val, s_lang in candidates:
            pat = self._build_pattern(src_val, s_lang)
            for match in pat.finditer(text):
                start, end = match.span()
                if any(occupied[start:end]):
                    continue
                for idx in range(start, end):
                    occupied[idx] = True
                replacements.append((start, end, match.group(0), tgt_val, s_lang))

        if not replacements:
            return html.escape(text), []

        replacements.sort(key=lambda r: r[0])
        out_parts: list[str] = []
        matched: list[dict[str, str]] = []
        cursor = 0

        for start, end, orig_slice, tgt_val, _ in replacements:
            if start > cursor:
                out_parts.append(html.escape(text[cursor:start]))
            out_parts.append(
                f'<span class="notranslate" translate="no">{html.escape(tgt_val)}</span>'
            )
            matched.append({"source": orig_slice, "target": tgt_val})
            cursor = end

        if cursor < len(text):
            out_parts.append(html.escape(text[cursor:]))

        return "".join(out_parts), matched

    @staticmethod
    def unprotect_terms_html(translated_html: str) -> str:
        """Gỡ thẻ span bảo vệ và unescape HTML sau khi nhận kết quả từ Google Translation API."""
        cleaned = _SPAN_RE.sub(lambda m: m.group(1), translated_html)
        return " ".join(html.unescape(cleaned).split())

    def build_gemini_glossary_hint(
        self,
        source_lang: str,
        target_lang: str,
        max_terms: int = 55,
    ) -> str:
        """Tạo danh sách ánh xạ thuật ngữ PCCC ngắn gọn để chèn vào system prompt cho Gemini."""
        tgt = "zh" if target_lang.startswith("zh") else target_lang
        if tgt not in SUPPORTED_GLOSSARY_LANGS:
            return ""
        src = "zh" if source_lang.startswith("zh") else source_lang

        pairs: list[str] = []
        for term in self.terms:
            tgt_val = self._term_text(term, tgt)
            if not tgt_val:
                continue
            if src in SUPPORTED_GLOSSARY_LANGS and src != tgt:
                src_val = self._term_text(term, src)
                if src_val:
                    pairs.append(f"{src_val} => {tgt_val}")
            else:
                alts = [
                    self._term_text(term, l)
                    for l in SUPPORTED_GLOSSARY_LANGS
                    if l != tgt and self._term_text(term, l)
                ]
                if alts:
                    pairs.append(f"{' / '.join(alts)} => {tgt_val}")
            if len(pairs) >= max_terms:
                break

        if not pairs:
            return ""
        return (
            "Fire protection (PCCC) terminology glossary — strictly prefer these exact translations:\n"
            + "\n".join(f"- {p}" for p in pairs)
        )
