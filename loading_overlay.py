from __future__ import annotations

from collections import deque
import os
import random
import sys
import tkinter as tk
from typing import Optional

from PIL import Image, ImageDraw, ImageOps, ImageTk


# (quote_text, avatar_key) -> maps exact quote numbers to a/b/c/d/e images
LOADING_QUOTES: tuple[tuple[str, str], ...] = (
    ("عینک زدی؟", "b"),                                                                        # 1
    ("قوز نکن", "b"),                                                                           # 2
    ("میو معو", "a"),                                                                           # 3
    ("داد از غم تنهایی", "b"),                                                                  # 4
    ("این بود تموم داستان", "b"),                                                               # 5
    ("چخبرا سناتور؟", "d"),                                                                     # 6
    ("دلم گرفته", "b"),                                                                         # 7
    ("لقولقولقوووو", "b"),                                                                      # 8
    ("اگر تو شاعری من بچه موذی", "b"),                                                          # 9
    ("غمگین ترین قسمت مجسمه لبخندی است که با چاقو تراشیدند", "c"),                              # 10
    ("حتی الان گرونیه ولی بعضیا مفت نمیارزن", "d"),                                             # 11
    ("خسته شدی نه؟", "b"),                                                                      # 12
    ("بابا کارت درسته", "b"),                                                                   # 13
    ("ریدم", "a"),                                                                              # 14
    ("آمد که بگیرد ز ممد نقطه ضعفی / بیچاره ندانست ممد نقطه ندارد", "b"),                       # 15
    ("همه اتون اگه متحد شید / نمیتونید حتی میم محمد شید", "b"),                                 # 16
    ("آنان که کیر مرا خدای خود میدانند / کفرش به کنار عجب خدایی دارند", "c"),                   # 17
    ("بریم؟", "a"),                                                                             # 18
    ("خجالت بکش همسن و سالای تو الان دست بچه اشونو گرفتن میرن زیرزمین", "b"),                   # 19
    ("از این حصار خسته ام", "c"),                                                               # 20
    ("اینم جایزه درس خوندنت", "e"),                                                             # 21
)

CAT_STAGE1_QUOTES: tuple[tuple[str, str], ...] = (
    ("دارم صفحه رو میارم، عجله نکن.", "a"),
    ("این همه می‌خونی آخرش یادت می‌مونه؟", "a"),
    ("میو معو", "a"),
    ("چشماتو جمع نکن، نورو تنظیم کن.", "a"),
    ("صفحه بعدی داره لود میشه... اگه حوصله‌م بکشه.", "a"),
    ("فقط یه لحظه، دارم پنجه می‌زنم رو رندر.", "a"),
)

CAT_STAGE2_QUOTES: tuple[tuple[str, str], ...] = (
    ("او-ای-ای-آ او-ای-ای-آ... صفحه داره میچرخه", "a"),
    ("ساعت ۳ صبحه و گربه رو کیبورد خوابیده", "a"),
    ("گربه نارنجی با تک سلول مغزیش داره PDF رو رندر میکنه", "a"),
    ("هاااا؟ الان کدوم پاراگراف بودیم؟", "a"),
    ("صفحه افتاد زیر مبل، الان درش میارم", "a"),
)

SPECIAL_QUOTE_INDEX = 20        # Quote #21 (0-based index)
SPECIAL_QUOTE_PROBABILITY = 0.20
RECENT_HISTORY_SIZE = 10

_AVATAR_ALIASES: dict[str, tuple[str, ...]] = {
    "e": ("e", "photo_2026-12-11_11-37-30"),
}


def _find_avatar_path(key: str) -> Optional[str]:
    """Searches assets/ and root folders (both dev script and PyInstaller bundle) for avatar images."""
    base_dirs: list[str] = []
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        base_dirs.append(meipass)
    script_dir = os.path.dirname(os.path.abspath(__file__))
    if script_dir not in base_dirs:
        base_dirs.append(script_dir)
    cwd = os.getcwd()
    if cwd not in base_dirs:
        base_dirs.append(cwd)

    names = _AVATAR_ALIASES.get(key, (key,))
    exts = (".jpg", ".jpeg", ".png", ".webp")
    for base in base_dirs:
        for sub in ("assets", ""):
            folder = os.path.join(base, sub) if sub else base
            for name in names:
                for ext in exts:
                    candidate = os.path.join(folder, f"{name}{ext}")
                    if os.path.isfile(candidate):
                        return candidate
    return None


def _load_rounded_avatar(key: str, size: int = 62, radius: int = 12) -> Optional[ImageTk.PhotoImage]:
    """Loads an avatar thumbnail with smooth rounded corners, preserving aspect ratio for wide images."""
    path = _find_avatar_path(key)
    if not path:
        return None
    try:
        with Image.open(path) as src:
            img = ImageOps.exif_transpose(src).convert("RGBA")
            aspect = img.width / max(1, img.height)
            if aspect > 1.35:
                # Preserve horizontal proportions for wide images (e.g. banknote meme)
                target_h = size
                target_w = min(int(round(target_h * aspect)), int(round(size * 2.6)))
                fitted = ImageOps.fit(
                    img,
                    (target_w, target_h),
                    method=Image.Resampling.LANCZOS,
                    centering=(0.5, 0.5),
                )
                eff_radius = max(6, radius - 4)
            else:
                target_w = size
                target_h = size
                fitted = ImageOps.fit(
                    img,
                    (target_w, target_h),
                    method=Image.Resampling.LANCZOS,
                    centering=(0.5, 0.35),
                )
                eff_radius = radius

        # 4x supersampled rounded mask for clean anti-aliased edges on any background
        ss = 4
        mask_hi = Image.new("L", (target_w * ss, target_h * ss), 0)
        draw = ImageDraw.Draw(mask_hi)
        draw.rounded_rectangle(
            (0, 0, target_w * ss - 1, target_h * ss - 1),
            radius=eff_radius * ss,
            fill=255,
        )
        mask = mask_hi.resize((target_w, target_h), Image.Resampling.LANCZOS)

        fitted.putalpha(mask)
        return ImageTk.PhotoImage(fitted)
    except Exception:
        return None


class PageLoadingOverlay(tk.Frame):
    """Smooth theme-aware animated loading card with quote-matched avatars centered over the canvas."""

    FRAME_MS = 28
    AVATAR_SIZE = 62

    def __init__(self, parent: tk.Widget) -> None:
        super().__init__(parent, highlightthickness=2, bd=0, padx=22, pady=15)
        self._palette: dict[str, str] = {}
        self._angle: float = 90.0
        self._visible: bool = False
        self._show_after_id: Optional[str] = None
        self._anim_after_id: Optional[str] = None
        self._recent_indices: deque[int] = deque(maxlen=RECENT_HISTORY_SIZE)

        # Lazy-loaded thumbnail cache (keeps PhotoImage references alive for Tkinter)
        self._avatar_cache: dict[str, Optional[ImageTk.PhotoImage]] = {}
        self._avatar_shown: bool = False
        self._cat_stage: int = 0

        self._row = tk.Frame(self, bd=0)
        self._row.pack()

        # Right: spinning progress ring
        self._spinner = tk.Canvas(self._row, width=42, height=42, highlightthickness=0, bd=0)
        self._spinner.pack(side=tk.RIGHT, padx=(14, 0))
        self._track_id = self._spinner.create_oval(5, 5, 37, 37, outline="#CBD5E1", width=4)
        self._arc_id = self._spinner.create_arc(
            5, 5, 37, 37, start=self._angle, extent=105, style=tk.ARC, outline="#2F5D8C", width=4
        )

        # Center: status title + random quote
        self._text_col = tk.Frame(self._row, bd=0)
        self._text_col.pack(side=tk.RIGHT)

        self._msg_lbl = tk.Label(
            self._text_col,
            text="در حال بارگذاری صفحه...",
            font=("Tahoma", 11, "bold"),
            anchor=tk.E,
            justify=tk.RIGHT,
        )
        self._msg_lbl.pack(anchor=tk.E)

        self._sub_lbl = tk.Label(
            self._text_col,
            text="",
            font=("Tahoma", 12, "bold"),
            anchor=tk.E,
            justify=tk.RIGHT,
            wraplength=400,
        )
        self._sub_lbl.pack(anchor=tk.E, pady=(6, 0))

        # Left: compact rounded avatar matched to the active quote
        self._avatar_lbl = tk.Label(self._row, bd=0, highlightthickness=0)

        self.bind("<Destroy>", self._on_destroy)

    def _get_avatar(self, key: str) -> Optional[ImageTk.PhotoImage]:
        if key not in self._avatar_cache:
            self._avatar_cache[key] = _load_rounded_avatar(key, size=self.AVATAR_SIZE)
        return self._avatar_cache[key]

    def _set_avatar(self, key: str) -> None:
        photo = self._get_avatar(key)
        if photo is not None:
            self._avatar_lbl.configure(image=photo)
            if not self._avatar_shown:
                self._avatar_lbl.pack(side=tk.LEFT, padx=(0, 16))
                self._avatar_shown = True
        else:
            if self._avatar_shown:
                self._avatar_lbl.pack_forget()
                self._avatar_shown = False

    def set_cat_stage(self, stage: int) -> None:
        self._cat_stage = max(0, min(2, int(stage)))

    def _pick_quote(self) -> tuple[str, str]:
        if self._cat_stage == 1:
            return random.choice(CAT_STAGE1_QUOTES)
        if self._cat_stage >= 2:
            return random.choice(CAT_STAGE2_QUOTES)
        """Picks a quote not seen in the last 10 reveals: 20% for #21 (when eligible), equal for #1-#20."""
        recent = set(self._recent_indices)
        normal_pool = [
            idx
            for idx in range(len(LOADING_QUOTES))
            if idx != SPECIAL_QUOTE_INDEX and idx not in recent
        ]
        special_eligible = SPECIAL_QUOTE_INDEX not in recent

        if special_eligible and (not normal_pool or random.random() < SPECIAL_QUOTE_PROBABILITY):
            chosen_idx = SPECIAL_QUOTE_INDEX
        elif normal_pool:
            chosen_idx = random.choice(normal_pool)
        else:
            chosen_idx = random.randrange(len(LOADING_QUOTES))

        self._recent_indices.append(chosen_idx)
        return LOADING_QUOTES[chosen_idx]

    def apply_palette(self, p: dict[str, str]) -> None:
        self._palette = p
        is_dark = p.get("is_dark") == "1"
        bg = p.get("surface_alt", "#25211D") if is_dark else p.get("surface", "#FAF9F6")
        border = p.get("accent_hover", "#D99E62") if is_dark else p.get("accent", "#2F5D8C")
        track = p.get("border", "#E2DFD7")
        text = p.get("text", "#23211E")
        quote_fg = border

        self.configure(bg=bg, highlightbackground=border, highlightcolor=border)
        self._row.configure(bg=bg)
        self._text_col.configure(bg=bg)
        self._spinner.configure(bg=bg)
        self._spinner.itemconfigure(self._track_id, outline=track)
        self._spinner.itemconfigure(self._arc_id, outline=border)
        self._msg_lbl.configure(bg=bg, fg=text)
        self._sub_lbl.configure(bg=bg, fg=quote_fg)
        self._avatar_lbl.configure(bg=bg)

    def show(self, message: str = "در حال بارگذاری صفحه...", delay_ms: int = 60) -> None:
        """Schedules or updates the loading overlay with optional anti-flicker delay."""
        self._msg_lbl.configure(text=message)
        if self._visible:
            self.lift()
            return

        self._cancel_show_timer()
        if delay_ms <= 0:
            self._reveal()
        else:
            self._show_after_id = self.after(delay_ms, self._reveal)

    def hide(self) -> None:
        """Hides the loading overlay and stops the animation timer immediately."""
        self._cancel_show_timer()
        self._cancel_anim_timer()
        if self._visible:
            self._visible = False
            try:
                self.place_forget()
            except tk.TclError:
                pass

    def _reveal(self) -> None:
        self._show_after_id = None
        if self._visible:
            return
        self._visible = True
        quote_text, avatar_key = self._pick_quote()
        self._sub_lbl.configure(text=quote_text)
        self._set_avatar(avatar_key)
        try:
            self.place(relx=0.5, rely=0.5, anchor=tk.CENTER)
            self.lift()
        except tk.TclError:
            self._visible = False
            return
        self._animate()

    def _animate(self) -> None:
        if not self._visible:
            self._anim_after_id = None
            return
        step = -26.0 if self._cat_stage >= 2 else -14.0
        self._angle = (self._angle + step) % 360.0
        try:
            self._spinner.itemconfigure(self._arc_id, start=self._angle)
            self._anim_after_id = self.after(self.FRAME_MS, self._animate)
        except tk.TclError:
            self._anim_after_id = None
            self._visible = False

    def _cancel_show_timer(self) -> None:
        if self._show_after_id is not None:
            try:
                self.after_cancel(self._show_after_id)
            except tk.TclError:
                pass
            self._show_after_id = None

    def _cancel_anim_timer(self) -> None:
        if self._anim_after_id is not None:
            try:
                self.after_cancel(self._anim_after_id)
            except tk.TclError:
                pass
            self._anim_after_id = None

    def _on_destroy(self, _event: tk.Event) -> None:
        self._cancel_show_timer()
        self._cancel_anim_timer()
        self._visible = False