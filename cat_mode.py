from __future__ import annotations

import math
import os
import random
import sys
import time
import tkinter as tk
from typing import Any, Callable, Optional

from PIL import Image, ImageDraw, ImageOps, ImageTk


CAT_TRIGGER_WORDS: set[str] = {"میو", "ميو", "miew", "meow"}
CAT_EXIT_WORDS: set[str] = {"پیشت", "پيشت", "psht", "کیش", "كيش"}

# Stage 1: Dry, understated feline overlays layered on top of each existing UI theme
_STAGE1_OVERLAYS: dict[str, dict[str, str]] = {
    "light": {
        "bg": "#F8F3EB",
        "surface": "#FDF9F3",
        "surface_alt": "#F2E9DD",
        "card": "#FFFBF5",
        "border": "#E3D4C3",
        "icon": "#5B483A",
        "accent": "#B85D3B",
        "accent_hover": "#984A2D",
        "accent_fg": "#FFFDF9",
        "checked_bg": "#F4E1D6",
        "hover_bg": "#EFE4D6",
        "select_bg": "#B85D3B",
        "split_line": "#B85D3B",
        "track": "#DCCAB7",
    },
    "sepia": {
        "bg": "#EFE5D5",
        "surface": "#F5ECE0",
        "surface_alt": "#E9DCC8",
        "card": "#F9F2E8",
        "border": "#D7C3AA",
        "accent": "#A85227",
        "accent_hover": "#8A401C",
        "checked_bg": "#ECD5C0",
        "hover_bg": "#E6D7C2",
        "select_bg": "#A85227",
        "split_line": "#A85227",
    },
    "green_day": {
        "bg": "#DDE7DB",
        "surface": "#E6EFE4",
        "surface_alt": "#D6E3D4",
        "card": "#ECF4EA",
        "border": "#BFCFBC",
        "accent": "#2E7555",
        "accent_hover": "#235C42",
        "checked_bg": "#CAE0D1",
        "hover_bg": "#D2E1D0",
        "select_bg": "#2E7555",
        "split_line": "#2E7555",
    },
    "dark": {
        "bg": "#111318",
        "surface": "#161920",
        "surface_alt": "#1E222B",
        "card": "#1A1E26",
        "border": "#2C3240",
        "icon": "#C5BA9F",
        "accent": "#DFA43A",
        "accent_hover": "#F0B954",
        "accent_fg": "#121419",
        "checked_bg": "#2F281A",
        "hover_bg": "#232732",
        "select_bg": "#C78F2C",
        "select_fg": "#121419",
        "split_line": "#DFA43A",
    },
    "warm_night": {
        "bg": "#151210",
        "surface": "#1C1815",
        "surface_alt": "#26201C",
        "card": "#211C18",
        "border": "#382E26",
        "icon": "#CDBCA8",
        "accent": "#E09242",
        "accent_hover": "#F0A75B",
        "accent_fg": "#151210",
        "checked_bg": "#3A2818",
        "hover_bg": "#2B241E",
        "select_bg": "#CE8135",
        "select_fg": "#151210",
        "split_line": "#E09242",
    },
    "green_night": {
        "bg": "#101612",
        "surface": "#151D18",
        "surface_alt": "#1C2720",
        "card": "#19231C",
        "border": "#2A3A30",
        "icon": "#B5C9B9",
        "accent": "#9AC962",
        "accent_hover": "#B0DC7B",
        "accent_fg": "#101612",
        "checked_bg": "#253821",
        "hover_bg": "#202D24",
        "select_bg": "#86B552",
        "select_fg": "#101612",
        "split_line": "#9AC962",
    },
}

# Stage 2 (3 AM Chaos): keeps the user's chosen light/dark/sepia/green base, amps up cat-eye & laser accents
_STAGE2_ACCENTS: dict[str, dict[str, str]] = {
    "light": {"accent": "#D9462F", "accent_hover": "#B83420", "checked_bg": "#FADCD6", "border": "#E3B8AE", "split_line": "#D9462F"},
    "sepia": {"accent": "#C94A1E", "accent_hover": "#A53813", "checked_bg": "#F2D1C2", "border": "#D9B09B", "split_line": "#C94A1E"},
    "green_day": {"accent": "#C85A28", "accent_hover": "#A4461B", "checked_bg": "#E8D5C5", "border": "#B8C9B5", "split_line": "#C85A28"},
    "dark": {"accent": "#F5B82E", "accent_hover": "#FFD05B", "checked_bg": "#3A2D12", "border": "#4A3C1E", "split_line": "#F5B82E"},
    "warm_night": {"accent": "#FF8C3B", "accent_hover": "#FFA463", "checked_bg": "#402412", "border": "#4E301D", "split_line": "#FF8C3B"},
    "green_night": {"accent": "#C4F042", "accent_hover": "#D7FF66", "checked_bg": "#2A3B14", "border": "#3B4F22", "split_line": "#C4F042"},
}


def get_cat_palette(theme_name: str, base_palette: dict[str, str], stage: int) -> dict[str, str]:
    """Layers Cat Mode colors cleanly onto whichever base theme the user selected."""
    if stage <= 0:
        return base_palette
    out = dict(base_palette)
    ov1 = _STAGE1_OVERLAYS.get(theme_name, _STAGE1_OVERLAYS["light"])
    out.update(ov1)
    if stage >= 2:
        ov2 = _STAGE2_ACCENTS.get(theme_name, _STAGE2_ACCENTS["dark"])
        out.update(ov2)
        out["select_bg"] = out["accent"]
    return out


def draw_cat_icon(
    d: ImageDraw.ImageDraw,
    name: str,
    pt: Callable[[float, float], tuple[float, float]],
    dim: int,
    w: int,
    c: str,
    stage: int = 1,
) -> bool:
    """Draws minimal monochrome feline vector icons for IconFactory. Returns True if handled."""
    if stage <= 0:
        return False

    if name == "open":
        # Folder with two crisp cat ears on top
        d.rounded_rectangle([pt(2.5, 7.5), pt(21.5, 19.8)], radius=2.2 * dim / 24, outline=c, width=w)
        d.line([pt(2.5, 11.2), pt(21.5, 11.2)], fill=c, width=w)
        d.polygon([pt(4.5, 7.5), pt(6.3, 3.3), pt(9.0, 7.5)], outline=c, width=w)
        d.polygon([pt(15.0, 7.5), pt(17.7, 3.3), pt(19.5, 7.5)], outline=c, width=w)
        return True

    if name == "zoom_in":
        # Cat eye with wide dilated hunting pupil
        d.arc([pt(2.0, 5.5), pt(22.0, 18.5)], start=195, end=345, fill=c, width=w)
        d.arc([pt(2.0, 5.5), pt(22.0, 18.5)], start=15, end=165, fill=c, width=w)
        d.ellipse([pt(8.2, 8.2), pt(15.8, 15.8)], fill=c)
        # Tiny catchlight cut-out dot
        d.ellipse([pt(12.6, 9.6), pt(14.3, 11.3)], fill=(0, 0, 0, 0))
        return True

    if name == "zoom_out":
        # Cat eye with narrow vertical slit pupil
        d.arc([pt(2.0, 5.5), pt(22.0, 18.5)], start=195, end=345, fill=c, width=w)
        d.arc([pt(2.0, 5.5), pt(22.0, 18.5)], start=15, end=165, fill=c, width=w)
        d.ellipse([pt(10.8, 7.2), pt(13.2, 16.8)], fill=c)
        return True

    if name == "cut":
        # Three minimal diagonal claw slashes
        d.line([pt(4.5, 17.5), pt(13.0, 4.5)], fill=c, width=w)
        d.line([pt(8.8, 19.5), pt(17.2, 5.5)], fill=c, width=w)
        d.line([pt(13.5, 19.5), pt(20.5, 9.0)], fill=c, width=w)
        return True

    if name == "select_text":
        # Laser target reticle
        d.ellipse([pt(4.2, 4.2), pt(19.8, 19.8)], outline=c, width=w)
        d.line([pt(12, 2.0), pt(12, 6.2)], fill=c, width=w)
        d.line([pt(12, 17.8), pt(12, 22.0)], fill=c, width=w)
        d.line([pt(2.0, 12), pt(6.2, 12)], fill=c, width=w)
        d.line([pt(17.8, 12), pt(22.0, 12)], fill=c, width=w)
        d.ellipse([pt(9.8, 9.8), pt(14.2, 14.2)], fill=c)
        return True

    if name == "bookmark":
        # Minimal horizontal fishbone
        d.line([pt(6.5, 12), pt(18.5, 12)], fill=c, width=w)
        d.polygon([pt(3.0, 12), pt(7.5, 8.2), pt(7.5, 15.8)], outline=c, width=w)
        for rx in (10.5, 13.5, 16.0):
            d.line([pt(rx, 8.6), pt(rx, 15.4)], fill=c, width=max(2, w - 1))
        d.line([pt(18.5, 12), pt(21.2, 8.8)], fill=c, width=w)
        d.line([pt(18.5, 12), pt(21.2, 15.2)], fill=c, width=w)
        return True

    if name == "note":
        # Page with pointed cat-ear top corners
        d.polygon(
            [pt(4.5, 7.0), pt(6.5, 3.2), pt(9.5, 6.5), pt(14.5, 6.5), pt(17.5, 3.2), pt(19.5, 7.0), pt(19.5, 20.5), pt(4.5, 20.5)],
            outline=c,
            width=w,
        )
        d.line([pt(8.0, 11.2), pt(16.0, 11.2)], fill=c, width=w)
        d.line([pt(8.0, 15.2), pt(14.0, 15.2)], fill=c, width=w)
        return True

    if name == "settings":
        # Minimal monochrome paw pad
        d.ellipse([pt(7.2, 11.5), pt(16.8, 19.6)], outline=c, width=w)
        d.ellipse([pt(4.2, 7.2), pt(7.6, 10.8)], fill=c)
        d.ellipse([pt(10.3, 4.6), pt(13.7, 8.4)], fill=c)
        d.ellipse([pt(16.4, 7.2), pt(19.8, 10.8)], fill=c)
        return True

    if name == "history":
        # Clock with subtle cat ears
        d.ellipse([pt(4.0, 6.0), pt(20.0, 21.2)], outline=c, width=w)
        d.line([pt(5.5, 8.0), pt(6.2, 3.5), pt(9.5, 6.3)], fill=c, width=w)
        d.line([pt(18.5, 8.0), pt(17.8, 3.5), pt(14.5, 6.3)], fill=c, width=w)
        d.line([pt(12.0, 9.6), pt(12.0, 13.6), pt(15.2, 15.6)], fill=c, width=w)
        return True

    if name == "highlight":
        # Paw-tip marker diagonal
        d.polygon([pt(4.5, 16.5), pt(14.2, 5.8), pt(19.2, 10.8), pt(9.5, 20.5)], outline=c, width=w)
        d.ellipse([pt(16.5, 4.0), pt(19.2, 6.7)], fill=c)
        d.line([pt(3.5, 20.5), pt(12.5, 20.5)], fill=c, width=w)
        return True

    if name == "full":
        # Box with cat ears
        d.rounded_rectangle([pt(4.2, 6.2), pt(19.8, 20.5)], radius=2.0 * dim / 24, outline=c, width=w)
        d.line([pt(5.2, 6.2), pt(7.0, 3.0), pt(9.5, 6.2)], fill=c, width=w)
        d.line([pt(14.5, 6.2), pt(17.0, 3.0), pt(18.8, 6.2)], fill=c, width=w)
        d.line([pt(8.0, 11.2), pt(16.0, 11.2)], fill=c, width=w)
        d.line([pt(8.0, 15.2), pt(16.0, 15.2)], fill=c, width=w)
        return True

    return False


def _find_custom_cat_image(names: tuple[str, ...]) -> Optional[str]:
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

    exts = (".png", ".jpg", ".jpeg", ".webp")
    for base in base_dirs:
        for sub in ("assets", ""):
            folder = os.path.join(base, sub) if sub else base
            for name in names:
                for ext in exts:
                    cand = os.path.join(folder, f"{name}{ext}")
                    if os.path.isfile(cand):
                        return cand
    return None


def _build_oiia_cat_base(size: int = 160) -> Image.Image:
    """Loads optional user oiia.png/jpg or renders a crisp deadpan OIIA tabby cat sprite."""
    custom = _find_custom_cat_image(("oiia", "oiia_cat"))
    if custom:
        try:
            with Image.open(custom) as src:
                img = ImageOps.exif_transpose(src).convert("RGBA")
                img.thumbnail((size, size), Image.Resampling.LANCZOS)
                return img
        except Exception:
            pass

    s = size * 2
    img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)

    # Soft floor shadow
    d.ellipse((s * 0.20, s * 0.80, s * 0.80, s * 0.93), fill=(0, 0, 0, 68))

    fur_main = (138, 134, 129, 255)
    fur_dark = (74, 71, 68, 255)
    fur_light = (238, 234, 228, 255)
    ear_pink = (214, 152, 152, 255)

    # Chubby sitting body
    d.ellipse((s * 0.24, s * 0.44, s * 0.76, s * 0.87), fill=fur_main, outline=fur_dark, width=4)
    # White chest bib
    d.ellipse((s * 0.36, s * 0.54, s * 0.64, s * 0.84), fill=fur_light)
    # Little front paws
    d.ellipse((s * 0.34, s * 0.78, s * 0.48, s * 0.88), fill=fur_light, outline=fur_dark, width=3)
    d.ellipse((s * 0.52, s * 0.78, s * 0.66, s * 0.88), fill=fur_light, outline=fur_dark, width=3)

    # Pointed ears
    d.polygon([(s * 0.27, s * 0.35), (s * 0.24, s * 0.13), (s * 0.43, s * 0.24)], fill=fur_main, outline=fur_dark)
    d.polygon([(s * 0.73, s * 0.35), (s * 0.76, s * 0.13), (s * 0.57, s * 0.24)], fill=fur_main, outline=fur_dark)
    d.polygon([(s * 0.29, s * 0.31), (s * 0.27, s * 0.18), (s * 0.39, s * 0.25)], fill=ear_pink)
    d.polygon([(s * 0.71, s * 0.31), (s * 0.73, s * 0.18), (s * 0.61, s * 0.25)], fill=ear_pink)

    # Round deadpan head
    d.ellipse((s * 0.24, s * 0.20, s * 0.76, s * 0.60), fill=fur_main, outline=fur_dark, width=4)
    # White lower muzzle
    d.ellipse((s * 0.34, s * 0.41, s * 0.66, s * 0.59), fill=fur_light)

    # Forehead tabby M stripes
    for ox in (-0.06, 0.0, 0.06):
        d.line([(s * (0.50 + ox), s * 0.22), (s * (0.50 + ox * 0.7), s * 0.31)], fill=fur_dark, width=5)

    # Wide unblinking deadpan eyes
    for ex in (0.39, 0.61):
        d.ellipse((s * (ex - 0.075), s * 0.33, s * (ex + 0.075), s * 0.46), fill=(224, 214, 118, 255), outline=fur_dark, width=3)
        d.ellipse((s * (ex - 0.048), s * 0.352, s * (ex + 0.048), s * 0.442), fill=(18, 18, 20, 255))
        d.ellipse((s * (ex + 0.012), s * 0.362, s * (ex + 0.036), s * 0.386), fill=(255, 255, 255, 240))

    # Nose & flat unimpressed mouth
    d.polygon([(s * 0.47, s * 0.45), (s * 0.53, s * 0.45), (s * 0.50, s * 0.485)], fill=(205, 130, 135, 255))
    d.line([(s * 0.50, s * 0.485), (s * 0.50, s * 0.515)], fill=fur_dark, width=3)
    d.line([(s * 0.43, s * 0.52), (s * 0.57, s * 0.52)], fill=fur_dark, width=3)

    # Whiskers
    for side in (-1, 1):
        for dy in (-0.02, 0.01, 0.04):
            d.line(
                [(s * (0.50 + side * 0.14), s * (0.47 + dy)), (s * (0.50 + side * 0.32), s * (0.45 + dy * 1.4))],
                fill=fur_dark,
                width=2,
            )

    return img.resize((size, size), Image.Resampling.LANCZOS)


def _build_perched_cat_pil(size: int = 86, flip: bool = False) -> Image.Image:
    """Draws a perched black-amber silhouette cat for the Gravity Tilt corner perch."""
    s = size * 2
    img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    body = (28, 30, 36, 245)
    eye = (245, 196, 66, 255)

    # Tail hanging down
    d.arc((s * 0.08, s * 0.46, s * 0.46, s * 0.96), start=110, end=275, fill=body, width=14)
    # Loaf body
    d.ellipse((s * 0.24, s * 0.42, s * 0.84, s * 0.86), fill=body)
    # Head + ears
    d.ellipse((s * 0.48, s * 0.20, s * 0.86, s * 0.56), fill=body)
    d.polygon([(s * 0.52, s * 0.28), (s * 0.52, s * 0.08), (s * 0.65, s * 0.22)], fill=body)
    d.polygon([(s * 0.82, s * 0.28), (s * 0.84, s * 0.08), (s * 0.71, s * 0.22)], fill=body)
    # Glowing eyes
    d.ellipse((s * 0.57, s * 0.33, s * 0.66, s * 0.41), fill=eye)
    d.ellipse((s * 0.71, s * 0.33, s * 0.80, s * 0.41), fill=eye)
    d.line([(s * 0.615, s * 0.34), (s * 0.615, s * 0.40)], fill=(15, 15, 18, 255), width=3)
    d.line([(s * 0.755, s * 0.34), (s * 0.755, s * 0.40)], fill=(15, 15, 18, 255), width=3)

    out = img.resize((size, size), Image.Resampling.LANCZOS)
    return ImageOps.mirror(out) if flip else out


def _build_paw_pil(size: int = 84, angle_deg: float = 0.0) -> Image.Image:
    """Draws a tabby paw with pink pads for knocking buttons and slapping edges."""
    s = size * 2
    img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    fur = (176, 126, 82, 250)
    stripe = (122, 80, 46, 250)
    pad = (232, 156, 162, 255)

    # Forearm + paw
    d.rounded_rectangle((s * 0.32, s * 0.0, s * 0.68, s * 0.74), radius=26, fill=fur, outline=stripe, width=4)
    for y in (0.14, 0.28, 0.42):
        d.line([(s * 0.35, s * y), (s * 0.65, s * y)], fill=stripe, width=6)
    # Paw tip + pads
    d.ellipse((s * 0.26, s * 0.52, s * 0.74, s * 0.88), fill=fur, outline=stripe, width=4)
    d.ellipse((s * 0.40, s * 0.63, s * 0.60, s * 0.77), fill=pad)
    for tx, ty in ((0.35, 0.78), (0.50, 0.82), (0.65, 0.78)):
        d.ellipse((s * (tx - 0.055), s * (ty - 0.045), s * (tx + 0.055), s * (ty + 0.045)), fill=pad)

    out = img.resize((size, size), Image.Resampling.LANCZOS)
    if abs(angle_deg) > 0.5:
        out = out.rotate(angle_deg, resample=Image.Resampling.BICUBIC, expand=True)
    return out


class CatEyesWidget(tk.Canvas):
    """Minimal pair of cat eyes in the toolbar that follow the cursor and nap when idle."""

    def __init__(
        self,
        parent: tk.Widget,
        on_stage1_click: Callable[[], None],
        on_annoyed_enter_stage2: Callable[[], None],
        on_stage2_trigger: Callable[[], None],
    ) -> None:
        super().__init__(parent, width=50, height=26, highlightthickness=1, bd=0, cursor="hand2")
        self._on_stage1_click = on_stage1_click
        self._on_annoyed = on_annoyed_enter_stage2
        self._on_stage2_trigger = on_stage2_trigger

        self._stage: int = 1
        self._palette: dict[str, str] = {}
        self._poll_id: Optional[str] = None
        self._last_ptr: tuple[int, int] = (0, 0)
        self._last_move_ts: float = time.monotonic()
        self._sleep_amt: float = 0.0
        self._blink_until: float = 0.0
        self._click_times: list[float] = []
        self._look_dx: float = 0.0
        self._look_dy: float = 0.0

        self.bind("<Button-1>", self._handle_click)
        self.bind("<Destroy>", self._on_destroy)

    def start(self, stage: int) -> None:
        self._stage = stage
        self._last_move_ts = time.monotonic()
        self._sleep_amt = 0.0
        if self._poll_id is None:
            self._tick()

    def stop(self) -> None:
        if self._poll_id is not None:
            try:
                self.after_cancel(self._poll_id)
            except tk.TclError:
                pass
            self._poll_id = None

    def wake_up(self) -> None:
        self._last_move_ts = time.monotonic()
        self._sleep_amt = 0.0

    def set_stage(self, stage: int) -> None:
        self._stage = stage
        self._click_times.clear()
        self.wake_up()
        self._redraw()

    def apply_palette(self, p: dict[str, str]) -> None:
        self._palette = p
        bg = p.get("surface", "#FAF9F6")
        border = p.get("accent", "#B85D3B") if self._stage >= 2 else p.get("border", "#E2DFD7")
        self.configure(bg=bg, highlightbackground=border, highlightcolor=border)
        self._redraw()

    def _handle_click(self, _event: tk.Event) -> None:
        now = time.monotonic()
        self.wake_up()
        self._blink_until = now + 0.14
        if self._stage == 1:
            self._click_times = [t for t in self._click_times if (now - t) <= 3.5]
            self._click_times.append(now)
            if len(self._click_times) >= 5:
                self._click_times.clear()
                self._on_annoyed()
            else:
                self._on_stage1_click()
        elif self._stage >= 2:
            self._on_stage2_trigger()
        self._redraw()

    def _tick(self) -> None:
        self._poll_id = None
        if not self.winfo_exists():
            return
        try:
            px, py = self.winfo_pointerxy()
            now = time.monotonic()
            if abs(px - self._last_ptr[0]) > 2 or abs(py - self._last_ptr[1]) > 2:
                self._last_ptr = (px, py)
                self._last_move_ts = now

            idle = now - self._last_move_ts
            if self._stage == 1 and idle > 16.0:
                self._sleep_amt = min(1.0, self._sleep_amt + 0.08)
            else:
                self._sleep_amt = max(0.0, self._sleep_amt - 0.25)

            cx = self.winfo_rootx() + 25
            cy = self.winfo_rooty() + 13
            dx = px - cx
            dy = py - cy
            dist = max(1.0, math.hypot(dx, dy))
            mag = min(3.4, dist / 45.0)
            self._look_dx = (dx / dist) * mag
            self._look_dy = (dy / dist) * mag * 0.75

            if self._stage >= 2 and random.random() < 0.08:
                self._look_dx += random.uniform(-1.5, 1.5)
                self._look_dy += random.uniform(-1.0, 1.0)

            self._redraw()
        except tk.TclError:
            return
        self._poll_id = self.after(75, self._tick)

    def _redraw(self) -> None:
        self.delete("all")
        p = self._palette
        bg = p.get("surface", "#FAF9F6")
        outline = p.get("accent", "#DFA43A") if self._stage >= 2 else p.get("icon", "#4E4A44")
        sclera = "#FFE066" if self._stage >= 2 else p.get("input_bg", "#FFFFFF")
        pupil = "#111318"
        now = time.monotonic()
        blinking = now < self._blink_until

        for ex in (14.0, 36.0):
            ey = 13.0
            rx, ry = 8.0, 6.2
            if blinking or self._sleep_amt >= 0.92:
                # Closed / napping curved eyelid line
                self.create_arc(ex - rx, ey - 2, ex + rx, ey + 6, start=200, extent=140, style=tk.ARC, outline=outline, width=2.0)
                continue

            self.create_oval(ex - rx, ey - ry, ex + rx, ey + ry, fill=sclera, outline=outline, width=1.6)
            px = ex + self._look_dx
            py = ey + self._look_dy
            if self._stage >= 2:
                # Wide dilated 3 AM hunting pupils
                self.create_oval(px - 4.4, py - 4.4, px + 4.4, py + 4.4, fill=pupil, outline="")
                self.create_oval(px + 1.0, py - 2.6, px + 2.8, py - 0.8, fill="#FFFFFF", outline="")
            else:
                # Calm vertical cat slit
                self.create_oval(px - 1.9, py - 4.2, px + 1.9, py + 4.2, fill=pupil, outline="")
                self.create_oval(px + 0.5, py - 2.3, px + 1.7, py - 1.1, fill="#FFFFFF", outline="")

            if self._sleep_amt > 0.05:
                lid_h = ry * 2.0 * self._sleep_amt
                self.create_rectangle(ex - rx - 1, ey - ry - 1, ex + rx + 1, ey - ry + lid_h, fill=bg, outline="")
                self.create_line(ex - rx, ey - ry + lid_h, ex + rx, ey - ry + lid_h, fill=outline, width=1.4)

    def _on_destroy(self, _e: tk.Event) -> None:
        self.stop()


class CatLoafProgress(tk.Canvas):
    """Minimal status-bar cat silhouette that morphs from alert sitting to full Loaf as you finish the book."""

    def __init__(self, parent: tk.Widget) -> None:
        super().__init__(parent, width=62, height=22, highlightthickness=0, bd=0)
        self._progress: float = 0.0
        self._palette: dict[str, str] = {}

    def set_progress(self, ratio: float) -> None:
        self._progress = max(0.0, min(1.0, float(ratio)))
        self._redraw()

    def apply_palette(self, p: dict[str, str]) -> None:
        self._palette = p
        self.configure(bg=p.get("surface", "#FAF9F6"))
        self._redraw()

    def _redraw(self) -> None:
        self.delete("all")
        p = self._palette
        fg = p.get("accent", "#B85D3B")
        muted = p.get("border", "#D4D0C7")
        t = self._progress

        # Progress bar track underneath
        self.create_line(4, 19, 58, 19, fill=muted, width=2, capstyle=tk.ROUND)
        if t > 0.01:
            self.create_line(4, 19, 4 + 54 * t, 19, fill=fg, width=2, capstyle=tk.ROUND)

        # Morph silhouette: 0.0 = tall alert cat with raised tail, 1.0 = compact rounded loaf
        cx = 31.0
        body_w = 11.0 + 7.0 * t
        body_h = 8.0 + 2.5 * (1.0 - t)
        self.create_oval(cx - body_w, 17 - body_h * 1.4, cx + body_w, 17, fill=fg, outline="")

        # Head position lowers into the loaf
        hx = cx + body_w * 0.52
        hy = 9.5 + 2.0 * t
        self.create_oval(hx - 5.2, hy - 4.6, hx + 5.2, hy + 4.6, fill=fg, outline="")
        # Pointed ears
        self.create_polygon(hx - 4.2, hy - 2.5, hx - 3.6, hy - 7.5, hx - 0.6, hy - 3.6, fill=fg, outline="")
        self.create_polygon(hx + 4.2, hy - 2.5, hx + 3.6, hy - 7.5, hx + 0.6, hy - 3.6, fill=fg, outline="")

        # Tail curls in as loaf completes
        if t < 0.78:
            tail_rise = (1.0 - t / 0.78) * 10.0
            self.create_line(
                cx - body_w + 1, 14,
                cx - body_w - 5, 11 - tail_rise * 0.5,
                cx - body_w - 3, 5 + (10.0 - tail_rise) * 0.6,
                fill=fg, width=2.2, smooth=True, capstyle=tk.ROUND,
            )


class CatModeManager:
    """Orchestrates Stage 1 (study mode) and Stage 2 (3 AM interactive chaos) cleanly and safely."""

    STAGE1_JUMP_QUIPS: tuple[str, ...] = (
        "رد شدی یا واقعاً خوندی؟",
        "فصل قبلو پیچوندی، ولی باشه.",
        "جهش جالبی بود. امتحانشم میپری؟",
        "این همه صفحه رو با نگاه اول حفظ کردی؟",
    )
    STAGE1_POKE_QUIPS: tuple[str, ...] = (
        "چیه؟ کتابتو بخون.",
        "دوباره بزنی میام وسط صفحه می‌شینم.",
        "حوصله‌ات سر رفته؟",
        "یک بار دیگه کلیک کنی ساعت ۳ صبح میشه...",
    )
    STAGE1_OCR_QUIPS: tuple[str, ...] = (
        "خوندمش، دفعه بعد خودت بخون.",
        "با لیزر شکار شد.",
        "کپی شد. لطفاً با وقار استفاده کن.",
    )
    STAGE2_OCR_QUIPS: tuple[str, ...] = (
        "میو میو (شوخی کردم، متن اصلی سالم ثبت شد).",
        "OIIA! متن کپی شد ولی من حواسم هست.",
        "گربه تأیید کرد، متن اصلی ذخیره شد.",
    )

    def __init__(self, window: Any) -> None:
        self._win = window
        self._stage: int = 0
        self._last_pdf_page: int = 1

        # Widgets (packed only when stage > 0)
        self._eyes = CatEyesWidget(
            window._toolbar,
            on_stage1_click=self._on_eyes_stage1_click,
            on_annoyed_enter_stage2=self._enter_stage2_from_annoyance,
            on_stage2_trigger=self.trigger_random_chaos,
        )
        self._loaf = CatLoafProgress(window._status_bar)

        # Cached PIL / PhotoImage sprites
        self._oiia_base: Optional[Image.Image] = None
        self._oiia_photo: Optional[ImageTk.PhotoImage] = None
        self._mini_oiia_photos: list[ImageTk.PhotoImage] = []
        self._perch_photo: Optional[ImageTk.PhotoImage] = None
        self._paw_photo: Optional[ImageTk.PhotoImage] = None

        # Stage 2 runtime state
        self._chaos_scheduler_id: Optional[str] = None
        self._last_stunt: str = ""
        self._after_ids: set[str] = set()

        # OIIA cat state
        self._oiia_active: bool = False
        self._oiia_item: Optional[int] = None
        self._oiia_label: Optional[int] = None
        self._oiia_bar_bg: Optional[int] = None
        self._oiia_bar_fg: Optional[int] = None
        self._oiia_pos: tuple[float, float] = (300.0, 260.0)
        self._oiia_clicks: int = 0
        self._oiia_spinning: bool = False
        self._oiia_upside_down: bool = False
        self._oiia_pet_progress: float = 0.0
        self._oiia_last_pet_x: Optional[float] = None
        self._oiia_spin_step: int = 0
        self._oiia_mini_items: list[int] = []

        # Gravity tilt state
        self._tilt_active: bool = False
        self._tilt_side: int = -1  # -1 left, +1 right
        self._tilt_clicks: int = 0
        self._tilt_cat_item: Optional[int] = None
        self._tilt_angle: float = 0.0

        # Drift laser chase state
        self._chase_tick_id: Optional[str] = None
        self._chase_cat_pos: list[float] = [80.0, 80.0]
        self._chase_cat_vel: list[float] = [0.0, 0.0]
        self._chase_target: Optional[tuple[float, float]] = None
        self._chase_cat_item: Optional[int] = None
        self._chase_laser_item: Optional[int] = None
        self._chase_pounce_cd: float = 0.0

        # Wipeable claw scratches: list of [item_ids, cx, cy, remaining_hits]
        self._scratches: list[list[Any]] = []
        self._edge_hover_start: Optional[float] = None
        self._edge_slap_cd: float = 0.0

        # Keyboard walk cooldown
        self._kbd_walk_cd: float = 0.0
        self._win._page_spin.bind("<FocusIn>", self._on_page_spin_focus, add="+")

    @property
    def stage(self) -> int:
        return self._stage

    def _schedule(self, delay_ms: int, fn: Callable[[], None]) -> str:
        def _wrapped() -> None:
            self._after_ids.discard(aid)
            if self._win.winfo_exists():
                fn()

        aid = self._win.after(delay_ms, _wrapped)
        self._after_ids.add(aid)
        return aid

    def _cancel_all_timers(self) -> None:
        if self._chaos_scheduler_id is not None:
            try:
                self._win.after_cancel(self._chaos_scheduler_id)
            except tk.TclError:
                pass
            self._chaos_scheduler_id = None
        if self._chase_tick_id is not None:
            try:
                self._win.after_cancel(self._chase_tick_id)
            except tk.TclError:
                pass
            self._chase_tick_id = None
        for aid in list(self._after_ids):
            try:
                self._win.after_cancel(aid)
            except tk.TclError:
                pass
        self._after_ids.clear()

    def _is_busy_tool(self) -> bool:
        c = self._win.canvas
        return bool(c.is_edit_mode or c.is_annotate_mode or c.is_text_select_mode)

    def set_stage(self, new_stage: int) -> None:
        new_stage = max(0, min(2, int(new_stage)))
        prev = self._stage
        self._cleanup_stage2(reset_page=True)
        self._stage = new_stage

        if new_stage == 0:
            self._eyes.stop()
            self._eyes.pack_forget()
            self._loaf.pack_forget()
            self._win.canvas.set_cat_handler(None)
            if prev > 0:
                self._win.show_status_message("گربه‌ها رفتن چرت بزنن. حالت عادی فعال شد.", 3200)
        elif new_stage == 1:
            self._pack_cat_widgets()
            self._eyes.start(1)
            self._win.canvas.set_cat_handler(self)
            self._win.show_status_message(
                "فاز ۱ گربه‌ای (حالت مطالعه) فعال شد • برای فاز ۲ دوباره «میو» بنویس یا ۵ بار روی چشم‌ها بزن.",
                4500,
            )
            self._spawn_subtle_paw_burst()
        else:
            self._pack_cat_widgets()
            self._eyes.start(2)
            self._win.canvas.set_cat_handler(self)
            self._win.show_status_message(
                "فاز ۲ گربه‌ای (ساعت ۳ صبح) فعال شد! روی چشم‌های بالا بزنی شیطنت فوری میاد • خروج: «میو» یا «پیشت»",
                5500,
            )
            self._start_stage2()

        self._win._tb_tier_widths.clear()
        self._win._schedule_toolbar_reflow(25)

    def _pack_cat_widgets(self) -> None:
        if not self._eyes.winfo_ismapped():
            self._eyes.pack(side=tk.LEFT, padx=(8, 4), pady=8)
        if not self._loaf.winfo_ismapped():
            self._loaf.pack(side=tk.LEFT, padx=(6, 0), pady=2)

    def apply_palette(self, p: dict[str, str]) -> None:
        self._eyes.set_stage(max(1, self._stage))
        self._eyes.apply_palette(p)
        self._loaf.apply_palette(p)

    def pause_for_editing_tool(self) -> None:
        """Temporarily clears Stage 2 page transforms/sprites so split/annotate/OCR stay pixel-accurate."""
        if self._stage >= 2:
            self._cleanup_stage2(reset_page=True)
            # Keep scheduler alive so chaos resumes gently once editing ends
            self._schedule_next_chaos(delay_ms=14000)

    def shutdown(self) -> None:
        self._eyes.stop()
        self._cleanup_stage2(reset_page=False)

    # --- Stage 1 & Shared Events ---

    def _on_eyes_stage1_click(self) -> None:
        self._win.show_status_message(random.choice(self.STAGE1_POKE_QUIPS), 2600)

    def _enter_stage2_from_annoyance(self) -> None:
        self._win.set_cat_mode(2)

    def on_page_changed(self, pdf_page: int, total_pages: int) -> None:
        self._eyes.wake_up()
        if self._stage <= 0:
            self._last_pdf_page = pdf_page
            return

        ratio = pdf_page / float(max(1, total_pages))
        self._loaf.set_progress(ratio)

        jump = abs(pdf_page - self._last_pdf_page)
        self._last_pdf_page = pdf_page
        if self._stage == 1 and jump >= 15:
            self._win.show_status_message(random.choice(self.STAGE1_JUMP_QUIPS), 3200)
        elif self._stage >= 2 and self._tilt_active:
            self._clear_tilt(smooth=False)

    def on_event(self, event_name: str, **kwargs: Any) -> None:
        if self._stage <= 0:
            return
        if event_name == "ocr_start":
            self._spawn_subtle_paw_burst(count=1)
        elif event_name == "ocr_action":
            pool = self.STAGE2_OCR_QUIPS if self._stage >= 2 else self.STAGE1_OCR_QUIPS
            self._win.show_status_message(random.choice(pool), 3200)
        elif event_name == "bookmark":
            self._win.show_status_message("اینجا رو چنگ انداختم یادت بمونه.", 2800)

    def _spawn_subtle_paw_burst(self, count: int = 3) -> None:
        cv = self._win.canvas._canvas
        cw = max(200, cv.winfo_width())
        ch = max(160, cv.winfo_height())
        accent = self._win._active_palette().get("accent", "#B85D3B")
        ids: list[int] = []
        for i in range(count):
            px = cw - 42 - i * 32
            py = ch - 36 - (i % 2) * 14
            ids.append(cv.create_oval(px - 6, py - 5, px + 6, py + 5, fill=accent, outline="", tags="cat_fx"))
            for dx, dy in ((-6, -8), (0, -10), (6, -8)):
                ids.append(cv.create_oval(px + dx - 2.4, py + dy - 2.4, px + dx + 2.4, py + dy + 2.4, fill=accent, outline="", tags="cat_fx"))
        self._schedule(950, lambda: [cv.delete(i) for i in ids])

    # --- Stage 2 Lifecycle & Cleanup ---

    def _start_stage2(self) -> None:
        self._start_drift_chase()
        # Spawn OIIA cat shortly after entering Stage 2 so the user sees the centerpiece right away
        self._schedule(700, self._spawn_oiia_cat)
        self._schedule_next_chaos(delay_ms=16000)

    def _cleanup_stage2(self, reset_page: bool = True) -> None:
        self._cancel_all_timers()
        self._oiia_active = False
        self._oiia_spinning = False
        self._oiia_upside_down = False
        self._oiia_item = None
        self._oiia_label = None
        self._oiia_bar_bg = None
        self._oiia_bar_fg = None
        self._oiia_mini_items.clear()
        self._tilt_active = False
        self._tilt_cat_item = None
        self._tilt_angle = 0.0
        self._chase_cat_item = None
        self._chase_laser_item = None
        self._scratches.clear()
        try:
            cv = self._win.canvas._canvas
            cv.delete("cat_stage2")
            cv.delete("cat_fx")
        except Exception:
            pass
        if reset_page:
            try:
                self._win.canvas.set_visual_transform(0.0, 0, 0, fast=False)
            except Exception:
                pass

    def _schedule_next_chaos(self, delay_ms: Optional[int] = None) -> None:
        if self._stage < 2:
            return
        if self._chaos_scheduler_id is not None:
            try:
                self._win.after_cancel(self._chaos_scheduler_id)
            except tk.TclError:
                pass
        wait = delay_ms if delay_ms is not None else random.randint(15000, 24000)
        self._chaos_scheduler_id = self._win.after(wait, self._auto_chaos_tick)

    def _auto_chaos_tick(self) -> None:
        self._chaos_scheduler_id = None
        if self._stage < 2 or not self._win.winfo_exists():
            return
        if not self._is_busy_tool() and not self._oiia_spinning:
            self.trigger_random_chaos()
        self._schedule_next_chaos()

    def trigger_random_chaos(self) -> None:
        """Fires a varied Stage 2 stunt (never repeating the exact same stunt back-to-back)."""
        if self._stage < 2 or self._is_busy_tool():
            return
        stunts = ["oiia", "tilt", "knock", "scratches", "blackout"]
        if self._oiia_active:
            stunts = ["knock", "scratches", "blackout", "oiia_spin"]
        elif self._tilt_active:
            stunts = ["knock", "scratches", "blackout"]
        choices = [s for s in stunts if s != self._last_stunt] or stunts
        pick = random.choice(choices)
        self._last_stunt = pick

        if pick == "oiia":
            self._spawn_oiia_cat()
        elif pick == "oiia_spin":
            self._on_oiia_clicked()
        elif pick == "tilt":
            self._trigger_gravity_tilt()
        elif pick == "knock":
            self._trigger_knock_button()
        elif pick == "scratches":
            self._trigger_claw_scratches()
        elif pick == "blackout":
            self._trigger_3am_blackout()

    # --- Stunt 1: OIIA Spinning Cat (blocks page, spins entire PDF on click!) ---

    def _spawn_oiia_cat(self) -> None:
        if self._stage < 2 or self._is_busy_tool() or self._oiia_active:
            return
        if self._tilt_active:
            self._clear_tilt(smooth=False)

        cv = self._win.canvas._canvas
        cw = max(300, cv.winfo_width())
        ch = max(240, cv.winfo_height())

        if self._oiia_base is None:
            self._oiia_base = _build_oiia_cat_base(154)

        self._oiia_active = True
        self._oiia_clicks = 0
        self._oiia_spinning = False
        self._oiia_upside_down = False
        self._oiia_pet_progress = 0.0
        self._oiia_last_pet_x = None
        self._oiia_pos = (cw * 0.5 + random.uniform(-40, 40), ch * 0.48 + random.uniform(-25, 25))

        self._oiia_photo = ImageTk.PhotoImage(self._oiia_base)
        self._oiia_item = cv.create_image(
            self._oiia_pos[0], self._oiia_pos[1], image=self._oiia_photo, tags=("cat_stage2", "cat_oiia")
        )
        p = self._win._active_palette()
        self._oiia_label = cv.create_text(
            self._oiia_pos[0],
            self._oiia_pos[1] - 92,
            text="بزن روش بره کنار (یا ۲ ثانیه نازش کن)",
            fill=p["accent"],
            font=("Tahoma", 9, "bold"),
            tags=("cat_stage2", "cat_oiia"),
        )
        cv.tag_raise("cat_stage2")

    def _on_oiia_clicked(self) -> None:
        if not self._oiia_active or self._oiia_spinning:
            return
        self._oiia_clicks += 1
        cv = self._win.canvas._canvas

        if self._oiia_upside_down:
            # Flip back right-side up with a quick spin
            self._oiia_upside_down = False
            self._start_oiia_spin(total_deg=180.0, start_deg=180.0, speed_mult=1.3, spawn_minis=False, end_text="باشه بابا، صافش کردم.")
            return

        if self._oiia_clicks == 1:
            self._start_oiia_spin(total_deg=720.0, start_deg=0.0, speed_mult=1.0, spawn_minis=False, end_text="او ای ای آ ای...")
        elif self._oiia_clicks == 2:
            self._oiia_upside_down = True
            self._start_oiia_spin(total_deg=540.0, start_deg=0.0, speed_mult=1.15, spawn_minis=False, end_text="نمی‌رم. (دوباره بزن یا ناز کن)")
        elif self._oiia_clicks == 3:
            self._start_oiia_spin(total_deg=1080.0, start_deg=0.0, speed_mult=1.8, spawn_minis=True, end_text="OIIA MAX OVERDRIVE")
        else:
            # Stubbornly hop 85px onto another paragraph
            cw = max(300, cv.winfo_width())
            ch = max(240, cv.winfo_height())
            nx = max(110.0, min(cw - 110.0, self._oiia_pos[0] + random.choice((-95.0, 95.0))))
            ny = max(110.0, min(ch - 110.0, self._oiia_pos[1] + random.uniform(-45.0, 45.0)))
            self._move_oiia_to(nx, ny)
            if self._oiia_label:
                cv.itemconfigure(self._oiia_label, text="اینجا بهتره. (دابل‌کلیک رو گوشه = لیزر)")
            self._oiia_clicks = 0

    def _move_oiia_to(self, nx: float, ny: float) -> None:
        cv = self._win.canvas._canvas
        self._oiia_pos = (nx, ny)
        if self._oiia_item:
            cv.coords(self._oiia_item, nx, ny)
        if self._oiia_label:
            cv.coords(self._oiia_label, nx, ny - 92)
        if self._oiia_bar_bg:
            cv.coords(self._oiia_bar_bg, nx - 45, ny + 84, nx + 45, ny + 92)
        if self._oiia_bar_fg:
            w = 90.0 * min(1.0, self._oiia_pet_progress)
            cv.coords(self._oiia_bar_fg, nx - 45, ny + 84, nx - 45 + w, ny + 92)

    def _start_oiia_spin(
        self,
        total_deg: float,
        start_deg: float,
        speed_mult: float,
        spawn_minis: bool,
        end_text: str,
    ) -> None:
        self._oiia_spinning = True
        self._oiia_spin_step = 0
        cv = self._win.canvas._canvas
        step_deg = 18.0 * speed_mult
        total_steps = max(10, int(round(total_deg / step_deg)))
        syllables = ("O", "I", "I", "A", "O", "I", "I", "A", "🌀")

        # Optional orbiting mini OIIA cats on turbo click
        self._clear_mini_oiias()
        if spawn_minis and self._oiia_base is not None:
            mini_img = self._oiia_base.resize((66, 66), Image.Resampling.LANCZOS)
            self._mini_oiia_photos = [ImageTk.PhotoImage(mini_img), ImageTk.PhotoImage(ImageOps.mirror(mini_img))]
            for ph in self._mini_oiia_photos:
                mid = cv.create_image(self._oiia_pos[0], self._oiia_pos[1], image=ph, tags=("cat_stage2", "cat_oiia_mini"))
                self._oiia_mini_items.append(mid)

        def _frame(step: int) -> None:
            if not self._oiia_active or self._stage < 2 or self._is_busy_tool():
                self._oiia_spinning = False
                self._clear_mini_oiias()
                return

            if step >= total_steps:
                self._oiia_spinning = False
                self._clear_mini_oiias()
                final_angle = (start_deg + total_deg) % 360.0
                if abs(final_angle) < 1.0 or abs(final_angle - 360.0) < 1.0:
                    final_angle = 0.0
                self._win.canvas.set_visual_transform(final_angle, 0, 0, fast=False)
                if self._oiia_base is not None and self._oiia_item is not None:
                    self._oiia_photo = ImageTk.PhotoImage(self._oiia_base)
                    cv.itemconfigure(self._oiia_item, image=self._oiia_photo)
                if self._oiia_label is not None:
                    cv.itemconfigure(self._oiia_label, text=end_text)
                cv.tag_raise("cat_stage2")
                return

            cur_angle = (start_deg + step * step_deg) % 360.0
            self._win.canvas.set_visual_transform(cur_angle, 0, 0, fast=True)

            # 3D turntable squash-flip spin for the OIIA cat sprite
            if self._oiia_base is not None and self._oiia_item is not None:
                phase = step * 0.72 * speed_mult
                cval = math.cos(phase)
                w_scale = max(0.10, abs(cval))
                bw, bh = self._oiia_base.size
                src = ImageOps.mirror(self._oiia_base) if cval < 0 else self._oiia_base
                squashed = src.resize((max(10, int(bw * w_scale)), bh), Image.Resampling.BILINEAR)
                self._oiia_photo = ImageTk.PhotoImage(squashed)
                cv.itemconfigure(self._oiia_item, image=self._oiia_photo)

            if self._oiia_label is not None:
                ch_txt = " ".join(syllables[(step + k) % len(syllables)] for k in range(5))
                cv.itemconfigure(self._oiia_label, text=ch_txt)

            # Orbit mini cats
            for idx, mid in enumerate(self._oiia_mini_items):
                ang = step * 0.35 + idx * math.pi
                ox = self._oiia_pos[0] + math.cos(ang) * 115.0
                oy = self._oiia_pos[1] + math.sin(ang) * 70.0
                cv.coords(mid, ox, oy)

            cv.tag_raise("cat_stage2")
            self._schedule(28, lambda: _frame(step + 1))

        _frame(0)

    def _clear_mini_oiias(self) -> None:
        cv = self._win.canvas._canvas
        for mid in self._oiia_mini_items:
            cv.delete(mid)
        self._oiia_mini_items.clear()
        self._mini_oiia_photos.clear()

    def _dismiss_oiia_cat(self, reason: str, target_pos: Optional[tuple[float, float]] = None) -> None:
        if not self._oiia_active:
            return
        self._oiia_spinning = False
        self._oiia_upside_down = False
        self._clear_mini_oiias()
        cv = self._win.canvas._canvas
        self._win.canvas.set_visual_transform(0.0, 0, 0, fast=False)
        if self._oiia_label:
            cv.itemconfigure(self._oiia_label, text=reason)

        tx, ty = target_pos if target_pos is not None else (self._oiia_pos[0], cv.winfo_height() + 110.0)

        def _slide(step: int) -> None:
            if not self._oiia_active:
                return
            if step >= 14:
                self._oiia_active = False
                cv.delete("cat_oiia")
                self._oiia_item = None
                self._oiia_label = None
                self._oiia_bar_bg = None
                self._oiia_bar_fg = None
                return
            nx = self._oiia_pos[0] + (tx - self._oiia_pos[0]) * 0.28
            ny = self._oiia_pos[1] + (ty - self._oiia_pos[1]) * 0.28
            self._move_oiia_to(nx, ny)
            self._schedule(28, lambda: _slide(step + 1))

        _slide(0)

    # --- Stunt 2: Gravity Tilt (cat sits on corner of PDF, tilting the paper!) ---

    def _trigger_gravity_tilt(self) -> None:
        if self._stage < 2 or self._is_busy_tool() or self._oiia_active or self._tilt_active:
            return
        cv = self._win.canvas._canvas
        ix, iy, iw, ih = self._win.canvas._img_box
        if iw < 120 or ih < 120:
            return

        self._tilt_active = True
        self._tilt_side = random.choice((-1, 1))
        self._tilt_clicks = 0
        self._animate_tilt_to(self._tilt_side * 9.0)
        self._place_perched_cat()
        self._win.show_status_message("گربه نشست گوشه صفحه و کاغذ کج شد! بزن روش تعادلش برگرده.", 4000)

        # Safety auto-level after 16 seconds
        self._schedule(16000, lambda: self._clear_tilt(smooth=True) if self._tilt_active else None)

    def _place_perched_cat(self) -> None:
        cv = self._win.canvas._canvas
        if self._tilt_cat_item is not None:
            cv.delete(self._tilt_cat_item)
        ix, iy, iw, ih = self._win.canvas._img_box
        cx = (ix + 58.0) if self._tilt_side < 0 else (ix + iw - 58.0)
        cy = max(48.0, iy + 32.0)
        self._perch_photo = ImageTk.PhotoImage(_build_perched_cat_pil(86, flip=(self._tilt_side > 0)))
        self._tilt_cat_item = cv.create_image(cx, cy, image=self._perch_photo, tags=("cat_stage2", "cat_tilt"))
        cv.tag_raise("cat_stage2")

    def _animate_tilt_to(self, target_deg: float) -> None:
        start = self._tilt_angle
        steps = 7

        def _step(i: int) -> None:
            if self._stage < 2 or self._is_busy_tool():
                return
            ang = start + (target_deg - start) * (i / float(steps))
            self._tilt_angle = ang
            is_last = i >= steps
            self._win.canvas.set_visual_transform(ang, 0, 0, fast=(not is_last))
            self._win.canvas._canvas.tag_raise("cat_stage2")
            if not is_last:
                self._schedule(28, lambda: _step(i + 1))

        _step(1)

    def _on_tilt_cat_clicked(self) -> None:
        self._tilt_clicks += 1
        if self._tilt_clicks == 1:
            # Seesaw jump to opposite corner!
            self._tilt_side = -self._tilt_side
            self._animate_tilt_to(self._tilt_side * 9.0)
            self._place_perched_cat()
            self._win.show_status_message("پرید اون‌ور صفحه! یه بار دیگه بزن روش بره پایین.", 3000)
        else:
            self._clear_tilt(smooth=True)

    def _clear_tilt(self, smooth: bool = True) -> None:
        if not self._tilt_active:
            return
        self._tilt_active = False
        cv = self._win.canvas._canvas
        if self._tilt_cat_item is not None:
            cv.delete(self._tilt_cat_item)
            self._tilt_cat_item = None
        if smooth:
            self._animate_tilt_to(0.0)
        else:
            self._tilt_angle = 0.0
            self._win.canvas.set_visual_transform(0.0, 0, 0, fast=False)

    # --- Stunt 3: Knocking a Toolbar Button Off the Table ---

    def _trigger_knock_button(self) -> None:
        if self._stage < 2 or self._is_busy_tool():
            return
        cv = self._win.canvas._canvas
        cw = cv.winfo_width()
        ch = cv.winfo_height()
        if cw < 240 or ch < 180:
            return

        btns = [b for b in self._win._toolbar_buttons if b.winfo_ismapped() and b._raw_text]
        if not btns:
            return
        btn = random.choice(btns)
        label_txt = btn._raw_text
        bx = float(btn.winfo_rootx() - cv.winfo_rootx() + btn.winfo_width() // 2)
        bx = max(60.0, min(cw - 60.0, bx))
        by = 18.0
        bw = max(54.0, float(btn.winfo_width()))
        bh = 26.0

        p = self._win._active_palette()
        decoy_rect = cv.create_rectangle(
            bx - bw / 2, by - bh / 2, bx + bw / 2, by + bh / 2,
            fill=p["surface_alt"], outline=p["accent"], width=2, tags=("cat_stage2", "cat_knock"),
        )
        decoy_txt = cv.create_text(
            bx, by, text=label_txt, fill=p["text"], font=("Tahoma", 9, "bold"), tags=("cat_stage2", "cat_knock")
        )
        self._paw_photo = ImageTk.PhotoImage(_build_paw_pil(74, angle_deg=0.0))
        paw_item = cv.create_image(bx - 12, -32.0, image=self._paw_photo, tags=("cat_stage2", "cat_knock"))
        cv.tag_raise("cat_stage2")

        state = {"x": bx, "y": by, "vx": 0.0, "vy": 0.0, "phase": 0}

        def _anim() -> None:
            if self._stage < 2 or not self._win.winfo_exists():
                cv.delete(decoy_rect)
                cv.delete(decoy_txt)
                cv.delete(paw_item)
                return

            ph = state["phase"]
            state["phase"] += 1
            if ph < 10:
                # Paw slides down & taps decoy button twice (tap... tap...)
                py = -32.0 + ph * 4.2
                cv.coords(paw_item, bx - 14, py)
                if ph in (5, 9):
                    state["x"] += 8.0
                    cv.move(decoy_rect, 8.0, 2.0)
                    cv.move(decoy_txt, 8.0, 2.0)
                self._schedule(45, _anim)
                return
            if ph == 10:
                # Shove!
                state["vx"] = random.choice((-3.2, 3.2))
                state["vy"] = 2.0
                self._win.show_status_message(f"دکمه «{label_txt}» رو از رو میز انداخت پایین...", 2800)

            # Retract paw & drop decoy with gravity
            cv.move(paw_item, 0, -9.0)
            state["vy"] += 1.65
            state["x"] += state["vx"]
            state["y"] += state["vy"]
            cv.move(decoy_rect, state["vx"], state["vy"])
            cv.move(decoy_txt, state["vx"], state["vy"])

            if state["y"] < ch + 60:
                self._schedule(26, _anim)
            else:
                cv.delete(decoy_rect)
                cv.delete(decoy_txt)
                cv.delete(paw_item)

        _anim()

    # --- Stunt 4: Wipeable Claw Scratches on Glass ---

    def _trigger_claw_scratches(self) -> None:
        if self._stage < 2 or self._is_busy_tool() or len(self._scratches) >= 4:
            return
        cv = self._win.canvas._canvas
        cw = max(260, cv.winfo_width())
        ch = max(200, cv.winfo_height())
        from_right = random.choice((True, False))
        sx = cw - 90.0 if from_right else 90.0
        sy = random.uniform(ch * 0.25, ch * 0.72)

        self._paw_photo = ImageTk.PhotoImage(_build_paw_pil(82, angle_deg=(75.0 if from_right else -75.0)))
        paw = cv.create_image(cw + 30 if from_right else -30, sy, image=self._paw_photo, tags=("cat_stage2", "cat_fx"))

        p = self._win._active_palette()
        slash_col = p["accent"]
        halo_col = p["surface"]

        def _swipe(step: int) -> None:
            if self._stage < 2 or not self._win.winfo_exists():
                cv.delete(paw)
                return
            if step < 6:
                dx = -24.0 if from_right else 24.0
                cv.move(paw, dx, 6.0)
                if step == 4:
                    # Leave 3 parallel wipeable scratches
                    for k in (-1, 0, 1):
                        ox = sx + k * 16.0
                        oy = sy + k * 10.0
                        x0, y0 = ox - 46.0, oy - 34.0
                        x1, y1 = ox + 46.0, oy + 34.0
                        i1 = cv.create_line(x0, y0, x1, y1, fill=halo_col, width=5, capstyle=tk.ROUND, tags=("cat_stage2", "cat_scratch"))
                        i2 = cv.create_line(x0, y0, x1, y1, fill=slash_col, width=2.5, capstyle=tk.ROUND, tags=("cat_stage2", "cat_scratch"))
                        self._scratches.append([[i1, i2], ox, oy, 3])
                    self._win.show_status_message("جای چنگال افتاد رو صفحه! ماوسو بکش روش پاک شه.", 3200)
                self._schedule(26, lambda: _swipe(step + 1))
            elif step < 12:
                dx = 28.0 if from_right else -28.0
                cv.move(paw, dx, -5.0)
                self._schedule(26, lambda: _swipe(step + 1))
            else:
                cv.delete(paw)

        _swipe(0)

    # --- Stunt 5: 3 AM Blackout Stare (brief, rare, deadpan) ---

    def _trigger_3am_blackout(self) -> None:
        if self._stage < 2 or self._is_busy_tool():
            return
        cv = self._win.canvas._canvas
        cw = max(200, cv.winfo_width())
        ch = max(160, cv.winfo_height())
        cx, cy = cw / 2.0, ch / 2.0

        ids: list[int] = [
            cv.create_rectangle(0, 0, cw, ch, fill="#090A0D", outline="", tags=("cat_stage2", "cat_blackout")),
        ]
        for ex in (cx - 48, cx + 48):
            ids.append(cv.create_oval(ex - 26, cy - 19, ex + 26, cy + 19, fill="#F6C84C", outline="", tags=("cat_stage2", "cat_blackout")))
            ids.append(cv.create_oval(ex - 14, cy - 14, ex + 14, cy + 14, fill="#090A0D", outline="", tags=("cat_stage2", "cat_blackout")))
            ids.append(cv.create_oval(ex + 3, cy - 9, ex + 9, cy - 3, fill="#FFFFFF", outline="", tags=("cat_stage2", "cat_blackout")))
        cv.tag_raise("cat_blackout")

        self._schedule(650, lambda: [cv.delete(i) for i in ids])

    # --- Stunt 6: Laser Drift Chase (physics inertia cat chasing cursor) ---

    def _start_drift_chase(self) -> None:
        if self._chase_tick_id is not None:
            return
        self._chase_cat_pos = [70.0, 70.0]
        self._chase_cat_vel = [0.0, 0.0]
        self._drift_chase_tick()

    def _drift_chase_tick(self) -> None:
        self._chase_tick_id = None
        if self._stage < 2 or not self._win.winfo_exists():
            return

        cv = self._win.canvas._canvas
        if self._is_busy_tool() or self._oiia_spinning:
            self._chase_tick_id = self._win.after(120, self._drift_chase_tick)
            return

        if self._chase_target is not None:
            tx, ty = self._chase_target
            cx, cy = self._chase_cat_pos
            dx, dy = tx - cx, ty - cy
            dist = math.hypot(dx, dy)

            # Spring-drift inertia (slides on ceramic floor!)
            if dist > 18.0:
                ax = (dx / dist) * min(2.4, dist * 0.03)
                ay = (dy / dist) * min(2.4, dist * 0.03)
                self._chase_cat_vel[0] = (self._chase_cat_vel[0] + ax) * 0.86
                self._chase_cat_vel[1] = (self._chase_cat_vel[1] + ay) * 0.86
            else:
                self._chase_cat_vel[0] *= 0.72
                self._chase_cat_vel[1] *= 0.72
                now = time.monotonic()
                if now > self._chase_pounce_cd and dist < 20.0:
                    self._chase_pounce_cd = now + 4.5
                    self._micro_shake()

            cx += self._chase_cat_vel[0]
            cy += self._chase_cat_vel[1]
            self._chase_cat_pos = [cx, cy]

            # Draw sleek tiny laser dot + chasing void-cat glyph
            if self._chase_laser_item is None:
                self._chase_laser_item = cv.create_oval(tx - 4, ty - 4, tx + 4, ty + 4, fill="#FF2D2D", outline="#FF9999", width=1, tags="cat_stage2")
            else:
                cv.coords(self._chase_laser_item, tx - 4, ty - 4, tx + 4, ty + 4)

            p = self._win._active_palette()
            if self._chase_cat_item is None:
                self._chase_cat_item = cv.create_text(cx, cy, text="🐈‍⬛", font=("Segoe UI Emoji", 15), fill=p["accent"], tags="cat_stage2")
            else:
                cv.coords(self._chase_cat_item, cx, cy)
            cv.tag_raise("cat_stage2")

        self._chase_tick_id = self._win.after(32, self._drift_chase_tick)

    def _micro_shake(self) -> None:
        if self._oiia_spinning or self._tilt_active or self._is_busy_tool():
            return
        offsets = [(4, -2), (-4, 2), (2, 2), (-2, -1), (0, 0)]

        def _do(idx: int) -> None:
            if self._stage < 2 or self._oiia_spinning or self._tilt_active:
                return
            dx, dy = offsets[idx]
            is_last = idx == len(offsets) - 1
            self._win.canvas.set_visual_transform(0.0, dx, dy, fast=(not is_last))
            if not is_last:
                self._schedule(28, lambda: _do(idx + 1))

        _do(0)

    # --- Stunt 7: Keyboard Walk on Page Search ---

    def _on_page_spin_focus(self, _event: tk.Event) -> None:
        if self._stage < 2:
            return
        now = time.monotonic()
        if now < self._kbd_walk_cd or random.random() > 0.35:
            return
        self._kbd_walk_cd = now + 26.0

        def _walk() -> None:
            if self._stage < 2 or self._win.focus_get() is not self._win._page_spin:
                return
            cur = self._win._page_var.get().strip().lower()
            # Never interfere if user is already typing an exit/trigger command
            if any(cur.startswith(prefix) for prefix in ("م", "m", "پ", "p")):
                return
            gibberish = random.choice(("ثثث۴", "ggg;", "ججج۷", "ککک۲"))
            self._win._suppress_spin = True
            self._win._page_var.set(gibberish)
            self._win._suppress_spin = False
            try:
                self._win._page_spin.selection_range(0, tk.END)
            except tk.TclError:
                pass
            self._win.show_status_message("از رو کیبورد رد شد.", 2600)

        self._schedule(140, _walk)

    # --- Canvas Mouse Event Hooks ---

    def on_canvas_move(self, event: tk.Event) -> None:
        if self._stage < 2 or self._is_busy_tool():
            return
        x, y = float(event.x), float(event.y)
        self._chase_target = (x, y)

        # 1. Wipe claw scratches by rubbing cursor across them
        if self._scratches:
            cv = self._win.canvas._canvas
            kept: list[list[Any]] = []
            for entry in self._scratches:
                ids, sx, sy, hits = entry
                if math.hypot(x - sx, y - sy) < 42.0:
                    hits -= 1
                    if hits <= 0:
                        for iid in ids:
                            cv.delete(iid)
                        continue
                    entry[3] = hits
                kept.append(entry)
            self._scratches = kept

        # 2. Petting the OIIA cat horizontally calms it down and makes it leave!
        if self._oiia_active and not self._oiia_spinning:
            ox, oy = self._oiia_pos
            if math.hypot(x - ox, y - oy) <= 78.0:
                if self._oiia_last_pet_x is not None:
                    dx = abs(x - self._oiia_last_pet_x)
                    if 2.0 <= dx <= 60.0:
                        self._oiia_pet_progress = min(1.0, self._oiia_pet_progress + dx / 520.0)
                        cv = self._win.canvas._canvas
                        p = self._win._active_palette()
                        if self._oiia_bar_bg is None:
                            self._oiia_bar_bg = cv.create_rectangle(
                                ox - 45, oy + 84, ox + 45, oy + 92,
                                fill=p["surface"], outline=p["border"], tags=("cat_stage2", "cat_oiia"),
                            )
                            self._oiia_bar_fg = cv.create_rectangle(
                                ox - 45, oy + 84, ox - 45, oy + 92,
                                fill=p["success"], outline="", tags=("cat_stage2", "cat_oiia"),
                            )
                        w = 90.0 * self._oiia_pet_progress
                        cv.coords(self._oiia_bar_fg, ox - 45, oy + 84, ox - 45 + w, oy + 92)
                        if self._oiia_label:
                            cv.itemconfigure(self._oiia_label, text="خُرخُر... (ادامه بده)")
                        if self._oiia_pet_progress >= 1.0:
                            self._dismiss_oiia_cat("راضی شد، رفت پایین.")
                self._oiia_last_pet_x = x
            else:
                self._oiia_last_pet_x = None

        # 3. Rare playful edge-slap back one page if hovering right against edge
        cw = self._win.canvas._canvas.winfo_width()
        now = time.monotonic()
        if cw > 240 and (x < 16.0 or x > cw - 16.0) and not self._oiia_active:
            if self._edge_hover_start is None:
                self._edge_hover_start = now
            elif (now - self._edge_hover_start) > 2.4 and now > self._edge_slap_cd:
                self._edge_hover_start = None
                self._edge_slap_cd = now + 22.0
                self._win.show_status_message("اینو خوب نخوندی، برگرد یه صفحه عقب!", 3000)
                self._win._emit_navigate(-1)
        else:
            self._edge_hover_start = None

    def on_canvas_down(self, event: tk.Event) -> bool:
        if self._stage < 2 or self._is_busy_tool():
            return False
        x, y = float(event.x), float(event.y)

        if self._oiia_active:
            ox, oy = self._oiia_pos
            if math.hypot(x - ox, y - oy) <= 82.0:
                self._on_oiia_clicked()
                return True

        if self._tilt_active and self._tilt_cat_item is not None:
            coords = self._win.canvas._canvas.coords(self._tilt_cat_item)
            if len(coords) >= 2 and math.hypot(x - coords[0], y - coords[1]) <= 52.0:
                self._on_tilt_cat_clicked()
                return True

        return False

    def on_canvas_double_click(self, event: tk.Event) -> bool:
        if self._stage < 2 or self._is_busy_tool() or not self._oiia_active:
            return False
        x, y = float(event.x), float(event.y)
        ox, oy = self._oiia_pos
        if math.hypot(x - ox, y - oy) > 95.0:
            # Laser dot distraction sends OIIA cat dashing off the paragraph!
            cv = self._win.canvas._canvas
            dot = cv.create_oval(x - 7, y - 7, x + 7, y + 7, fill="#FF2020", outline="#FFB3B3", width=2, tags="cat_fx")
            self._schedule(750, lambda: cv.delete(dot))
            off_x = -120.0 if x < ox else (cv.winfo_width() + 120.0)
            self._dismiss_oiia_cat("لیزر دید! دوید دنبالش...", target_pos=(off_x, y))
            return True
        return False
