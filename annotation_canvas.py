from __future__ import annotations

import math
import tkinter as tk
from typing import Any, Callable, Optional

from PIL import Image

from annotations import AnnotationStroke


class _CanvasEvent:
    """Minimal event dispatcher matching ui_viewer.Event."""

    def __init__(self) -> None:
        self._handlers: list[Callable[..., None]] = []

    def connect(self, handler: Callable[..., None]) -> None:
        if handler not in self._handlers:
            self._handlers.append(handler)

    def emit(self, *args: Any, **kwargs: Any) -> None:
        for handler in list(self._handlers):
            handler(*args, **kwargs)


class CanvasAnnotationController:
    """Handles live highlighter/marker drawing with straight Ruler mode, freehand mode, and eraser."""

    def __init__(self, page_canvas: Any) -> None:
        self._page = page_canvas
        self._canvas: tk.Canvas = page_canvas._canvas

        self.stroke_added = _CanvasEvent()
        self.erase_requested = _CanvasEvent()

        self._active: bool = False
        self._cfg: dict[str, Any] = {
            "tool": "highlighter",
            "color": "#F6D55C",
            "width": 16,
            "opacity": 0.42,
            "line_style": "solid",
            "smart_line": True,  # Acts as Ruler mode (straight line)
        }

        self._drag: Optional[tuple[Any, ...]] = None
        self._live_pts: list[tuple[float, float]] = []
        self._erasing: bool = False

        # Right-click panning while zoomed in annotation mode
        self._canvas.bind("<ButtonPress-3>", self._on_right_pan_start, add="+")
        self._canvas.bind("<B3-Motion>", self._on_right_pan_move, add="+")

    @property
    def is_active(self) -> bool:
        return self._active

    def set_smart_line_source(self, pil_image: Optional[Image.Image]) -> None:
        """Kept as a lightweight no-op for controller compatibility (Ruler mode needs no image scan)."""
        return None

    def enter(self, settings: dict[str, Any]) -> None:
        self._active = True
        self._cfg = dict(settings)
        self._drag = None
        self._live_pts = []
        self._erasing = False
        self._update_cursor()

    def exit(self) -> None:
        self._active = False
        self._drag = None
        self._live_pts = []
        self._erasing = False
        self._canvas.delete("annot_preview")
        self._canvas.configure(cursor="")

    def update_settings(self, settings: dict[str, Any]) -> None:
        self._cfg = dict(settings)
        if self._active:
            self._update_cursor()

    def _update_cursor(self) -> None:
        if not self._active:
            self._canvas.configure(cursor="")
            return
        tool = self._cfg.get("tool", "highlighter")
        self._canvas.configure(cursor="dotbox" if tool == "eraser" else "crosshair")

    def _event_to_canvas(self, event: tk.Event) -> tuple[float, float]:
        return (float(self._canvas.canvasx(event.x)), float(self._canvas.canvasy(event.y)))

    def _canvas_to_norm(self, cx: float, cy: float) -> tuple[float, float]:
        ix, iy, iw, ih = self._page._img_box
        return ((cx - ix) / max(1.0, iw), (cy - iy) / max(1.0, ih))

    def _norm_to_canvas(self, nx: float, ny: float) -> tuple[float, float]:
        ix, iy, iw, ih = self._page._img_box
        return (ix + nx * iw, iy + ny * ih)

    def _dash_pattern(self, style: str) -> Optional[tuple[int, int]]:
        if style == "dashed":
            return (10, 6)
        if style == "dotted":
            return (3, 5)
        return None

    def _draw_live_preview(self) -> None:
        self._canvas.delete("annot_preview")
        if len(self._live_pts) < 2:
            return

        coords: list[float] = []
        for nx, ny in self._live_pts:
            cx, cy = self._norm_to_canvas(nx, ny)
            coords.extend([cx, cy])

        iw = max(1.0, float(self._page._img_box[2]))
        scale = max(0.55, iw / 1280.0)
        width_px = max(2, int(round(int(self._cfg.get("width", 16)) * scale)))
        color = str(self._cfg.get("color", "#F6D55C"))
        tool = self._cfg.get("tool", "highlighter")
        dash = self._dash_pattern(str(self._cfg.get("line_style", "solid")))

        kwargs: dict[str, Any] = {
            "fill": color,
            "width": width_px,
            "capstyle": tk.ROUND,
            "joinstyle": tk.ROUND,
            "tags": "annot_preview",
        }
        if dash is not None:
            kwargs["dash"] = dash
        if tool == "highlighter" or float(self._cfg.get("opacity", 0.9)) < 0.65:
            kwargs["stipple"] = "gray50"

        self._canvas.create_line(*coords, **kwargs)

    # --- Event Hooks Called by ZoomablePageCanvas ---

    def _on_right_pan_start(self, event: tk.Event) -> None:
        if self._active and not self._page._fit_mode and not self._page._edit_mode:
            self._canvas.scan_mark(event.x, event.y)

    def _on_right_pan_move(self, event: tk.Event) -> None:
        if self._active and not self._page._fit_mode and not self._page._edit_mode:
            self._canvas.scan_dragto(event.x, event.y, gain=1)

    def on_move(self, _event: tk.Event) -> bool:
        return self._active

    def on_down(self, event: tk.Event) -> bool:
        if not self._active or self._page._pil_image is None:
            return False

        cx, cy = self._event_to_canvas(event)
        nx, ny = self._canvas_to_norm(cx, cy)
        if not (-0.02 <= nx <= 1.02 and -0.02 <= ny <= 1.02):
            return True

        nx = max(0.0, min(1.0, nx))
        ny = max(0.0, min(1.0, ny))
        tool = self._cfg.get("tool", "highlighter")

        if tool == "eraser":
            self._erasing = True
            self.erase_requested.emit(nx, ny)
            return True

        if self._cfg.get("smart_line", True):
            # Ruler mode: anchor exactly where clicked without jumping
            self._drag = ("ruler", nx, ny, cx, cy)
            self._live_pts = [(nx, ny), (nx, ny)]
        else:
            self._drag = ("free",)
            self._live_pts = [(nx, ny)]
        return True

    def on_drag(self, event: tk.Event) -> bool:
        if not self._active:
            return False

        cx, cy = self._event_to_canvas(event)
        nx, ny = self._canvas_to_norm(cx, cy)
        nx = max(0.0, min(1.0, nx))
        ny = max(0.0, min(1.0, ny))

        if self._erasing:
            self.erase_requested.emit(nx, ny)
            return True

        if self._drag is None:
            return True

        if self._drag[0] == "ruler":
            _, start_nx, start_ny, start_cx, start_cy = self._drag
            shift_held = bool(event.state & 0x0001)
            dx_px = abs(cx - start_cx)
            dy_px = abs(cy - start_cy)

            if shift_held:
                # Hold Shift for a straight angled ruler (useful for tilted scans)
                end_nx, end_ny = nx, ny
            elif dy_px > dx_px * 1.5 and dy_px > 12.0:
                # Straight vertical margin line
                end_nx, end_ny = start_nx, ny
            else:
                # Straight horizontal line locked exactly to click height
                end_nx, end_ny = nx, start_ny

            self._live_pts = [(start_nx, start_ny), (end_nx, end_ny)]
            self._draw_live_preview()
        else:
            last_x, last_y = self._live_pts[-1]
            if math.hypot(nx - last_x, ny - last_y) >= 0.0025:
                self._live_pts.append((nx, ny))
                self._draw_live_preview()
        return True

    def on_up(self, _event: tk.Event) -> bool:
        if not self._active:
            return False
        if self._erasing:
            self._erasing = False
            return True
        if self._drag is None:
            return True

        is_ruler = self._drag[0] == "ruler"
        pts = list(self._live_pts)
        self._drag = None
        self._live_pts = []
        self._canvas.delete("annot_preview")

        if len(pts) < 2:
            return True

        path_len = sum(
            math.hypot(pts[i + 1][0] - pts[i][0], pts[i + 1][1] - pts[i][1])
            for i in range(len(pts) - 1)
        )
        if path_len < 0.004:
            return True

        tool = self._cfg.get("tool", "highlighter")
        if tool not in ("highlighter", "marker"):
            return True

        stroke = AnnotationStroke(
            tool=tool,
            color=str(self._cfg.get("color", "#F6D55C")),
            width=int(self._cfg.get("width", 16)),
            opacity=float(self._cfg.get("opacity", 0.42)),
            line_style=self._cfg.get("line_style", "solid"),
            points=tuple(pts),
            smart_line=is_ruler,
        )
        self.stroke_added.emit(stroke)
        return True