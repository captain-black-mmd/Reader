from __future__ import annotations

import ctypes
import math
import os
import re
import sys
import tkinter as tk
from dataclasses import dataclass
from tkinter import filedialog, simpledialog, ttk
from typing import Any, Callable, Literal, Optional, Sequence

from PIL import Image, ImageDraw, ImageTk

from loading_overlay import PageLoadingOverlay

from annotation_canvas import CanvasAnnotationController
from annotations import AnnotationBar
from rich_notes import NotePanel
import cat_mode

ViewMode = Literal["split", "full", "raw"]
_PERSIAN_ARABIC_DIGITS = (
    "\u06f0\u06f1\u06f2\u06f3\u06f4\u06f5\u06f6\u06f7\u06f8\u06f9"
    "\u0660\u0661\u0662\u0663\u0664\u0665\u0666\u0667\u0668\u0669"
)
_PERSIAN_DIGIT_TRANS = str.maketrans(_PERSIAN_ARABIC_DIGITS, "01234567890123456789")
NotePosition = Literal["bottom", "top"]
UIThemeName = Literal["light", "sepia", "green_day", "dark", "warm_night", "green_night"]


@dataclass(frozen=True)
class HistoryViewItem:
    pdf_page: int
    sub_page: int
    label: str
    is_bookmark: bool
    formatted_time: str


class Event:
    """Lightweight observer signal without external dependencies."""

    def __init__(self) -> None:
        self._handlers: list[Callable[..., None]] = []

    def connect(self, handler: Callable[..., None]) -> None:
        if handler not in self._handlers:
            self._handlers.append(handler)

    def emit(self, *args: Any, **kwargs: Any) -> None:
        for handler in list(self._handlers):
            handler(*args, **kwargs)


THEME_PALETTES: dict[UIThemeName, dict[str, str]] = {
    # Warm Alabaster (Day / Original / E-Ink)
    "light": {
        "is_dark": "0",
        "bg": "#F5F4F0",
        "surface": "#FAF9F6",
        "surface_alt": "#EFECE6",
        "card": "#FCFBF8",
        "border": "#E2DFD7",
        "text": "#23211E",
        "muted": "#6F6A62",
        "icon": "#4E4A44",
        "accent": "#2F5D8C",
        "accent_hover": "#254A70",
        "accent_fg": "#FFFFFF",
        "checked_bg": "#E2EAF2",
        "hover_bg": "#EDEAE3",
        "input_bg": "#FFFFFF",
        "select_bg": "#2F5D8C",
        "select_fg": "#FFFFFF",
        "track": "#D4D0C7",
        "split_line": "#2F5D8C",
        "split_halo": "#FAF9F6",
        "success": "#2E7D5B",
        "warn": "#B7791F",
    },
    # Kindle Parchment (Sepia)
    "sepia": {
        "is_dark": "0",
        "bg": "#EAE3D6",
        "surface": "#F0EAE0",
        "surface_alt": "#E5DDD0",
        "card": "#F4EFE6",
        "border": "#D6CCBC",
        "text": "#2B241E",
        "muted": "#6E6154",
        "icon": "#4F4236",
        "accent": "#8C5A3C",
        "accent_hover": "#73482F",
        "accent_fg": "#FAF6EF",
        "checked_bg": "#E6D6C5",
        "hover_bg": "#E2D9CA",
        "input_bg": "#F8F4EC",
        "select_bg": "#8C5A3C",
        "select_fg": "#FAF6EF",
        "track": "#CCC0AD",
        "split_line": "#8C5A3C",
        "split_halo": "#F8F4EC",
        "success": "#3D7A4F",
        "warn": "#A16207",
    },
    # Eye-Care Green Day
    "green_day": {
        "is_dark": "0",
        "bg": "#DAE5DA",
        "surface": "#E2ECE2",
        "surface_alt": "#D4E1D4",
        "card": "#E6EFE6",
        "border": "#C2D1C2",
        "text": "#1E2B22",
        "muted": "#55685B",
        "icon": "#3B5041",
        "accent": "#2E6F52",
        "accent_hover": "#235840",
        "accent_fg": "#F4FAF6",
        "checked_bg": "#CBE0D3",
        "hover_bg": "#D1DFD1",
        "input_bg": "#EDF5ED",
        "select_bg": "#2E6F52",
        "select_fg": "#F4FAF6",
        "track": "#B7C8B7",
        "split_line": "#2E6F52",
        "split_halo": "#EDF5ED",
        "success": "#2E6F52",
        "warn": "#9A6B25",
    },
    # Nord / Slate Dark
    "dark": {
        "is_dark": "1",
        "bg": "#14171D",
        "surface": "#181C24",
        "surface_alt": "#1F242E",
        "card": "#1C2029",
        "border": "#2A303D",
        "text": "#D8DEE9",
        "muted": "#828D9F",
        "icon": "#AAB4C5",
        "accent": "#6B93C8",
        "accent_hover": "#82A7D6",
        "accent_fg": "#0F131A",
        "checked_bg": "#223045",
        "hover_bg": "#232935",
        "input_bg": "#12151B",
        "select_bg": "#5E81AC",
        "select_fg": "#ECEFF4",
        "track": "#2F3645",
        "split_line": "#6B93C8",
        "split_halo": "#14171D",
        "success": "#6BA888",
        "warn": "#D4A959",
    },
    # Espresso Dark (Warm Night)
    "warm_night": {
        "is_dark": "1",
        "bg": "#171412",
        "surface": "#1D1A17",
        "surface_alt": "#25211D",
        "card": "#211E1B",
        "border": "#322D28",
        "text": "#DDD3C6",
        "muted": "#968B7E",
        "icon": "#BFB4A6",
        "accent": "#C88A4B",
        "accent_hover": "#D99E62",
        "accent_fg": "#171412",
        "checked_bg": "#34271B",
        "hover_bg": "#2A2520",
        "input_bg": "#151210",
        "select_bg": "#B87B3E",
        "select_fg": "#171412",
        "track": "#3A342E",
        "split_line": "#C88A4B",
        "split_halo": "#171412",
        "success": "#6EA87A",
        "warn": "#D6A04C",
    },
    # Eye-Care Green Night
    "green_night": {
        "is_dark": "1",
        "bg": "#121814",
        "surface": "#161E19",
        "surface_alt": "#1C2620",
        "card": "#1A231D",
        "border": "#28352D",
        "text": "#CEDBD2",
        "muted": "#7F9386",
        "icon": "#A5B8AC",
        "accent": "#5F9E7D",
        "accent_hover": "#74B392",
        "accent_fg": "#101612",
        "checked_bg": "#1F3429",
        "hover_bg": "#202C25",
        "input_bg": "#101612",
        "select_bg": "#4F8A6B",
        "select_fg": "#101612",
        "track": "#2C3B32",
        "split_line": "#5F9E7D",
        "split_halo": "#121814",
        "success": "#66B38A",
        "warn": "#C9A457",
    },
}


def preset_to_ui_theme(preset: str) -> UIThemeName:
    """Maps a reading display preset to its matching cohesive window theme."""
    if preset == "warm_night":
        return "warm_night"
    if preset == "dark":
        return "dark"
    if preset == "sepia":
        return "sepia"
    if preset == "green_day":
        return "green_day"
    if preset == "green_night":
        return "green_night"
    return "light"


def apply_windows_titlebar_style(
    window: tk.Misc,
    dark: bool,
    caption_hex: str,
    text_hex: str,
    border_hex: str,
) -> None:
    """Styles the native Windows 10/11 title bar to eliminate the default white top bar."""
    if sys.platform != "win32":
        return
    try:
        window.update_idletasks()
        hwnd = ctypes.windll.user32.GetParent(window.winfo_id()) or window.winfo_id()
        dwmapi = ctypes.windll.dwmapi

        def to_colorref(hex_str: str) -> ctypes.c_int:
            h = hex_str.lstrip("#")
            r, g, b = int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
            return ctypes.c_int(r | (g << 8) | (b << 16))

        dark_val = ctypes.c_int(1 if dark else 0)
        for attr in (20, 19):  # DWMWA_USE_IMMERSIVE_DARK_MODE (Win11 / Win10)
            dwmapi.DwmSetWindowAttribute(hwnd, attr, ctypes.byref(dark_val), ctypes.sizeof(dark_val))

        cap_ref = to_colorref(caption_hex)
        txt_ref = to_colorref(text_hex)
        brd_ref = to_colorref(border_hex)
        dwmapi.DwmSetWindowAttribute(hwnd, 35, ctypes.byref(cap_ref), ctypes.sizeof(cap_ref))  # CAPTION_COLOR
        dwmapi.DwmSetWindowAttribute(hwnd, 36, ctypes.byref(txt_ref), ctypes.sizeof(txt_ref))  # TEXT_COLOR
        dwmapi.DwmSetWindowAttribute(hwnd, 34, ctypes.byref(brd_ref), ctypes.sizeof(brd_ref))  # BORDER_COLOR
    except Exception:
        pass


class IconFactory:
    """Generates crisp supersampled monochrome vector icons using Pillow."""

    _cache: dict[tuple[str, str, int, int], ImageTk.PhotoImage] = {}
    _cat_stage: int = 0

    @classmethod
    def set_cat_stage(cls, stage: int) -> None:
        cls._cat_stage = max(0, min(2, int(stage)))

    @classmethod
    def get(cls, name: str, color_hex: str, size: int = 17) -> ImageTk.PhotoImage:
        key = (name, color_hex, size, cls._cat_stage)
        cached = cls._cache.get(key)
        if cached is not None:
            return cached

        scale = 4
        dim = size * scale
        img = Image.new("RGBA", (dim, dim), (0, 0, 0, 0))
        d = ImageDraw.Draw(img)

        def pt(x: float, y: float) -> tuple[float, float]:
            return (x / 24.0 * dim, y / 24.0 * dim)

        w = max(2, int(round(1.9 / 24.0 * dim)))
        c = color_hex

        if cls._cat_stage > 0 and cat_mode.draw_cat_icon(d, name, pt, dim, w, c, stage=cls._cat_stage):
            pass
        elif name == "open":
            d.rounded_rectangle([pt(2.5, 6), pt(21.5, 19.5)], radius=2.2 * dim / 24, outline=c, width=w)
            d.line([pt(2.5, 10), pt(21.5, 10)], fill=c, width=w)
            d.line([pt(4, 6), pt(5.5, 4), pt(10, 4), pt(11.5, 6)], fill=c, width=w)
        elif name == "prev":
            d.line([pt(9.5, 5.5), pt(16, 12), pt(9.5, 18.5)], fill=c, width=w)
        elif name == "next":
            d.line([pt(14.5, 5.5), pt(8, 12), pt(14.5, 18.5)], fill=c, width=w)
        elif name == "highlight":
            d.polygon([pt(4.5, 16.5), pt(14.5, 5.5), pt(19.5, 10.5), pt(9.5, 20.5)], outline=c, width=w)
            d.line([pt(3.5, 20.5), pt(11.5, 20.5)], fill=c, width=w)
            d.line([pt(12.2, 8.0), pt(17.0, 12.8)], fill=c, width=w)
        elif name == "cut":
            d.line([pt(3, 12), pt(21, 12)], fill=c, width=w)
            d.ellipse([pt(2.5, 9.5), pt(7.5, 14.5)], fill=c)
            d.ellipse([pt(16.5, 9.5), pt(21.5, 14.5)], fill=c)
            d.rounded_rectangle([pt(9.5, 9), pt(14.5, 15)], radius=1.5 * dim / 24, outline=c, width=w)
        elif name == "full":
            d.rounded_rectangle([pt(4, 3), pt(20, 21)], radius=2 * dim / 24, outline=c, width=w)
            d.line([pt(8, 8.5), pt(16, 8.5)], fill=c, width=w)
            d.line([pt(8, 12.5), pt(16, 12.5)], fill=c, width=w)
            d.line([pt(8, 16.5), pt(13.5, 16.5)], fill=c, width=w)
        elif name == "rotate":
            d.arc([pt(4, 4), pt(20, 20)], start=320, end=250, fill=c, width=w)
            d.line([pt(17.5, 4.5), pt(20, 9), pt(15, 9.2)], fill=c, width=w)
        elif name == "zoom_in":
            d.ellipse([pt(3.5, 3.5), pt(16.5, 16.5)], outline=c, width=w)
            d.line([pt(15, 15), pt(20.5, 20.5)], fill=c, width=w)
            d.line([pt(10, 7), pt(10, 13)], fill=c, width=w)
            d.line([pt(7, 10), pt(13, 10)], fill=c, width=w)
        elif name == "zoom_out":
            d.ellipse([pt(3.5, 3.5), pt(16.5, 16.5)], outline=c, width=w)
            d.line([pt(15, 15), pt(20.5, 20.5)], fill=c, width=w)
            d.line([pt(7, 10), pt(13, 10)], fill=c, width=w)
        elif name == "fit":
            d.line([pt(4, 9), pt(4, 4), pt(9, 4)], fill=c, width=w)
            d.line([pt(15, 4), pt(20, 4), pt(20, 9)], fill=c, width=w)
            d.line([pt(20, 15), pt(20, 20), pt(15, 20)], fill=c, width=w)
            d.line([pt(9, 20), pt(4, 20), pt(4, 15)], fill=c, width=w)
        elif name == "note":
            d.rounded_rectangle([pt(4, 3), pt(20, 21)], radius=2 * dim / 24, outline=c, width=w)
            d.line([pt(8, 8), pt(16, 8)], fill=c, width=w)
            d.line([pt(8, 12), pt(16, 12)], fill=c, width=w)
            d.line([pt(8, 16), pt(12.5, 16)], fill=c, width=w)
        elif name == "swap":
            d.line([pt(8, 5), pt(8, 19)], fill=c, width=w)
            d.line([pt(5, 8), pt(8, 5), pt(11, 8)], fill=c, width=w)
            d.line([pt(16, 5), pt(16, 19)], fill=c, width=w)
            d.line([pt(13, 16), pt(16, 19), pt(19, 16)], fill=c, width=w)
        elif name == "bookmark":
            d.polygon([pt(6, 4), pt(18, 4), pt(18, 20.5), pt(12, 16), pt(6, 20.5)], outline=c, width=w)
        elif name == "history":
            d.ellipse([pt(3.5, 3.5), pt(20.5, 20.5)], outline=c, width=w)
            d.line([pt(12, 7.5), pt(12, 12.2), pt(15.8, 14.5)], fill=c, width=w)
        elif name == "export":
            d.line([pt(12, 4), pt(12, 15)], fill=c, width=w)
            d.line([pt(8, 11), pt(12, 15), pt(16, 11)], fill=c, width=w)
            d.line([pt(4, 16.5), pt(4, 19.5), pt(20, 19.5), pt(20, 16.5)], fill=c, width=w)
        elif name == "settings":
            d.line([pt(4, 7), pt(20, 7)], fill=c, width=w)
            d.ellipse([pt(7.2, 5.2), pt(10.8, 8.8)], fill=c)
            d.line([pt(4, 12), pt(20, 12)], fill=c, width=w)
            d.ellipse([pt(13.2, 10.2), pt(16.8, 13.8)], fill=c)
            d.line([pt(4, 17), pt(20, 17)], fill=c, width=w)
            d.ellipse([pt(8.2, 15.2), pt(11.8, 18.8)], fill=c)
        elif name == "check":
            d.line([pt(4.5, 12.5), pt(9.5, 17.5), pt(19.5, 6.5)], fill=c, width=max(3, w + 1))
        elif name == "close":
            d.line([pt(6, 6), pt(18, 18)], fill=c, width=w)
            d.line([pt(18, 6), pt(6, 18)], fill=c, width=w)
        elif name == "reset":
            d.arc([pt(4.5, 4.5), pt(19.5, 19.5)], start=40, end=310, fill=c, width=w)
            d.line([pt(7.5, 4.5), pt(4.5, 8.5), pt(9.5, 8.8)], fill=c, width=w)
        elif name == "select_text":
            d.rectangle([pt(3.5, 4.5), pt(20.5, 19.5)], outline=c, width=w)
            d.line([pt(7.5, 9), pt(16.5, 9)], fill=c, width=w)
            d.line([pt(7.5, 12.5), pt(16.5, 12.5)], fill=c, width=w)
            d.line([pt(7.5, 16), pt(13, 16)], fill=c, width=w)

        resized = img.resize((size, size), Image.Resampling.LANCZOS)
        photo = ImageTk.PhotoImage(resized)
        cls._cache[key] = photo
        return photo


class HoverTooltip:
    """Modern dark tooltip card showing action title, shortcut badge, and short description."""

    DELAY_MS = 380

    def __init__(
        self,
        widget: tk.Widget,
        title: str,
        description: str,
        shortcut: Optional[str] = None,
    ) -> None:
        self._widget = widget
        self._title = title
        self._description = description
        self._shortcut = shortcut
        self._after_id: Optional[str] = None
        self._tip_window: Optional[tk.Toplevel] = None

        widget.bind("<Enter>", self._schedule, add="+")
        widget.bind("<Leave>", self._cancel, add="+")
        widget.bind("<ButtonPress>", self._cancel, add="+")
        widget.bind("<Destroy>", self._cancel, add="+")

    def _schedule(self, _event: tk.Event) -> None:
        self._cancel()
        self._after_id = self._widget.after(self.DELAY_MS, self._show)

    def _cancel(self, _event: Optional[tk.Event] = None) -> None:
        if self._after_id is not None:
            try:
                self._widget.after_cancel(self._after_id)
            except tk.TclError:
                pass
            self._after_id = None
        if self._tip_window is not None:
            try:
                self._tip_window.destroy()
            except tk.TclError:
                pass
            self._tip_window = None

    def _show(self) -> None:
        self._after_id = None
        if not self._widget.winfo_exists():
            return

        tip = tk.Toplevel(self._widget)
        tip.wm_overrideredirect(True)
        try:
            tip.wm_attributes("-topmost", True)
        except tk.TclError:
            pass

        frame = tk.Frame(tip, bg="#1C2129", highlightbackground="#333C4A", highlightthickness=1, padx=10, pady=7)
        frame.pack()

        header_row = tk.Frame(frame, bg="#1C2129")
        header_row.pack(fill=tk.X)

        tk.Label(
            header_row,
            text=self._title,
            bg="#1C2129",
            fg="#ECEFF4",
            font=("Tahoma", 9, "bold"),
            justify=tk.RIGHT,
        ).pack(side=tk.RIGHT)

        if self._shortcut:
            tk.Label(
                header_row,
                text=f"[{self._shortcut}]",
                bg="#1C2129",
                fg="#93B8E6",
                font=("Consolas", 9, "bold"),
            ).pack(side=tk.RIGHT, padx=(0, 8))

        tk.Label(
            frame,
            text=self._description,
            bg="#1C2129",
            fg="#BAC4D4",
            font=("Tahoma", 8),
            justify=tk.RIGHT,
            wraplength=250,
        ).pack(anchor=tk.E, pady=(3, 0))

        tip.update_idletasks()
        tip_w = tip.winfo_reqwidth()
        tip_h = tip.winfo_reqheight()
        screen_w = tip.winfo_screenwidth()
        screen_h = tip.winfo_screenheight()

        x = self._widget.winfo_rootx() + (self._widget.winfo_width() // 2) - (tip_w // 2)
        y = self._widget.winfo_rooty() + self._widget.winfo_height() + 8

        x = max(8, min(x, screen_w - tip_w - 8))
        if y + tip_h > screen_h - 12:
            y = max(8, self._widget.winfo_rooty() - tip_h - 8)

        tip.wm_geometry(f"+{x}+{y}")
        self._tip_window = tip


class ModernButton(tk.Label):
    """Sleek flat icon+text button with crisp vector icons, smooth hover, active states, and responsive density."""

    def __init__(
        self,
        parent: tk.Widget,
        text: str = "",
        icon_name: Optional[str] = None,
        command: Optional[Callable[[], None]] = None,
        variant: Literal["toolbar", "secondary", "primary"] = "toolbar",
        icon_size: int = 16,
        padx: int = 9,
        pady: int = 5,
    ) -> None:
        display_text = f"{text} " if (text and icon_name) else text
        super().__init__(
            parent,
            text=display_text,
            compound=tk.RIGHT if (text and icon_name) else tk.CENTER,
            font=("Tahoma", 9, "bold" if variant == "primary" else "normal"),
            cursor="hand2",
            padx=padx,
            pady=pady,
            relief=tk.FLAT,
            highlightthickness=1,
        )
        self._raw_text = text
        self._icon_name = icon_name
        self._icon_size = icon_size
        self._base_icon_size = icon_size
        self._base_padx = padx
        self._base_pady = pady
        self._show_text = True
        self._command = command
        self._variant = variant
        self._active = False
        self._hovered = False
        self._palette = THEME_PALETTES["light"]
        self._icon_ref: Optional[ImageTk.PhotoImage] = None

        self.bind("<Enter>", self._on_enter)
        self.bind("<Leave>", self._on_leave)
        self.bind("<Button-1>", self._on_click)

    def _sync_label_display(self) -> None:
        shown = self._raw_text if (self._show_text or not self._icon_name) else ""
        display_text = f"{shown} " if (shown and self._icon_name) else shown
        self.configure(
            text=display_text,
            compound=tk.RIGHT if (shown and self._icon_name) else tk.CENTER,
        )

    def set_text(self, text: str) -> None:
        self._raw_text = text
        self._sync_label_display()

    def set_density(
        self,
        *,
        show_text: bool,
        font_size: int,
        padx: int,
        pady: int,
        icon_size: int,
    ) -> None:
        self._show_text = bool(show_text)
        self._icon_size = max(12, int(icon_size))
        weight = "bold" if self._variant == "primary" else "normal"
        self.configure(font=("Tahoma", font_size, weight), padx=padx, pady=pady)
        self._sync_label_display()
        self._refresh_style()

    def set_active(self, active: bool) -> None:
        self._active = active
        self._refresh_style()

    def apply_palette(self, palette: dict[str, str]) -> None:
        self._palette = palette
        self._refresh_style()

    def _on_enter(self, _e: tk.Event) -> None:
        self._hovered = True
        self._refresh_style()

    def _on_leave(self, _e: tk.Event) -> None:
        self._hovered = False
        self._refresh_style()

    def _on_click(self, _e: tk.Event) -> None:
        if self._command is not None:
            self._command()

    def _refresh_style(self) -> None:
        p = self._palette
        if self._variant == "primary":
            bg = p["accent_hover"] if self._hovered else p["accent"]
            fg = p["accent_fg"]
            border = bg
            icon_color = fg
        elif self._active:
            bg = p["checked_bg"]
            fg = p["accent"]
            border = p["accent"]
            icon_color = p["accent"]
        elif self._variant == "secondary":
            bg = p["hover_bg"] if self._hovered else p["surface_alt"]
            fg = p["text"]
            border = p["accent"] if self._hovered else p["border"]
            icon_color = p["icon"]
        else:  # toolbar
            bg = p["hover_bg"] if self._hovered else p["surface"]
            fg = p["text"]
            border = p["border"] if self._hovered else p["surface"]
            icon_color = p["icon"]

        self.configure(bg=bg, fg=fg, highlightbackground=border, highlightcolor=border)
        if self._icon_name:
            self._icon_ref = IconFactory.get(self._icon_name, icon_color, size=self._icon_size)
            self.configure(image=self._icon_ref)


class ModernSlider(tk.Canvas):
    """Custom sleek horizontal slider with rounded progress bar and smooth circular thumb."""

    def __init__(
        self,
        parent: tk.Widget,
        min_val: float,
        max_val: float,
        default: float,
        on_change: Callable[[float], None],
        height: int = 24,
    ) -> None:
        super().__init__(parent, height=height, highlightthickness=0, bd=0, cursor="hand2")
        self._min = float(min_val)
        self._max = float(max_val)
        self._value = float(default)
        self._on_change = on_change
        self._hovered = False
        self._dragging = False
        self._palette = THEME_PALETTES["light"]

        self.bind("<Configure>", lambda _e: self._redraw())
        self.bind("<Enter>", self._on_enter)
        self.bind("<Leave>", self._on_leave)
        self.bind("<Button-1>", self._on_press)
        self.bind("<B1-Motion>", self._on_drag)
        self.bind("<ButtonRelease-1>", self._on_release)

    def get(self) -> float:
        return self._value

    def set(self, value: float, silent: bool = True) -> None:
        clamped = max(self._min, min(self._max, float(value)))
        self._value = clamped
        self._redraw()
        if not silent:
            self._on_change(self._value)

    def apply_palette(self, palette: dict[str, str]) -> None:
        self._palette = palette
        self.configure(bg=palette["card"])
        self._redraw()

    def _on_enter(self, _e: tk.Event) -> None:
        self._hovered = True
        self._redraw()

    def _on_leave(self, _e: tk.Event) -> None:
        self._hovered = False
        self._redraw()

    def _update_from_x(self, x: float) -> None:
        w = max(24, self.winfo_width())
        pad = 9.0
        ratio = (x - pad) / max(1.0, (w - 2 * pad))
        ratio = max(0.0, min(1.0, ratio))
        new_val = self._min + ratio * (self._max - self._min)
        if abs(new_val - self._value) > 1e-4:
            self._value = new_val
            self._redraw()
            self._on_change(self._value)

    def _on_press(self, event: tk.Event) -> None:
        self._dragging = True
        self._update_from_x(event.x)

    def _on_drag(self, event: tk.Event) -> None:
        if self._dragging:
            self._update_from_x(event.x)

    def _on_release(self, _event: tk.Event) -> None:
        self._dragging = False
        self._redraw()

    def _redraw(self) -> None:
        self.delete("all")
        w = self.winfo_width()
        h = self.winfo_height()
        if w < 20 or h < 10:
            return

        p = self._palette
        pad = 9.0
        cy = h / 2.0
        ratio = (self._value - self._min) / max(1e-6, (self._max - self._min))
        tx = pad + ratio * (w - 2 * pad)

        self.create_line(pad, cy, w - pad, cy, fill=p["track"], width=4, capstyle=tk.ROUND)
        if tx > pad + 1:
            self.create_line(pad, cy, tx, cy, fill=p["accent"], width=4, capstyle=tk.ROUND)

        if self._hovered or self._dragging:
            self.create_oval(tx - 10, cy - 10, tx + 10, cy + 10, fill=p["checked_bg"], outline="")

        r = 6.5 if (self._hovered or self._dragging) else 5.5
        thumb_fill = p["accent"] if self._dragging else p["surface"]
        self.create_oval(tx - r, cy - r, tx + r, cy + r, fill=thumb_fill, outline=p["accent"], width=2)


class ZoomablePageCanvas(tk.Frame):
    """Displays page images with zoom/pan and a split-line editor featuring full-width vertical strip zoom."""

    ZOOM_STEP = 1.15
    MIN_ZOOM = 0.25
    MAX_ZOOM = 4.0
    EDIT_ZOOM_BAND_RATIO = 0.18  # Vertical strip ratio (~18% height, 100% width) while dragging

    def __init__(self, parent: tk.Widget) -> None:
        super().__init__(parent)
        self._pil_image: Optional[Image.Image] = None
        self._photo_image: Optional[ImageTk.PhotoImage] = None
        self._img_item_id: Optional[int] = None
        self._fit_mode: bool = True
        self._zoom_factor: float = 1.0
        self._canvas_rgb: tuple[int, int, int] = (245, 244, 240)
        self._palette: dict[str, str] = THEME_PALETTES["light"]
        self._resize_after_id: Optional[str] = None

        # Interactive Split-Line Editor state
        self._edit_mode: bool = False
        self._edit_zoom_active: bool = False
        self._edit_band_y0: float = 0.0
        self._edit_band_h: float = 1.0
        self._edit_points: list[tuple[float, float]] = [(0.0, 0.5), (1.0, 0.5)]
        self._img_box: tuple[float, float, float, float] = (0.0, 0.0, 1.0, 1.0)
        self._drag_state: Optional[tuple[Any, ...]] = None
        self._pill_center: tuple[float, float] = (0.0, 0.0)
        self._hover_target: Optional[tuple[str, int]] = None

        self.grid_rowconfigure(0, weight=1)
        self.grid_columnconfigure(0, weight=1)

        self._canvas = tk.Canvas(self, highlightthickness=0, bd=0)
        self._v_scroll = ttk.Scrollbar(self, orient=tk.VERTICAL, command=self._canvas.yview)
        self._h_scroll = ttk.Scrollbar(self, orient=tk.HORIZONTAL, command=self._canvas.xview)
        self._canvas.configure(yscrollcommand=self._v_scroll.set, xscrollcommand=self._h_scroll.set)

        self._canvas.grid(row=0, column=0, sticky="nsew")
        self._v_scroll.grid(row=0, column=1, sticky="ns")
        self._h_scroll.grid(row=1, column=0, sticky="ew")
        self._v_scroll.grid_remove()
        self._h_scroll.grid_remove()

        self._placeholder_id = self._canvas.create_text(
            400,
            260,
            text="فایلی باز نشده است\n\nبرای شروع، کلید Ctrl+O را بزنید یا روی دکمه «باز کردن» کلیک کنید.",
            font=("Tahoma", 11),
            justify=tk.CENTER,
            fill="#6F6A62",
        )

        self._canvas.bind("<Configure>", self._on_canvas_configure)
        self._canvas.bind("<MouseWheel>", self._on_mouse_wheel)
        self._canvas.bind("<Button-4>", self._on_linux_mouse_wheel)
        self._canvas.bind("<Button-5>", self._on_linux_mouse_wheel)
        self._canvas.bind("<ButtonPress-1>", self._on_mouse_down)
        self._canvas.bind("<B1-Motion>", self._on_mouse_drag)
        self._canvas.bind("<ButtonRelease-1>", self._on_mouse_up)
        self._canvas.bind("<Motion>", self._on_mouse_move)
        self._canvas.bind("<Double-Button-1>", self._on_mouse_double_click)

        self.set_canvas_rgb(self._canvas_rgb)
        self.annotator = CanvasAnnotationController(self)
        self.annotation_stroke_added = self.annotator.stroke_added
        self.annotation_erase_requested = self.annotator.erase_requested
        self.text_region_selected = Event()
        self._select_mode: bool = False
        self._select_drag_start: Optional[tuple[float, float]] = None
        self._text_lines: list[tuple[int, float, float, float, float]] = []
        self._text_rtl: bool = True
        self._select_anchor: Optional[tuple[int, float]] = None
        self._select_rects: list[tuple[float, float, float, float]] = []
        self._visual_angle: float = 0.0
        self._visual_offset: tuple[int, int] = (0, 0)
        self._anim_base_img: Optional[Image.Image] = None
        self._anim_base_key: Optional[tuple[int, int, int]] = None
        self._cat_handler: Optional[Any] = None

    @property
    def is_edit_mode(self) -> bool:
        return self._edit_mode

    @property
    def is_annotate_mode(self) -> bool:
        return self.annotator.is_active

    @property
    def is_text_select_mode(self) -> bool:
        return self._select_mode

    def set_text_lines(self, lines: list[tuple[int, float, float, float, float]], rtl: bool = True) -> None:
        self._text_lines = list(lines)
        self._text_rtl = bool(rtl)

    def enter_text_select_mode(self) -> None:
        self._select_mode = True
        self._select_drag_start = None
        self._select_anchor = None
        self._select_rects = []
        self._canvas.delete("text_sel_overlay")
        self._canvas.configure(cursor="xterm")

    def exit_text_select_mode(self) -> None:
        self._select_mode = False
        self._select_drag_start = None
        self._select_anchor = None
        self._select_rects = []
        self._canvas.delete("text_sel_overlay")
        self._canvas.configure(cursor="")

    def clear_text_selection(self) -> None:
        self._select_drag_start = None
        self._select_anchor = None
        self._select_rects = []
        self._canvas.delete("text_sel_overlay")

    def _find_nearest_text_line(self, nx: float, ny: float, restrict_col: Optional[int] = None) -> Optional[int]:
        if not self._text_lines:
            return None
        best_idx: Optional[int] = None
        best_dist = 1e9
        for idx, (col, x0, y0, x1, y1) in enumerate(self._text_lines):
            if restrict_col is not None and col != restrict_col:
                continue
            if restrict_col is None and not (x0 - 0.04 <= nx <= x1 + 0.04):
                continue
            if y0 <= ny <= y1:
                dy = 0.0
            else:
                dy = min(abs(ny - y0), abs(ny - y1))
            if dy < best_dist:
                best_dist = dy
                best_idx = idx
        if best_idx is not None and (restrict_col is not None or best_dist <= 0.06):
            return best_idx
        return None

    def _compute_line_selection_rects(
        self,
        anchor: tuple[int, float],
        cur_line_idx: int,
        cur_nx: float,
    ) -> list[tuple[float, float, float, float]]:
        a_idx, a_x = anchor
        b_idx, b_x = cur_line_idx, cur_nx
        if a_idx > b_idx:
            a_idx, b_idx = b_idx, a_idx
            a_x, b_x = b_x, a_x

        col_id = self._text_lines[a_idx][0]
        rects: list[tuple[float, float, float, float]] = []

        if a_idx == b_idx:
            _, lx0, ly0, lx1, ly1 = self._text_lines[a_idx]
            rx0 = max(lx0, min(lx1, min(a_x, b_x)))
            rx1 = max(lx0, min(lx1, max(a_x, b_x)))
            if (rx1 - rx0) >= 0.004:
                rects.append((rx0, ly0, rx1, ly1))
            return rects

        for i in range(a_idx, b_idx + 1):
            c, lx0, ly0, lx1, ly1 = self._text_lines[i]
            if c != col_id:
                continue
            if i == a_idx:
                if self._text_rtl:
                    rx0, rx1 = lx0, max(lx0, min(lx1, a_x))
                else:
                    rx0, rx1 = max(lx0, min(lx1, a_x)), lx1
            elif i == b_idx:
                if self._text_rtl:
                    rx0, rx1 = max(lx0, min(lx1, b_x)), lx1
                else:
                    rx0, rx1 = lx0, max(lx0, min(lx1, b_x))
            else:
                rx0, rx1 = lx0, lx1
            if (rx1 - rx0) >= 0.004:
                rects.append((rx0, ly0, rx1, ly1))
        return rects

    def _draw_selection_rects(self, rects: list[tuple[float, float, float, float]]) -> None:
        self._canvas.delete("text_sel_overlay")
        ix, iy, iw, ih = self._img_box
        if iw < 10 or ih < 10:
            return
        accent = self._palette.get("accent", "#2F5D8C")
        for nx0, ny0, nx1, ny1 in rects:
            self._canvas.create_rectangle(
                ix + nx0 * iw, iy + ny0 * ih, ix + nx1 * iw, iy + ny1 * ih,
                fill=accent, stipple="gray25", outline=accent, width=1,
                tags="text_sel_overlay",
            )

    def set_smart_line_source(self, pil_image: Image.Image) -> None:
        self.annotator.set_smart_line_source(pil_image)

    def enter_annotation_mode(self, settings: dict[str, Any]) -> None:
        self.annotator.enter(settings)

    def exit_annotation_mode(self) -> None:
        self.annotator.exit()

    def set_annotation_settings(self, settings: dict[str, Any]) -> None:
        self.annotator.update_settings(settings)

    def focus_canvas(self) -> None:
        self._canvas.focus_set()

    @staticmethod
    def _rgb_to_hex(rgb: tuple[int, int, int]) -> str:
        r, g, b = (max(0, min(255, int(c))) for c in rgb)
        return f"#{r:02x}{g:02x}{b:02x}"

    def apply_palette(self, palette: dict[str, str]) -> None:
        self._palette = palette
        if self._edit_mode:
            self._redraw_split_overlay()

    def set_canvas_rgb(self, rgb: tuple[int, int, int]) -> None:
        self._canvas_rgb = rgb
        bg_hex = self._rgb_to_hex(rgb)
        self.configure(bg=bg_hex)
        self._canvas.configure(bg=bg_hex)
        placeholder_fg = "#968B7E" if sum(rgb) < 300 else "#6F6A62"
        self._canvas.itemconfigure(self._placeholder_id, fill=placeholder_fg)

    def set_cat_handler(self, handler: Optional[Any]) -> None:
        self._cat_handler = handler

    def set_visual_transform(
        self,
        angle_deg: float = 0.0,
        dx: int = 0,
        dy: int = 0,
        fast: bool = False,
    ) -> None:
        self._visual_angle = float(angle_deg) % 360.0
        if abs(self._visual_angle) < 0.05 or abs(self._visual_angle - 360.0) < 0.05:
            self._visual_angle = 0.0
        self._visual_offset = (int(dx), int(dy))
        if self._visual_angle == 0.0 and self._visual_offset == (0, 0):
            self._anim_base_img = None
            self._anim_base_key = None
        if self._pil_image is not None and not self._edit_mode:
            self._render_image(fast=fast)

    def _on_mouse_double_click(self, event: tk.Event) -> None:
        if not self._edit_mode and not self._select_mode and not self.annotator.is_active:
            if self._cat_handler is not None:
                self._cat_handler.on_canvas_double_click(event)

    def set_page_image(self, pil_image: Image.Image) -> None:
        self._pil_image = pil_image.convert("RGB")
        self._anim_base_img = None
        self._anim_base_key = None
        self._canvas.itemconfigure(self._placeholder_id, state="hidden")
        self._render_image()

    # --- Interactive Split-Line Editor API ---

    def enter_split_edit_mode(
        self,
        single_page_img: Image.Image,
        points: Sequence[tuple[float, float]],
    ) -> None:
        self._edit_mode = True
        self._edit_zoom_active = False
        self._edit_band_y0 = 0.0
        self._edit_band_h = 1.0
        self._fit_mode = True
        self._zoom_factor = 1.0
        self._drag_state = None
        self._hover_target = None

        cleaned = sorted(
            ((max(0.0, min(1.0, float(x))), max(0.04, min(0.96, float(y)))) for x, y in points),
            key=lambda pt: pt[0],
        )
        if len(cleaned) < 2:
            cleaned = [(0.0, 0.5), (1.0, 0.5)]
        else:
            cleaned[0] = (0.0, cleaned[0][1])
            cleaned[-1] = (1.0, cleaned[-1][1])
        self._edit_points = cleaned
        self.set_page_image(single_page_img)

    def exit_split_edit_mode(self) -> None:
        self._edit_mode = False
        self._edit_zoom_active = False
        self._edit_band_y0 = 0.0
        self._edit_band_h = 1.0
        self._drag_state = None
        self._hover_target = None
        self._canvas.delete("split_overlay")
        self._canvas.configure(cursor="")

    def get_edit_points(self) -> list[tuple[float, float]]:
        return list(self._edit_points)

    def set_edit_point_count(self, count: int) -> None:
        """Resamples the current split polyline evenly to `count` draggable control points (2..8)."""
        target_n = max(2, min(8, int(count)))
        if not self._edit_points:
            self._edit_points = [(i / (target_n - 1), 0.5) for i in range(target_n)]
        else:
            resampled: list[tuple[float, float]] = []
            for i in range(target_n):
                nx = i / float(target_n - 1)
                ny = self._interp_y(nx)
                resampled.append((nx, ny))
            self._edit_points = resampled
        if self._edit_mode:
            self._redraw_split_overlay()

    def _interp_y(self, nx: float) -> float:
        pts = self._edit_points
        if not pts:
            return 0.5
        if nx <= pts[0][0]:
            return pts[0][1]
        if nx >= pts[-1][0]:
            return pts[-1][1]
        for i in range(len(pts) - 1):
            x0, y0 = pts[i]
            x1, y1 = pts[i + 1]
            if x0 <= nx <= x1:
                span = max(1e-6, x1 - x0)
                t = (nx - x0) / span
                return y0 + t * (y1 - y0)
        return pts[-1][1]

    def _norm_to_canvas(self, nx: float, ny: float) -> tuple[float, float]:
        ix, iy, iw, ih = self._img_box
        if self._edit_zoom_active:
            rel_y = (ny - self._edit_band_y0) / max(1e-6, self._edit_band_h)
            return (ix + nx * iw, iy + rel_y * ih)
        return (ix + nx * iw, iy + ny * ih)

    def _draw_rounded_pill(
        self,
        cx: float,
        cy: float,
        width: float,
        height: float,
        fill: str,
        outline: str,
        line_w: float = 2.0,
    ) -> None:
        r = height / 2.0
        x0 = cx - width / 2.0
        x1 = cx + width / 2.0
        y0 = cy - r
        y1 = cy + r

        points = [
            x0 + r, y0,
            x1 - r, y0,
            x1, y0,
            x1, cy,
            x1, y1,
            x1 - r, y1,
            x0 + r, y1,
            x0, y1,
            x0, cy,
            x0, y0,
        ]
        self._canvas.create_polygon(
            points,
            smooth=True,
            splinesteps=16,
            fill=fill,
            outline=outline,
            width=line_w,
            tags="split_overlay",
        )

    def _redraw_split_overlay(self) -> None:
        self._canvas.delete("split_overlay")
        if not self._edit_mode or self._pil_image is None:
            return

        ix, iy, iw, ih = self._img_box
        if iw < 20 or ih < 20:
            return

        p = self._palette
        line_color = p["split_line"]
        halo_color = p["split_halo"]
        grip_color = p["accent_fg"]

        canvas_pts = [self._norm_to_canvas(nx, ny) for nx, ny in self._edit_points]
        flat_coords: list[float] = []
        for x, y in canvas_pts:
            flat_coords.extend([x, y])

        self._canvas.create_rectangle(
            ix, iy, ix + iw, iy + ih,
            outline=line_color,
            width=2 if self._edit_zoom_active else 1,
            dash=() if self._edit_zoom_active else (4, 4),
            tags="split_overlay",
        )

        if self._edit_zoom_active:
            pct_top = int(round(self._edit_band_y0 * 100))
            pct_bot = int(round((self._edit_band_y0 + self._edit_band_h) * 100))
            badge_text = f"بزرگ‌نمایی دقیق: {pct_top}% تا {pct_bot}% ارتفاع صفحه"
            bx1 = ix + iw - 10
            by0 = iy + 10
            bx0 = bx1 - 210
            by1 = by0 + 24
            self._canvas.create_rectangle(
                bx0, by0, bx1, by1,
                fill=p["surface"],
                outline=line_color,
                width=1,
                tags="split_overlay",
            )
            self._canvas.create_text(
                (bx0 + bx1) / 2.0,
                (by0 + by1) / 2.0,
                text=badge_text,
                fill=p["text"],
                font=("Tahoma", 8, "bold"),
                tags="split_overlay",
            )

        self._canvas.create_line(
            *flat_coords, fill=halo_color, width=5, capstyle=tk.ROUND, joinstyle=tk.ROUND, tags="split_overlay"
        )
        self._canvas.create_line(
            *flat_coords, fill=line_color, width=2.5, capstyle=tk.ROUND, joinstyle=tk.ROUND, tags="split_overlay"
        )

        mid_cx, mid_cy = self._norm_to_canvas(0.5, self._interp_y(0.5))
        near_center_vertex = any(abs(px - mid_cx) < 34 and abs(py - mid_cy) < 24 for px, py in canvas_pts)
        if near_center_vertex:
            offset_y = -28.0 if (mid_cy - iy) > 48 else 28.0
            pill_cx, pill_cy = mid_cx, mid_cy + offset_y
            self._canvas.create_line(
                mid_cx, mid_cy, pill_cx, pill_cy,
                fill=halo_color, width=3, tags="split_overlay",
            )
            self._canvas.create_line(
                mid_cx, mid_cy, pill_cx, pill_cy,
                fill=line_color, width=1.6, tags="split_overlay",
            )
        else:
            pill_cx, pill_cy = mid_cx, mid_cy

        self._pill_center = (pill_cx, pill_cy)
        pill_hovered = self._hover_target is not None and self._hover_target[0] == "center"
        pill_fill = p["accent_hover"] if pill_hovered else line_color

        pill_w, pill_h = 54.0, 20.0
        self._draw_rounded_pill(pill_cx, pill_cy, pill_w, pill_h, fill=pill_fill, outline=halo_color, line_w=2.0)

        for dy in (-3.5, 0.0, 3.5):
            self._canvas.create_line(
                pill_cx - 12, pill_cy + dy, pill_cx + 12, pill_cy + dy,
                fill=grip_color, width=1.5, capstyle=tk.ROUND, tags="split_overlay",
            )

        for idx, (px, py) in enumerate(canvas_pts):
            is_hov = self._hover_target == ("point", idx)
            r = 8.5 if is_hov else 7.0
            self._canvas.create_oval(
                px - r - 2, py - r - 2, px + r + 2, py + r + 2,
                fill=halo_color, outline="", tags="split_overlay",
            )
            self._canvas.create_oval(
                px - r, py - r, px + r, py + r,
                fill=p["accent_hover"] if is_hov else line_color,
                outline=halo_color,
                width=2,
                tags="split_overlay",
            )
            self._canvas.create_oval(
                px - 2.2, py - 2.2, px + 2.2, py + 2.2,
                fill=grip_color, outline="", tags="split_overlay",
            )

    def _hit_test_overlay(self, x: float, y: float) -> Optional[tuple[str, int]]:
        if not self._edit_mode:
            return None

        for idx, (nx, ny) in enumerate(self._edit_points):
            px, py = self._norm_to_canvas(nx, ny)
            if math.hypot(x - px, y - py) <= 13.0:
                return ("point", idx)

        pill_cx, pill_cy = self._pill_center
        if abs(x - pill_cx) <= 30.0 and abs(y - pill_cy) <= 14.0:
            return ("center", 0)

        pts = [self._norm_to_canvas(nx, ny) for nx, ny in self._edit_points]
        for i in range(len(pts) - 1):
            x0, y0 = pts[i]
            x1, y1 = pts[i + 1]
            dx, dy = x1 - x0, y1 - y0
            seg_len_sq = dx * dx + dy * dy
            if seg_len_sq < 1e-6:
                continue
            t = max(0.0, min(1.0, ((x - x0) * dx + (y - y0) * dy) / seg_len_sq))
            proj_x = x0 + t * dx
            proj_y = y0 + t * dy
            if math.hypot(x - proj_x, y - proj_y) <= 9.0:
                return ("center", 0)

        return None

    def _activate_edit_strip_zoom(self, focus_y: float, line_span: float) -> None:
        """Zooms vertically into a ~18% slice across 100% page width for high-precision line placement."""
        band_h = self.EDIT_ZOOM_BAND_RATIO
        if line_span + 0.05 > band_h:
            band_h = min(0.45, line_span + 0.05)

        band_y0 = max(0.0, min(1.0 - band_h, focus_y - band_h / 2.0))
        self._edit_zoom_active = True
        self._edit_band_y0 = band_y0
        self._edit_band_h = band_h
        self._render_image(fast=True)

    # --- Zoom & Mouse Handlers ---

    def zoom_in(self) -> None:
        if self._pil_image is None or self._edit_mode:
            return
        self._fit_mode = False
        self._zoom_factor = min(self.MAX_ZOOM, self._zoom_factor * self.ZOOM_STEP)
        self._render_image()

    def zoom_out(self) -> None:
        if self._pil_image is None or self._edit_mode:
            return
        self._fit_mode = False
        self._zoom_factor = max(self.MIN_ZOOM, self._zoom_factor / self.ZOOM_STEP)
        self._render_image()

    def fit_to_window(self) -> None:
        self._fit_mode = True
        self._zoom_factor = 1.0
        self._render_image()

    def _on_canvas_configure(self, event: tk.Event) -> None:
        if self._pil_image is None:
            self._canvas.coords(self._placeholder_id, event.width / 2, event.height / 2)
            return
        if self._fit_mode:
            if self._resize_after_id is not None:
                self.after_cancel(self._resize_after_id)
            self._resize_after_id = self.after(30, self._render_image)

    def _on_mouse_wheel(self, event: tk.Event) -> None:
        if self._edit_mode:
            return
        ctrl_pressed = bool(event.state & 0x0004)
        shift_pressed = bool(event.state & 0x0001)

        if ctrl_pressed:
            if event.delta > 0:
                self.zoom_in()
            else:
                self.zoom_out()
            return

        if not self._fit_mode:
            units = int(-1 * (event.delta / 120))
            if shift_pressed:
                self._canvas.xview_scroll(units, "units")
            else:
                self._canvas.yview_scroll(units, "units")

    def _on_linux_mouse_wheel(self, event: tk.Event) -> None:
        if self._edit_mode:
            return
        ctrl_pressed = bool(event.state & 0x0004)
        shift_pressed = bool(event.state & 0x0001)
        scroll_up = getattr(event, "num", 5) == 4
        if ctrl_pressed:
            if scroll_up:
                self.zoom_in()
            else:
                self.zoom_out()
            return
        if not self._fit_mode:
            units = -3 if scroll_up else 3
            if shift_pressed:
                self._canvas.xview_scroll(units, "units")
            else:
                self._canvas.yview_scroll(units, "units")

    def _on_mouse_move(self, event: tk.Event) -> None:
        if not self._edit_mode:
            if self._cat_handler is not None:
                self._cat_handler.on_canvas_move(event)
            self.annotator.on_move(event)
            return
        if self._drag_state is not None:
            return
        hit = self._hit_test_overlay(event.x, event.y)
        if hit != self._hover_target:
            self._hover_target = hit
            if hit is None:
                self._canvas.configure(cursor="")
            elif hit[0] == "center":
                self._canvas.configure(cursor="sb_v_double_arrow")
            else:
                idx = hit[1]
                is_end = idx == 0 or idx == len(self._edit_points) - 1
                self._canvas.configure(cursor="sb_v_double_arrow" if is_end else "fleur")
            self._redraw_split_overlay()

    def _on_mouse_down(self, event: tk.Event) -> None:
        self._canvas.focus_set()
        if self._edit_mode:
            hit = self._hit_test_overlay(event.x, event.y)
            if hit is not None:
                orig_pts = list(self._edit_points)
                ys = [pt[1] for pt in orig_pts]
                line_span = max(ys) - min(ys)

                if hit[0] == "point":
                    idx = hit[1]
                    self._activate_edit_strip_zoom(focus_y=orig_pts[idx][1], line_span=line_span)
                    self._drag_state = ("point", idx, float(event.x), float(event.y), orig_pts)
                else:
                    focus_y = (min(ys) + max(ys)) / 2.0
                    self._activate_edit_strip_zoom(focus_y=focus_y, line_span=line_span)
                    self._drag_state = ("center", float(event.y), orig_pts)
            return

        if self._select_mode:
            ix, iy, iw, ih = self._img_box
            if iw > 10 and ih > 10:
                cx = max(ix, min(ix + iw, float(event.x)))
                cy = max(iy, min(iy + ih, float(event.y)))
                self._select_drag_start = (cx, cy)
                nx = (cx - ix) / iw
                ny = (cy - iy) / ih
                line_idx = self._find_nearest_text_line(nx, ny)
                self._select_anchor = (line_idx, nx) if line_idx is not None else None
                self._select_rects = []
                self._canvas.delete("text_sel_overlay")
            return

        if self.annotator.on_down(event):
            return

        if self._cat_handler is not None and self._cat_handler.on_canvas_down(event):
            return

        if not self._fit_mode:
            self._canvas.scan_mark(event.x, event.y)

    def _on_mouse_drag(self, event: tk.Event) -> None:
        if self._edit_mode:
            if self._drag_state is None:
                return

            iw = max(1.0, self._img_box[2])
            ih = max(1.0, self._img_box[3])
            band_h = self._edit_band_h if self._edit_zoom_active else 1.0
            edge_margin = band_h * 0.14
            kind = self._drag_state[0]

            if kind == "point":
                _, idx, start_x, start_y, orig_pts = self._drag_state
                orig_x, orig_y = orig_pts[idx]
                dx_norm = (event.x - start_x) / iw
                dy_norm = ((event.y - start_y) / ih) * band_h
                ny = max(0.04, min(0.96, orig_y + dy_norm))

                if idx == 0:
                    nx = 0.0
                elif idx == len(self._edit_points) - 1:
                    nx = 1.0
                else:
                    min_x = self._edit_points[idx - 1][0] + 0.04
                    max_x = self._edit_points[idx + 1][0] - 0.04
                    nx = max(min_x, min(max_x, orig_x + dx_norm))

                self._edit_points[idx] = (nx, ny)

                if self._edit_zoom_active:
                    new_y0 = self._edit_band_y0
                    if ny < self._edit_band_y0 + edge_margin:
                        new_y0 = max(0.0, ny - edge_margin)
                    elif ny > (self._edit_band_y0 + band_h) - edge_margin:
                        new_y0 = min(1.0 - band_h, ny + edge_margin - band_h)
                    if abs(new_y0 - self._edit_band_y0) > 0.002:
                        self._edit_band_y0 = new_y0
                        self._render_image(fast=True)
                        return

                self._redraw_split_overlay()

            elif kind == "center":
                _, start_y, orig_pts = self._drag_state
                dy_norm = ((event.y - start_y) / ih) * band_h
                min_orig_y = min(pt[1] for pt in orig_pts)
                max_orig_y = max(pt[1] for pt in orig_pts)
                dy_clamped = max(0.04 - min_orig_y, min(0.96 - max_orig_y, dy_norm))
                self._edit_points = [(px, py + dy_clamped) for px, py in orig_pts]

                if self._edit_zoom_active:
                    cur_min_y = min(pt[1] for pt in self._edit_points)
                    cur_max_y = max(pt[1] for pt in self._edit_points)
                    new_y0 = self._edit_band_y0
                    if cur_min_y < self._edit_band_y0 + edge_margin:
                        new_y0 = max(0.0, cur_min_y - edge_margin)
                    elif cur_max_y > (self._edit_band_y0 + band_h) - edge_margin:
                        new_y0 = min(1.0 - band_h, cur_max_y + edge_margin - band_h)
                    if abs(new_y0 - self._edit_band_y0) > 0.002:
                        self._edit_band_y0 = new_y0
                        self._render_image(fast=True)
                        return

                self._redraw_split_overlay()
            return

        if self._select_mode:
            if self._select_drag_start is not None:
                ix, iy, iw, ih = self._img_box
                ex = max(ix, min(ix + iw, float(event.x)))
                ey = max(iy, min(iy + ih, float(event.y)))
                nx = (ex - ix) / iw
                ny = (ey - iy) / ih
                if self._select_anchor is not None:
                    anchor_col = self._text_lines[self._select_anchor[0]][0]
                    cur_idx = self._find_nearest_text_line(nx, ny, restrict_col=anchor_col)
                    if cur_idx is not None:
                        self._select_rects = self._compute_line_selection_rects(self._select_anchor, cur_idx, nx)
                        self._draw_selection_rects(self._select_rects)
                else:
                    sx, sy = self._select_drag_start
                    self._canvas.delete("text_sel_overlay")
                    accent = self._palette.get("accent", "#2F5D8C")
                    self._canvas.create_rectangle(
                        min(sx, ex), min(sy, ey), max(sx, ex), max(sy, ey),
                        outline=accent, width=2, dash=(5, 3), tags="text_sel_overlay",
                    )
            return

        if self.annotator.on_drag(event):
            return

        if not self._fit_mode:
            self._canvas.scan_dragto(event.x, event.y, gain=1)

    def _on_mouse_up(self, event: tk.Event) -> None:
        if not self._edit_mode and self._select_mode:
            start = self._select_drag_start
            anchor = self._select_anchor
            rects = list(self._select_rects)
            self._select_drag_start = None
            self._select_anchor = None
            if start is not None:
                ix, iy, iw, ih = self._img_box
                if anchor is not None and rects:
                    last_r = rects[-1]
                    mid_x = ix + ((last_r[0] + last_r[2]) / 2.0) * iw
                    bot_y = iy + last_r[3] * ih
                    root_x = int(self._canvas.winfo_rootx() + mid_x)
                    root_y = int(self._canvas.winfo_rooty() + bot_y + 8)
                    self.text_region_selected.emit(rects, (root_x, root_y))
                else:
                    sx, sy = start
                    ex = max(ix, min(ix + iw, float(event.x)))
                    ey = max(iy, min(iy + ih, float(event.y)))
                    x0, x1 = min(sx, ex), max(sx, ex)
                    y0, y1 = min(sy, ey), max(sy, ey)
                    if (x1 - x0) >= 10 and (y1 - y0) >= 8 and iw > 10 and ih > 10:
                        nx0 = max(0.0, min(1.0, (x0 - ix) / iw))
                        ny0 = max(0.0, min(1.0, (y0 - iy) / ih))
                        nx1 = max(0.0, min(1.0, (x1 - ix) / iw))
                        ny1 = max(0.0, min(1.0, (y1 - iy) / ih))
                        root_x = int(self._canvas.winfo_rootx() + (x0 + x1) / 2.0)
                        root_y = int(self._canvas.winfo_rooty() + y1 + 8)
                        self.text_region_selected.emit([(nx0, ny0, nx1, ny1)], (root_x, root_y))
                    else:
                        self._canvas.delete("text_sel_overlay")
            return
        if not self._edit_mode and self.annotator.on_up(event):
            return
        was_zoomed = self._edit_zoom_active
        self._drag_state = None
        if was_zoomed:
            self._edit_zoom_active = False
            self._edit_band_y0 = 0.0
            self._edit_band_h = 1.0
            self._render_image(fast=False)

    def _render_image(self, fast: bool = False) -> None:
        self._resize_after_id = None
        if self._pil_image is None:
            return

        cw = self._canvas.winfo_width()
        ch = self._canvas.winfo_height()
        if cw <= 10 or ch <= 10:
            self._resize_after_id = self.after(45, self._render_image)
            return

        full_w, full_h = self._pil_image.size
        if full_w <= 0 or full_h <= 0:
            return

        # Crop only vertically (keep 100% full width) during active split-line strip zoom
        if self._edit_mode and self._edit_zoom_active:
            crop_y0 = max(0, min(full_h - 2, int(round(self._edit_band_y0 * full_h))))
            crop_y1 = max(crop_y0 + 2, min(full_h, int(round((self._edit_band_y0 + self._edit_band_h) * full_h))))
            self._edit_band_y0 = crop_y0 / float(full_h)
            self._edit_band_h = (crop_y1 - crop_y0) / float(full_h)
            source_img = self._pil_image.crop((0, crop_y0, full_w, crop_y1))
        else:
            source_img = self._pil_image

        src_w, src_h = source_img.size

        if self._fit_mode or self._edit_mode:
            self._v_scroll.grid_remove()
            self._h_scroll.grid_remove()
            pad_x = 24 if self._edit_zoom_active else (34 if self._edit_mode else 24)
            pad_y = 28 if self._edit_zoom_active else (34 if self._edit_mode else 24)
            avail_w = max(50, cw - pad_x)
            avail_h = max(50, ch - pad_y)
            scale = min(avail_w / src_w, avail_h / src_h)
            target_w = max(1, int(src_w * scale))
            target_h = max(1, int(src_h * scale))
            x_pos = cw // 2
            y_pos = ch // 2
            anchor = tk.CENTER
            self._img_box = (x_pos - target_w / 2.0, y_pos - target_h / 2.0, float(target_w), float(target_h))
        else:
            target_w = max(50, int(src_w * self._zoom_factor))
            target_h = max(50, int(src_h * self._zoom_factor))
            if target_h > ch:
                self._v_scroll.grid()
            else:
                self._v_scroll.grid_remove()
            if target_w > cw:
                self._h_scroll.grid()
            else:
                self._h_scroll.grid_remove()
            x_pos = max(12, (cw - target_w) // 2)
            y_pos = max(12, (ch - target_h) // 2)
            anchor = tk.NW
            self._img_box = (float(x_pos), float(y_pos), float(target_w), float(target_h))

        resampler = Image.Resampling.BILINEAR if fast else Image.Resampling.LANCZOS
        dx_off, dy_off = (0, 0) if self._edit_mode else self._visual_offset
        ang = 0.0 if self._edit_mode else self._visual_angle

        if ang != 0.0 or dx_off != 0 or dy_off != 0:
            shrink = 0.86 if abs(ang) > 15.0 else 0.95
            tw_a = max(40, int(target_w * shrink))
            th_a = max(40, int(target_h * shrink))
            key_a = (id(self._pil_image), tw_a, th_a)
            if self._anim_base_img is None or self._anim_base_key != key_a:
                self._anim_base_img = source_img.resize((tw_a, th_a), Image.Resampling.BILINEAR)
                self._anim_base_key = key_a
            resized = (
                self._anim_base_img.rotate(
                    -ang,
                    resample=Image.Resampling.BILINEAR if fast else Image.Resampling.BICUBIC,
                    expand=True,
                    fillcolor=self._canvas_rgb,
                )
                if ang != 0.0
                else self._anim_base_img
            )
            draw_x, draw_y = x_pos + dx_off, y_pos + dy_off
        else:
            resized = source_img.resize((target_w, target_h), resampler)
            draw_x, draw_y = x_pos, y_pos

        self._photo_image = ImageTk.PhotoImage(resized)

        if self._img_item_id is None:
            self._img_item_id = self._canvas.create_image(draw_x, draw_y, image=self._photo_image, anchor=anchor)
        else:
            self._canvas.itemconfigure(self._img_item_id, image=self._photo_image, anchor=anchor)
            self._canvas.coords(self._img_item_id, draw_x, draw_y)
        self._canvas.tag_raise("cat_stage2")
        self._canvas.tag_raise("cat_fx")

        if self._fit_mode or self._edit_mode:
            self._canvas.configure(scrollregion=(0, 0, cw, ch))
            self._canvas.xview_moveto(0)
            self._canvas.yview_moveto(0)
        else:
            self._canvas.configure(scrollregion=(0, 0, max(cw, target_w + 24), max(ch, target_h + 24)))

        if self._edit_mode:
            self._redraw_split_overlay()
        else:
            self._canvas.delete("split_overlay")


class SplitEditorBar(tk.Frame):
    """Sleek contextual action bar displayed above the page while visually editing the split line."""

    def __init__(self, parent: tk.Widget) -> None:
        super().__init__(parent)
        self.apply_requested = Event()
        self.cancel_requested = Event()
        self.reset_auto_requested = Event()
        self.point_count_changed = Event()

        self._point_count: int = 2
        self._palette: dict[str, str] = THEME_PALETTES["light"]

        self._inner = tk.Frame(self)
        self._inner.pack(fill=tk.X, padx=12, pady=7)

        self._title_lbl = tk.Label(
            self._inner,
            text="تنظیم خط برش — هنگام کشیدن نقاط یا مستطیل وسط، بخش خط به‌صورت خودکار بزرگ‌نمایی می‌شود",
            font=("Tahoma", 9, "bold"),
        )
        self._title_lbl.pack(side=tk.RIGHT)

        self._pts_wrap = tk.Frame(self._inner)
        self._pts_wrap.pack(side=tk.RIGHT, padx=(18, 16))

        self._pts_lbl = tk.Label(self._pts_wrap, text="تعداد نقاط:", font=("Tahoma", 9))
        self._pts_lbl.pack(side=tk.RIGHT, padx=(0, 6))

        self._inc_btn = ModernButton(self._pts_wrap, text="＋", command=lambda: self._step_points(1), variant="secondary", padx=7, pady=2)
        self._inc_btn.pack(side=tk.RIGHT, padx=2)
        HoverTooltip(self._inc_btn, "افزایش نقاط خط برش", "اضافه کردن نقطه کنترلی برای برش‌های منحنی یا چندتکه‌ای")

        self._count_badge = tk.Label(self._pts_wrap, text="2", font=("Consolas", 10, "bold"), width=3, relief=tk.FLAT, highlightthickness=1)
        self._count_badge.pack(side=tk.RIGHT, padx=2)

        self._dec_btn = ModernButton(self._pts_wrap, text="－", command=lambda: self._step_points(-1), variant="secondary", padx=7, pady=2)
        self._dec_btn.pack(side=tk.RIGHT, padx=2)
        HoverTooltip(self._dec_btn, "کاهش نقاط خط برش", "کم کردن تعداد نقاط تا حداقل ۲ نقطه (ابتدا و انتها)")

        self._cancel_btn = ModernButton(self._inner, text="انصراف", icon_name="close", command=self.cancel_requested.emit, variant="secondary", padx=10, pady=4)
        self._cancel_btn.pack(side=tk.LEFT, padx=(0, 6))
        HoverTooltip(self._cancel_btn, "انصراف از ویرایش", "بازگشت بدون ذخیره تغییر خط برش", "Esc")

        self._reset_btn = ModernButton(self._inner, text="خودکار", icon_name="reset", command=self.reset_auto_requested.emit, variant="secondary", padx=10, pady=4)
        self._reset_btn.pack(side=tk.LEFT, padx=4)
        HoverTooltip(self._reset_btn, "بازگشت به برش هوشمند", "حذف خط دستی این صفحه و بازگشت به تشخیص خودکار")

        self._apply_btn = ModernButton(self._inner, text="اعمال برش", icon_name="check", command=self.apply_requested.emit, variant="primary", padx=12, pady=4)
        self._apply_btn.pack(side=tk.LEFT, padx=4)
        HoverTooltip(self._apply_btn, "اعمال خط برش جدید", "نصف کردن صفحه دقیقاً از روی خط تنظیم‌شده", "Enter")

        self._bottom_border = tk.Frame(self, height=1)
        self._bottom_border.pack(fill=tk.X, side=tk.BOTTOM)

    def set_point_count(self, count: int) -> None:
        self._point_count = max(2, min(8, int(count)))
        self._count_badge.configure(text=str(self._point_count))

    def _step_points(self, delta: int) -> None:
        new_count = max(2, min(8, self._point_count + delta))
        if new_count != self._point_count:
            self.set_point_count(new_count)
            self.point_count_changed.emit(new_count)

    def apply_palette(self, p: dict[str, str]) -> None:
        self._palette = p
        bg = p["surface_alt"]
        self.configure(bg=bg)
        self._inner.configure(bg=bg)
        self._pts_wrap.configure(bg=bg)
        self._bottom_border.configure(bg=p["accent"])
        self._title_lbl.configure(bg=bg, fg=p["accent"])
        self._pts_lbl.configure(bg=bg, fg=p["text"])
        self._count_badge.configure(bg=p["input_bg"], fg=p["text"], highlightbackground=p["border"])
        for btn in (self._inc_btn, self._dec_btn, self._cancel_btn, self._reset_btn, self._apply_btn):
            btn.apply_palette(p)

class ControlPanel(tk.Frame):
    """Modern card-based side panel for visual split editing, orientation, and optical display filters."""

    PRESET_ITEMS: tuple[tuple[str, str], ...] = (
        ("اصلی / روز (Alabaster)", "original"),
        ("کاغذ کتان (Sepia)", "sepia"),
        ("سبز یشمی روز (Green Day)", "green_day"),
        ("سربی شب (Slate Dark)", "dark"),
        ("قهوه‌ای شب (Espresso)", "warm_night"),
        ("سبز یشمی شب (Green Night)", "green_night"),
        ("کتاب‌خوان (E-Ink)", "eink"),
    )

    VIEW_MODES: tuple[tuple[str, ViewMode], ...] = (
        ("دو نیمه کنار هم (هوشمند)", "split"),
        ("تمام‌صفحه (لغو برش)", "full"),
        ("صفحه خام PDF (بدون جداسازی)", "raw"),
    )

    def __init__(self, parent: tk.Widget) -> None:
        super().__init__(parent, width=288)
        self.pack_propagate(False)

        self.view_mode_changed = Event()
        self.split_edit_requested = Event()
        self.manual_split_reset_requested = Event()
        self.rotate_requested = Event()
        self.rtl_changed = Event()
        self.display_settings_changed = Event()
        self.focus_release_requested = Event()

        self._suppress_events: bool = False
        self._display_after_id: Optional[str] = None
        self._rtl_state: bool = True

        self._mode_label_to_val = {lbl: val for lbl, val in self.VIEW_MODES}
        self._mode_val_to_label = {val: lbl for lbl, val in self.VIEW_MODES}
        self._preset_label_to_val = {lbl: val for lbl, val in self.PRESET_ITEMS}
        self._preset_val_to_label = {val: lbl for lbl, val in self.PRESET_ITEMS}

        self._cards: list[tk.Frame] = []
        self._card_rows: list[tk.Frame] = []
        self._card_titles: list[tk.Label] = []
        self._card_labels: list[tk.Label] = []
        self._muted_labels: list[tk.Label] = []
        self._buttons: list[ModernButton] = []
        self._sliders: list[ModernSlider] = []

        self._header_lbl = tk.Label(self, text="تنظیمات برش و مطالعه", font=("Tahoma", 10, "bold"), anchor=tk.E)
        self._header_lbl.pack(fill=tk.X, padx=14, pady=(12, 8))

        self._build_split_card()
        self._build_display_card()

    def _make_card(self, title: str) -> tk.Frame:
        card = tk.Frame(self, highlightthickness=1, padx=11, pady=10)
        card.pack(fill=tk.X, padx=10, pady=(0, 10))
        self._cards.append(card)

        hdr = tk.Label(card, text=title, font=("Tahoma", 9, "bold"), anchor=tk.E)
        hdr.pack(fill=tk.X, pady=(0, 8))
        self._card_titles.append(hdr)
        return card

    def _build_split_card(self) -> None:
        card = self._make_card("برش و جهت صفحه")

        row1 = tk.Frame(card)
        row1.pack(fill=tk.X, pady=(0, 10))
        self._card_rows.append(row1)

        lbl_mode = tk.Label(row1, text="نمایش:", font=("Tahoma", 9))
        lbl_mode.pack(side=tk.RIGHT, padx=(6, 0))
        self._card_labels.append(lbl_mode)

        self._mode_var = tk.StringVar(value=self.VIEW_MODES[0][0])
        self._mode_combo = ttk.Combobox(
            row1,
            textvariable=self._mode_var,
            values=[lbl for lbl, _ in self.VIEW_MODES],
            state="readonly",
            justify=tk.RIGHT,
        )
        self._mode_combo.pack(side=tk.LEFT, fill=tk.X, expand=True)
        self._mode_combo.bind("<<ComboboxSelected>>", self._on_mode_selected)
        HoverTooltip(self._mode_combo, "حالت نمایش صفحه", "تغییر بین نمای دو نیمه هوشمند، تمام‌صفحه یا خام PDF", "F")

        self._edit_split_btn = ModernButton(
            card,
            text="تنظیم دستی خط برش روی صفحه",
            icon_name="cut",
            command=self.split_edit_requested.emit,
            variant="primary",
            padx=10,
            pady=6,
        )
        self._edit_split_btn.pack(fill=tk.X, pady=(0, 6))
        self._buttons.append(self._edit_split_btn)
        HoverTooltip(
            self._edit_split_btn,
            "ویرایشگر بصری خط برش",
            "نمایش کامل صفحه و جابه‌جایی خط برش به‌صورت صاف، اریب یا چندنقطه‌ای",
            "C",
        )

        self._auto_split_btn = ModernButton(
            card,
            text="بازگشت به برش خودکار",
            icon_name="reset",
            command=self.manual_split_reset_requested.emit,
            variant="secondary",
            icon_size=14,
            padx=8,
            pady=5,
        )
        self._auto_split_btn.pack(fill=tk.X, pady=(0, 10))
        self._buttons.append(self._auto_split_btn)
        HoverTooltip(self._auto_split_btn, "برش هوشمند خودکار", "حذف خط برش دستی این صفحه و بازگشت به حالت خودکار")

        row2 = tk.Frame(card)
        row2.pack(fill=tk.X)
        self._card_rows.append(row2)

        self._rotate_btn = ModernButton(
            row2,
            text="چرخش ۹۰°",
            icon_name="rotate",
            command=self.rotate_requested.emit,
            variant="secondary",
            icon_size=14,
            padx=8,
            pady=5,
        )
        self._rotate_btn.pack(side=tk.RIGHT, fill=tk.X, expand=True, padx=(0, 4))
        self._buttons.append(self._rotate_btn)
        HoverTooltip(self._rotate_btn, "چرخش صفحه", "چرخش ۹۰ درجه ساعتگرد برای صفحات خوابیده اسکن‌شده", "R")

        self._rtl_btn = ModernButton(
            row2,
            text="فارسی (RTL)",
            command=self._on_rtl_toggled,
            variant="secondary",
            padx=8,
            pady=5,
        )
        self._rtl_btn.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(4, 0))
        self._buttons.append(self._rtl_btn)
        HoverTooltip(self._rtl_btn, "جهت خواندن کتاب", "تغییر چیدمان دو نیمه بین فارسی (راست به چپ) و انگلیسی")

    def _build_display_card(self) -> None:
        card = self._make_card("نور و فیلتر مطالعه")

        row_preset = tk.Frame(card)
        row_preset.pack(fill=tk.X, pady=(0, 10))
        self._card_rows.append(row_preset)

        lbl_preset = tk.Label(row_preset, text="تم:", font=("Tahoma", 9))
        lbl_preset.pack(side=tk.RIGHT, padx=(6, 0))
        self._card_labels.append(lbl_preset)

        self._preset_var = tk.StringVar(value=self.PRESET_ITEMS[0][0])
        self._preset_combo = ttk.Combobox(
            row_preset,
            textvariable=self._preset_var,
            values=[lbl for lbl, _ in self.PRESET_ITEMS],
            state="readonly",
            justify=tk.RIGHT,
        )
        self._preset_combo.pack(side=tk.LEFT, fill=tk.X, expand=True)
        self._preset_combo.bind("<<ComboboxSelected>>", self._on_preset_selected)
        HoverTooltip(self._preset_combo, "تم مطالعه", "تغییر رنگ صفحه و هماهنگ‌سازی خودکار کل پنجره")

        self._brightness_slider, self._brightness_lbl = self._add_filter_slider(
            card, "نور:", 30, 160, 100, "نور صفحه", "کاهش یا افزایش روشنایی صفحه کتاب"
        )
        self._contrast_slider, self._contrast_lbl = self._add_filter_slider(
            card, "کنتراست:", 50, 200, 100, "کنتراست", "پررنگ‌تر کردن متن کتاب‌های اسکن‌شده و کم‌رنگ"
        )
        self._warmth_slider, self._warmth_lbl = self._add_filter_slider(
            card, "نور گرم:", 0, 100, 0, "فیلتر نور آبی", "افزایش گرمای رنگ صفحه برای مطالعه طولانی در شب"
        )
        self._sharpness_slider, self._sharpness_lbl = self._add_filter_slider(
            card, "وضوح:", 50, 200, 100, "وضوح متن", "شفاف‌تر کردن لبه‌های حروف در صفحات کمی تار"
        )

        reset_btn = ModernButton(
            card,
            text="بازنشانی فیلترها",
            icon_name="reset",
            command=self.reset_display_settings,
            variant="secondary",
            icon_size=14,
            padx=8,
            pady=5,
        )
        reset_btn.pack(fill=tk.X, pady=(8, 0))
        self._buttons.append(reset_btn)
        HoverTooltip(reset_btn, "بازنشانی تنظیمات نوری", "برگرداندن تم، نور، کنتراست و گرما به حالت پیش‌فرض")

    def _add_filter_slider(
        self,
        parent: tk.Widget,
        title: str,
        min_v: int,
        max_v: int,
        default: int,
        tip_title: str,
        tip_desc: str,
    ) -> tuple[ModernSlider, tk.Label]:
        row = tk.Frame(parent)
        row.pack(fill=tk.X, pady=3)
        self._card_rows.append(row)

        lbl = tk.Label(row, text=title, font=("Tahoma", 9), width=7, anchor=tk.E)
        lbl.pack(side=tk.RIGHT)
        self._card_labels.append(lbl)

        val_lbl = tk.Label(row, text=f"{default}%", font=("Consolas", 9), width=5, anchor=tk.W)
        val_lbl.pack(side=tk.LEFT)
        self._muted_labels.append(val_lbl)

        def _on_slide(val: float) -> None:
            pct = int(round(val))
            val_lbl.configure(text=f"{pct}%")
            if not self._suppress_events:
                self._schedule_display_emit()

        slider = ModernSlider(row, min_v, max_v, default, on_change=_on_slide)
        slider.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=4)
        self._sliders.append(slider)
        HoverTooltip(slider, tip_title, tip_desc)
        return slider, val_lbl

    def _on_mode_selected(self, _event: tk.Event) -> None:
        self.focus_release_requested.emit()
        if self._suppress_events:
            return
        mode = self._mode_label_to_val.get(self._mode_var.get(), "split")
        self.view_mode_changed.emit(mode)

    def _on_preset_selected(self, _event: tk.Event) -> None:
        self.focus_release_requested.emit()
        self._emit_display_now()

    def _on_rtl_toggled(self) -> None:
        self._rtl_state = not self._rtl_state
        self._rtl_btn.set_text("فارسی (RTL)" if self._rtl_state else "انگلیسی (LTR)")
        self.rtl_changed.emit(self._rtl_state)

    def _schedule_display_emit(self) -> None:
        if self._display_after_id is not None:
            self.after_cancel(self._display_after_id)
        self._display_after_id = self.after(30, self._emit_display_now)

    def _emit_display_now(self) -> None:
        self._display_after_id = None
        self.display_settings_changed.emit(self.get_display_settings())

    def get_display_settings(self) -> dict:
        preset = self._preset_label_to_val.get(self._preset_var.get(), "original")
        return {
            "preset": preset,
            "brightness": round(self._brightness_slider.get()) / 100.0,
            "contrast": round(self._contrast_slider.get()) / 100.0,
            "warmth": round(self._warmth_slider.get()) / 100.0,
            "sharpness": round(self._sharpness_slider.get()) / 100.0,
        }

    def set_display_settings(self, cfg: dict, emit: bool = False) -> None:
        self._suppress_events = True
        preset_key = cfg.get("preset", "original")
        if preset_key in self._preset_val_to_label:
            self._preset_var.set(self._preset_val_to_label[preset_key])

        b_val = max(30, min(160, int(round(float(cfg.get("brightness", 1.0)) * 100))))
        c_val = max(50, min(200, int(round(float(cfg.get("contrast", 1.0)) * 100))))
        w_val = max(0, min(100, int(round(float(cfg.get("warmth", 0.0)) * 100))))
        s_val = max(50, min(200, int(round(float(cfg.get("sharpness", 1.0)) * 100))))

        self._brightness_slider.set(b_val, silent=True)
        self._contrast_slider.set(c_val, silent=True)
        self._warmth_slider.set(w_val, silent=True)
        self._sharpness_slider.set(s_val, silent=True)

        self._brightness_lbl.configure(text=f"{b_val}%")
        self._contrast_lbl.configure(text=f"{c_val}%")
        self._warmth_lbl.configure(text=f"{w_val}%")
        self._sharpness_lbl.configure(text=f"{s_val}%")
        self._suppress_events = False

        if emit:
            self._emit_display_now()

    def reset_display_settings(self) -> None:
        self.set_display_settings(
            {"preset": "original", "brightness": 1.0, "contrast": 1.0, "warmth": 0.0, "sharpness": 1.0},
            emit=True,
        )

    def set_view_mode(self, mode: ViewMode, emit: bool = False) -> None:
        if mode not in self._mode_val_to_label:
            return
        self._suppress_events = True
        self._mode_var.set(self._mode_val_to_label[mode])
        self._suppress_events = False
        if emit:
            self.view_mode_changed.emit(mode)

    def set_rtl_state(self, rtl: bool) -> None:
        self._rtl_state = rtl
        self._rtl_btn.set_text("فارسی (RTL)" if rtl else "انگلیسی (LTR)")

    def apply_palette(self, p: dict[str, str]) -> None:
        self.configure(bg=p["surface"])
        self._header_lbl.configure(bg=p["surface"], fg=p["text"])
        for card in self._cards:
            card.configure(bg=p["card"], highlightbackground=p["border"])
        for row in self._card_rows:
            row.configure(bg=p["card"])
        for lbl in self._card_titles:
            lbl.configure(bg=p["card"], fg=p["accent"])
        for lbl in self._card_labels:
            lbl.configure(bg=p["card"], fg=p["text"])
        for lbl in self._muted_labels:
            lbl.configure(bg=p["card"], fg=p["muted"])
        for btn in self._buttons:
            btn.apply_palette(p)
        for slider in self._sliders:
            slider.apply_palette(p)


class HistoryDialog(tk.Toplevel):
    """Modal dialog displaying saved reading history and bookmarks with themed title bar."""

    def __init__(
        self,
        parent: tk.Widget,
        entries: list[HistoryViewItem],
        on_jump: Callable[[int, int], None],
        palette: dict[str, str],
    ) -> None:
        super().__init__(parent)
        self.title("تاریخچه مطالعه و نشانه‌گذاری‌ها")
        self.geometry("540x410")
        self.transient(parent)
        self.grab_set()
        self.configure(bg=palette["bg"])

        apply_windows_titlebar_style(
            self,
            dark=(palette["is_dark"] == "1"),
            caption_hex=palette["surface"],
            text_hex=palette["text"],
            border_hex=palette["border"],
        )

        self._entries = entries
        self._on_jump = on_jump

        tk.Label(
            self,
            text="برای پرش سریع به هر صفحه، روی آن دوبار کلیک کنید:",
            bg=palette["bg"],
            fg=palette["muted"],
            font=("Tahoma", 9),
            anchor=tk.E,
        ).pack(fill=tk.X, padx=14, pady=(12, 6))

        list_frame = tk.Frame(self, bg=palette["bg"])
        list_frame.pack(fill=tk.BOTH, expand=True, padx=14, pady=(0, 10))

        self._listbox = tk.Listbox(
            list_frame,
            bg=palette["input_bg"],
            fg=palette["text"],
            selectbackground=palette["select_bg"],
            selectforeground=palette["select_fg"],
            font=("Tahoma", 9),
            relief=tk.FLAT,
            highlightthickness=1,
            highlightbackground=palette["border"],
            highlightcolor=palette["accent"],
            justify=tk.RIGHT,
        )
        scroll = ttk.Scrollbar(list_frame, orient=tk.VERTICAL, command=self._listbox.yview)
        self._listbox.configure(yscrollcommand=scroll.set)
        scroll.pack(side=tk.LEFT, fill=tk.Y)
        self._listbox.pack(side=tk.RIGHT, fill=tk.BOTH, expand=True)

        if not entries:
            self._listbox.insert(tk.END, "هنوز تاریخچه یا نشانه‌ای ثبت نشده است.")
            self._listbox.configure(state=tk.DISABLED)
        else:
            for item in entries:
                tag = "★ نشانه" if item.is_bookmark else "• مطالعه"
                sub_str = f" (بخش {item.sub_page})" if item.sub_page > 1 else ""
                note_part = f" — {item.label}" if item.label else ""
                self._listbox.insert(
                    tk.END,
                    f"{tag}  |  صفحه {item.pdf_page}{sub_str}  |  {item.formatted_time}{note_part}",
                )
            self._listbox.selection_set(0)
            self._listbox.bind("<Double-Button-1>", lambda _e: self._jump_selected())

        btn_row = tk.Frame(self, bg=palette["bg"])
        btn_row.pack(fill=tk.X, padx=14, pady=(0, 12))

        close_btn = ModernButton(btn_row, text="بستن", command=self.destroy, variant="secondary", padx=14, pady=5)
        close_btn.apply_palette(palette)
        close_btn.pack(side=tk.LEFT)

        if entries:
            jump_btn = ModernButton(
                btn_row,
                text="رفتن به صفحه انتخاب‌شده",
                icon_name="check",
                command=self._jump_selected,
                variant="primary",
                padx=14,
                pady=5,
            )
            jump_btn.apply_palette(palette)
            jump_btn.pack(side=tk.LEFT, padx=(8, 0))

    def _jump_selected(self) -> None:
        sel = self._listbox.curselection()
        if not sel or not self._entries:
            return
        entry = self._entries[sel[0]]
        self.destroy()
        self._on_jump(entry.pdf_page, entry.sub_page)


class TextSelectionPopup(tk.Toplevel):
    def __init__(self, parent: tk.Widget, screen_pos: tuple[int, int], palette: dict[str, str], on_action: Callable[[str, str], None], on_close: Callable[[], None]) -> None:
        super().__init__(parent)
        self.wm_overrideredirect(True)
        try:
            self.wm_attributes("-topmost", True)
        except tk.TclError:
            pass
        self._palette = palette
        self._on_action = on_action
        self._on_close = on_close
        self._extracted_text: str = ""
        self._ready: bool = False
        bg = palette["surface"]
        frame = tk.Frame(self, bg=bg, highlightbackground=palette["accent"], highlightthickness=1, padx=8, pady=6)
        frame.pack()
        self._status_lbl = tk.Label(frame, text="در حال خواندن متن...", bg=bg, fg=palette["muted"], font=("Tahoma", 8), anchor=tk.E, justify=tk.RIGHT, wraplength=260)
        self._status_lbl.pack(fill=tk.X, pady=(0, 6))
        btn_row = tk.Frame(frame, bg=bg)
        btn_row.pack(fill=tk.X)
        self._copy_btn = ModernButton(btn_row, text="copy", command=lambda: self._trigger("copy"), variant="secondary", padx=10, pady=4)
        self._quote_btn = ModernButton(btn_row, text="quote", command=lambda: self._trigger("quote"), variant="secondary", padx=10, pady=4)
        self._note_btn = ModernButton(btn_row, text="note", command=lambda: self._trigger("note"), variant="primary", padx=10, pady=4)
        self._close_btn = ModernButton(btn_row, text="✕", command=self.close_popup, variant="toolbar", padx=6, pady=4)
        for b in (self._copy_btn, self._quote_btn, self._note_btn, self._close_btn):
            b.apply_palette(palette)
        self._note_btn.pack(side=tk.RIGHT, padx=(0, 4))
        self._quote_btn.pack(side=tk.RIGHT, padx=4)
        self._copy_btn.pack(side=tk.RIGHT, padx=4)
        self._close_btn.pack(side=tk.LEFT, padx=(6, 0))
        self.bind("<Escape>", lambda _e: self.close_popup())
        self.update_idletasks()
        pw, ph = max(210, self.winfo_reqwidth()), max(68, self.winfo_reqheight())
        sw, sh = self.winfo_screenwidth(), self.winfo_screenheight()
        x = max(8, min(int(screen_pos[0] - pw // 2), sw - pw - 8))
        y = int(screen_pos[1])
        if y + ph > sh - 14:
            y = max(8, y - ph - 36)
        self.wm_geometry(f"+{x}+{y}")

    def set_extracted_text(self, text: str) -> None:
        if not self.winfo_exists():
            return
        clean = (text or "").strip()
        if not clean:
            self._ready = False
            self._status_lbl.configure(text="متنی در این محدوده تشخیص داده نشد.", fg=self._palette.get("warn", "#B7791F"))
            return
        self._extracted_text = clean
        self._ready = True
        preview = " ".join(clean.split())
        self._status_lbl.configure(text=(preview[:58] + "...") if len(preview) > 58 else preview, fg=self._palette["text"])

    def set_error(self, msg: str) -> None:
        if not self.winfo_exists():
            return
        self._ready = False
        self._status_lbl.configure(text=msg, fg=self._palette.get("warn", "#B7791F"))

    def _trigger(self, action: str) -> None:
        if not self._ready or not self._extracted_text:
            return
        txt = self._extracted_text
        self.close_popup()
        self._on_action(action, txt)

    def close_popup(self) -> None:
        try:
            self.destroy()
        except tk.TclError:
            pass
        self._on_close()


class ReaderMainWindow(tk.Tk):
    """Polished lightweight tkinter window with reading-calibrated themes, dark title bar, and visual split editor."""

    def __init__(self) -> None:
        super().__init__()
        self.title("کتاب‌خوان هوشمند PDF")
        sw = max(800, self.winfo_screenwidth())
        sh = max(600, self.winfo_screenheight())
        init_w = min(1340, max(760, sw - 40))
        init_h = min(830, max(520, sh - 80))
        self.geometry(f"{init_w}x{init_h}")
        self.minsize(min(740, sw - 40), min(500, sh - 80))

        # Public events matching Module 5 controller
        self.open_pdf_requested = Event()
        self.navigate_requested = Event()
        self.goto_page_requested = Event()
        self.view_mode_changed = Event()
        self.split_edit_requested = Event()
        self.manual_split_points_applied = Event()
        self.manual_split_reset_requested = Event()
        self.split_edit_cancelled = Event()
        self.rotate_requested = Event()
        self.rtl_changed = Event()
        self.display_settings_changed = Event()
        self.note_saved = Event()
        self.bookmark_requested = Event()
        self.history_requested = Event()
        self.export_notes_requested = Event()
        self.closing_requested = Event()
        self.annotation_stroke_added = Event()
        self.annotation_erase_requested = Event()
        self.annotation_undo_requested = Event()
        self.annotation_clear_page_requested = Event()
        self.annotation_settings_changed = Event()
        self.note_style_changed = Event()
        self.text_region_selected = Event()

        self._current_view_mode: ViewMode = "split"
        self._note_position: NotePosition = "bottom"
        self._notes_visible: bool = True
        self._dock_visible: bool = True
        self._saved_note_height: int = 155
        self._ui_theme: UIThemeName = "light"
        self._status_after_id: Optional[str] = None
        self._total_pages: int = 1
        self._suppress_spin: bool = False
        self._toolbar_buttons: list[ModernButton] = []
        self._tb_priority_text_btns: set[ModernButton] = set()
        self._tb_density: str = "full"
        self._tb_tier_widths: dict[str, int] = {}
        self._tb_reflow_after_id: Optional[str] = None
        self._tb_last_width: int = 0
        self._text_sel_popup: Optional[TextSelectionPopup] = None
        self._cat_stage: int = 0
        self._book_title_raw: str = ""
        self._current_pdf_page: int = 1

        self._style = ttk.Style(self)
        if "clam" in self._style.theme_names():
            self._style.theme_use("clam")

        self._setup_toolbar()
        self._setup_split_editor_bar()
        self._setup_body()
        self._setup_statusbar()
        self._cat_manager = cat_mode.CatModeManager(self)
        self._connect_internal_events()
        self._bind_shortcuts()
        self.apply_ui_theme("light")

        self.after(30, self._sync_windows_titlebar)
        self.protocol("WM_DELETE_WINDOW", self._handle_close)

    def _setup_toolbar(self) -> None:
        self._toolbar = tk.Frame(self, height=48)
        self._toolbar.pack(side=tk.TOP, fill=tk.X)

        self._tb_separators: list[tk.Frame] = []

        def add_sep() -> None:
            sep = tk.Frame(self._toolbar, width=1, height=22)
            sep.pack(side=tk.RIGHT, padx=7, pady=10)
            self._tb_separators.append(sep)

        def add_btn(
            text: str,
            icon: str,
            cmd: Callable[[], None],
            tip_title: str,
            tip_desc: str,
            shortcut: Optional[str] = None,
            padx: int = 9,
        ) -> ModernButton:
            btn = ModernButton(self._toolbar, text=text, icon_name=icon, command=cmd, variant="toolbar", padx=padx, pady=6)
            btn.pack(side=tk.RIGHT, padx=2, pady=6)
            self._toolbar_buttons.append(btn)
            HoverTooltip(btn, tip_title, tip_desc, shortcut)
            return btn

        # File
        self._open_btn = add_btn("باز کردن", "open", self._prompt_open_file, "باز کردن کتاب PDF", "انتخاب فایل PDF جدید از سیستم", "Ctrl+O")
        add_sep()

        # Page Navigation (Arrow keys)
        add_btn("قبلی", "prev", lambda: self._emit_navigate(-1), "صفحه قبلی", "رفتن به صفحه قبلی کتاب", "→ / ↑")

        self._page_var = tk.StringVar(value="1")
        self._page_spin = ttk.Spinbox(
            self._toolbar,
            from_=1,
            to=1,
            width=5,
            textvariable=self._page_var,
            justify=tk.CENTER,
            command=self._on_page_spin_submitted,
        )
        self._page_spin.pack(side=tk.RIGHT, padx=4, pady=8)
        self._page_var.trace_add("write", self._normalize_page_var)
        self._page_spin.bind("<Return>", lambda _e: self._on_page_spin_submitted())
        self._page_spin.bind("<KP_Enter>", lambda _e: self._on_page_spin_submitted())
        self._page_spin.bind("<KeyPress>", self._on_page_spin_keypress)
        self._page_spin.bind("<FocusIn>", lambda _e: self.after(10, lambda: self._page_spin.selection_range(0, tk.END)), add="+")
        HoverTooltip(self._page_spin, "شماره صفحه", "شماره صفحه دلخواه را وارد کرده و Enter بزنید.", "Enter")

        self._total_pages_label = tk.Label(self._toolbar, text=" از 0 ", font=("Tahoma", 9))
        self._total_pages_label.pack(side=tk.RIGHT, padx=(2, 4))

        add_btn("بعدی", "next", lambda: self._emit_navigate(1), "صفحه بعدی", "رفتن به صفحه بعدی کتاب", "← / ↓")
        add_sep()

        # Highlighter & Marker Tool
        self._annotate_btn = add_btn(
            "هایلایت",
            "highlight",
            self.toggle_annotation_mode,
            "هایلایت و ماژیک خط‌کشی",
            "باز کردن نوار ابزار هایلایت، ماژیک، رنگ‌های تم و خط‌کش",
            "M",
        )

        # Visual Split Editor, Full Page & Rotate
        self._select_text_btn = add_btn(
            "انتخاب متن",
            "select_text",
            self.toggle_text_select_mode,
            "انتخاب متن (OCR)",
            "کشیدن کادر دور متن برای copy، quote یا درج در note",
            "X",
        )
        self._cut_btn = add_btn(
            "خط برش",
            "cut",
            self.split_edit_requested.emit,
            "تنظیم دستی خط برش",
            "نمایش کامل صفحه برای جابه‌جایی صاف، اریب یا چندنقطه‌ای خط برش",
            "C",
        )
        self._full_btn = add_btn(
            "تمام‌صفحه",
            "full",
            self._on_full_toggle,
            "تمام‌صفحه / لغو برش",
            "بازگشت فوری به نمایش یک‌تکه صفحه (مناسب نمودار و جدول)",
            "F",
        )
        add_btn("چرخش", "rotate", self.rotate_requested.emit, "چرخش ۹۰ درجه", "چرخش ساعتگرد برای اسکن‌های خوابیده", "R")
        add_sep()

        # Compact Icon-Only Zoom Controls
        add_btn("", "zoom_in", lambda: self.canvas.zoom_in(), "بزرگ‌نمایی", "بزرگ کردن تصویر صفحه کتاب", "Ctrl+=", padx=7)
        add_btn("", "zoom_out", lambda: self.canvas.zoom_out(), "کوچک‌نمایی", "کوچک کردن تصویر صفحه کتاب", "Ctrl+-", padx=7)
        add_btn("", "fit", lambda: self.canvas.fit_to_window(), "تطبیق با پنجره", "اندازه خودکار متناسب با عرض لپ‌تاپ", "Ctrl+0", padx=7)
        add_sep()

        # Notes, Bookmarks, History & Export
        self._notes_btn = add_btn(
            "یادداشت",
            "note",
            lambda: self.set_notes_visible(not self._notes_visible),
            "نمایش / مخفی یادداشت",
            "باز یا بسته کردن کادر خلاصه‌نویسی صفحه فعلی",
            "N",
        )
        add_btn("", "swap", self.toggle_note_position, "یادداشت بالا / پایین", "جابه‌جایی کادر یادداشت بین بالا و پایین صفحه", "T", padx=7)
        add_btn("نشانه", "bookmark", self._prompt_bookmark, "نشانه‌گذاری صفحه", "ثبت صفحه فعلی همراه با تاریخ و عنوان یادآور", "B")
        add_btn("تاریخچه", "history", self.history_requested.emit, "تاریخچه و نشانه‌ها", "مشاهده صفحات خوانده‌شده با تاریخ و پرش سریع", "H")

        self._export_btn = add_btn(
            "خروجی ▾",
            "export",
            self._show_export_menu,
            "خروجی خلاصه یادداشت‌ها",
            "دریافت فایل یکپارچه کل یادداشت‌های کتاب (HTML / MD / TXT)",
            "Ctrl+E",
        )
        self._export_menu = tk.Menu(self, tearoff=0)
        self._export_menu.add_command(
            label="خروجی HTML (شیک و مناسب چاپ / PDF)",
            command=lambda: self.export_notes_requested.emit("html"),
        )
        self._export_menu.add_command(
            label="خروجی Markdown (.md)",
            command=lambda: self.export_notes_requested.emit("md"),
        )
        self._export_menu.add_command(
            label="خروجی متن ساده (.txt)",
            command=lambda: self.export_notes_requested.emit("txt"),
        )

        add_sep()

        # Settings Panel Toggle
        self._settings_btn = add_btn(
            "تنظیمات",
            "settings",
            self.toggle_controls_panel,
            "پنل تنظیمات برش و نور",
            "باز یا جمع کردن پنل کناری برای مطالعه تمام‌عرض",
            "S",
        )

        self._tb_priority_text_btns = {
            self._open_btn,
            self._notes_btn,
            self._export_btn,
            self._settings_btn,
        }
        self._toolbar.bind("<Configure>", self._on_toolbar_configure)
        self.after(60, self._reflow_toolbar)

        self._toolbar_border = tk.Frame(self, height=1)
        self._toolbar_border.pack(side=tk.TOP, fill=tk.X)

    def _on_toolbar_configure(self, event: tk.Event) -> None:
        w = int(getattr(event, "width", 0) or 0)
        if w < 100 or abs(w - self._tb_last_width) < 4:
            return
        self._tb_last_width = w
        self._schedule_toolbar_reflow(delay_ms=35)

    def _schedule_toolbar_reflow(self, delay_ms: int = 35) -> None:
        if self._tb_reflow_after_id is not None:
            try:
                self.after_cancel(self._tb_reflow_after_id)
            except tk.TclError:
                pass
        self._tb_reflow_after_id = self.after(delay_ms, self._reflow_toolbar)

    def _apply_toolbar_density(self, tier: str) -> None:
        self._tb_density = tier
        if tier == "full":
            btn_pack_x, sep_pack_x, font_sz, icon_sz, spin_w, spin_px, lbl_sz = 2, 7, 9, 16, 5, 4, 9
        elif tier == "compact":
            btn_pack_x, sep_pack_x, font_sz, icon_sz, spin_w, spin_px, lbl_sz = 1, 4, 8, 15, 5, 3, 8
        elif tier == "hybrid":
            btn_pack_x, sep_pack_x, font_sz, icon_sz, spin_w, spin_px, lbl_sz = 1, 3, 8, 16, 4, 2, 8
        else:  # "icons"
            btn_pack_x, sep_pack_x, font_sz, icon_sz, spin_w, spin_px, lbl_sz = 1, 2, 8, 16, 4, 2, 8

        for btn in self._toolbar_buttons:
            has_text = bool(btn._raw_text)
            if tier == "full":
                show_txt = has_text
                px = btn._base_padx
                py = 6
            elif tier == "compact":
                show_txt = has_text
                px = max(4, btn._base_padx - 4)
                py = 5
            elif tier == "hybrid":
                show_txt = has_text and (btn in self._tb_priority_text_btns)
                px = 6 if show_txt else 5
                py = 5
            else:
                show_txt = False
                px = 5
                py = 5

            btn.set_density(
                show_text=show_txt,
                font_size=font_sz,
                padx=px,
                pady=py,
                icon_size=icon_sz,
            )
            btn.pack_configure(padx=btn_pack_x, pady=6)

        for sep in self._tb_separators:
            sep.pack_configure(padx=sep_pack_x, pady=10)

        self._page_spin.configure(width=spin_w)
        self._page_spin.pack_configure(padx=spin_px, pady=8)
        self._total_pages_label.configure(font=("Tahoma", lbl_sz))

    def _reflow_toolbar(self) -> None:
        self._tb_reflow_after_id = None
        if not self.winfo_exists():
            return
        avail_w = self._toolbar.winfo_width()
        if avail_w < 120:
            self._schedule_toolbar_reflow(delay_ms=60)
            return

        budget_w = avail_w - 10
        tiers = ("full", "compact", "hybrid", "icons")

        # Measure current tier first
        self._toolbar.update_idletasks()
        cur_req = self._toolbar.winfo_reqwidth()
        self._tb_tier_widths[self._tb_density] = cur_req

        # If current tier already fits and the next wider tier still wouldn't fit (with 20px hysteresis), keep it
        cur_idx = tiers.index(self._tb_density) if self._tb_density in tiers else 0
        if cur_req <= budget_w:
            if cur_idx == 0:
                return
            wider_tier = tiers[cur_idx - 1]
            cached_wider = self._tb_tier_widths.get(wider_tier)
            if cached_wider is not None and cached_wider > (budget_w - 20):
                return

        # Pick the widest tier that fits inside budget_w
        for tier in tiers:
            cached = self._tb_tier_widths.get(tier)
            if cached is not None and cached > budget_w and tier != "icons":
                continue
            if self._tb_density != tier:
                self._apply_toolbar_density(tier)
                self._toolbar.update_idletasks()
            req_w = self._toolbar.winfo_reqwidth()
            self._tb_tier_widths[tier] = req_w
            if req_w <= budget_w or tier == "icons":
                break

    def _setup_split_editor_bar(self) -> None:
        self.split_editor_bar = SplitEditorBar(self)
        self.annotation_bar = AnnotationBar(self)

    def _setup_body(self) -> None:
        self._body = tk.Frame(self)
        self._body.pack(side=tk.TOP, fill=tk.BOTH, expand=True)

        self.controls = ControlPanel(self._body)
        self._dock_border = tk.Frame(self._body, width=1)

        self._paned = tk.PanedWindow(self._body, orient=tk.VERTICAL, sashwidth=5, bd=0, relief=tk.FLAT)
        self.canvas = ZoomablePageCanvas(self._paned)
        self.loading_overlay = PageLoadingOverlay(self.canvas)
        self.note_panel = NotePanel(self._paned)

        self._paned.add(self.canvas, stretch="always", minsize=220)
        self._paned.add(self.note_panel, stretch="never", minsize=110, height=self._saved_note_height)

        self.controls.pack(side=tk.LEFT, fill=tk.Y)
        self._dock_border.pack(side=tk.LEFT, fill=tk.Y)
        self._paned.pack(side=tk.RIGHT, fill=tk.BOTH, expand=True)

    def _setup_statusbar(self) -> None:
        self._status_border = tk.Frame(self, height=1)
        self._status_border.pack(side=tk.BOTTOM, fill=tk.X)

        self._status_bar = tk.Frame(self, height=28)
        self._status_bar.pack(side=tk.BOTTOM, fill=tk.X)

        self._status_msg_label = tk.Label(self._status_bar, text="", font=("Tahoma", 8), anchor=tk.E)
        self._status_msg_label.pack(side=tk.RIGHT, padx=12, pady=4)

        self._meta_label = tk.Label(
            self._status_bar,
            text="آماده برای باز کردن کتاب",
            font=("Tahoma", 8),
            padx=10,
            pady=2,
            relief=tk.FLAT,
            highlightthickness=1,
        )
        self._meta_label.pack(side=tk.LEFT, padx=12, pady=3)

    def _connect_internal_events(self) -> None:
        self.note_panel.note_saved.connect(self.note_saved.emit)
        self.note_panel.swap_position_requested.connect(self.toggle_note_position)
        self.note_panel.hide_requested.connect(lambda: self.set_notes_visible(False))

        self.controls.view_mode_changed.connect(self._on_control_view_mode)
        self.controls.split_edit_requested.connect(self.split_edit_requested.emit)
        self.controls.manual_split_reset_requested.connect(self.manual_split_reset_requested.emit)
        self.controls.rotate_requested.connect(self.rotate_requested.emit)
        self.controls.rtl_changed.connect(self.rtl_changed.emit)
        self.controls.display_settings_changed.connect(self._on_display_settings_changed)
        self.controls.focus_release_requested.connect(self.canvas.focus_canvas)

        self.split_editor_bar.apply_requested.connect(self._on_split_edit_apply)
        self.split_editor_bar.cancel_requested.connect(self.split_edit_cancelled.emit)
        self.split_editor_bar.reset_auto_requested.connect(self.manual_split_reset_requested.emit)
        self.split_editor_bar.point_count_changed.connect(self.canvas.set_edit_point_count)

        self.annotation_bar.settings_changed.connect(self.canvas.set_annotation_settings)
        self.annotation_bar.settings_changed.connect(self.annotation_settings_changed.emit)
        self.note_panel.style_settings_changed.connect(self.note_style_changed.emit)
        self.annotation_bar.undo_requested.connect(self.annotation_undo_requested.emit)
        self.annotation_bar.clear_page_requested.connect(self.annotation_clear_page_requested.emit)
        self.annotation_bar.close_requested.connect(self.exit_annotation_mode)

        self.canvas.annotation_stroke_added.connect(self.annotation_stroke_added.emit)
        self.canvas.annotation_erase_requested.connect(self.annotation_erase_requested.emit)
        self.canvas.text_region_selected.connect(self.text_region_selected.emit)

    def _bind_shortcuts(self) -> None:
        self.bind_all("<KeyPress>", self._on_global_key_press)

    def _is_typing_widget(self, widget: Optional[tk.Widget]) -> bool:
        return isinstance(widget, (tk.Text, tk.Entry, ttk.Entry, tk.Spinbox, ttk.Spinbox, ttk.Combobox))

    def _on_global_key_press(self, event: tk.Event) -> Optional[str]:
        ctrl = bool(event.state & 0x0004)
        ks = event.keysym.lower()
        kc = event.keycode if sys.platform == "win32" else -1
        focused = self.focus_get()

        # Quick Enter / Escape while editing the visual split line
        if self.canvas.is_edit_mode and not self._is_typing_widget(focused):
            if ks in ("return", "kp_enter"):
                self._on_split_edit_apply()
                return "break"
            if ks == "escape":
                self.split_edit_cancelled.emit()
                return "break"

        if self.canvas.is_annotate_mode and not self._is_typing_widget(focused):
            if ks == "escape":
                self.exit_annotation_mode()
                return "break"

        if self.canvas.is_text_select_mode and not self._is_typing_widget(focused):
            if ks == "escape":
                self.exit_text_select_mode()
                return "break"

        if ctrl:
            if (ks == "z" or kc == 90) and self.canvas.is_annotate_mode and not self._is_typing_widget(focused):
                self.annotation_undo_requested.emit()
                return "break"
            if ks == "o" or kc == 79:
                self._prompt_open_file()
                return "break"
            if ks == "s" or kc == 83:
                self.note_panel.flush_save()
                return "break"
            if ks == "e" or kc == 69:
                self._show_export_menu()
                return "break"
            if ks in ("equal", "plus", "kp_add"):
                self.canvas.zoom_in()
                return "break"
            if ks in ("minus", "kp_subtract"):
                self.canvas.zoom_out()
                return "break"
            if ks in ("0", "kp_0"):
                self.canvas.fit_to_window()
                return "break"
            return None

        if self._is_typing_widget(focused):
            return None

        # Arrow-key page navigation (disabled during split-line editing to prevent accidental page turns)
        if not self.canvas.is_edit_mode:
            if ks in ("left", "down"):
                self._emit_navigate(1)
                return "break"
            if ks in ("right", "up"):
                self._emit_navigate(-1)
                return "break"

        if ks == "m" or kc == 77:
            self.toggle_annotation_mode()
            return "break"
        if ks == "x" or kc == 88:
            self.toggle_text_select_mode()
            return "break"
        if ks == "c" or kc == 67:
            self.split_edit_requested.emit()
            return "break"
        if ks == "f" or kc == 70:
            self._on_full_toggle()
            return "break"
        if ks == "r" or kc == 82:
            self.rotate_requested.emit()
            return "break"
        if ks == "n" or kc == 78:
            self.set_notes_visible(not self._notes_visible)
            return "break"
        if ks == "t" or kc == 84:
            self.toggle_note_position()
            return "break"
        if ks == "b" or kc == 66:
            self._prompt_bookmark()
            return "break"
        if ks == "h" or kc == 72:
            self.history_requested.emit()
            return "break"
        if ks == "s" or kc == 83:
            self.toggle_controls_panel()
            return "break"
        return None

    def _show_export_menu(self) -> None:
        x = self._export_btn.winfo_rootx()
        y = self._export_btn.winfo_rooty() + self._export_btn.winfo_height() + 2
        self._export_menu.tk_popup(x, y)

    def _apply_app_icon(self) -> None:
        import os, sys
        base = getattr(sys, '_MEIPASS', os.path.dirname(os.path.abspath(__file__)))
        for cand in (os.path.join(base, 'app.ico'), os.path.join(os.getcwd(), 'app.ico')):
            if os.path.isfile(cand):
                try:
                    self.iconbitmap(cand)
                except Exception:
                    pass
                break

    def _active_palette(self) -> dict[str, str]:
        return cat_mode.get_cat_palette(self._ui_theme, THEME_PALETTES[self._ui_theme], self._cat_stage)

    def cycle_cat_mode(self) -> None:
        self.set_cat_mode((self._cat_stage + 1) % 3)

    def set_cat_mode(self, stage: int) -> None:
        stage = max(0, min(2, int(stage)))
        self._cat_stage = stage
        IconFactory.set_cat_stage(stage)
        self.loading_overlay.set_cat_stage(stage)
        self._cat_manager.set_stage(stage)
        self.apply_ui_theme(self._ui_theme)
        self._refresh_window_title()

    def notify_cat_event(self, event_name: str, **kwargs: Any) -> None:
        self._cat_manager.on_event(event_name, **kwargs)

    def _refresh_window_title(self) -> None:
        base = f"{self._book_title_raw} — کتاب‌خوان هوشمند PDF" if self._book_title_raw else "کتاب‌خوان هوشمند PDF"
        if self._cat_stage == 1:
            self.title(f"🐾 {base} (حالت گربه‌ای)")
        elif self._cat_stage >= 2:
            self.title(f"🐱 {base} — ساعت ۳ صبح [OIIA]")
        else:
            self.title(base)

    def _sync_windows_titlebar(self) -> None:
        p = self._active_palette()
        apply_windows_titlebar_style(
            self,
            dark=(p["is_dark"] == "1"),
            caption_hex=p["surface"],
            text_hex=p["text"],
            border_hex=p["border"],
        )

    def apply_ui_theme(self, theme_name: UIThemeName) -> None:
        """Applies cohesive adaptive styling across toolbar, sidebar, dialogs, and Windows title bar."""
        self._ui_theme = theme_name
        p = self._active_palette()

        self.configure(bg=p["bg"])
        self._body.configure(bg=p["bg"])
        self._paned.configure(bg=p["border"])
        self._toolbar.configure(bg=p["surface"])
        self._toolbar_border.configure(bg=p["border"])
        self._dock_border.configure(bg=p["border"])
        self._status_border.configure(bg=p["border"])
        self._status_bar.configure(bg=p["surface"])

        for sep in self._tb_separators:
            sep.configure(bg=p["border"])

        self._total_pages_label.configure(bg=p["surface"], fg=p["muted"])
        self._status_msg_label.configure(bg=p["surface"], fg=p["muted"])
        self._meta_label.configure(
            bg=p["surface_alt"],
            fg=p["muted"],
            highlightbackground=p["border"],
        )
        self._export_menu.configure(
            bg=p["surface"],
            fg=p["text"],
            activebackground=p["checked_bg"],
            activeforeground=p["accent"],
        )

        s = self._style
        s.configure(
            "TCombobox",
            fieldbackground=p["input_bg"],
            background=p["surface_alt"],
            foreground=p["text"],
            arrowcolor=p["icon"],
            bordercolor=p["border"],
            padding=5,
        )
        s.map("TCombobox", fieldbackground=[("readonly", p["input_bg"])], foreground=[("readonly", p["text"])])

        s.configure(
            "TSpinbox",
            fieldbackground=p["input_bg"],
            background=p["surface_alt"],
            foreground=p["text"],
            arrowcolor=p["icon"],
            bordercolor=p["border"],
            padding=4,
        )
        s.configure("TScrollbar", background=p["border"], troughcolor=p["surface"], arrowcolor=p["muted"])

        self.option_add("*TCombobox*Listbox.background", p["surface"])
        self.option_add("*TCombobox*Listbox.foreground", p["text"])
        self.option_add("*TCombobox*Listbox.selectBackground", p["checked_bg"])
        self.option_add("*TCombobox*Listbox.selectForeground", p["accent"])

        for btn in self._toolbar_buttons:
            btn.apply_palette(p)
        self.split_editor_bar.apply_palette(p)
        self.annotation_bar.set_theme(theme_name, p, auto_select_default=True)
        self.canvas.set_annotation_settings(self.annotation_bar.get_settings())
        self.controls.apply_palette(p)
        self.note_panel.apply_palette(p)
        self.canvas.apply_palette(p)
        self.loading_overlay.apply_palette(p)
        self._cat_manager.apply_palette(p)
        self._refresh_toggle_styles()
        self._sync_windows_titlebar()

    def _refresh_toggle_styles(self) -> None:
        self._annotate_btn.set_active(self.canvas.is_annotate_mode)
        self._select_text_btn.set_active(self.canvas.is_text_select_mode)
        self._cut_btn.set_active(self.canvas.is_edit_mode)
        self._full_btn.set_active(self._current_view_mode != "split" and not self.canvas.is_edit_mode)
        self._notes_btn.set_active(self._notes_visible)
        self._settings_btn.set_active(self._dock_visible)

    def _on_display_settings_changed(self, cfg: dict) -> None:
        target_theme = preset_to_ui_theme(str(cfg.get("preset", "original")))
        if target_theme != self._ui_theme:
            self.apply_ui_theme(target_theme)
        self.display_settings_changed.emit(cfg)

    def _on_split_edit_apply(self) -> None:
        points = self.canvas.get_edit_points()
        self.manual_split_points_applied.emit(points)

    def _emit_navigate(self, delta: int) -> None:
        self.note_panel.flush_save()
        self.navigate_requested.emit(delta)

    def _normalize_page_var(self, *_args: Any) -> None:
        if self._suppress_spin:
            return
        val = self._page_var.get()
        normalized = val.translate(_PERSIAN_DIGIT_TRANS)
        if normalized != val:
            try:
                pos = self._page_spin.index(tk.INSERT)
            except tk.TclError:
                pos = len(normalized)
            self._suppress_spin = True
            self._page_var.set(normalized)
            self._suppress_spin = False
            try:
                self._page_spin.icursor(pos)
            except tk.TclError:
                pass

    def _on_page_spin_keypress(self, event: tk.Event) -> Optional[str]:
        if event.state & (0x0004 | 0x20000):
            return None
        ch = event.char or ""
        digit: Optional[str] = None
        if len(ch) == 1 and ch in _PERSIAN_ARABIC_DIGITS:
            digit = ch.translate(_PERSIAN_DIGIT_TRANS)
        elif sys.platform == "win32" and not (event.state & 0x0001):
            if 48 <= event.keycode <= 57:
                digit = chr(event.keycode)
            elif 96 <= event.keycode <= 105:
                digit = str(event.keycode - 96)
        if digit is not None:
            try:
                if self._page_spin.selection_present():
                    self._page_spin.delete("sel.first", "sel.last")
            except tk.TclError:
                pass
            self._page_spin.insert(tk.INSERT, digit)
            return "break"
        return None

    def _restore_page_spin_value(self) -> None:
        self._suppress_spin = True
        self._page_var.set(str(max(1, min(self._current_pdf_page, self._total_pages))))
        self._suppress_spin = False

    def _on_page_spin_submitted(self) -> None:
        if self._suppress_spin:
            return
        raw_text = self._page_var.get().strip()
        norm_cmd = (
            raw_text.translate(_PERSIAN_DIGIT_TRANS)
            .replace("\u200c", "")
            .replace("ي", "ی")
            .replace("ك", "ک")
            .lower()
        )
        letters_only = re.sub(r"[0-9\s]+", "", norm_cmd)

        if letters_only in cat_mode.CAT_TRIGGER_WORDS or any(w in norm_cmd for w in ("میو", "miew", "meow", "mew")):
            self._restore_page_spin_value()
            self.canvas.focus_canvas()
            self.cycle_cat_mode()
            return
        if letters_only in cat_mode.CAT_EXIT_WORDS or any(w in norm_cmd for w in ("پیشت", "psht", "کیش")):
            self._restore_page_spin_value()
            self.canvas.focus_canvas()
            if self._cat_stage > 0:
                self.set_cat_mode(0)
            return

        raw = raw_text.translate(_PERSIAN_DIGIT_TRANS)
        if not raw.isdigit():
            return
        self.note_panel.flush_save()
        self.canvas.focus_canvas()
        self.goto_page_requested.emit(int(raw))

    def _on_full_toggle(self) -> None:
        mode: ViewMode = "split" if self._current_view_mode != "split" else "full"
        self._current_view_mode = mode
        self.controls.set_view_mode(mode, emit=False)
        self._refresh_toggle_styles()
        self.view_mode_changed.emit(mode)

    def _on_control_view_mode(self, mode: str) -> None:
        self._current_view_mode = mode  # type: ignore[assignment]
        self._refresh_toggle_styles()
        self.view_mode_changed.emit(mode)

    def _prompt_open_file(self) -> None:
        path = filedialog.askopenfilename(
            parent=self,
            title="انتخاب فایل PDF کتاب",
            filetypes=[("PDF Files", "*.pdf"), ("All Files", "*.*")],
        )
        if path:
            self.note_panel.flush_save()
            self.open_pdf_requested.emit(path)

    def _prompt_bookmark(self) -> None:
        label = simpledialog.askstring(
            "ثبت نشانه‌گذاری",
            "عنوان یادآوری برای این صفحه (اختیاری):",
            parent=self,
        )
        if label is not None:
            self.bookmark_requested.emit(label.strip())

    def toggle_controls_panel(self) -> None:
        self.set_controls_visible(not self._dock_visible)

    def set_controls_visible(self, visible: bool) -> None:
        self._dock_visible = visible
        if visible:
            self.controls.pack(side=tk.LEFT, fill=tk.Y, before=self._paned)
            self._dock_border.pack(side=tk.LEFT, fill=tk.Y, before=self._paned)
        else:
            self.controls.pack_forget()
            self._dock_border.pack_forget()
        self._refresh_toggle_styles()

    def _capture_note_height(self) -> None:
        if self._notes_visible and str(self.note_panel) in self._paned.panes():
            h = self.note_panel.winfo_height()
            if h >= 90:
                self._saved_note_height = h

    def _rebuild_panes(self) -> None:
        for pane_name in list(self._paned.panes()):
            self._paned.forget(pane_name)

        if self._notes_visible and self._note_position == "top":
            self._paned.add(self.note_panel, stretch="never", minsize=110, height=self._saved_note_height)
            self._paned.add(self.canvas, stretch="always", minsize=220)
        elif self._notes_visible:
            self._paned.add(self.canvas, stretch="always", minsize=220)
            self._paned.add(self.note_panel, stretch="never", minsize=110, height=self._saved_note_height)
        else:
            self._paned.add(self.canvas, stretch="always", minsize=220)

    def set_notes_visible(self, visible: bool) -> None:
        self._capture_note_height()
        self._notes_visible = visible
        self._rebuild_panes()
        self._refresh_toggle_styles()
        if visible:
            self.note_panel.focus_editor()
        else:
            self.canvas.focus_canvas()

    def ensure_notes_open_for_quote(self, min_height: int = 250) -> None:
        """Opens the note panel and ensures enough height for the quote line + annotation line."""
        cur_h = self.note_panel.winfo_height() if self._notes_visible else 0
        if self._saved_note_height < min_height:
            self._saved_note_height = min_height
        if not self._notes_visible:
            self._notes_visible = True
            self._rebuild_panes()
            self._refresh_toggle_styles()
        elif cur_h < min_height:
            self._rebuild_panes()
        self.update_idletasks()
        self.note_panel.focus_editor()

    def set_note_position(self, position: NotePosition, show_notes: bool = True) -> None:
        self._capture_note_height()
        self._note_position = "top" if position == "top" else "bottom"
        self.note_panel.set_position_label(self._note_position)
        if show_notes:
            self._notes_visible = True
        self._rebuild_panes()
        self._refresh_toggle_styles()
        if show_notes:
            self.note_panel.focus_editor()

    def toggle_note_position(self) -> None:
        next_pos: NotePosition = "top" if self._note_position == "bottom" else "bottom"
        self.set_note_position(next_pos, show_notes=True)

    def maximize(self) -> None:
        try:
            if sys.platform == "win32":
                self.state("zoomed")
            else:
                self.attributes("-zoomed", True)
        except tk.TclError:
            pass

    def export_ui_state(self) -> dict:
        self._capture_note_height()
        is_max = False
        try:
            if sys.platform == "win32":
                is_max = self.state() == "zoomed"
            else:
                is_max = bool(self.attributes("-zoomed"))
        except tk.TclError:
            pass

        return {
            "display": self.controls.get_display_settings(),
            "view_mode": self._current_view_mode,
            "note_position": self._note_position,
            "notes_visible": self._notes_visible,
            "dock_visible": self._dock_visible,
            "note_height": self._saved_note_height,
            "window_width": self.winfo_width(),
            "window_height": self.winfo_height(),
            "maximized": is_max,
        }

    def restore_ui_state(self, state: dict) -> None:
        display_cfg = state.get("display")
        if isinstance(display_cfg, dict):
            self.controls.set_display_settings(display_cfg, emit=False)
            self.apply_ui_theme(preset_to_ui_theme(str(display_cfg.get("preset", "original"))))

        mode = state.get("view_mode", "split")
        if mode in ("split", "full", "raw"):
            self._current_view_mode = mode
            self.controls.set_view_mode(mode, emit=False)

        note_h = state.get("note_height")
        if not isinstance(note_h, int):
            sizes = state.get("splitter_sizes")
            if isinstance(sizes, list) and len(sizes) == 2 and isinstance(sizes[1], int):
                note_h = sizes[1]
        if isinstance(note_h, int) and 90 <= note_h <= 500:
            self._saved_note_height = note_h

        note_pos = state.get("note_position", "bottom")
        if note_pos in ("top", "bottom"):
            self._note_position = note_pos
            self.note_panel.set_position_label(note_pos)

        self._notes_visible = bool(state.get("notes_visible", True))
        self._rebuild_panes()

        self.set_controls_visible(bool(state.get("dock_visible", True)))

        win_w = state.get("window_width")
        win_h = state.get("window_height")
        if isinstance(win_w, int) and isinstance(win_h, int) and win_w >= 740 and win_h >= 500:
            sw = max(800, self.winfo_screenwidth())
            sh = max(600, self.winfo_screenheight())
            safe_w = min(win_w, max(740, sw - 24))
            safe_h = min(win_h, max(500, sh - 70))
            self.geometry(f"{safe_w}x{safe_h}")

        self._refresh_toggle_styles()
        self._tb_tier_widths.clear()
        self._schedule_toolbar_reflow(delay_ms=80)

    # --- Public Controller API (called by Module 5 main.py) ---

    @property
    def is_split_edit_mode(self) -> bool:
        return self.canvas.is_edit_mode

    @property
    def is_annotation_mode(self) -> bool:
        return self.canvas.is_annotate_mode

    def toggle_annotation_mode(self) -> None:
        if self.canvas.is_annotate_mode:
            self.exit_annotation_mode()
        else:
            if self.canvas.is_text_select_mode:
                self.exit_text_select_mode()
            if self.canvas.is_edit_mode:
                self.split_edit_cancelled.emit()
            self._cat_manager.pause_for_editing_tool()
            if not self.annotation_bar.winfo_ismapped():
                self.annotation_bar.pack(side=tk.TOP, fill=tk.X, before=self._body)
            self.canvas.enter_annotation_mode(self.annotation_bar.get_settings())
            self.canvas.focus_canvas()
            self._refresh_toggle_styles()
            self.show_status_message("حالت هایلایت و خط‌کشی فعال شد • بازگشت: Ctrl+Z • خروج: Esc", 4000)

    def exit_annotation_mode(self) -> None:
        if self.annotation_bar.winfo_ismapped():
            self.annotation_bar.pack_forget()
        self.canvas.exit_annotation_mode()
        self._refresh_toggle_styles()

    @property
    def is_text_select_mode(self) -> bool:
        return self.canvas.is_text_select_mode

    def toggle_text_select_mode(self) -> None:
        if self.canvas.is_text_select_mode:
            self.exit_text_select_mode()
        else:
            if self.canvas.is_annotate_mode:
                self.exit_annotation_mode()
            if self.canvas.is_edit_mode:
                self.split_edit_cancelled.emit()
            self._cat_manager.pause_for_editing_tool()
            self.canvas.enter_text_select_mode()
            self.canvas.focus_canvas()
            self._refresh_toggle_styles()
            self.show_status_message("حالت انتخاب متن فعال شد • دور متن کادر بکشید (خروج: Esc)", 4000)

    def exit_text_select_mode(self) -> None:
        self.close_text_selection_popup()
        self.canvas.exit_text_select_mode()
        self._refresh_toggle_styles()

    def close_text_selection_popup(self) -> None:
        if self._text_sel_popup is not None:
            pop = self._text_sel_popup
            self._text_sel_popup = None
            try:
                if pop.winfo_exists():
                    pop.destroy()
            except tk.TclError:
                pass
        self.canvas.clear_text_selection()

    def show_text_selection_popup(self, screen_pos: tuple[int, int], on_action: Callable[[str, str], None]) -> TextSelectionPopup:
        self.close_text_selection_popup()
        def _on_close() -> None:
            self._text_sel_popup = None
            self.canvas.clear_text_selection()
        pop = TextSelectionPopup(self, screen_pos=screen_pos, palette=self._active_palette(), on_action=on_action, on_close=_on_close)
        self._text_sel_popup = pop
        return pop

    def enter_split_edit_mode(
        self,
        single_page_img: Image.Image,
        canvas_rgb: tuple[int, int, int],
        points: Sequence[tuple[float, float]],
    ) -> None:
        self._cat_manager.pause_for_editing_tool()
        if self.canvas.is_annotate_mode:
            self.exit_annotation_mode()
        self.split_editor_bar.set_point_count(max(2, len(points)))
        if not self.split_editor_bar.winfo_ismapped():
            self.split_editor_bar.pack(side=tk.TOP, fill=tk.X, before=self._body)
        self.canvas.set_canvas_rgb(canvas_rgb)
        self.canvas.enter_split_edit_mode(single_page_img, points)
        self.canvas.focus_canvas()
        self._refresh_toggle_styles()

    def update_split_edit_image(self, single_page_img: Image.Image, canvas_rgb: tuple[int, int, int]) -> None:
        self.canvas.set_canvas_rgb(canvas_rgb)
        self.canvas.set_page_image(single_page_img)

    def exit_split_edit_mode(self) -> None:
        if self.split_editor_bar.winfo_ismapped():
            self.split_editor_bar.pack_forget()
        self.canvas.exit_split_edit_mode()
        self.canvas.focus_canvas()
        self._refresh_toggle_styles()

    def set_book_title(self, title: str) -> None:
        self._book_title_raw = title
        self._refresh_window_title()

    def set_busy(self, busy: bool) -> None:
        try:
            self.configure(cursor="watch" if busy else "")
            self.update_idletasks()
        except tk.TclError:
            pass

    def show_loading(self, message: str = "\u062f\u0631 \u062d\u0627\u0644 \u0628\u0627\u0631\u06af\u0630\u0627\u0631\u06cc...", delay_ms: int = 60) -> None:
        self.loading_overlay.show(message, delay_ms=delay_ms)

    def hide_loading(self) -> None:
        self.loading_overlay.hide()

    def set_page_number_preview(self, pdf_page: int) -> None:
        self._suppress_spin = True
        self._page_var.set(str(max(1, min(pdf_page, self._total_pages))))
        self._suppress_spin = False

    def set_page_image(self, pil_image: Image.Image, canvas_rgb: tuple[int, int, int]) -> None:
        self.canvas.set_canvas_rgb(canvas_rgb)
        self.canvas.set_page_image(pil_image)

    def set_page_metadata(
        self,
        pdf_page: int,
        total_pages: int,
        sub_page: int = 1,
        total_sub_pages: int = 1,
        split_status: str = "auto_split",
        rotation_cw: int = 0,
        rtl: bool = True,
    ) -> None:
        self._current_pdf_page = max(1, pdf_page)
        self._total_pages = max(1, total_pages)
        self._suppress_spin = True
        self._page_spin.configure(from_=1, to=self._total_pages)
        self._page_var.set(str(max(1, min(pdf_page, self._total_pages))))
        self._suppress_spin = False

        sub_info = f" (بخش {sub_page}/{total_sub_pages})" if total_sub_pages > 1 else ""
        self._total_pages_label.configure(text=f" از {total_pages}{sub_info} ")
        self._tb_tier_widths.clear()
        self._schedule_toolbar_reflow(delay_ms=20)

        self.controls.set_rtl_state(rtl)
        dir_text = "فارسی" if rtl else "انگلیسی"
        self._meta_label.configure(
            text=f"برش: {split_status}   •   چرخش: {rotation_cw}°   •   جهت: {dir_text}"
        )
        self._cat_manager.on_page_changed(pdf_page, total_pages)

    def set_note_text(self, text: str, updated_label: str = "") -> None:
        self.note_panel.set_note_content(text, updated_label)

    def show_status_message(self, message: str, timeout_ms: int = 3500) -> None:
        self._status_msg_label.configure(text=message)
        if self._status_after_id is not None:
            self.after_cancel(self._status_after_id)
        if timeout_ms > 0:
            self._status_after_id = self.after(timeout_ms, lambda: self._status_msg_label.configure(text=""))

    def show_history_dialog(
        self,
        entries: list[HistoryViewItem],
        on_jump: Callable[[int, int], None],
    ) -> None:
        HistoryDialog(self, entries=entries, on_jump=on_jump, palette=self._active_palette())

    def _handle_close(self) -> None:
        self._cat_manager.shutdown()
        self.note_panel.flush_save()
        self.closing_requested.emit()
        self.destroy()