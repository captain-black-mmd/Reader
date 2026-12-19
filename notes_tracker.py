from __future__ import annotations

import hashlib
import html
import json
import re
import os
import sqlite3
from dataclasses import dataclass
from datetime import datetime
from typing import Literal, Optional

ExportFormat = Literal["md", "txt", "html"]


@dataclass(frozen=True)
class BookRecord:
    book_id: str
    title: str
    file_path: str
    total_pages: int
    last_pdf_page: int
    last_sub_page: int
    last_opened_at: str
    created_at: str


@dataclass(frozen=True)
class ProgressEntry:
    entry_id: int
    book_id: str
    pdf_page: int
    sub_page: int
    label: str
    is_bookmark: bool
    saved_at: str


@dataclass(frozen=True)
class NoteRecord:
    note_id: int
    book_id: str
    pdf_page: int
    sub_page: int
    content: str
    created_at: str
    updated_at: str


def gregorian_to_jalali(gy: int, gm: int, gd: int) -> tuple[int, int, int]:
    """Converts a Gregorian date to Jalali (Shamsi) without external dependencies."""
    g_d_m = (0, 31, 59, 90, 120, 151, 181, 212, 243, 273, 304, 334)
    gy2 = gy + 1 if gm > 2 else gy
    days = (
        355666
        + (365 * gy)
        + ((gy2 + 3) // 4)
        - ((gy2 + 99) // 100)
        + ((gy2 + 399) // 400)
        + gd
        + g_d_m[gm - 1]
    )
    jy = -1595 + (33 * (days // 12053))
    days %= 12053
    jy += 4 * (days // 1461)
    days %= 1461
    if days > 365:
        jy += (days - 1) // 365
        days = (days - 1) % 365
    if days < 186:
        jm = 1 + (days // 31)
        jd = 1 + (days % 31)
    else:
        jm = 7 + ((days - 186) // 30)
        jd = 1 + ((days - 186) % 30)
    return jy, jm, jd


def format_timestamp(iso_str: str, use_jalali: bool = True) -> str:
    """Formats an ISO timestamp string into Jalali or readable Gregorian display text."""
    try:
        dt = datetime.fromisoformat(iso_str)
    except ValueError:
        return iso_str

    if use_jalali:
        jy, jm, jd = gregorian_to_jalali(dt.year, dt.month, dt.day)
        return f"{jy:04d}/{jm:02d}/{jd:02d} - {dt.strftime('%H:%M')}"
    return dt.strftime("%Y-%m-%d %H:%M")



_RICH_PREFIX_V2 = "<!--RICH_NOTE_V2-->"
_RICH_PREFIX_V1 = "<!--RICH_NOTE_V1-->"


def _decode_rich_note(raw: str) -> tuple[str, dict[str, str]]:
    """Extracts clean plain text and full-quote map from V2/V1 rich note payloads."""
    if not raw:
        return ("", {})
    if raw.startswith(_RICH_PREFIX_V2):
        try:
            data = json.loads(raw[len(_RICH_PREFIX_V2) :])
            if isinstance(data, dict):
                txt = str(data.get("text", ""))
                q = data.get("quotes")
                q_map = {str(k): str(v) for k, v in q.items()} if isinstance(q, dict) else {}
                return (txt, q_map)
        except (ValueError, TypeError):
            pass
    if raw.startswith(_RICH_PREFIX_V1):
        try:
            data = json.loads(raw[len(_RICH_PREFIX_V1) :])
            if isinstance(data, dict) and isinstance(data.get("text"), str):
                return (data["text"], {})
        except (ValueError, TypeError):
            pass
    return (raw, {})


def _expand_note_for_plain_export(raw: str) -> str:
    """Expands compact quote snippets to full guillemet quotes for TXT and Markdown exports."""
    plain, quotes = _decode_rich_note(raw)
    out_lines: list[str] = []
    for line in plain.splitlines():
        s = line.strip()
        if s in quotes:
            out_lines.append(f"«{quotes[s]}»")
        else:
            out_lines.append(line)
    return "\n".join(out_lines).strip()


def _render_note_body_html(raw: str) -> tuple[str, bool]:
    """Renders note text to HTML with rich quote cards and returns (html_str, has_quote)."""
    plain, quotes = _decode_rich_note(raw)
    blocks: list[str] = []
    normal_buf: list[str] = []
    has_quote = False

    def _flush_normal() -> None:
        if not normal_buf:
            return
        joined = "<br>".join(html.escape(x) for x in normal_buf).strip()
        if joined:
            blocks.append(f'<div class="note-text">{joined}</div>')
        normal_buf.clear()

    for line in plain.splitlines():
        s = line.strip()
        quote_text: Optional[str] = None
        if s in quotes:
            quote_text = quotes[s]
        elif s.startswith("▍ ") and s[2:].strip() in quotes:
            quote_text = quotes[s[2:].strip()]
        elif (s.startswith("«") and ("»" in s)) or s.startswith("▍ "):
            quote_text = s.lstrip("▍ ").strip().strip("«»").strip()

        if quote_text:
            _flush_normal()
            has_quote = True
            q_html = html.escape(quote_text)
            blocks.append(
                f"""<blockquote class="quote-box">
  <div class="quote-top">
    <span class="quote-badge">
      <svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" stroke-width="2"><path d="M10 11H6a1 1 0 0 1-1-1V7a1 1 0 0 1 1-1h3a1 1 0 0 1 1 1v6c0 2.5-1.5 4.5-4 5"/><path d="M20 11h-4a1 1 0 0 1-1-1V7a1 1 0 0 1 1-1h3a1 1 0 0 1 1 1v6c0 2.5-1.5 4.5-4 5"/></svg>
      نقل‌قول از متن
    </span>
    <button class="copy-q-btn" type="button" onclick="copyQuote(this)" title="کپی نقل‌قول">
      <svg viewBox="0 0 24 24" width="13" height="13" fill="none" stroke="currentColor" stroke-width="2"><rect x="9" y="9" width="13" height="13" rx="2"/><path d="M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1"/></svg>
      <span>کپی</span>
    </button>
  </div>
  <p class="quote-content"><span class="quote-mark">«</span>{q_html}<span class="quote-mark">»</span></p>
</blockquote>"""
            )
        else:
            normal_buf.append(line)

    _flush_normal()
    return ("\n".join(blocks), has_quote)


class NotesTracker:
    """Manages reading progress, timestamped page logs, bookmarks, notes, and summary exports."""

    HASH_CHUNK_BYTES = 65536

    def __init__(self, db_path: str = "reader_data.db"):
        self.db_path = db_path
        self._conn = sqlite3.connect(db_path)
        self._conn.row_factory = sqlite3.Row
        self._conn.execute("PRAGMA foreign_keys = ON;")
        self._init_schema()

    def __enter__(self) -> NotesTracker:
        return self

    def __exit__(self, exc_type, exc_val, exc_tb) -> None:
        self.close()

    def close(self) -> None:
        self._conn.close()

    @staticmethod
    def _now_iso() -> str:
        return datetime.now().isoformat(timespec="seconds")

    def _init_schema(self) -> None:
        """Creates SQLite tables and indexes if they do not already exist."""
        with self._conn:
            self._conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS books (
                    book_id TEXT PRIMARY KEY,
                    title TEXT NOT NULL,
                    file_path TEXT NOT NULL,
                    total_pages INTEGER NOT NULL DEFAULT 0,
                    last_pdf_page INTEGER NOT NULL DEFAULT 1,
                    last_sub_page INTEGER NOT NULL DEFAULT 1,
                    last_opened_at TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS progress_history (
                    entry_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    book_id TEXT NOT NULL,
                    pdf_page INTEGER NOT NULL,
                    sub_page INTEGER NOT NULL DEFAULT 1,
                    label TEXT NOT NULL DEFAULT '',
                    is_bookmark INTEGER NOT NULL DEFAULT 0,
                    saved_at TEXT NOT NULL,
                    FOREIGN KEY (book_id) REFERENCES books(book_id) ON DELETE CASCADE
                );

                CREATE TABLE IF NOT EXISTS notes (
                    note_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    book_id TEXT NOT NULL,
                    pdf_page INTEGER NOT NULL,
                    sub_page INTEGER NOT NULL DEFAULT 1,
                    content TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    UNIQUE (book_id, pdf_page, sub_page),
                    FOREIGN KEY (book_id) REFERENCES books(book_id) ON DELETE CASCADE
                );

                CREATE INDEX IF NOT EXISTS idx_history_book_time
                    ON progress_history(book_id, saved_at DESC);
                CREATE INDEX IF NOT EXISTS idx_notes_book_page
                    ON notes(book_id, pdf_page ASC, sub_page ASC);
                """
            )

    @classmethod
    def compute_book_id(cls, pdf_path: str) -> str:
        """Computes a stable fingerprint from file size and header bytes (falls back to path)."""
        abs_path = os.path.abspath(pdf_path)
        hasher = hashlib.sha256()

        if os.path.isfile(abs_path):
            file_size = os.path.getsize(abs_path)
            hasher.update(str(file_size).encode("utf-8"))
            with open(abs_path, "rb") as fh:
                hasher.update(fh.read(cls.HASH_CHUNK_BYTES))
        else:
            hasher.update(abs_path.lower().encode("utf-8"))

        return hasher.hexdigest()[:16]

    @staticmethod
    def _row_to_book(row: sqlite3.Row) -> BookRecord:
        return BookRecord(
            book_id=row["book_id"],
            title=row["title"],
            file_path=row["file_path"],
            total_pages=row["total_pages"],
            last_pdf_page=row["last_pdf_page"],
            last_sub_page=row["last_sub_page"],
            last_opened_at=row["last_opened_at"],
            created_at=row["created_at"],
        )

    @staticmethod
    def _row_to_progress(row: sqlite3.Row) -> ProgressEntry:
        return ProgressEntry(
            entry_id=row["entry_id"],
            book_id=row["book_id"],
            pdf_page=row["pdf_page"],
            sub_page=row["sub_page"],
            label=row["label"],
            is_bookmark=bool(row["is_bookmark"]),
            saved_at=row["saved_at"],
        )

    @staticmethod
    def _row_to_note(row: sqlite3.Row) -> NoteRecord:
        return NoteRecord(
            note_id=row["note_id"],
            book_id=row["book_id"],
            pdf_page=row["pdf_page"],
            sub_page=row["sub_page"],
            content=row["content"],
            created_at=row["created_at"],
            updated_at=row["updated_at"],
        )

    def register_book(
        self,
        pdf_path: str,
        total_pages: int = 0,
        title: Optional[str] = None,
    ) -> BookRecord:
        """Registers a PDF book or updates its path/timestamp if already tracked."""
        abs_path = os.path.abspath(pdf_path)
        book_id = self.compute_book_id(abs_path)
        book_title = (title or os.path.splitext(os.path.basename(abs_path))[0]).strip() or "Untitled"
        now = self._now_iso()

        existing = self.get_book(book_id)
        with self._conn:
            if existing is None:
                self._conn.execute(
                    """
                    INSERT INTO books (
                        book_id, title, file_path, total_pages,
                        last_pdf_page, last_sub_page, last_opened_at, created_at
                    ) VALUES (?, ?, ?, ?, 1, 1, ?, ?)
                    """,
                    (book_id, book_title, abs_path, max(0, total_pages), now, now),
                )
            else:
                updated_total = total_pages if total_pages > 0 else existing.total_pages
                updated_title = title.strip() if title else existing.title
                self._conn.execute(
                    """
                    UPDATE books
                    SET title = ?, file_path = ?, total_pages = ?, last_opened_at = ?
                    WHERE book_id = ?
                    """,
                    (updated_title, abs_path, updated_total, now, book_id),
                )

        record = self.get_book(book_id)
        assert record is not None
        return record

    def get_book(self, book_id: str) -> Optional[BookRecord]:
        row = self._conn.execute("SELECT * FROM books WHERE book_id = ?", (book_id,)).fetchone()
        return self._row_to_book(row) if row else None

    def list_recent_books(self, limit: int = 10) -> list[BookRecord]:
        rows = self._conn.execute(
            "SELECT * FROM books ORDER BY last_opened_at DESC LIMIT ?",
            (limit,),
        ).fetchall()
        return [self._row_to_book(r) for r in rows]

    def save_progress(
        self,
        book_id: str,
        pdf_page: int,
        sub_page: int = 1,
        label: str = "",
        log_history: bool = True,
    ) -> Optional[ProgressEntry]:
        """Updates last read page and optionally appends a timestamped reading log entry."""
        now = self._now_iso()
        safe_page = max(1, pdf_page)
        safe_sub = max(1, sub_page)

        with self._conn:
            self._conn.execute(
                """
                UPDATE books
                SET last_pdf_page = ?, last_sub_page = ?, last_opened_at = ?
                WHERE book_id = ?
                """,
                (safe_page, safe_sub, now, book_id),
            )

            if not log_history:
                return None

            cursor = self._conn.execute(
                """
                INSERT INTO progress_history (book_id, pdf_page, sub_page, label, is_bookmark, saved_at)
                VALUES (?, ?, ?, ?, 0, ?)
                """,
                (book_id, safe_page, safe_sub, label.strip(), now),
            )
            entry_id = cursor.lastrowid

        row = self._conn.execute(
            "SELECT * FROM progress_history WHERE entry_id = ?",
            (entry_id,),
        ).fetchone()
        return self._row_to_progress(row) if row else None

    def add_bookmark(
        self,
        book_id: str,
        pdf_page: int,
        sub_page: int = 1,
        label: str = "",
    ) -> ProgressEntry:
        """Saves a timestamped bookmark for a specific page."""
        now = self._now_iso()
        with self._conn:
            cursor = self._conn.execute(
                """
                INSERT INTO progress_history (book_id, pdf_page, sub_page, label, is_bookmark, saved_at)
                VALUES (?, ?, ?, ?, 1, ?)
                """,
                (book_id, max(1, pdf_page), max(1, sub_page), label.strip(), now),
            )
            entry_id = cursor.lastrowid

        row = self._conn.execute(
            "SELECT * FROM progress_history WHERE entry_id = ?",
            (entry_id,),
        ).fetchone()
        assert row is not None
        return self._row_to_progress(row)

    def get_history(
        self,
        book_id: str,
        bookmarks_only: bool = False,
        limit: int = 50,
    ) -> list[ProgressEntry]:
        """Returns recent timestamped reading checkpoints or bookmarks."""
        if bookmarks_only:
            rows = self._conn.execute(
                """
                SELECT * FROM progress_history
                WHERE book_id = ? AND is_bookmark = 1
                ORDER BY saved_at DESC LIMIT ?
                """,
                (book_id, limit),
            ).fetchall()
        else:
            rows = self._conn.execute(
                """
                SELECT * FROM progress_history
                WHERE book_id = ?
                ORDER BY saved_at DESC LIMIT ?
                """,
                (book_id, limit),
            ).fetchall()
        return [self._row_to_progress(r) for r in rows]

    def delete_history_entry(self, entry_id: int) -> bool:
        with self._conn:
            cursor = self._conn.execute(
                "DELETE FROM progress_history WHERE entry_id = ?",
                (entry_id,),
            )
        return cursor.rowcount > 0

    def save_note(
        self,
        book_id: str,
        pdf_page: int,
        content: str,
        sub_page: int = 1,
    ) -> Optional[NoteRecord]:
        """Creates or updates the note attached to a page; removes it if content is blank."""
        cleaned = content.strip()
        safe_page = max(1, pdf_page)
        safe_sub = max(1, sub_page)

        if not cleaned:
            self.delete_note(book_id, safe_page, safe_sub)
            return None

        now = self._now_iso()
        with self._conn:
            self._conn.execute(
                """
                INSERT INTO notes (book_id, pdf_page, sub_page, content, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT(book_id, pdf_page, sub_page) DO UPDATE SET
                    content = excluded.content,
                    updated_at = excluded.updated_at
                """,
                (book_id, safe_page, safe_sub, cleaned, now, now),
            )

        return self.get_note(book_id, safe_page, safe_sub)

    def get_note(self, book_id: str, pdf_page: int, sub_page: int = 1) -> Optional[NoteRecord]:
        row = self._conn.execute(
            """
            SELECT * FROM notes
            WHERE book_id = ? AND pdf_page = ? AND sub_page = ?
            """,
            (book_id, max(1, pdf_page), max(1, sub_page)),
        ).fetchone()
        return self._row_to_note(row) if row else None

    def list_notes(self, book_id: str) -> list[NoteRecord]:
        """Returns all notes for a book sorted in page order."""
        rows = self._conn.execute(
            """
            SELECT * FROM notes
            WHERE book_id = ?
            ORDER BY pdf_page ASC, sub_page ASC
            """,
            (book_id,),
        ).fetchall()
        return [self._row_to_note(r) for r in rows]

    def search_notes(self, book_id: str, query: str) -> list[NoteRecord]:
        """Searches notes within a book by keyword."""
        pattern = f"%{query.strip()}%"
        rows = self._conn.execute(
            """
            SELECT * FROM notes
            WHERE book_id = ? AND content LIKE ?
            ORDER BY pdf_page ASC, sub_page ASC
            """,
            (book_id, pattern),
        ).fetchall()
        return [self._row_to_note(r) for r in rows]

    def delete_note(self, book_id: str, pdf_page: int, sub_page: int = 1) -> bool:
        with self._conn:
            cursor = self._conn.execute(
                """
                DELETE FROM notes
                WHERE book_id = ? AND pdf_page = ? AND sub_page = ?
                """,
                (book_id, max(1, pdf_page), max(1, sub_page)),
            )
        return cursor.rowcount > 0

    def _build_markdown_summary(self, book: BookRecord, notes: list[NoteRecord], use_jalali: bool) -> str:
        exported_at = format_timestamp(self._now_iso(), use_jalali=use_jalali)
        lines = [
            f"# خلاصه و یادداشت‌های کتاب: {book.title}",
            "",
            f"- **تاریخ خروجی:** {exported_at}",
            f"- **آخرین صفحه خوانده‌شده:** صفحه {book.last_pdf_page}",
            f"- **تعداد یادداشت‌ها:** {len(notes)}",
            "",
            "---",
            "",
        ]

        if not notes:
            lines.append("_هنوز یادداشتی برای این کتاب ثبت نشده است._")
            return "\n".join(lines)

        for note in notes:
            sub_tag = f" (بخش {note.sub_page})" if note.sub_page > 1 else ""
            ts = format_timestamp(note.updated_at, use_jalali=use_jalali)
            lines.append(f"## صفحه {note.pdf_page}{sub_tag}")
            lines.append(f"<sub>آخرین ویرایش: {ts}</sub>")
            lines.append("")
            lines.append(_expand_note_for_plain_export(note.content))
            lines.append("")
            lines.append("---")
            lines.append("")

        return "\n".join(lines)

    def _build_txt_summary(self, book: BookRecord, notes: list[NoteRecord], use_jalali: bool) -> str:
        exported_at = format_timestamp(self._now_iso(), use_jalali=use_jalali)
        divider = "=" * 50
        lines = [
            f"خلاصه و یادداشت‌های کتاب: {book.title}",
            f"تاریخ خروجی: {exported_at}",
            f"آخرین صفحه خوانده‌شده: {book.last_pdf_page}",
            f"تعداد یادداشت‌ها: {len(notes)}",
            divider,
            "",
        ]

        if not notes:
            lines.append("هنوز یادداشتی برای این کتاب ثبت نشده است.")
            return "\n".join(lines)

        for note in notes:
            sub_tag = f" (بخش {note.sub_page})" if note.sub_page > 1 else ""
            ts = format_timestamp(note.updated_at, use_jalali=use_jalali)
            lines.append(f"[صفحه {note.pdf_page}{sub_tag}]  |  {ts}")
            lines.append(_expand_note_for_plain_export(note.content))
            lines.append("-" * 40)
            lines.append("")

        return "\n".join(lines)

    def _build_html_summary(self, book: BookRecord, notes: list[NoteRecord], use_jalali: bool) -> str:
        exported_at = format_timestamp(self._now_iso(), use_jalali=use_jalali)
        safe_title = html.escape(book.title)

        cards: list[str] = []
        quote_cards_count = 0
        for note in notes:
            sub_tag = f" (بخش {note.sub_page})" if note.sub_page > 1 else ""
            ts = html.escape(format_timestamp(note.updated_at, use_jalali=use_jalali))
            body_rendered, has_quote = _render_note_body_html(note.content)
            if has_quote:
                quote_cards_count += 1
            q_attr = "1" if has_quote else "0"
            cards.append(
                f"""
                <article class="note-card" data-has-quote="{q_attr}">
                    <header class="card-header">
                        <span class="page-badge">
                            <svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" stroke-width="2"><path d="M4 19.5A2.5 2.5 0 0 1 6.5 17H20"/><path d="M6.5 2H20v20H6.5A2.5 2.5 0 0 1 4 19.5v-15A2.5 2.5 0 0 1 6.5 2z"/></svg>
                            صفحه {note.pdf_page}{sub_tag}
                        </span>
                        <span class="timestamp">
                            <svg viewBox="0 0 24 24" width="13" height="13" fill="none" stroke="currentColor" stroke-width="2"><circle cx="12" cy="12" r="10"/><polyline points="12 6 12 12 16 14"/></svg>
                            {ts}
                        </span>
                    </header>
                    <div class="note-body">{body_rendered}</div>
                </article>
                """
            )

        body_html = "\n".join(cards) if cards else "<p class='empty'>هنوز یادداشتی ثبت نشده است.</p>"

        return f"""<!DOCTYPE html>
<html lang="fa" dir="rtl" data-theme="light">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>خلاصه کتاب {safe_title}</title>
<style>
  :root, [data-theme="light"] {{
    --bg: #f3f1eb;
    --surface: #ffffff;
    --surface-alt: #f8f6f1;
    --border: #e5e0d5;
    --text: #22201d;
    --muted: #6f6960;
    --accent: #2f5d8c;
    --accent-soft: #e7f0f9;
    --header-bg: linear-gradient(135deg, #1f4166 0%, #346699 55%, #4a7fb5 100%);
    --quote-bg: linear-gradient(to left, #edf4fc 0%, #f8fbff 100%);
    --quote-border: #2f5d8c;
    --quote-text: #1b334c;
    --shadow: 0 6px 22px rgba(24, 34, 48, 0.06);
  }}
  [data-theme="dark"] {{
    --bg: #11151c;
    --surface: #181e28;
    --surface-alt: #1f2734;
    --border: #2a3444;
    --text: #e2e8f0;
    --muted: #94a3b8;
    --accent: #7aa7e0;
    --accent-soft: #1e2d42;
    --header-bg: linear-gradient(135deg, #162235 0%, #223857 55%, #2d4c75 100%);
    --quote-bg: linear-gradient(to left, #1c2a3f 0%, #172130 100%);
    --quote-border: #6b9ce0;
    --quote-text: #d7e6f8;
    --shadow: 0 8px 28px rgba(0, 0, 0, 0.35);
  }}
  [data-theme="sepia"] {{
    --bg: #ebe3d5;
    --surface: #f7f2e8;
    --surface-alt: #efe7d8;
    --border: #d9ccb8;
    --text: #2e251d;
    --muted: #766657;
    --accent: #8c5332;
    --accent-soft: #ecdfd1;
    --header-bg: linear-gradient(135deg, #5e3722 0%, #844e30 60%, #a36744 100%);
    --quote-bg: linear-gradient(to left, #f0e4d4 0%, #f8f2e8 100%);
    --quote-border: #9a5d3a;
    --quote-text: #3d281b;
    --shadow: 0 6px 20px rgba(72, 48, 28, 0.08);
  }}
  [data-theme="forest"] {{
    --bg: #101914;
    --surface: #16221b;
    --surface-alt: #1d2c23;
    --border: #273c30;
    --text: #d8e6dd;
    --muted: #8aa595;
    --accent: #63b088;
    --accent-soft: #1b3628;
    --header-bg: linear-gradient(135deg, #133123 0%, #1f4f38 55%, #2d6c4d 100%);
    --quote-bg: linear-gradient(to left, #193125 0%, #15251d 100%);
    --quote-border: #58a67d;
    --quote-text: #cfe8d9;
    --shadow: 0 8px 28px rgba(0, 0, 0, 0.35);
  }}

  * {{ box-sizing: border-box; }}
  body {{
    font-family: "Vazirmatn", "B Nazanin", Tahoma, "Segoe UI", sans-serif;
    background: var(--bg);
    color: var(--text);
    max-width: 880px;
    margin: 28px auto 60px auto;
    padding: 0 20px;
    line-height: 1.95;
    transition: background 0.25s ease, color 0.25s ease;
  }}

  .doc-header {{
    background: var(--header-bg);
    color: #ffffff;
    border-radius: 16px;
    padding: 24px 28px;
    margin-bottom: 18px;
    box-shadow: var(--shadow);
  }}
  .doc-title-row {{
    display: flex;
    align-items: center;
    gap: 12px;
    margin-bottom: 12px;
  }}
  .doc-icon {{
    width: 40px;
    height: 40px;
    border-radius: 12px;
    background: rgba(255, 255, 255, 0.16);
    display: inline-flex;
    align-items: center;
    justify-content: center;
    flex-shrink: 0;
  }}
  .doc-header h1 {{
    margin: 0;
    font-size: 21px;
    font-weight: 700;
  }}
  .meta-pills {{
    display: flex;
    flex-wrap: wrap;
    gap: 8px;
    font-size: 12.5px;
  }}
  .meta-pill {{
    background: rgba(255, 255, 255, 0.15);
    backdrop-filter: blur(4px);
    padding: 4px 12px;
    border-radius: 999px;
    display: inline-flex;
    align-items: center;
    gap: 6px;
  }}

  .toolbar {{
    background: var(--surface);
    border: 1px solid var(--border);
    border-radius: 14px;
    padding: 10px 14px;
    margin-bottom: 22px;
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    justify-content: space-between;
    gap: 10px;
    box-shadow: var(--shadow);
    position: sticky;
    top: 10px;
    z-index: 20;
  }}
  .search-wrap {{
    display: flex;
    align-items: center;
    gap: 8px;
    background: var(--surface-alt);
    border: 1px solid var(--border);
    border-radius: 10px;
    padding: 5px 10px;
    flex: 1 1 220px;
    color: var(--muted);
  }}
  .search-wrap input {{
    border: none;
    background: transparent;
    color: var(--text);
    font-family: inherit;
    font-size: 13px;
    width: 100%;
    outline: none;
  }}
  .tb-group {{
    display: flex;
    align-items: center;
    gap: 6px;
    flex-wrap: wrap;
  }}
  .tb-btn {{
    background: var(--surface-alt);
    color: var(--text);
    border: 1px solid var(--border);
    border-radius: 9px;
    padding: 5px 10px;
    font-family: inherit;
    font-size: 12px;
    cursor: pointer;
    display: inline-flex;
    align-items: center;
    gap: 5px;
    transition: all 0.18s ease;
  }}
  .tb-btn:hover, .tb-btn.active {{
    background: var(--accent-soft);
    color: var(--accent);
    border-color: var(--accent);
  }}
  .theme-dot {{
    width: 11px;
    height: 11px;
    border-radius: 50%;
    display: inline-block;
    border: 1px solid rgba(128,128,128,0.4);
  }}

  .note-card {{
    background: var(--surface);
    border: 1px solid var(--border);
    border-radius: 14px;
    padding: 18px 22px;
    margin-bottom: 18px;
    box-shadow: var(--shadow);
    page-break-inside: avoid;
    transition: transform 0.15s ease, border-color 0.2s ease;
  }}
  .note-card:hover {{
    border-color: var(--accent);
  }}
  .card-header {{
    display: flex;
    justify-content: space-between;
    align-items: center;
    margin-bottom: 12px;
    border-bottom: 1px solid var(--border);
    padding-bottom: 9px;
  }}
  .page-badge {{
    background: var(--accent-soft);
    color: var(--accent);
    font-weight: 700;
    font-size: 13px;
    padding: 4px 12px;
    border-radius: 999px;
    display: inline-flex;
    align-items: center;
    gap: 6px;
  }}
  .timestamp {{
    color: var(--muted);
    font-size: 12px;
    direction: ltr;
    display: inline-flex;
    align-items: center;
    gap: 5px;
  }}
  .note-body {{ font-size: 15.5px; }}
  .note-text {{
    white-space: pre-wrap;
    margin: 8px 0;
    color: var(--text);
  }}

  .quote-box {{
    margin: 12px 0 14px 0;
    padding: 12px 18px 14px 16px;
    background: var(--quote-bg);
    border-right: 4px solid var(--quote-border);
    border-radius: 10px;
    color: var(--quote-text);
    box-shadow: inset 0 0 0 1px rgba(128, 150, 180, 0.14);
  }}
  .quote-top {{
    display: flex;
    justify-content: space-between;
    align-items: center;
    margin-bottom: 6px;
  }}
  .quote-badge {{
    font-size: 11.5px;
    font-weight: 700;
    color: var(--accent);
    display: inline-flex;
    align-items: center;
    gap: 5px;
  }}
  .copy-q-btn {{
    background: transparent;
    color: var(--muted);
    border: 1px solid var(--border);
    border-radius: 7px;
    padding: 2px 8px;
    font-family: inherit;
    font-size: 11px;
    cursor: pointer;
    display: inline-flex;
    align-items: center;
    gap: 4px;
    transition: all 0.15s ease;
  }}
  .copy-q-btn:hover {{
    color: var(--accent);
    border-color: var(--accent);
    background: var(--accent-soft);
  }}
  .quote-content {{
    margin: 0;
    font-style: italic;
    line-height: 2.0;
  }}
  .quote-mark {{
    color: var(--accent);
    font-weight: 700;
    font-style: normal;
    font-size: 17px;
    margin: 0 4px;
  }}
  .empty {{ color: var(--muted); text-align: center; padding: 36px; }}

  @media print {{
    .toolbar, .copy-q-btn {{ display: none !important; }}
    body {{ background: #fff !important; color: #111 !important; margin: 0; max-width: 100%; }}
    .note-card {{ box-shadow: none !important; border: 1px solid #ccc !important; }}
  }}
</style>
</head>
<body>
  <section class="doc-header">
    <div class="doc-title-row">
      <span class="doc-icon">
        <svg viewBox="0 0 24 24" width="22" height="22" fill="none" stroke="currentColor" stroke-width="2"><path d="M2 3h6a4 4 0 0 1 4 4v14a3 3 0 0 0-3-3H2z"/><path d="M22 3h-6a4 4 0 0 0-4 4v14a3 3 0 0 1 3-3h7z"/></svg>
      </span>
      <h1>خلاصه و یادداشت‌های کتاب: {safe_title}</h1>
    </div>
    <div class="meta-pills">
      <span class="meta-pill">تاریخ خروجی: {html.escape(exported_at)}</span>
      <span class="meta-pill">آخرین صفحه: {book.last_pdf_page}</span>
      <span class="meta-pill">یادداشت‌ها: {len(notes)}</span>
      <span class="meta-pill">صفحات دارای نقل‌قول: {quote_cards_count}</span>
    </div>
  </section>

  <nav class="toolbar">
    <div class="search-wrap">
      <svg viewBox="0 0 24 24" width="15" height="15" fill="none" stroke="currentColor" stroke-width="2"><circle cx="11" cy="11" r="8"/><line x1="21" y1="21" x2="16.65" y2="16.65"/></svg>
      <input id="searchInput" type="search" placeholder="جستجو در یادداشت‌ها و نقل‌قول‌ها..." oninput="applyFilters()">
    </div>
    <div class="tb-group">
      <button id="btnAll" class="tb-btn active" type="button" onclick="setQuoteFilter(false)">همه</button>
      <button id="btnQuotes" class="tb-btn" type="button" onclick="setQuoteFilter(true)">فقط نقل‌قول‌ها</button>
    </div>
    <div class="tb-group">
      <button class="tb-btn" type="button" onclick="setTheme('light')"><span class="theme-dot" style="background:#f3f1eb"></span>روشن</button>
      <button class="tb-btn" type="button" onclick="setTheme('dark')"><span class="theme-dot" style="background:#181e28"></span>دارک</button>
      <button class="tb-btn" type="button" onclick="setTheme('sepia')"><span class="theme-dot" style="background:#e8dcc8"></span>کتان</button>
      <button class="tb-btn" type="button" onclick="setTheme('forest')"><span class="theme-dot" style="background:#193125"></span>سبز شب</button>
      <button class="tb-btn" type="button" onclick="window.print()">چاپ / PDF</button>
    </div>
  </nav>

  <main id="notesList">
    {body_html}
  </main>

<script>
  let quotesOnly = false;
  function setTheme(name) {{
    document.documentElement.setAttribute('data-theme', name);
    try {{ localStorage.setItem('smart_pdf_export_theme', name); }} catch (e) {{}}
  }}
  (function initTheme() {{
    try {{
      const saved = localStorage.getItem('smart_pdf_export_theme');
      if (saved) document.documentElement.setAttribute('data-theme', saved);
    }} catch (e) {{}}
  }})();

  function setQuoteFilter(onlyQ) {{
    quotesOnly = onlyQ;
    document.getElementById('btnAll').classList.toggle('active', !onlyQ);
    document.getElementById('btnQuotes').classList.toggle('active', onlyQ);
    applyFilters();
  }}

  function applyFilters() {{
    const q = (document.getElementById('searchInput').value || '').trim().toLowerCase();
    document.querySelectorAll('.note-card').forEach(card => {{
      const hasQ = card.getAttribute('data-has-quote') === '1';
      const txt = (card.innerText || '').toLowerCase();
      const show = (!quotesOnly || hasQ) && (!q || txt.includes(q));
      card.style.display = show ? '' : 'none';
    }});
  }}

  function copyQuote(btn) {{
    const box = btn.closest('.quote-box');
    const p = box ? box.querySelector('.quote-content') : null;
    if (!p) return;
    const txt = p.innerText.trim();
    if (navigator.clipboard) {{
      navigator.clipboard.writeText(txt).then(() => {{
        const sp = btn.querySelector('span');
        if (sp) {{ sp.textContent = 'کپی شد ✓'; setTimeout(() => sp.textContent = 'کپی', 1500); }}
      }});
    }}
  }}
</script>
</body>
</html>
"""

    def export_notes(
        self,
        book_id: str,
        output_path: str,
        fmt: ExportFormat = "md",
        use_jalali: bool = True,
    ) -> str:
        """Exports all saved notes for a book as a clean summary file (md, txt, or html)."""
        book = self.get_book(book_id)
        if book is None:
            raise ValueError(f"Book not found for id: {book_id}")

        notes = self.list_notes(book_id)

        if fmt == "md":
            rendered = self._build_markdown_summary(book, notes, use_jalali)
        elif fmt == "txt":
            rendered = self._build_txt_summary(book, notes, use_jalali)
        elif fmt == "html":
            rendered = self._build_html_summary(book, notes, use_jalali)
        else:
            raise ValueError(f"Unsupported export format: {fmt}")

        parent_dir = os.path.dirname(os.path.abspath(output_path))
        if parent_dir:
            os.makedirs(parent_dir, exist_ok=True)

        with open(output_path, "w", encoding="utf-8") as fh:
            fh.write(rendered)

        return os.path.abspath(output_path)


def _clean_cli_path(raw_path: str) -> str:
    """Removes quotes and PowerShell drag-and-drop prefixes from a file path."""
    cleaned = raw_path.strip()
    if cleaned.startswith("& "):
        cleaned = cleaned[2:].strip()
    return cleaned.strip("'\"")


def _run_cli_test() -> None:
    os.makedirs("test_output", exist_ok=True)
    test_db = os.path.join("test_output", "test_notes.db")

    raw_pdf = _clean_cli_path(input("PDF path to track (or press Enter for sample book): "))
    pdf_path = raw_pdf or "sample_book.pdf"
    custom_title = input("Book title (optional, Enter to use filename): ").strip() or None

    with NotesTracker(db_path=test_db) as tracker:
        book = tracker.register_book(pdf_path, total_pages=250, title=custom_title)
        print(f"\nRegistered book: [{book.book_id}] {book.title}")
        print(f"Last read page : {book.last_pdf_page} (opened: {format_timestamp(book.last_opened_at)})")

        # 1. Save sample reading progress & bookmark
        tracker.save_progress(book.book_id, pdf_page=12, label="پایان فصل اول")
        tracker.save_progress(book.book_id, pdf_page=25, label="شروع مبحث جدید")
        tracker.add_bookmark(book.book_id, pdf_page=18, label="نکته مهم امتحانی")

        # 2. Save sample notes + allow interactive note entry
        tracker.save_note(
            book.book_id,
            pdf_page=12,
            content="نکته کلیدی صفحه ۱۲: تعریف اصلی و شروط تحقق قاعده به زبان ساده.",
        )
        tracker.save_note(
            book.book_id,
            pdf_page=18,
            content="مقایسه دو نظریه مطرح‌شده در این صفحه:\n- نظریه اول: ...\n- نظریه دوم: ...",
        )

        user_note = input("\nAdd a custom note for page 25 (or Enter to use default): ").strip()
        tracker.save_note(
            book.book_id,
            pdf_page=25,
            content=user_note or "خلاصه صفحه ۲۵: جمع‌بندی نکات مهم برای مرور سریع.",
        )

        # 3. Print timestamped history
        print("\n--- Timestamped Reading History & Bookmarks ---")
        for entry in tracker.get_history(book.book_id):
            tag = "[BOOKMARK]" if entry.is_bookmark else "[PROGRESS]"
            ts = format_timestamp(entry.saved_at, use_jalali=True)
            print(f"  {tag} Page {entry.pdf_page:<4d} | {ts} | {entry.label}")

        # 4. Export summaries in all 3 formats
        export_dir = os.path.join("test_output", "notes_export")
        md_out = tracker.export_notes(book.book_id, os.path.join(export_dir, "summary.md"), fmt="md")
        txt_out = tracker.export_notes(book.book_id, os.path.join(export_dir, "summary.txt"), fmt="txt")
        html_out = tracker.export_notes(book.book_id, os.path.join(export_dir, "summary.html"), fmt="html")

        print("\n--- Exported Summary Files ---")
        print(f"  Markdown : {md_out}")
        print(f"  Text     : {txt_out}")
        print(f"  HTML     : {html_out}")

    if os.name == "nt":
        os.startfile(html_out)


if __name__ == "__main__":
    _run_cli_test()