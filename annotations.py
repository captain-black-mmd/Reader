from __future__ import annotations

import math
import tkinter as tk
from dataclasses import dataclass
from typing import Any, Callable, Literal, Optional, Sequence

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

AnnotationTool = Literal["highlighter", "marker", "eraser"]
LineStyle = Literal["solid", "dashed", "dotted"]


class _LocalEvent:
    """Lightweight observer signal avoiding circular imports with ui_viewer."""

    def __init__(self) -> None:
        self._handlers: list[Callable[..., None]] = []

    def connect(self, handler: Callable[..., None]) -> None:
        if handler not in self._handlers:
            self._handlers.append(handler)

    def emit(self, *args: Any, **kwargs: Any) -> None:
        for handler in list(self._handlers):
            handler(*args, **kwargs)


# 5 calibrated colors per reading theme:
# index 0 = best-fitting default color (auto-selected), indices 1..4 = complementary theme colors
THEME_ANNOTATION_PALETTES: dict[str, tuple[tuple[str, str], ...]] = {
    "light": (
        ("زرد آفتابی", "#F6D55C"),
        ("سبز نعنایی", "#6ED49C"),
        ("آبی آسمانی", "#6BB3F5"),
        ("مرجانی ملایم", "#F28B8B"),
        ("یاسی روشن", "#B692F6"),
    ),
    "sepia": (
        ("کهربایی کتان", "#E8B84B"),
        ("زیتونی گرم", "#8FB569"),
        ("آجری ملایم", "#D97A58"),
        ("فیروزه‌ای کدر", "#5BA6A0"),
        ("آلبالویی نرم", "#C46D84"),
    ),
    "green_day": (
        ("لیمویی ملایم", "#E8D25B"),
        ("زمردی روشن", "#4FB585"),
        ("هلویی گرم", "#E8996D"),
        ("آبی دریایی", "#5B9AD4"),
        ("ارغوانی نرم", "#B382B8"),
    ),
    "dark": (
        ("آبی یخی", "#5E9CE6"),
        ("طلایی شب", "#D9AA4C"),
        ("نعنایی آرام", "#56B38A"),
        ("مرجانی شب", "#DC7272"),
        ("یاسی شب", "#A882DD"),
    ),
    "warm_night": (
        ("مسی کهربایی", "#DE9649"),
        ("طلایی گرم", "#CEB256"),
        ("زیتونی نرم", "#7BA868"),
        ("آجری شب", "#D46E5B"),
        ("فیروزه‌ای گرم", "#5CA39D"),
    ),
    "green_night": (
        ("سبز نعنایی", "#5EBC8D"),
        ("کهربایی نرم", "#D6A856"),
        ("فیروزه‌ای شب", "#56A8B8"),
        ("مرجانی گرم", "#D67A6A"),
        ("بنفش آرام", "#A382CC"),
    ),
}

GENERAL_ANNOTATION_COLORS: tuple[tuple[str, str], ...] = (
    ("قرمز", "#E53935"),
    ("نارنجی", "#FB8C00"),
    ("زرد خالص", "#FDD835"),
    ("سبز چمنی", "#43A047"),
    ("فیروزه‌ای", "#00ACC1"),
    ("آبی کبود", "#1E88E5"),
    ("نیلی", "#3949AB"),
    ("بنفش", "#8E24AA"),
    ("صورتی", "#D81B60"),
    ("خاکستری سربی", "#78909C"),
)

LINE_STYLES: tuple[tuple[LineStyle, str], ...] = (
    ("solid", "خط ساده"),
    ("dashed", "خط‌چین"),
    ("dotted", "نقطه‌چین"),
)


def _hex_to_rgb(hex_str: str) -> tuple[int, int, int]:
    h = hex_str.lstrip("#")
    if len(h) != 6:
        return (246, 213, 92)
    return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))


@dataclass(frozen=True)
class AnnotationStroke:
    """Normalized page annotation stroke persisted per (book, pdf_page, sub_page, view_mode)."""

    tool: Literal["highlighter", "marker"]
    color: str
    width: int            # Display-reference thickness in px (2..28)
    opacity: float        # 0.15 .. 1.00
    line_style: LineStyle
    points: tuple[tuple[float, float], ...]  # Normalized (x, y) in [0.0, 1.0]
    smart_line: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "tool": self.tool,
            "color": self.color,
            "width": int(self.width),
            "opacity": round(float(self.opacity), 3),
            "line_style": self.line_style,
            "smart_line": bool(self.smart_line),
            "points": [[round(float(x), 5), round(float(y), 5)] for x, y in self.points],
        }

    @classmethod
    def from_dict(cls, raw: Any) -> Optional[AnnotationStroke]:
        if not isinstance(raw, dict):
            return None
        tool = raw.get("tool")
        if tool not in ("highlighter", "marker"):
            return None
        color = raw.get("color")
        if not isinstance(color, str) or not color.startswith("#") or len(color) != 7:
            return None
        line_style = raw.get("line_style", "solid")
        if line_style not in ("solid", "dashed", "dotted"):
            line_style = "solid"
        raw_pts = raw.get("points")
        if not isinstance(raw_pts, list) or len(raw_pts) < 2:
            return None
        pts: list[tuple[float, float]] = []
        for item in raw_pts:
            if isinstance(item, (list, tuple)) and len(item) == 2:
                try:
                    pts.append((max(0.0, min(1.0, float(item[0]))), max(0.0, min(1.0, float(item[1])))))
                except (TypeError, ValueError):
                    pass
        if len(pts) < 2:
            return None

        try:
            width = max(1, min(40, int(raw.get("width", 4))))
            opacity = max(0.10, min(1.0, float(raw.get("opacity", 0.85))))
        except (TypeError, ValueError):
            width, opacity = 4, 0.85

        return cls(
            tool=tool,
            color=color,
            width=width,
            opacity=opacity,
            line_style=line_style,
            points=tuple(pts),
            smart_line=bool(raw.get("smart_line", False)),
        )


@dataclass(frozen=True)
class DetectedTextLine:
    """Normalized vertical bounds of one detected text line inside a column/half."""

    y_top: float
    y_bottom: float
    y_underline: float
    y_center: float
    col_x0: float
    col_x1: float

    @property
    def height(self) -> float:
        return max(0.005, self.y_bottom - self.y_top)


class SmartLineDetector:
    """Detects text line baselines on both light and dark pages (single or side-by-side split)."""

    def __init__(self) -> None:
        self._columns: list[tuple[float, float, list[DetectedTextLine]]] = []
        self._analyzed_size: tuple[int, int] = (0, 0)

    def clear(self) -> None:
        self._columns = []
        self._analyzed_size = (0, 0)

    def analyze(self, pil_image: Image.Image) -> None:
        """Extracts normalized text-line baselines for instant live underline snapping."""
        w, h = pil_image.size
        if w < 30 or h < 30:
            self.clear()
            return

        # Downscale wide images gently for fast (<20ms) line detection while keeping sub-line accuracy
        scale = min(1.0, 1100.0 / max(w, h))
        sw = max(30, int(round(w * scale)))
        sh = max(30, int(round(h * scale)))
        gray_pil = pil_image.convert("L").resize((sw, sh), Image.Resampling.BILINEAR)
        bg_pil = gray_pil.filter(ImageFilter.BoxBlur(radius=12))

        gray = np.array(gray_pil, dtype=np.int16)
        bg = np.array(bg_pil, dtype=np.int16)

        # Works identically on light, sepia, green, and inverted dark themes
        ink = np.abs(bg - gray) > 16

        is_side_by_side = (sw / float(sh)) >= 1.15
        if is_side_by_side:
            mid = sw // 2
            pad = max(4, int(sw * 0.015))
            col_ranges = [
                (0, max(1, mid - pad), 0.0, (mid - pad) / float(sw)),
                (min(sw - 1, mid + pad), sw, (mid + pad) / float(sw), 1.0),
            ]
        else:
            col_ranges = [(0, sw, 0.0, 1.0)]

        columns_out: list[tuple[float, float, list[DetectedTextLine]]] = []
        for x0, x1, nx0, nx1 in col_ranges:
            region = ink[:, x0:x1]
            if region.size == 0:
                columns_out.append((nx0, nx1, []))
                continue

            # Ignore 2% outermost margin borders to avoid scanner frame noise
            mx = max(1, int((x1 - x0) * 0.02))
            inner = region[:, mx:-mx] if (x1 - x0) > mx * 3 else region
            row_density = np.mean(inner, axis=1)

            # Adaptive threshold resilient to faint scans or dark-mode anti-aliasing
            p90 = float(np.percentile(row_density, 90))
            thresh = max(0.008, min(0.028, p90 * 0.18))
            has_ink = row_density >= thresh

            raw_bands = self._extract_bands(has_ink, min_px=2)
            merged_bands = self._merge_persian_diacritics(raw_bands, sh)

            lines: list[DetectedTextLine] = []
            for y0, y1 in merged_bands:
                band_h = y1 - y0 + 1
                if band_h < max(3, int(sh * 0.006)):
                    continue
                ny_top = y0 / float(sh)
                ny_bot = (y1 + 1) / float(sh)
                # Place live underline snugly just below the baseline (accounting for Persian descenders)
                under_pad = max(1.5, band_h * 0.14) / float(sh)
                ny_under = min(0.992, ny_bot + under_pad)
                lines.append(
                    DetectedTextLine(
                        y_top=ny_top,
                        y_bottom=ny_bot,
                        y_underline=ny_under,
                        y_center=(ny_top + ny_bot) / 2.0,
                        col_x0=nx0,
                        col_x1=nx1,
                    )
                )

            columns_out.append((nx0, nx1, lines))

        self._columns = columns_out
        self._analyzed_size = (w, h)

    @staticmethod
    def _extract_bands(mask: np.ndarray, min_px: int = 2) -> list[tuple[int, int]]:
        bands: list[tuple[int, int]] = []
        in_band = False
        start = 0
        n = len(mask)
        for i in range(n):
            if mask[i] and not in_band:
                in_band = True
                start = i
            elif not mask[i] and in_band:
                in_band = False
                if (i - start) >= min_px:
                    bands.append((start, i - 1))
        if in_band and (n - start) >= min_px:
            bands.append((start, n - 1))
        return bands

    @staticmethod
    def _merge_persian_diacritics(bands: list[tuple[int, int]], total_h: int) -> list[tuple[int, int]]:
        """Merges tiny detached dot/diacritic bands (نقطه و اعراب) with their adjacent main text line."""
        if len(bands) <= 1:
            return bands

        heights = sorted(b[1] - b[0] + 1 for b in bands)
        median_h = heights[len(heights) // 2]
        small_limit = max(4, int(median_h * 0.50))
        max_dot_gap = max(3, min(int(total_h * 0.012), int(median_h * 0.42)))

        merged: list[tuple[int, int]] = [bands[0]]
        for b0, b1 in bands[1:]:
            p0, p1 = merged[-1]
            gap = b0 - p1 - 1
            cur_h = b1 - b0 + 1
            prev_h = p1 - p0 + 1
            if gap <= max_dot_gap and (cur_h <= small_limit or prev_h <= small_limit):
                merged[-1] = (p0, b1)
            else:
                merged.append((b0, b1))
        return merged

    def snap(self, norm_x: float, norm_y: float) -> Optional[DetectedTextLine]:
        """Returns the nearest detected text line for the column containing `norm_x`."""
        if not self._columns:
            return None

        target_lines: list[DetectedTextLine] = []
        best_col_dist = 999.0
        for nx0, nx1, lines in self._columns:
            if nx0 <= norm_x <= nx1:
                target_lines = lines
                break
            col_center = (nx0 + nx1) / 2.0
            dist = abs(norm_x - col_center)
            if dist < best_col_dist:
                best_col_dist = dist
                target_lines = lines

        if not target_lines:
            return None

        # Prefer a line whose vertical envelope contains norm_y (or sits right above it)
        best_line = target_lines[0]
        best_score = 999.0
        for line in target_lines:
            if line.y_top - 0.008 <= norm_y <= line.y_underline + 0.012:
                score = abs(norm_y - line.y_underline) * 0.5
            else:
                score = min(abs(norm_y - line.y_center), abs(norm_y - line.y_underline)) + 0.02
            if score < best_score:
                best_score = score
                best_line = line

        # Ignore snapping only if pointer is far out in an empty page margin
        if best_score > 0.14:
            return None
        return best_line


class AnnotationRenderer:
    """Composites annotations with 4x ROI supersampled anti-aliasing and crisp vector-like strokes."""

    REFERENCE_WIDTH = 1280.0

    @staticmethod
    def _smooth_freehand(pts: list[tuple[float, float]]) -> list[tuple[float, float]]:
        """Applies one Chaikin corner-cutting pass to remove hand-tremor jaggies on freehand strokes."""
        if len(pts) <= 2:
            return pts
        out: list[tuple[float, float]] = [pts[0]]
        for i in range(len(pts) - 1):
            x0, y0 = pts[i]
            x1, y1 = pts[i + 1]
            out.append((0.75 * x0 + 0.25 * x1, 0.75 * y0 + 0.25 * y1))
            out.append((0.25 * x0 + 0.75 * x1, 0.25 * y0 + 0.75 * y1))
        out.append(pts[-1])
        return out

    @staticmethod
    def _draw_capsule(
        draw: ImageDraw.ImageDraw,
        x0: float,
        y0: float,
        x1: float,
        y1: float,
        radius: float,
    ) -> None:
        """Draws a mathematically uniform segment with exact circular end-caps."""
        dx = x1 - x0
        dy = y1 - y0
        seg_len = math.hypot(dx, dy)
        draw.ellipse((x0 - radius, y0 - radius, x0 + radius, y0 + radius), fill=255)
        if seg_len < 0.25:
            return
        draw.ellipse((x1 - radius, y1 - radius, x1 + radius, y1 + radius), fill=255)
        nx = (-dy / seg_len) * radius
        ny = (dx / seg_len) * radius
        draw.polygon(
            [
                (x0 + nx, y0 + ny),
                (x1 + nx, y1 + ny),
                (x1 - nx, y1 - ny),
                (x0 - nx, y0 - ny),
            ],
            fill=255,
        )

    @classmethod
    def render_onto_image(
        cls,
        base_image: Image.Image,
        strokes: Sequence[AnnotationStroke],
        is_dark_theme: bool = False,
    ) -> Image.Image:
        if not strokes:
            return base_image

        w, h = base_image.size
        if w <= 0 or h <= 0:
            return base_image

        scale = max(0.55, w / cls.REFERENCE_WIDTH)
        result_arr = np.array(base_image.convert("RGB"), dtype=np.float32)

        for stroke in strokes:
            if len(stroke.points) < 2:
                continue

            px_pts = [(x * w, y * h) for x, y in stroke.points]
            if not stroke.smart_line and len(px_pts) > 2:
                px_pts = cls._smooth_freehand(px_pts)

            stroke_w = max(2.0, stroke.width * scale)
            pad = int(math.ceil(stroke_w / 2.0)) + 4

            min_x = max(0, int(math.floor(min(p[0] for p in px_pts))) - pad)
            min_y = max(0, int(math.floor(min(p[1] for p in px_pts))) - pad)
            max_x = min(w, int(math.ceil(max(p[0] for p in px_pts))) + pad)
            max_y = min(h, int(math.ceil(max(p[1] for p in px_pts))) + pad)
            roi_w = max_x - min_x
            roi_h = max_y - min_y
            if roi_w <= 0 or roi_h <= 0:
                continue

            # Adaptive supersampling on tight stroke ROI for crisp anti-aliased edges
            roi_area = roi_w * roi_h
            ss = 4 if roi_area <= 450_000 else (3 if roi_area <= 1_200_000 else 2)

            local_pts = [((x - min_x) * ss, (y - min_y) * ss) for x, y in px_pts]
            hi_mask = Image.new("L", (roi_w * ss, roi_h * ss), 0)
            draw = ImageDraw.Draw(hi_mask)
            cls._draw_styled_polyline(draw, local_pts, width=stroke_w * ss, style=stroke.line_style)

            lo_mask = hi_mask.resize((roi_w, roi_h), Image.Resampling.BOX)
            mask = (np.array(lo_mask, dtype=np.float32) / 255.0) * float(stroke.opacity)
            if not np.any(mask > 0.001):
                continue

            roi_arr = result_arr[min_y:max_y, min_x:max_x]
            rgb = np.array(_hex_to_rgb(stroke.color), dtype=np.float32)
            alpha = mask[:, :, None]

            if stroke.tool == "highlighter":
                if is_dark_theme:
                    screen = 255.0 - ((255.0 - roi_arr) * (255.0 - rgb) / 255.0)
                    blended_color = 0.65 * screen + 0.35 * rgb
                else:
                    multiply = (roi_arr * rgb) / 255.0
                    blended_color = 0.78 * multiply + 0.22 * rgb
                result_arr[min_y:max_y, min_x:max_x] = roi_arr * (1.0 - alpha) + blended_color * alpha
            else:
                result_arr[min_y:max_y, min_x:max_x] = roi_arr * (1.0 - alpha) + rgb * alpha

        return Image.fromarray(np.clip(result_arr, 0, 255).astype(np.uint8))

    @classmethod
    def _draw_styled_polyline(
        cls,
        draw: ImageDraw.ImageDraw,
        pts: list[tuple[float, float]],
        width: float,
        style: LineStyle,
    ) -> None:
        radius = width / 2.0

        if style == "solid":
            for i in range(len(pts) - 1):
                cls._draw_capsule(draw, pts[i][0], pts[i][1], pts[i + 1][0], pts[i + 1][1], radius)
            return

        if style == "dotted":
            step = max(4.0, width * 2.2)
            next_dot = 0.0
            dist_acc = 0.0
            for i in range(len(pts) - 1):
                x0, y0 = pts[i]
                x1, y1 = pts[i + 1]
                dx, dy = x1 - x0, y1 - y0
                seg_len = math.hypot(dx, dy)
                if seg_len < 0.25:
                    continue
                ux, uy = dx / seg_len, dy / seg_len
                while next_dot <= dist_acc + seg_len:
                    t = next_dot - dist_acc
                    cx, cy = x0 + ux * t, y0 + uy * t
                    draw.ellipse((cx - radius, cy - radius, cx + radius, cy + radius), fill=255)
                    next_dot += step
                dist_acc += seg_len
            return

        # Dashed style with clean rounded capsules
        dash_len = max(6.0, width * 2.6)
        gap_len = max(5.0, width * 1.9)
        cycle = dash_len + gap_len
        dist_acc = 0.0

        for i in range(len(pts) - 1):
            x0, y0 = pts[i]
            x1, y1 = pts[i + 1]
            dx, dy = x1 - x0, y1 - y0
            seg_len = math.hypot(dx, dy)
            if seg_len < 0.25:
                continue
            ux, uy = dx / seg_len, dy / seg_len

            pos = 0.0
            while pos < seg_len:
                phase = (dist_acc + pos) % cycle
                if phase < dash_len:
                    draw_rem = min(dash_len - phase, seg_len - pos)
                    sx, sy = x0 + ux * pos, y0 + uy * pos
                    ex, ey = x0 + ux * (pos + draw_rem), y0 + uy * (pos + draw_rem)
                    cls._draw_capsule(draw, sx, sy, ex, ey, radius)
                    pos += max(draw_rem, 0.5)
                else:
                    skip_rem = min(cycle - phase, seg_len - pos)
                    pos += max(skip_rem, 0.5)

            dist_acc += seg_len

    @staticmethod
    def hit_test_index(
        strokes: Sequence[AnnotationStroke],
        norm_x: float,
        norm_y: float,
        tolerance: float = 0.018,
    ) -> Optional[int]:
        """Returns the index of the topmost stroke touching (norm_x, norm_y) for the Eraser tool."""
        for idx in range(len(strokes) - 1, -1, -1):
            stroke = strokes[idx]
            eff_tol = max(tolerance, (stroke.width / 1280.0) * 0.9)
            pts = stroke.points
            for i in range(len(pts) - 1):
                x0, y0 = pts[i]
                x1, y1 = pts[i + 1]
                dx, dy = x1 - x0, y1 - y0
                seg_sq = dx * dx + dy * dy
                if seg_sq < 1e-9:
                    d = math.hypot(norm_x - x0, norm_y - y0)
                else:
                    t = max(0.0, min(1.0, ((norm_x - x0) * dx + (norm_y - y0) * dy) / seg_sq))
                    d = math.hypot(norm_x - (x0 + t * dx), norm_y - (y0 + t * dy))
                if d <= eff_tol:
                    return idx
        return None


class _MiniTooltip:
    """Compact dark tooltip matching the rest of the reader UI."""

    DELAY_MS = 380

    def __init__(self, widget: tk.Widget, title: str, desc: str, shortcut: Optional[str] = None) -> None:
        self._widget = widget
        self._title = title
        self._desc = desc
        self._shortcut = shortcut
        self._after_id: Optional[str] = None
        self._tip_win: Optional[tk.Toplevel] = None

        widget.bind("<Enter>", self._schedule, add="+")
        widget.bind("<Leave>", self._cancel, add="+")
        widget.bind("<ButtonPress>", self._cancel, add="+")
        widget.bind("<Destroy>", self._cancel, add="+")

    def _schedule(self, _e: tk.Event) -> None:
        self._cancel()
        self._after_id = self._widget.after(self.DELAY_MS, self._show)

    def _cancel(self, _e: Optional[tk.Event] = None) -> None:
        if self._after_id is not None:
            try:
                self._widget.after_cancel(self._after_id)
            except tk.TclError:
                pass
            self._after_id = None
        if self._tip_win is not None:
            try:
                self._tip_win.destroy()
            except tk.TclError:
                pass
            self._tip_win = None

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

        frame = tk.Frame(tip, bg="#1C2129", highlightbackground="#333C4A", highlightthickness=1, padx=9, pady=6)
        frame.pack()
        hdr = tk.Frame(frame, bg="#1C2129")
        hdr.pack(fill=tk.X)
        tk.Label(hdr, text=self._title, bg="#1C2129", fg="#ECEFF4", font=("Tahoma", 9, "bold")).pack(side=tk.RIGHT)
        if self._shortcut:
            tk.Label(hdr, text=f"[{self._shortcut}]", bg="#1C2129", fg="#93B8E6", font=("Consolas", 9, "bold")).pack(
                side=tk.RIGHT, padx=(0, 7)
            )
        tk.Label(
            frame,
            text=self._desc,
            bg="#1C2129",
            fg="#BAC4D4",
            font=("Tahoma", 8),
            justify=tk.RIGHT,
            wraplength=240,
        ).pack(anchor=tk.E, pady=(3, 0))

        tip.update_idletasks()
        tw, th = tip.winfo_reqwidth(), tip.winfo_reqheight()
        sw, sh = tip.winfo_screenwidth(), tip.winfo_screenheight()
        x = max(8, min(self._widget.winfo_rootx() + self._widget.winfo_width() // 2 - tw // 2, sw - tw - 8))
        y = min(sh - th - 10, self._widget.winfo_rooty() + self._widget.winfo_height() + 7)
        tip.wm_geometry(f"+{x}+{y}")
        self._tip_win = tip


class _BarButton(tk.Label):
    """Flat themed button for the annotation ribbon."""

    def __init__(
        self,
        parent: tk.Widget,
        text: str,
        command: Callable[[], None],
        variant: Literal["secondary", "primary"] = "secondary",
        padx: int = 9,
        pady: int = 4,
    ) -> None:
        super().__init__(
            parent,
            text=text,
            font=("Tahoma", 8, "bold" if variant == "primary" else "normal"),
            cursor="hand2",
            padx=padx,
            pady=pady,
            relief=tk.FLAT,
            highlightthickness=1,
        )
        self._command = command
        self._variant = variant
        self._active = False
        self._hovered = False
        self._palette: dict[str, str] = {}

        self.bind("<Enter>", self._on_enter)
        self.bind("<Leave>", self._on_leave)
        self.bind("<Button-1>", self._on_click)

    def set_text(self, text: str) -> None:
        self.configure(text=text)

    def set_active(self, active: bool) -> None:
        self._active = active
        self._refresh()

    def apply_palette(self, p: dict[str, str]) -> None:
        self._palette = p
        self._refresh()

    def _on_enter(self, _e: tk.Event) -> None:
        self._hovered = True
        self._refresh()

    def _on_leave(self, _e: tk.Event) -> None:
        self._hovered = False
        self._refresh()

    def _on_click(self, _e: tk.Event) -> None:
        self._command()

    def _refresh(self) -> None:
        p = self._palette
        if not p:
            return
        if self._variant == "primary":
            bg = p.get("accent_hover", "#254A70") if self._hovered else p.get("accent", "#2F5D8C")
            fg = p.get("accent_fg", "#FFFFFF")
            border = bg
        elif self._active:
            bg = p.get("checked_bg", "#E2EAF2")
            fg = p.get("accent", "#2F5D8C")
            border = p.get("accent", "#2F5D8C")
        else:
            bg = p.get("hover_bg", "#EDEAE3") if self._hovered else p.get("surface", "#FAF9F6")
            fg = p.get("text", "#23211E")
            border = p.get("accent", "#2F5D8C") if self._hovered else p.get("border", "#E2DFD7")

        self.configure(bg=bg, fg=fg, highlightbackground=border, highlightcolor=border)


class _CompactSlider(tk.Canvas):
    """Sleek inline slider for stroke width and opacity controls."""

    def __init__(
        self,
        parent: tk.Widget,
        min_val: float,
        max_val: float,
        default: float,
        on_change: Callable[[float], None],
        width: int = 86,
    ) -> None:
        super().__init__(parent, width=width, height=22, highlightthickness=0, bd=0, cursor="hand2")
        self._min = float(min_val)
        self._max = float(max_val)
        self._value = float(default)
        self._on_change = on_change
        self._dragging = False
        self._palette: dict[str, str] = {}

        self.bind("<Configure>", lambda _e: self._redraw())
        self.bind("<Button-1>", self._on_press)
        self.bind("<B1-Motion>", self._on_drag)
        self.bind("<ButtonRelease-1>", self._on_release)

    def get(self) -> float:
        return self._value

    def set(self, val: float) -> None:
        self._value = max(self._min, min(self._max, float(val)))
        self._redraw()

    def apply_palette(self, p: dict[str, str]) -> None:
        self._palette = p
        self.configure(bg=p.get("surface_alt", "#EFECE6"))
        self._redraw()

    def _update_from_x(self, x: float) -> None:
        w = max(24, self.winfo_width())
        pad = 8.0
        ratio = max(0.0, min(1.0, (x - pad) / max(1.0, w - 2 * pad)))
        new_val = self._min + ratio * (self._max - self._min)
        if abs(new_val - self._value) > 1e-4:
            self._value = new_val
            self._redraw()
            self._on_change(self._value)

    def _on_press(self, e: tk.Event) -> None:
        self._dragging = True
        self._update_from_x(e.x)

    def _on_drag(self, e: tk.Event) -> None:
        if self._dragging:
            self._update_from_x(e.x)

    def _on_release(self, _e: tk.Event) -> None:
        self._dragging = False
        self._redraw()

    def _redraw(self) -> None:
        self.delete("all")
        w, h = self.winfo_width(), self.winfo_height()
        if w < 16 or h < 10 or not self._palette:
            return
        p = self._palette
        pad = 8.0
        cy = h / 2.0
        ratio = (self._value - self._min) / max(1e-6, self._max - self._min)
        tx = pad + ratio * (w - 2 * pad)

        self.create_line(pad, cy, w - pad, cy, fill=p.get("track", "#CBD5E1"), width=4, capstyle=tk.ROUND)
        if tx > pad + 1:
            self.create_line(pad, cy, tx, cy, fill=p.get("accent", "#2F5D8C"), width=4, capstyle=tk.ROUND)
        r = 6.0 if self._dragging else 5.0
        fill = p.get("accent", "#2F5D8C") if self._dragging else p.get("surface", "#FFFFFF")
        self.create_oval(tx - r, cy - r, tx + r, cy + r, fill=fill, outline=p.get("accent", "#2F5D8C"), width=2)


class _AnnotationColorPopup(tk.Toplevel):
    """Color picker placing the 5 theme-tailored colors (1 default + 4) strictly ABOVE general colors."""

    def __init__(
        self,
        anchor: tk.Widget,
        theme_colors: tuple[tuple[str, str], ...],
        active_hex: str,
        palette: dict[str, str],
        on_pick: Callable[[str], None],
    ) -> None:
        super().__init__(anchor)
        self.wm_overrideredirect(True)
        try:
            self.wm_attributes("-topmost", True)
        except tk.TclError:
            pass

        self._on_pick = on_pick
        bg = palette.get("surface", "#FFFFFF")
        border = palette.get("border", "#CBD5E1")
        accent = palette.get("accent", "#2F5D8C")
        muted = palette.get("muted", "#64748B")
        text = palette.get("text", "#0F172A")

        root = tk.Frame(self, bg=bg, highlightbackground=border, highlightthickness=1, padx=10, pady=9)
        root.pack()

        # Section 1 (TOP): 1 Default + 4 Theme-Matched Colors
        tk.Label(
            root,
            text="۵ رنگ پیشنهادی این تم (★ پیش‌فرض متناسب)",
            bg=bg,
            fg=accent,
            font=("Tahoma", 8, "bold"),
            anchor=tk.E,
        ).pack(fill=tk.X, pady=(0, 6))

        top_row = tk.Frame(root, bg=bg)
        top_row.pack(fill=tk.X)
        for idx, (label, hex_col) in enumerate(theme_colors):
            is_sel = hex_col.lower() == active_hex.lower()
            is_def = idx == 0
            swatch = tk.Label(
                top_row,
                text="★" if is_def else ("✓" if is_sel else ""),
                bg=hex_col,
                fg="#181410" if sum(_hex_to_rgb(hex_col)) > 360 else "#FFFFFF",
                font=("Tahoma", 9, "bold"),
                width=4,
                height=1,
                cursor="hand2",
                relief=tk.FLAT,
                highlightthickness=2 if is_sel else 1,
                highlightbackground=accent if is_sel else border,
            )
            swatch.pack(side=tk.RIGHT, padx=3, pady=2)
            swatch.bind("<Button-1>", lambda _e, col=hex_col: self._choose(col))
            tip_title = f"{label} (پیش‌فرض تم)" if is_def else label
            _MiniTooltip(swatch, tip_title, f"کد رنگ: {hex_col}")

        # Divider
        tk.Frame(root, bg=border, height=1).pack(fill=tk.X, pady=8)

        # Section 2 (BELOW): General Colors
        tk.Label(
            root,
            text="رنگ‌های عمومی",
            bg=bg,
            fg=muted,
            font=("Tahoma", 8, "bold"),
            anchor=tk.E,
        ).pack(fill=tk.X, pady=(0, 5))

        gen_grid = tk.Frame(root, bg=bg)
        gen_grid.pack()
        for idx, (label, hex_col) in enumerate(GENERAL_ANNOTATION_COLORS):
            r, c = divmod(idx, 5)
            is_sel = hex_col.lower() == active_hex.lower()
            swatch = tk.Label(
                gen_grid,
                text="✓" if is_sel else "",
                bg=hex_col,
                fg="#181410" if sum(_hex_to_rgb(hex_col)) > 380 else "#FFFFFF",
                font=("Tahoma", 8, "bold"),
                width=4,
                height=1,
                cursor="hand2",
                relief=tk.FLAT,
                highlightthickness=2 if is_sel else 1,
                highlightbackground=text if is_sel else border,
            )
            swatch.grid(row=r, column=4 - c, padx=3, pady=3)
            swatch.bind("<Button-1>", lambda _e, col=hex_col: self._choose(col))
            _MiniTooltip(swatch, label, f"کد رنگ: {hex_col}")

        self.update_idletasks()
        pw, ph = self.winfo_reqwidth(), self.winfo_reqheight()
        sw, sh = self.winfo_screenwidth(), self.winfo_screenheight()
        x = max(8, min(anchor.winfo_rootx() - pw // 2 + anchor.winfo_width() // 2, sw - pw - 8))
        y = min(sh - ph - 10, anchor.winfo_rooty() + anchor.winfo_height() + 5)
        self.wm_geometry(f"+{x}+{y}")

        self.bind("<FocusOut>", lambda _e: self.destroy())
        self.bind("<Escape>", lambda _e: self.destroy())
        self.focus_set()

    def _choose(self, hex_col: str) -> None:
        self.destroy()
        self._on_pick(hex_col)


class AnnotationBar(tk.Frame):
    """Contextual toolbar for PDF Highlighter & Marker with theme-matched colors and live Smart-Line mode."""

    def __init__(self, parent: tk.Widget) -> None:
        super().__init__(parent)
        self.settings_changed = _LocalEvent()
        self.undo_requested = _LocalEvent()
        self.clear_page_requested = _LocalEvent()
        self.close_requested = _LocalEvent()

        self._theme_name: str = "light"
        self._palette: dict[str, str] = {}

        # Active annotation state
        self._tool: AnnotationTool = "highlighter"
        self._smart_line: bool = True
        self._line_style_idx: int = 0  # 0=solid, 1=dashed, 2=dotted
        self._color: str = THEME_ANNOTATION_PALETTES["light"][0][1]

        # Independent sensible defaults per tool (remembered when switching tools)
        self._tool_prefs: dict[str, dict[str, float]] = {
            "highlighter": {"width": 16.0, "opacity": 42.0},
            "marker": {"width": 4.0, "opacity": 92.0},
        }

        self._seps: list[tk.Frame] = []
        self._labels: list[tk.Label] = []
        self._quick_swatches: list[tuple[tk.Label, str]] = []

        self._build_ui()

    def _build_ui(self) -> None:
        self._inner = tk.Frame(self)
        self._inner.pack(fill=tk.X, padx=10, pady=6)

        def add_sep() -> None:
            sep = tk.Frame(self._inner, width=1, height=20)
            sep.pack(side=tk.RIGHT, padx=6, pady=2)
            self._seps.append(sep)

        # 1. Tool Mode: Highlighter / Marker / Eraser
        self._hl_btn = _BarButton(self._inner, "هایلایت", lambda: self.set_tool("highlighter"))
        self._hl_btn.pack(side=tk.RIGHT, padx=2)
        _MiniTooltip(self._hl_btn, "ماژیک هایلایت", "برجسته‌سازی نیمه‌شفاف روی سطرهای متن بدون محو شدن نوشته")

        self._mk_btn = _BarButton(self._inner, "ماژیک خط‌کشی", lambda: self.set_tool("marker"))
        self._mk_btn.pack(side=tk.RIGHT, padx=2)
        _MiniTooltip(self._mk_btn, "ماژیک خط‌کشی", "کشیدن خط زیر سطرها یا خط‌کشی آزاد روی صفحه")

        self._er_btn = _BarButton(self._inner, "پاک‌کن", lambda: self.set_tool("eraser"))
        self._er_btn.pack(side=tk.RIGHT, padx=2)
        _MiniTooltip(self._er_btn, "پاک‌کن حاشیه‌نویسی", "با کلیک یا کشیدن روی هر خط یا هایلایت، آن را پاک می‌کند.")

        add_sep()

        # 2. Smart-Line Live Snapping Toggle
        self._smart_btn = _BarButton(self._inner, "خط‌کش", self.toggle_smart_line)
        self._smart_btn.pack(side=tk.RIGHT, padx=2)
        _MiniTooltip(
            self._smart_btn,
            "حالت خط‌کش (مستقیم)",
            "هرجا کلیک کنید خط کاملاً مستقیم (افقی یا عمودی) می‌کشد؛ برای خط صاف اریب Shift را نگه دارید.",
        )

        # 3. Line Style (Solid / Dashed / Dotted)
        self._style_btn = _BarButton(self._inner, "خط ساده", self._cycle_line_style)
        self._style_btn.pack(side=tk.RIGHT, padx=2)
        _MiniTooltip(self._style_btn, "نوع خط (ساده / خط‌چین / نقطه‌چین)", "تغییر سبک خط‌کشی بین خط پیوسته، خط‌چین و نقطه‌چین")

        add_sep()

        # 4. Theme Quick Swatches (5 theme colors) + Full Color Popup
        self._swatch_wrap = tk.Frame(self._inner)
        self._swatch_wrap.pack(side=tk.RIGHT, padx=2)

        self._more_colors_btn = _BarButton(self._inner, "رنگ‌ها ▾", self._open_color_popup, padx=8, pady=4)
        self._more_colors_btn.pack(side=tk.RIGHT, padx=(4, 2))
        _MiniTooltip(
            self._more_colors_btn,
            "پالت رنگ‌ها",
            "۵ رنگ اختصاصی این تم (در بالا) + رنگ‌های عمومی (در پایین)",
        )

        add_sep()

        # 5. Thickness Slider
        lbl_w = tk.Label(self._inner, text="کلفتی:", font=("Tahoma", 8))
        lbl_w.pack(side=tk.RIGHT, padx=(2, 2))
        self._labels.append(lbl_w)

        self._width_slider = _CompactSlider(self._inner, 2, 28, 16, self._on_width_changed, width=78)
        self._width_slider.pack(side=tk.RIGHT, padx=2)
        _MiniTooltip(self._width_slider, "ضخامت ماژیک / هایلایت", "تنظیم کلفتی خط از ۲ تا ۲۸ پیکسل")

        self._width_val_lbl = tk.Label(self._inner, text="16px", font=("Consolas", 8), width=4)
        self._width_val_lbl.pack(side=tk.RIGHT, padx=(0, 6))
        self._labels.append(self._width_val_lbl)

        # 6. Opacity / Clarity Slider
        lbl_o = tk.Label(self._inner, text="وضوح:", font=("Tahoma", 8))
        lbl_o.pack(side=tk.RIGHT, padx=(2, 2))
        self._labels.append(lbl_o)

        self._opacity_slider = _CompactSlider(self._inner, 15, 100, 42, self._on_opacity_changed, width=78)
        self._opacity_slider.pack(side=tk.RIGHT, padx=2)
        _MiniTooltip(self._opacity_slider, "وضوح / شفافیت رنگ", "تنظیم شفافیت از ۱۵٪ (ملایم) تا ۱۰۰٪ (کاملاً پررنگ)")

        self._opacity_val_lbl = tk.Label(self._inner, text="42%", font=("Consolas", 8), width=4)
        self._opacity_val_lbl.pack(side=tk.RIGHT, padx=(0, 4))
        self._labels.append(self._opacity_val_lbl)

        # 7. Left Side Actions: Close, Clear Page, Undo
        self._close_btn = _BarButton(self._inner, "بستن", self.close_requested.emit, padx=9, pady=4)
        self._close_btn.pack(side=tk.LEFT, padx=(0, 4))
        _MiniTooltip(self._close_btn, "بستن ابزار خط‌کشی", "خروج از حالت هایلایت و بازگشت به مطالعه عادی", "Esc")

        self._clear_btn = _BarButton(self._inner, "پاک کردن صفحه", self.clear_page_requested.emit, padx=8, pady=4)
        self._clear_btn.pack(side=tk.LEFT, padx=3)
        _MiniTooltip(self._clear_btn, "پاک کردن تمام خط‌های صفحه", "حذف تمام هایلایت‌ها و خط‌کشی‌های همین صفحه")

        self._undo_btn = _BarButton(self._inner, "بازگشت ↶", self.undo_requested.emit, padx=8, pady=4)
        self._undo_btn.pack(side=tk.LEFT, padx=3)
        _MiniTooltip(self._undo_btn, "بازگشت (Undo)", "حذف آخرین خط یا هایلایت کشیده‌شده", "Ctrl+Z")

        self._bottom_border = tk.Frame(self, height=1)
        self._bottom_border.pack(side=tk.BOTTOM, fill=tk.X)

        self._rebuild_theme_swatches()
        self._sync_ui_states()

    def _rebuild_theme_swatches(self) -> None:
        for child in self._swatch_wrap.winfo_children():
            child.destroy()
        self._quick_swatches.clear()

        theme_colors = THEME_ANNOTATION_PALETTES.get(self._theme_name, THEME_ANNOTATION_PALETTES["light"])
        border = self._palette.get("border", "#CBD5E1")
        accent = self._palette.get("accent", "#2F5D8C")

        for idx, (label, hex_col) in enumerate(theme_colors):
            is_sel = hex_col.lower() == self._color.lower()
            sw = tk.Label(
                self._swatch_wrap,
                text="★" if idx == 0 else "",
                bg=hex_col,
                fg="#181410" if sum(_hex_to_rgb(hex_col)) > 360 else "#FFFFFF",
                font=("Tahoma", 8, "bold"),
                width=2,
                height=1,
                cursor="hand2",
                relief=tk.FLAT,
                highlightthickness=2 if is_sel else 1,
                highlightbackground=accent if is_sel else border,
            )
            sw.pack(side=tk.RIGHT, padx=2, pady=2)
            sw.bind("<Button-1>", lambda _e, col=hex_col: self.set_color(col))
            tip_t = f"{label} (پیش‌فرض تم)" if idx == 0 else label
            _MiniTooltip(sw, tip_t, "انتخاب سریع از ۵ رنگ پیشنهادی این تم")
            self._quick_swatches.append((sw, hex_col))

    def _refresh_swatch_borders(self) -> None:
        border = self._palette.get("border", "#CBD5E1")
        accent = self._palette.get("accent", "#2F5D8C")
        for sw, hex_col in self._quick_swatches:
            is_sel = hex_col.lower() == self._color.lower()
            sw.configure(
                highlightthickness=2 if is_sel else 1,
                highlightbackground=accent if is_sel else border,
            )

    def _open_color_popup(self) -> None:
        theme_colors = THEME_ANNOTATION_PALETTES.get(self._theme_name, THEME_ANNOTATION_PALETTES["light"])
        _AnnotationColorPopup(
            self._more_colors_btn,
            theme_colors=theme_colors,
            active_hex=self._color,
            palette=self._palette,
            on_pick=self.set_color,
        )

    def set_tool(self, tool: AnnotationTool) -> None:
        self._tool = tool
        if tool in self._tool_prefs:
            prefs = self._tool_prefs[tool]
            self._width_slider.set(prefs["width"])
            self._opacity_slider.set(prefs["opacity"])
            self._width_val_lbl.configure(text=f"{int(round(prefs['width']))}px")
            self._opacity_val_lbl.configure(text=f"{int(round(prefs['opacity']))}%")
        self._sync_ui_states()
        self.settings_changed.emit(self.get_settings())

    def toggle_smart_line(self) -> None:
        self._smart_line = not self._smart_line
        self._sync_ui_states()
        self.settings_changed.emit(self.get_settings())

    def _cycle_line_style(self) -> None:
        self._line_style_idx = (self._line_style_idx + 1) % len(LINE_STYLES)
        self._sync_ui_states()
        self.settings_changed.emit(self.get_settings())

    def set_color(self, hex_col: str) -> None:
        self._color = hex_col
        if self._tool == "eraser":
            self._tool = "highlighter"
        self._refresh_swatch_borders()
        self._sync_ui_states()
        self.settings_changed.emit(self.get_settings())

    def _on_width_changed(self, val: float) -> None:
        px = int(round(val))
        self._width_val_lbl.configure(text=f"{px}px")
        if self._tool in self._tool_prefs:
            self._tool_prefs[self._tool]["width"] = float(px)
        self.settings_changed.emit(self.get_settings())

    def _on_opacity_changed(self, val: float) -> None:
        pct = int(round(val))
        self._opacity_val_lbl.configure(text=f"{pct}%")
        if self._tool in self._tool_prefs:
            self._tool_prefs[self._tool]["opacity"] = float(pct)
        self.settings_changed.emit(self.get_settings())

    def _sync_ui_states(self) -> None:
        self._hl_btn.set_active(self._tool == "highlighter")
        self._mk_btn.set_active(self._tool == "marker")
        self._er_btn.set_active(self._tool == "eraser")
        self._smart_btn.set_active(self._smart_line)
        self._style_btn.set_text(LINE_STYLES[self._line_style_idx][1])
        self._style_btn.set_active(self._line_style_idx != 0)

    def get_settings(self) -> dict[str, Any]:
        active_key = self._tool if self._tool in self._tool_prefs else "highlighter"
        prefs = self._tool_prefs[active_key]
        return {
            "tool": self._tool,
            "color": self._color,
            "width": int(round(prefs["width"])),
            "opacity": round(prefs["opacity"] / 100.0, 3),
            "line_style": LINE_STYLES[self._line_style_idx][0],
            "smart_line": self._smart_line,
        }

    def export_state(self) -> dict[str, Any]:
        return {
            "tool": self._tool,
            "color": self._color,
            "smart_line": bool(self._smart_line),
            "line_style": LINE_STYLES[self._line_style_idx][0],
            "tool_prefs": {
                "highlighter": {
                    "width": int(round(self._tool_prefs["highlighter"]["width"])),
                    "opacity": int(round(self._tool_prefs["highlighter"]["opacity"])),
                },
                "marker": {
                    "width": int(round(self._tool_prefs["marker"]["width"])),
                    "opacity": int(round(self._tool_prefs["marker"]["opacity"])),
                },
            },
        }

    def restore_state(self, state: Any) -> None:
        """Restores saved tool, color, ruler, line style, and per-tool width/opacity silently."""
        if not isinstance(state, dict):
            return

        raw_tp = state.get("tool_prefs")
        if isinstance(raw_tp, dict):
            for key in ("highlighter", "marker"):
                item = raw_tp.get(key)
                if isinstance(item, dict):
                    if "width" in item:
                        try:
                            self._tool_prefs[key]["width"] = max(2.0, min(28.0, float(item["width"])))
                        except (TypeError, ValueError):
                            pass
                    if "opacity" in item:
                        try:
                            self._tool_prefs[key]["opacity"] = max(15.0, min(100.0, float(item["opacity"])))
                        except (TypeError, ValueError):
                            pass

        tool = state.get("tool")
        if tool in ("highlighter", "marker", "eraser"):
            self._tool = tool

        if isinstance(state.get("smart_line"), bool):
            self._smart_line = state["smart_line"]

        ls = state.get("line_style")
        for idx, (style_key, _lbl) in enumerate(LINE_STYLES):
            if ls == style_key:
                self._line_style_idx = idx
                break

        col = state.get("color")
        if isinstance(col, str) and col.startswith("#") and len(col) == 7:
            self._color = col

        active_key = self._tool if self._tool in self._tool_prefs else "highlighter"
        prefs = self._tool_prefs[active_key]
        self._width_slider.set(prefs["width"])
        self._opacity_slider.set(prefs["opacity"])
        self._width_val_lbl.configure(text=f"{int(round(prefs['width']))}px")
        self._opacity_val_lbl.configure(text=f"{int(round(prefs['opacity']))}%")
        self._refresh_swatch_borders()
        self._sync_ui_states()

    def set_theme(self, theme_name: str, palette: dict[str, str], auto_select_default: bool = True) -> None:
        """Applies the UI theme palette and switches to the theme's #1 best-matching default color."""
        theme_changed = theme_name != self._theme_name
        self._theme_name = theme_name if theme_name in THEME_ANNOTATION_PALETTES else "light"
        self._palette = palette

        if auto_select_default and theme_changed:
            self._color = THEME_ANNOTATION_PALETTES[self._theme_name][0][1]

        bg = palette.get("surface_alt", "#EFECE6")
        border = palette.get("border", "#E2DFD7")
        text = palette.get("text", "#23211E")
        accent = palette.get("accent", "#2F5D8C")

        self.configure(bg=bg)
        self._inner.configure(bg=bg)
        self._swatch_wrap.configure(bg=bg)
        self._bottom_border.configure(bg=accent)

        for sep in self._seps:
            sep.configure(bg=border)
        for lbl in self._labels:
            lbl.configure(bg=bg, fg=text)
        for btn in (
            self._hl_btn,
            self._mk_btn,
            self._er_btn,
            self._smart_btn,
            self._style_btn,
            self._more_colors_btn,
            self._undo_btn,
            self._clear_btn,
            self._close_btn,
        ):
            btn.apply_palette(palette)

        self._width_slider.apply_palette(palette)
        self._opacity_slider.apply_palette(palette)
        self._rebuild_theme_swatches()
        self._sync_ui_states()