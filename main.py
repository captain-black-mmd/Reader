from __future__ import annotations

from collections import OrderedDict
import copy
import json
import os
import subprocess
import sys
import threading
from tkinter import filedialog, messagebox
from typing import Any, Optional

import numpy as np
from PIL import Image

try:
    import ketab_engine
except ImportError:
    ketab_engine = None  # type: ignore[assignment]

from annotations import AnnotationRenderer, AnnotationStroke
from display_filter import DisplayConfig, DisplayFilter
from notes_tracker import BookRecord, ExportFormat, NotesTracker, format_timestamp
from ocr_helper import OCRConfig, OCRHelper
from smart_splitter import (
    PhysicalPageResult,
    RotationAngle,
    SmartPageSplitter,
    SplitResult,
    SplitterConfig,
)
from ui_viewer import HistoryViewItem, ReaderMainWindow, ViewMode, preset_to_ui_theme


APP_NAME = "SmartPDFReader"

STATUS_LABELS_FA: dict[str, str] = {
    "auto_split": "برش هوشمند",
    "valley_split": "برش هوشمند (اسکن)",
    "manual_split": "برش دستی",
    "unsplittable": "یک‌تکه (جدول/نمودار)",
    "full_page": "تمام‌صفحه",
    "raw_pdf": "صفحه خام PDF",
}

GLOBAL_UI_KEYS: tuple[str, ...] = (
    "note_position",
    "notes_visible",
    "dock_visible",
    "note_height",
    "window_width",
    "window_height",
    "maximized",
)

DEFAULT_DISPLAY_CFG: dict[str, Any] = {
    "preset": "original",
    "brightness": 1.0,
    "contrast": 1.0,
    "warmth": 0.0,
    "sharpness": 1.0,
}

DARK_PRESETS: set[str] = {"dark", "warm_night", "green_night"}


def get_app_data_dir() -> str:
    """Returns a user-writable app directory across Windows, Linux (XDG), and macOS."""
    if sys.platform == "win32":
        base = os.environ.get("APPDATA")
    elif sys.platform == "darwin":
        base = os.path.expanduser("~/Library/Application Support")
    else:
        base = os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share")

    if base:
        data_dir = os.path.join(base, APP_NAME)
        os.makedirs(data_dir, exist_ok=True)
        return data_dir
    return os.path.dirname(os.path.abspath(__file__))


def _open_path_in_os(path: str) -> None:
    """Opens a file or folder with the default system handler on Windows, Linux, or macOS."""
    try:
        if sys.platform == "win32":
            os.startfile(path)
        elif sys.platform == "darwin":
            subprocess.Popen(["open", path])
        else:
            subprocess.Popen(["xdg-open", path])
    except Exception:
        pass


def get_default_db_path() -> str:
    return os.path.join(get_app_data_dir(), "reader_data.db")


def get_settings_path() -> str:
    return os.path.join(get_app_data_dir(), "settings.json")


def _default_book_prefs() -> dict[str, Any]:
    return {
        "display": dict(DEFAULT_DISPLAY_CFG),
        "view_mode": "split",
        "annotation": {},
        "note_style": {},
    }


def _sanitize_book_prefs(raw: Any, fallback: Optional[dict[str, Any]] = None) -> dict[str, Any]:
    """Extracts clean independent display & view_mode preferences with safe fallbacks."""
    base = copy.deepcopy(fallback) if isinstance(fallback, dict) else _default_book_prefs()
    if not isinstance(raw, dict):
        return base

    raw_display = raw.get("display")
    if isinstance(raw_display, dict):
        merged_display = dict(base.get("display", DEFAULT_DISPLAY_CFG))
        for key in DEFAULT_DISPLAY_CFG:
            if key in raw_display:
                merged_display[key] = raw_display[key]
        base["display"] = merged_display

    raw_mode = raw.get("view_mode")
    if raw_mode in ("split", "full", "raw"):
        base["view_mode"] = raw_mode

    raw_ann = raw.get("annotation")
    if isinstance(raw_ann, dict) and raw_ann:
        base["annotation"] = copy.deepcopy(raw_ann)

    raw_note_style = raw.get("note_style")
    if isinstance(raw_note_style, dict) and raw_note_style:
        base["note_style"] = copy.deepcopy(raw_note_style)

    return base


class SettingsStore:
    """Reads and writes global UI layout, last-used defaults, and per-book preferences safely."""

    def __init__(self, file_path: Optional[str] = None) -> None:
        self.file_path = file_path or get_settings_path()

    def load(self) -> dict[str, Any]:
        """Loads settings and transparently migrates legacy flat settings.json files."""
        default_data: dict[str, Any] = {
            "global_ui": {},
            "last_book_prefs": _default_book_prefs(),
            "books": {},
        }
        if not os.path.isfile(self.file_path):
            return default_data

        try:
            with open(self.file_path, "r", encoding="utf-8") as fh:
                raw = json.load(fh)
        except (OSError, json.JSONDecodeError):
            return default_data

        if not isinstance(raw, dict):
            return default_data

        if "books" in raw or "global_ui" in raw or "last_book_prefs" in raw:
            global_ui = raw.get("global_ui") if isinstance(raw.get("global_ui"), dict) else {}
            last_prefs = _sanitize_book_prefs(raw.get("last_book_prefs"))
            books = raw.get("books") if isinstance(raw.get("books"), dict) else {}
            return {
                "global_ui": global_ui,
                "last_book_prefs": last_prefs,
                "books": books,
            }

        migrated_global = {k: raw[k] for k in GLOBAL_UI_KEYS if k in raw}
        migrated_last = _sanitize_book_prefs(raw)
        return {
            "global_ui": migrated_global,
            "last_book_prefs": migrated_last,
            "books": {},
        }

    def save(self, data: dict[str, Any]) -> None:
        try:
            parent = os.path.dirname(os.path.abspath(self.file_path))
            if parent:
                os.makedirs(parent, exist_ok=True)
            with open(self.file_path, "w", encoding="utf-8") as fh:
                json.dump(data, fh, ensure_ascii=False, indent=2)
        except OSError:
            pass


class ReaderController:
    """Coordinates PDF splitting, per-book settings, annotations, optical filters, notes, and UI."""

    HISTORY_LOG_DELAY_MS = 4000

    def __init__(
        self,
        window: ReaderMainWindow,
        db_path: Optional[str] = None,
        settings_path: Optional[str] = None,
        splitter_config: Optional[SplitterConfig] = None,
    ) -> None:
        self._window = window
        self._settings_store = SettingsStore(settings_path)
        self._settings_data: dict[str, Any] = self._settings_store.load()
        self._global_ui: dict[str, Any] = self._settings_data["global_ui"]
        self._last_book_prefs: dict[str, Any] = _sanitize_book_prefs(
            self._settings_data.get("last_book_prefs")
        )
        self._books_settings: dict[str, dict[str, Any]] = self._settings_data["books"]
        self._is_shut_down: bool = False

        self._splitter_config = splitter_config or SplitterConfig(
            search_min=0.40,
            search_max=0.60,
        )
        self._ocr_helper = OCRHelper(OCRConfig(default_rtl=self._splitter_config.default_rtl))
        self._display_filter = DisplayFilter(DisplayConfig())
        self._tracker = NotesTracker(db_path=db_path or get_default_db_path())

        # Active book & page runtime state
        self._splitter: Optional[SmartPageSplitter] = None
        self._book: Optional[BookRecord] = None
        self._pdf_page: int = 1
        self._sub_page: int = 1
        self._view_mode: ViewMode = "split"
        self._page_manual_points: dict[tuple[int, int], tuple[tuple[float, float], ...]] = {}
        self._page_overrides: dict[int, dict[str, Any]] = {}
        self._page_annotations: dict[tuple[int, int, str], list[AnnotationStroke]] = {}

        # Cached render outputs for instant annotation compositing & live display sliders
        self._physical_result: Optional[PhysicalPageResult] = None
        self._active_split_result: Optional[SplitResult] = None
        self._raw_display_image: Optional[Image.Image] = None
        self._filtered_clean_image: Optional[Image.Image] = None

        self._history_after_id: Optional[str] = None
        self._prefs_save_after_id: Optional[str] = None
        self._last_logged_pos: Optional[tuple[str, int, int]] = None
        self._render_lock = threading.Lock()
        self._render_seq: int = 0
        self._ocr_sel_seq: int = 0
        self._preload_seq: int = 0
        self._is_rendering: bool = False
        self._page_cache: OrderedDict[tuple[Any, ...], PhysicalPageResult] = OrderedDict()
        self._page_cache_max: int = 8

        self._restore_startup_ui()
        self._connect_signals()

    @property
    def should_start_maximized(self) -> bool:
        return bool(self._global_ui.get("maximized", False))

    # --- Settings Persistence & Per-Book Inheritance ---

    def _restore_startup_ui(self) -> None:
        startup_state = dict(self._global_ui)
        startup_state["display"] = copy.deepcopy(self._last_book_prefs["display"])
        startup_state["view_mode"] = self._last_book_prefs["view_mode"]

        self._window.restore_ui_state(startup_state)
        self._sync_filter_and_mode_from_prefs(self._last_book_prefs, update_ui=False)

    def _sync_filter_and_mode_from_prefs(self, prefs: dict[str, Any], update_ui: bool = True) -> None:
        display_cfg = prefs.get("display", DEFAULT_DISPLAY_CFG)
        if isinstance(display_cfg, dict):
            self._display_filter.update_config(
                preset=display_cfg.get("preset"),
                brightness=display_cfg.get("brightness"),
                contrast=display_cfg.get("contrast"),
                warmth=display_cfg.get("warmth"),
                sharpness=display_cfg.get("sharpness"),
            )
            if update_ui:
                self._window.controls.set_display_settings(display_cfg, emit=False)
                target_theme = preset_to_ui_theme(str(self._display_filter.config.preset))
                self._window.apply_ui_theme(target_theme)
            self._window.canvas.set_canvas_rgb(self._display_filter.get_canvas_rgb())

        mode = prefs.get("view_mode", "split")
        if mode in ("split", "full", "raw"):
            self._view_mode = mode
            if update_ui:
                self._window._current_view_mode = mode
                self._window.controls.set_view_mode(mode, emit=False)
                self._window._refresh_toggle_styles()

        ann_cfg = prefs.get("annotation")
        if isinstance(ann_cfg, dict) and ann_cfg:
            self._window.annotation_bar.restore_state(ann_cfg)
            self._window.canvas.set_annotation_settings(self._window.annotation_bar.get_settings())

        note_cfg = prefs.get("note_style")
        if isinstance(note_cfg, dict) and note_cfg:
            self._window.note_panel.restore_style_state(note_cfg)

    @staticmethod
    def _serialize_manual_points(
        points_map: dict[tuple[int, int], tuple[tuple[float, float], ...]],
    ) -> dict[str, list[list[float]]]:
        return {
            f"{page}:{sub}": [[round(float(x), 5), round(float(y), 5)] for x, y in pts]
            for (page, sub), pts in points_map.items()
            if len(pts) >= 2
        }

    @staticmethod
    def _deserialize_manual_points(
        raw_map: Any,
    ) -> dict[tuple[int, int], tuple[tuple[float, float], ...]]:
        restored: dict[tuple[int, int], tuple[tuple[float, float], ...]] = {}
        if not isinstance(raw_map, dict):
            return restored

        for key_str, raw_pts in raw_map.items():
            if not isinstance(key_str, str) or ":" not in key_str or not isinstance(raw_pts, list):
                continue
            parts = key_str.split(":", 1)
            if not (parts[0].isdigit() and parts[1].isdigit()):
                continue
            parsed_pts: list[tuple[float, float]] = []
            for item in raw_pts:
                if isinstance(item, (list, tuple)) and len(item) == 2:
                    try:
                        parsed_pts.append((float(item[0]), float(item[1])))
                    except (TypeError, ValueError):
                        pass
            if len(parsed_pts) >= 2:
                restored[(int(parts[0]), int(parts[1]))] = tuple(parsed_pts)
        return restored

    @staticmethod
    def _serialize_page_overrides(overrides: dict[int, dict[str, Any]]) -> dict[str, dict[str, Any]]:
        out: dict[str, dict[str, Any]] = {}
        for page_num, data in overrides.items():
            entry: dict[str, Any] = {}
            if data.get("rotation_cw") in (0, 90, 180, 270):
                entry["rotation_cw"] = data["rotation_cw"]
            if isinstance(data.get("rtl"), bool):
                entry["rtl"] = data["rtl"]
            if entry:
                out[str(page_num)] = entry
        return out

    @staticmethod
    def _deserialize_page_overrides(raw_map: Any) -> dict[int, dict[str, Any]]:
        restored: dict[int, dict[str, Any]] = {}
        if not isinstance(raw_map, dict):
            return restored

        for page_str, data in raw_map.items():
            if not isinstance(page_str, str) or not page_str.isdigit() or not isinstance(data, dict):
                continue
            entry: dict[str, Any] = {}
            rot = data.get("rotation_cw")
            if rot in (0, 90, 180, 270):
                entry["rotation_cw"] = rot
            rtl = data.get("rtl")
            if isinstance(rtl, bool):
                entry["rtl"] = rtl
            if entry:
                restored[int(page_str)] = entry
        return restored

    @staticmethod
    def _serialize_annotations(
        ann_map: dict[tuple[int, int, str], list[AnnotationStroke]],
    ) -> dict[str, list[dict[str, Any]]]:
        out: dict[str, list[dict[str, Any]]] = {}
        for (page, sub, mode), strokes in ann_map.items():
            if strokes:
                out[f"{page}:{sub}:{mode}"] = [s.to_dict() for s in strokes]
        return out

    @staticmethod
    def _deserialize_annotations(raw_map: Any) -> dict[tuple[int, int, str], list[AnnotationStroke]]:
        restored: dict[tuple[int, int, str], list[AnnotationStroke]] = {}
        if not isinstance(raw_map, dict):
            return restored

        for key_str, raw_list in raw_map.items():
            if not isinstance(key_str, str) or not isinstance(raw_list, list):
                continue
            parts = key_str.split(":")
            if len(parts) != 3 or not (parts[0].isdigit() and parts[1].isdigit()):
                continue
            mode = parts[2]
            if mode not in ("split", "full", "raw"):
                continue
            parsed = [s for item in raw_list if (s := AnnotationStroke.from_dict(item)) is not None]
            if parsed:
                restored[(int(parts[0]), int(parts[1]), mode)] = parsed
        return restored

    def _capture_current_book_prefs(self) -> dict[str, Any]:
        return {
            "display": copy.deepcopy(self._window.controls.get_display_settings()),
            "view_mode": self._view_mode,
            "annotation": copy.deepcopy(self._window.annotation_bar.export_state()),
            "note_style": copy.deepcopy(self._window.note_panel.export_style_state()),
        }

    def _schedule_persist_book_prefs(self, _payload: Any = None) -> None:
        if self._prefs_save_after_id is not None:
            try:
                self._window.after_cancel(self._prefs_save_after_id)
            except Exception:
                pass
        self._prefs_save_after_id = self._window.after(
            180, lambda: self._persist_settings(include_global_ui=False)
        )

    def _persist_settings(self, include_global_ui: bool = True) -> None:
        if self._prefs_save_after_id is not None:
            try:
                self._window.after_cancel(self._prefs_save_after_id)
            except Exception:
                pass
            self._prefs_save_after_id = None
        if include_global_ui:
            ui_state = self._window.export_ui_state()
            for key in GLOBAL_UI_KEYS:
                if key in ui_state:
                    self._global_ui[key] = ui_state[key]

        current_prefs = self._capture_current_book_prefs()
        self._last_book_prefs = copy.deepcopy(current_prefs)

        if self._book is not None:
            self._books_settings[self._book.book_id] = {
                "display": copy.deepcopy(current_prefs["display"]),
                "view_mode": current_prefs["view_mode"],
                "annotation": copy.deepcopy(current_prefs["annotation"]),
                "note_style": copy.deepcopy(current_prefs["note_style"]),
                "manual_points": self._serialize_manual_points(self._page_manual_points),
                "page_overrides": self._serialize_page_overrides(self._page_overrides),
                "annotations": self._serialize_annotations(self._page_annotations),
            }

        self._settings_store.save(
            {
                "global_ui": self._global_ui,
                "last_book_prefs": self._last_book_prefs,
                "books": self._books_settings,
            }
        )

    def _load_or_inherit_book_settings(self, book_id: str, splitter: SmartPageSplitter) -> bool:
        saved_entry = self._books_settings.get(book_id)
        has_saved = isinstance(saved_entry, dict)

        if has_saved:
            prefs = _sanitize_book_prefs(saved_entry, fallback=self._last_book_prefs)
            self._page_manual_points = self._deserialize_manual_points(saved_entry.get("manual_points"))
            self._page_overrides = self._deserialize_page_overrides(saved_entry.get("page_overrides"))
            self._page_annotations = self._deserialize_annotations(saved_entry.get("annotations"))

            for page_num, ov in self._page_overrides.items():
                if 1 <= page_num <= splitter.physical_page_count:
                    splitter.set_page_override(
                        page_num - 1,
                        rotation_cw=ov.get("rotation_cw"),
                        rtl=ov.get("rtl"),
                    )
        else:
            prefs = copy.deepcopy(self._last_book_prefs)
            self._page_manual_points = {}
            self._page_overrides = {}
            self._page_annotations = {}

        self._sync_filter_and_mode_from_prefs(prefs, update_ui=True)
        return has_saved

    def _connect_signals(self) -> None:
        w = self._window
        w.open_pdf_requested.connect(self.open_pdf)
        w.navigate_requested.connect(self.navigate)
        w.goto_page_requested.connect(self.goto_physical_page)
        w.view_mode_changed.connect(self.set_view_mode)
        w.split_edit_requested.connect(self.toggle_split_edit_mode)
        w.manual_split_points_applied.connect(self.apply_manual_split_points)
        w.manual_split_reset_requested.connect(self.reset_manual_split)
        w.split_edit_cancelled.connect(self.cancel_split_edit_mode)
        w.rotate_requested.connect(self.rotate_current_page)
        w.rtl_changed.connect(self.set_current_page_rtl)
        w.display_settings_changed.connect(self.update_display_settings)
        w.note_saved.connect(self.save_current_note)
        w.bookmark_requested.connect(self.add_bookmark)
        w.history_requested.connect(self.show_history)
        w.export_notes_requested.connect(self.export_notes)
        w.closing_requested.connect(self.shutdown)

        # Annotations
        w.annotation_stroke_added.connect(self.add_annotation_stroke)
        w.annotation_erase_requested.connect(self.erase_annotation_at)
        w.annotation_undo_requested.connect(self.undo_annotation)
        w.annotation_clear_page_requested.connect(self.clear_page_annotations)
        w.annotation_settings_changed.connect(self._schedule_persist_book_prefs)
        w.note_style_changed.connect(self._schedule_persist_book_prefs)
        w.text_region_selected.connect(self.handle_text_region_selected)

    # --- Book Lifecycle ---

    def open_initial_book(self, cli_pdf_path: Optional[str] = None) -> None:
        if cli_pdf_path and os.path.isfile(cli_pdf_path):
            self.open_pdf(cli_pdf_path)
            return

        recent = self._tracker.list_recent_books(limit=1)
        if recent and os.path.isfile(recent[0].file_path):
            self.open_pdf(recent[0].file_path)
        else:
            ocr_state = "فعال" if self._ocr_helper.is_tesseract_available else "غیرفعال (حالت امن)"
            self._window.show_status_message(f"آماده مطالعه  •  تشخیص خودکار OCR: {ocr_state}", 5000)

    def open_pdf(self, pdf_path: str) -> None:
        abs_path = os.path.abspath(pdf_path)
        if not os.path.isfile(abs_path):
            messagebox.showwarning("فایل یافت نشد", f"فایل زیر پیدا نشد:\n{abs_path}", parent=self._window)
            return

        self._window.close_text_selection_popup()
        if self._window.is_split_edit_mode:
            self._window.exit_split_edit_mode()

        self._persist_settings(include_global_ui=False)
        self._flush_active_book_state()
        self._close_current_splitter()

        try:
            splitter = SmartPageSplitter(
                abs_path,
                config=self._splitter_config,
                ocr_helper=self._ocr_helper,
            )
        except Exception as exc:
            messagebox.showerror(
                "خطا در باز کردن PDF",
                f"امکان باز کردن فایل وجود ندارد:\n{exc}",
                parent=self._window,
            )
            return

        if splitter.physical_page_count == 0:
            splitter.close()
            messagebox.showwarning("فایل خالی", "این فایل PDF هیچ صفحه‌ای ندارد.", parent=self._window)
            return

        self._splitter = splitter
        self._book = self._tracker.register_book(abs_path, total_pages=splitter.physical_page_count)
        self._physical_result = None
        self._active_split_result = None
        self._raw_display_image = None
        self._filtered_clean_image = None
        self._last_logged_pos = None

        restored_own = self._load_or_inherit_book_settings(self._book.book_id, splitter)
        self._persist_settings(include_global_ui=False)

        self._pdf_page = max(1, min(self._book.last_pdf_page, splitter.physical_page_count))
        self._sub_page = max(1, self._book.last_sub_page)
        self._window.set_book_title(self._book.title)

        self._render_current_physical_page(target_sub_page=self._sub_page)
        last_time = format_timestamp(self._book.last_opened_at, use_jalali=True)
        prefs_note = "تنظیمات اختصاصی بازیابی شد" if restored_own else "تنظیمات پیش‌فرض از کتاب قبلی اعمال شد"
        self._window.show_status_message(
            f"کتاب «{self._book.title}» باز شد  •  {prefs_note}  •  صفحه {self._pdf_page} ({last_time})",
            4500,
        )

    def _close_current_splitter(self) -> None:
        self._render_seq += 1
        self._preload_seq += 1
        self._is_rendering = False
        self._page_cache.clear()
        self._window.hide_loading()
        with self._render_lock:
            if self._splitter is not None:
                self._splitter.close()
                self._splitter = None

    def _cancel_history_timer(self) -> None:
        if self._history_after_id is not None:
            try:
                self._window.after_cancel(self._history_after_id)
            except Exception:
                pass
            self._history_after_id = None

    def _flush_active_book_state(self) -> None:
        if self._book is None or self._splitter is None or self._is_shut_down:
            return
        self._window.note_panel.flush_save()
        self._cancel_history_timer()
        self._log_reading_checkpoint()

    def shutdown(self) -> None:
        if self._is_shut_down:
            return
        self._persist_settings(include_global_ui=True)
        self._flush_active_book_state()
        self._close_current_splitter()
        self._tracker.close()
        self._is_shut_down = True

    # --- Navigation & Rendering ---

    def navigate(self, delta: int) -> None:
        if self._splitter is None:
            return

        self._window.close_text_selection_popup()
        if self._window.is_split_edit_mode:
            self._window.exit_split_edit_mode()

        if self._is_rendering or self._physical_result is None:
            if delta > 0 and self._pdf_page < self._splitter.physical_page_count:
                self._pdf_page += 1
                self._render_current_physical_page(target_sub_page=1)
            elif delta < 0 and self._pdf_page > 1:
                self._pdf_page -= 1
                self._render_current_physical_page(target_sub_page=-1)
            return

        total_subs = len(self._physical_result.book_pages)

        if delta > 0:
            if self._sub_page < total_subs:
                self._sub_page += 1
                self._activate_sub_page()
            elif self._pdf_page < self._splitter.physical_page_count:
                self._pdf_page += 1
                self._render_current_physical_page(target_sub_page=1)
            else:
                self._window.show_status_message("\u0628\u0647 \u0622\u062e\u0631\u06cc\u0646 \u0635\u0641\u062d\u0647 \u06a9\u062a\u0627\u0628 \u0631\u0633\u06cc\u062f\u06cc\u062f.", 2500)
        elif delta < 0:
            if self._sub_page > 1:
                self._sub_page -= 1
                self._activate_sub_page()
            elif self._pdf_page > 1:
                self._pdf_page -= 1
                self._render_current_physical_page(target_sub_page=-1)
            else:
                self._window.show_status_message("\u062f\u0631 \u0627\u0648\u0644\u06cc\u0646 \u0635\u0641\u062d\u0647 \u06a9\u062a\u0627\u0628 \u0647\u0633\u062a\u06cc\u062f.", 2500)

    def goto_physical_page(self, pdf_page: int, sub_page: int = 1) -> None:
        if self._splitter is None:
            return

        self._window.close_text_selection_popup()
        if self._window.is_split_edit_mode:
            self._window.exit_split_edit_mode()

        clamped_page = max(1, min(pdf_page, self._splitter.physical_page_count))
        if (not self._is_rendering) and clamped_page == self._pdf_page and self._physical_result is not None:
            total_subs = len(self._physical_result.book_pages)
            self._sub_page = max(1, min(sub_page, total_subs))
            self._activate_sub_page()
            return

        self._pdf_page = clamped_page
        self._render_current_physical_page(target_sub_page=sub_page)

    def _collect_sub_points_for_page(self, pdf_page: int) -> dict[int, tuple[tuple[float, float], ...]]:
        return {
            sub: pts
            for (p, sub), pts in self._page_manual_points.items()
            if p == pdf_page
        }

    def _make_page_cache_key(
        self,
        pdf_page: int,
        view_mode: str,
        sub_points: Optional[dict[int, tuple[tuple[float, float], ...]]],
    ) -> tuple[Any, ...]:
        pts_key = tuple(sorted(sub_points.items())) if sub_points else None
        ov = self._page_overrides.get(pdf_page)
        ov_key = (ov.get("rotation_cw"), ov.get("rtl")) if ov else None
        return (pdf_page, view_mode, pts_key, ov_key)

    def _store_in_page_cache(
        self,
        cache_key: tuple[Any, ...],
        result: PhysicalPageResult,
    ) -> None:
        self._page_cache[cache_key] = result
        self._page_cache.move_to_end(cache_key)
        while len(self._page_cache) > self._page_cache_max:
            self._page_cache.popitem(last=False)

    def _schedule_preload(self) -> None:
        if self._splitter is None or self._is_shut_down:
            return

        self._preload_seq += 1
        preload_id = self._preload_seq
        req_id = self._render_seq
        splitter = self._splitter
        cur_page = self._pdf_page
        view_mode = self._view_mode
        total_pages = splitter.physical_page_count

        targets = [p for p in (cur_page + 1, cur_page - 1, cur_page + 2) if 1 <= p <= total_pages]
        if not targets:
            return

        # Snapshot per-target params on UI thread
        jobs: list[tuple[int, Optional[dict[int, tuple[tuple[float, float], ...]]], tuple[Any, ...]]] = []
        for p in targets:
            sp = self._collect_sub_points_for_page(p) if view_mode == "split" else None
            ck = self._make_page_cache_key(p, view_mode, sp)
            if ck not in self._page_cache:
                jobs.append((p, sp, ck))

        if not jobs:
            return

        def _preload_worker() -> None:
            for p, sp, ck in jobs:
                if (
                    preload_id != self._preload_seq
                    or req_id != self._render_seq
                    or self._is_shut_down
                    or self._splitter is not splitter
                ):
                    return
                result: Optional[PhysicalPageResult] = None
                with self._render_lock:
                    if (
                        preload_id != self._preload_seq
                        or req_id != self._render_seq
                        or self._is_shut_down
                        or self._splitter is not splitter
                    ):
                        return
                    try:
                        result = splitter.process_physical_page(
                            pdf_index=p - 1,
                            force_full_page=(view_mode == "full"),
                            raw_pdf_page=(view_mode == "raw"),
                            manual_points_by_sub=sp,
                        )
                    except Exception:
                        continue

                if result is not None and not self._is_shut_down and self._splitter is splitter:
                    try:
                        self._window.after(
                            0,
                            lambda k=ck, r=result, s=splitter: (
                                self._store_in_page_cache(k, r)
                                if (not self._is_shut_down and self._splitter is s)
                                else None
                            ),
                        )
                    except Exception:
                        return

        threading.Thread(target=_preload_worker, daemon=True).start()

    def _render_current_physical_page(self, target_sub_page: int = 1) -> None:
        if self._splitter is None:
            return

        self._render_seq += 1
        req_id = self._render_seq

        splitter = self._splitter
        pdf_page = self._pdf_page
        view_mode = self._view_mode
        sub_points = (
            self._collect_sub_points_for_page(pdf_page)
            if view_mode == "split"
            else None
        )
        cache_key = self._make_page_cache_key(pdf_page, view_mode, sub_points)

        cached = self._page_cache.get(cache_key)
        if cached is not None:
            self._page_cache.move_to_end(cache_key)
            self._is_rendering = False
            self._window.hide_loading()
            self._physical_result = cached
            total_subs = len(cached.book_pages)
            self._sub_page = total_subs if target_sub_page < 0 else max(1, min(target_sub_page, total_subs))
            self._activate_sub_page()
            self._schedule_preload()
            return

        self._is_rendering = True
        self._window.set_page_number_preview(pdf_page)
        self._window.show_loading(f"\u062f\u0631 \u062d\u0627\u0644 \u0628\u0627\u0631\u06af\u0630\u0627\u0631\u06cc \u0635\u0641\u062d\u0647 {pdf_page}...")

        def _worker() -> None:
            result = None
            err: Optional[Exception] = None
            with self._render_lock:
                if req_id != self._render_seq or self._is_shut_down or self._splitter is not splitter:
                    return
                try:
                    result = splitter.process_physical_page(
                        pdf_index=pdf_page - 1,
                        force_full_page=(view_mode == "full"),
                        raw_pdf_page=(view_mode == "raw"),
                        manual_points_by_sub=sub_points,
                    )
                except Exception as exc:
                    err = exc

            if req_id != self._render_seq or self._is_shut_down:
                return
            try:
                self._window.after(
                    0,
                    lambda: self._on_physical_page_rendered(
                        req_id, splitter, pdf_page, target_sub_page, cache_key, result, err
                    ),
                )
            except Exception:
                pass

        threading.Thread(target=_worker, daemon=True).start()

    def _on_physical_page_rendered(
        self,
        req_id: int,
        splitter: SmartPageSplitter,
        pdf_page: int,
        target_sub_page: int,
        cache_key: tuple[Any, ...],
        result: Optional[PhysicalPageResult],
        err: Optional[Exception],
    ) -> None:
        if req_id != self._render_seq or self._is_shut_down or self._splitter is not splitter:
            return

        self._is_rendering = False
        self._window.hide_loading()

        if err is not None or result is None:
            self._window.show_status_message(f"\u062e\u0637\u0627 \u062f\u0631 \u067e\u0631\u062f\u0627\u0632\u0634 \u0635\u0641\u062d\u0647 {pdf_page}: {err}", 5000)
            return

        self._store_in_page_cache(cache_key, result)
        self._physical_result = result
        total_subs = len(result.book_pages)
        if target_sub_page < 0:
            self._sub_page = total_subs
        else:
            self._sub_page = max(1, min(target_sub_page, total_subs))

        self._activate_sub_page()
        self._schedule_preload()

    def _activate_sub_page(self) -> None:
        if self._physical_result is None or self._splitter is None or self._book is None:
            return

        book_pages = self._physical_result.book_pages
        total_subs = len(book_pages)
        idx = max(0, min(self._sub_page - 1, total_subs - 1))

        self._active_split_result = book_pages[idx]
        self._raw_display_image = self._active_split_result.side_by_side

        # Precompute clean text-line geometry once per page for instant live Smart-Line snapping
        self._window.canvas.set_smart_line_source(self._raw_display_image)
        is_two_col = (
            self._view_mode == "split"
            and self._active_split_result is not None
            and len(self._active_split_result.pieces) == 2
        )
        text_lines = self._detect_page_text_lines(self._raw_display_image, is_two_col=is_two_col)
        self._window.canvas.set_text_lines(text_lines, rtl=self._physical_result.meta.rtl)
        self._apply_display_filter_and_show()

        status_fa = STATUS_LABELS_FA.get(self._active_split_result.status, self._active_split_result.status)
        meta = self._physical_result.meta
        self._window.set_page_metadata(
            pdf_page=self._pdf_page,
            total_pages=self._splitter.physical_page_count,
            sub_page=self._sub_page,
            total_sub_pages=total_subs,
            split_status=status_fa,
            rotation_cw=meta.rotation_cw,
            rtl=meta.rtl,
        )

        note = self._tracker.get_note(self._book.book_id, self._pdf_page, self._sub_page)
        if note is not None:
            updated_str = format_timestamp(note.updated_at, use_jalali=True)
            self._window.set_note_text(note.content, updated_label=updated_str)
        else:
            self._window.set_note_text("", updated_label="")

        self._tracker.save_progress(
            self._book.book_id,
            pdf_page=self._pdf_page,
            sub_page=self._sub_page,
            log_history=False,
        )
        self._cancel_history_timer()
        self._history_after_id = self._window.after(self.HISTORY_LOG_DELAY_MS, self._log_reading_checkpoint)

    def _apply_display_filter_and_show(self) -> None:
        canvas_rgb = self._display_filter.get_canvas_rgb()
        if self._window.is_split_edit_mode and self._active_split_result is not None:
            filtered_full = self._display_filter.apply(self._active_split_result.single_page)
            self._window.update_split_edit_image(filtered_full, canvas_rgb)
            return

        if self._raw_display_image is None:
            return
        self._filtered_clean_image = self._display_filter.apply(self._raw_display_image)
        self._composite_and_show_page()

    def _current_annotation_key(self) -> tuple[int, int, str]:
        return (self._pdf_page, self._sub_page, self._view_mode)

    def _composite_and_show_page(self) -> None:
        """Composites active page strokes onto the cached filtered image without re-running filters."""
        if self._filtered_clean_image is None:
            return
        canvas_rgb = self._display_filter.get_canvas_rgb()
        strokes = self._page_annotations.get(self._current_annotation_key(), [])
        if strokes:
            is_dark = self._display_filter.config.preset in DARK_PRESETS
            composited = AnnotationRenderer.render_onto_image(
                self._filtered_clean_image,
                strokes,
                is_dark_theme=is_dark,
            )
        else:
            composited = self._filtered_clean_image
        self._window.set_page_image(composited, canvas_rgb)

    # --- PDF Annotations (Highlighter / Marker / Eraser / Undo) ---

    def add_annotation_stroke(self, stroke: AnnotationStroke) -> None:
        if self._book is None or self._filtered_clean_image is None:
            return
        key = self._current_annotation_key()
        self._page_annotations.setdefault(key, []).append(stroke)
        self._composite_and_show_page()
        self._persist_settings(include_global_ui=False)

    def erase_annotation_at(self, norm_x: float, norm_y: float) -> None:
        if self._book is None or self._filtered_clean_image is None:
            return
        key = self._current_annotation_key()
        strokes = self._page_annotations.get(key)
        if not strokes:
            return
        hit_idx = AnnotationRenderer.hit_test_index(strokes, norm_x, norm_y)
        if hit_idx is None:
            return
        strokes.pop(hit_idx)
        if not strokes:
            self._page_annotations.pop(key, None)
        self._composite_and_show_page()
        self._persist_settings(include_global_ui=False)

    def undo_annotation(self) -> None:
        if self._book is None:
            return
        key = self._current_annotation_key()
        strokes = self._page_annotations.get(key)
        if not strokes:
            self._window.show_status_message("خطی برای بازگشت روی این صفحه وجود ندارد.", 2000)
            return
        strokes.pop()
        if not strokes:
            self._page_annotations.pop(key, None)
        self._composite_and_show_page()
        self._persist_settings(include_global_ui=False)
        self._window.show_status_message("آخرین خط‌کشی / هایلایت حذف شد.", 2000)

    def clear_page_annotations(self) -> None:
        if self._book is None:
            return
        key = self._current_annotation_key()
        strokes = self._page_annotations.get(key)
        if not strokes:
            self._window.show_status_message("این صفحه هیچ هایلایت یا خط‌کشی ندارد.", 2000)
            return
        if len(strokes) >= 3:
            confirmed = messagebox.askyesno(
                "پاک کردن حاشیه‌نویسی صفحه",
                f"آیا از حذف تمام {len(strokes)} مورد هایلایت و خط‌کشی این صفحه مطمئن هستید؟",
                parent=self._window,
            )
            if not confirmed:
                return
        self._page_annotations.pop(key, None)
        self._composite_and_show_page()
        self._persist_settings(include_global_ui=False)
        self._window.show_status_message("تمام هایلایت‌ها و خط‌کشی‌های این صفحه پاک شد.", 2500)


    @staticmethod
    def _detect_page_text_lines(
        img: Image.Image,
        is_two_col: bool,
    ) -> list[tuple[int, float, float, float, float]]:
        """Fast numpy line detector returning (col_id, nx0, ny0, nx1, ny1) per text line."""
        w, h = img.size
        if w < 40 or h < 40:
            return []
        gray = np.asarray(img.convert("L"), dtype=np.float32)
        if is_two_col:
            mid = w // 2
            gap_pad = max(14, int(w * 0.015))
            cols = [(0, 0, max(1, mid - gap_pad)), (1, min(w - 1, mid + gap_pad), w)]
        else:
            cols = [(0, 0, w)]

        lines: list[tuple[int, float, float, float, float]] = []
        for col_id, cx0, cx1 in cols:
            sub = gray[:, cx0:cx1]
            if sub.size == 0:
                continue
            thresh = min(float(sub.mean()) - 15.0, 215.0)
            ink = sub < thresh
            row_ink = ink.mean(axis=1)
            active = row_ink > max(0.008, float(row_ink.mean()) * 0.25)

            in_band = False
            start = 0
            raw_bands: list[tuple[int, int]] = []
            for y, val in enumerate(active):
                if val and not in_band:
                    start = y
                    in_band = True
                elif not val and in_band:
                    if (y - start) >= 6:
                        raw_bands.append((start, y))
                    in_band = False
            if in_band and (h - start) >= 6:
                raw_bands.append((start, h))

            # Merge tiny vertical gaps (e.g. Persian dots/diacritics above/below letters)
            merged: list[tuple[int, int]] = []
            max_dot_gap = max(4, int(h * 0.005))
            for b0, b1 in raw_bands:
                if merged and (b0 - merged[-1][1]) <= max_dot_gap:
                    merged[-1] = (merged[-1][0], b1)
                else:
                    merged.append((b0, b1))

            for y0, y1 in merged:
                bh = y1 - y0
                if bh < 8 or bh > int(h * 0.14):
                    continue
                col_mask = ink[y0:y1, :].any(axis=0)
                xs = np.flatnonzero(col_mask)
                if xs.size < 4:
                    continue
                lx0 = max(cx0, cx0 + int(xs[0]) - 6)
                lx1 = min(cx1, cx0 + int(xs[-1]) + 6)
                py0 = max(0, y0 - 3)
                py1 = min(h, y1 + 3)
                lines.append((col_id, lx0 / float(w), py0 / float(h), lx1 / float(w), py1 / float(h)))
        return lines

    def handle_text_region_selected(
        self,
        norm_rects: list[tuple[float, float, float, float]],
        screen_pos: tuple[int, int],
    ) -> None:
        if self._raw_display_image is None or ketab_engine is None or not norm_rects:
            return

        w, h = self._raw_display_image.size
        crops: list[tuple[Image.Image, bool]] = []
        for nx0, ny0, nx1, ny1 in norm_rects:
            x0 = max(0, min(w - 2, int(round(nx0 * w)) - 3))
            x1 = max(x0 + 2, min(w, int(round(nx1 * w)) + 3))
            y0 = max(0, min(h - 2, int(round(ny0 * h)) - 3))
            y1 = max(y0 + 2, min(h, int(round(ny1 * h)) + 3))
            crop = self._raw_display_image.crop((x0, y0, x1, y1)).convert("RGB")
            use_split = len(norm_rects) == 1 and (y1 - y0) > int(h * 0.09)
            crops.append((crop, use_split))

        self._ocr_sel_seq += 1
        seq_id = self._ocr_sel_seq
        self._window.notify_cat_event("ocr_start")
        popup = self._window.show_text_selection_popup(
            screen_pos=screen_pos,
            on_action=self._handle_selected_text_action,
        )

        def _ocr_worker() -> None:
            parts: list[str] = []
            err_msg: Optional[str] = None
            try:
                for crop_img, use_split in crops:
                    raw_txt = ketab_engine.read_image(crop_img, split=use_split)
                    cleaned = " ".join(ln.strip() for ln in (raw_txt or "").splitlines() if ln.strip())
                    if cleaned:
                        parts.append(cleaned)
            except Exception as exc:
                err_msg = f"خطا در خواندن متن: {exc}"
            if seq_id != self._ocr_sel_seq or self._is_shut_down:
                return
            extracted = " ".join(parts).strip()
            try:
                self._window.after(
                    0,
                    lambda: popup.set_error(err_msg) if err_msg else popup.set_extracted_text(extracted),
                )
            except Exception:
                pass

        threading.Thread(target=_ocr_worker, daemon=True).start()

    def _handle_selected_text_action(self, action: str, text: str) -> None:
        book_title = self._book.title if self._book is not None else "کتاب"
        quoted = f"«{text}» — ({book_title}، ص {self._pdf_page})"
        if action == "copy":
            self._window.clipboard_clear()
            self._window.clipboard_append(text)
            self._window.update()
            self._window.show_status_message("متن انتخاب‌شده کپی شد (copy).", 2500)
        elif action == "quote":
            self._window.ensure_notes_open_for_quote(min_height=250)
            self._window.note_panel.append_quote(text)
            self._window.show_status_message("نقل‌قول در یادداشت درج شد؛ می‌توانید زیر آن حاشیه‌نویسی کنید (quote).", 3200)
        elif action == "note":
            if not self._window._notes_visible:
                self._window.set_notes_visible(True)
            self._window.note_panel.append_text(text, trailing_newline=True, focus_after=True)
            self._window.show_status_message("متن به یادداشت اضافه شد (note).", 2800)
        self._window.notify_cat_event("ocr_action", action=action)

    # --- Interactive Visual Split Editor ---

    def toggle_split_edit_mode(self) -> None:
        if self._splitter is None or self._active_split_result is None:
            self._window.show_status_message("ابتدا یک فایل PDF باز کنید.", 3000)
            return

        if self._window.is_split_edit_mode:
            self.cancel_split_edit_mode()
            return

        key = (self._pdf_page, self._sub_page)
        saved_pts = self._page_manual_points.get(key)
        if saved_pts:
            initial_points = list(saved_pts)
        else:
            y_ratio = (
                self._active_split_result.split_ratio
                if self._active_split_result.split_ratio is not None
                else 0.50
            )
            initial_points = [(0.0, y_ratio), (1.0, y_ratio)]

        filtered_single = self._display_filter.apply(self._active_split_result.single_page)
        canvas_rgb = self._display_filter.get_canvas_rgb()
        self._window.enter_split_edit_mode(filtered_single, canvas_rgb, initial_points)
        self._window.show_status_message(
            "حالت تنظیم خط برش فعال است • نقاط را برای برش اریب و مستطیل وسط را برای جابه‌جایی صاف بکشید.",
            5000,
        )

    def apply_manual_split_points(self, points: list[tuple[float, float]]) -> None:
        if self._splitter is None or len(points) < 2:
            return

        self._page_manual_points[(self._pdf_page, self._sub_page)] = tuple(
            (float(x), float(y)) for x, y in points
        )
        self._window.exit_split_edit_mode()
        self._view_mode = "split"
        self._window._current_view_mode = "split"
        self._window.controls.set_view_mode("split", emit=False)
        self._window._refresh_toggle_styles()
        self._persist_settings(include_global_ui=False)
        self._render_current_physical_page(target_sub_page=self._sub_page)
        self._window.show_status_message(f"برش دستی با {len(points)} نقطه برای این کتاب ذخیره و اعمال شد.", 3000)

    def cancel_split_edit_mode(self) -> None:
        if not self._window.is_split_edit_mode:
            return
        self._window.exit_split_edit_mode()
        self._apply_display_filter_and_show()
        self._window.show_status_message("ویرایش خط برش لغو شد.", 2000)

    def reset_manual_split(self) -> None:
        if self._splitter is None:
            return

        key = (self._pdf_page, self._sub_page)
        had_manual = key in self._page_manual_points
        self._page_manual_points.pop(key, None)

        self._window.close_text_selection_popup()
        if self._window.is_split_edit_mode:
            self._window.exit_split_edit_mode()

        self._view_mode = "split"
        self._window._current_view_mode = "split"
        self._window.controls.set_view_mode("split", emit=False)
        self._window._refresh_toggle_styles()
        self._persist_settings(include_global_ui=False)
        self._render_current_physical_page(target_sub_page=self._sub_page)
        msg = "خط برش این صفحه به حالت هوشمند خودکار بازگشت." if had_manual else "این صفحه در حالت برش هوشمند خودکار است."
        self._window.show_status_message(msg, 2500)

    # --- Split, Orientation & Display Controls ---

    def set_view_mode(self, mode: str) -> None:
        if mode not in ("split", "full", "raw"):
            return
        self._window.close_text_selection_popup()
        if self._window.is_split_edit_mode:
            self._window.exit_split_edit_mode()
        self._view_mode = mode  # type: ignore[assignment]
        self._persist_settings(include_global_ui=False)
        if self._splitter is not None:
            self._render_current_physical_page(target_sub_page=self._sub_page)

    def rotate_current_page(self) -> None:
        if self._splitter is None or self._physical_result is None:
            return

        self._window.close_text_selection_popup()
        if self._window.is_split_edit_mode:
            self._window.exit_split_edit_mode()

        current_rot = self._physical_result.meta.rotation_cw
        next_rot: RotationAngle = ((current_rot + 90) % 360)  # type: ignore[assignment]
        self._splitter.set_page_override(self._pdf_page - 1, rotation_cw=next_rot)

        ov = self._page_overrides.setdefault(self._pdf_page, {})
        ov["rotation_cw"] = next_rot
        self._persist_settings(include_global_ui=False)

        self._render_current_physical_page(target_sub_page=1)
        self._window.show_status_message(f"چرخش صفحه {self._pdf_page} به {next_rot}° تغییر کرد و ذخیره شد.", 2500)

    def set_current_page_rtl(self, rtl: bool) -> None:
        if self._splitter is None:
            return

        self._splitter.set_page_override(self._pdf_page - 1, rtl=rtl)
        ov = self._page_overrides.setdefault(self._pdf_page, {})
        ov["rtl"] = rtl
        self._persist_settings(include_global_ui=False)

        self._render_current_physical_page(target_sub_page=self._sub_page)
        self._window.show_status_message(
            f"جهت صفحه {self._pdf_page}: {'فارسی (راست به چپ)' if rtl else 'انگلیسی (چپ به راست)'}",
            2500,
        )

    def update_display_settings(self, cfg: dict) -> None:
        self._display_filter.update_config(
            preset=cfg.get("preset"),
            brightness=cfg.get("brightness"),
            contrast=cfg.get("contrast"),
            warmth=cfg.get("warmth"),
            sharpness=cfg.get("sharpness"),
        )
        self._apply_display_filter_and_show()
        self._persist_settings(include_global_ui=False)

    # --- Notes, History, Bookmarks & Summary Export ---

    def save_current_note(self, text: str) -> None:
        if self._book is None or self._is_shut_down:
            return
        self._tracker.save_note(
            book_id=self._book.book_id,
            pdf_page=self._pdf_page,
            sub_page=self._sub_page,
            content=text,
        )

    def _log_reading_checkpoint(self) -> None:
        self._history_after_id = None
        if self._book is None or self._is_shut_down:
            return
        pos = (self._book.book_id, self._pdf_page, self._sub_page)
        if pos == self._last_logged_pos:
            return

        self._tracker.save_progress(
            book_id=self._book.book_id,
            pdf_page=self._pdf_page,
            sub_page=self._sub_page,
            log_history=True,
        )
        self._last_logged_pos = pos

    def add_bookmark(self, label: str) -> None:
        if self._book is None:
            self._window.show_status_message("ابتدا یک فایل PDF باز کنید.", 3000)
            return

        self._tracker.add_bookmark(
            book_id=self._book.book_id,
            pdf_page=self._pdf_page,
            sub_page=self._sub_page,
            label=label,
        )
        self._window.show_status_message(f"صفحه {self._pdf_page} با تاریخ امروز نشانه‌گذاری شد.", 3000)
        self._window.notify_cat_event("bookmark")

    def show_history(self) -> None:
        if self._book is None:
            self._window.show_status_message("ابتدا یک فایل PDF باز کنید.", 3000)
            return

        raw_entries = self._tracker.get_history(self._book.book_id, limit=60)
        view_items = [
            HistoryViewItem(
                pdf_page=entry.pdf_page,
                sub_page=entry.sub_page,
                label=entry.label,
                is_bookmark=entry.is_bookmark,
                formatted_time=format_timestamp(entry.saved_at, use_jalali=True),
            )
            for entry in raw_entries
        ]
        self._window.show_history_dialog(
            entries=view_items,
            on_jump=lambda page, sub: self.goto_physical_page(page, sub),
        )

    def export_notes(self, fmt: str) -> None:
        if self._book is None:
            self._window.show_status_message("ابتدا یک فایل PDF باز کنید.", 3000)
            return

        self._window.note_panel.flush_save()
        if fmt not in ("md", "txt", "html"):
            return

        export_fmt: ExportFormat = fmt  # type: ignore[assignment]
        filetypes_map = {
            "html": [("HTML Document", "*.html")],
            "md": [("Markdown Document", "*.md")],
            "txt": [("Text Document", "*.txt")],
        }
        out_path = filedialog.asksaveasfilename(
            parent=self._window,
            title="ذخیره فایل خلاصه یادداشت‌ها",
            initialfile=f"{self._book.title}_summary.{export_fmt}",
            defaultextension=f".{export_fmt}",
            filetypes=filetypes_map[export_fmt],
        )
        if not out_path:
            return

        try:
            saved_path = self._tracker.export_notes(
                book_id=self._book.book_id,
                output_path=out_path,
                fmt=export_fmt,
                use_jalali=True,
            )
        except Exception as exc:
            messagebox.showerror("خطا در خروجی خلاصه", str(exc), parent=self._window)
            return

        self._window.show_status_message(f"خلاصه یادداشت‌ها ذخیره شد: {saved_path}", 5000)
        if messagebox.askyesno(
            "خروجی با موفقیت ذخیره شد",
            f"فایل خلاصه یادداشت‌ها در مسیر زیر ذخیره شد:\n{saved_path}\n\nآیا می‌خواهید فایل را الان باز کنید؟",
            parent=self._window,
        ):
            _open_path_in_os(saved_path)


def main() -> int:
    window = ReaderMainWindow()
    controller = ReaderController(window)

    if controller.should_start_maximized:
        window.maximize()

    cli_pdf = sys.argv[1] if len(sys.argv) > 1 else None
    window.after(80, lambda: controller.open_initial_book(cli_pdf))

    window.mainloop()
    return 0


if __name__ == "__main__":
    sys.exit(main())