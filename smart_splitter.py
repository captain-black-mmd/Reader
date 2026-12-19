from __future__ import annotations

import os
from dataclasses import dataclass, replace
from typing import Literal, Optional, Sequence

import fitz  # PyMuPDF
import numpy as np
from PIL import Image, ImageDraw, ImageFilter

try:
    from ocr_helper import OCRConfig, OCRHelper
except ImportError:
    OCRConfig = None  # type: ignore[assignment]
    OCRHelper = None  # type: ignore[assignment]

try:
    import ketab_engine as _ketab_engine
except ImportError:
    _ketab_engine = None  # type: ignore[assignment]

RotationAngle = Literal[0, 90, 180, 270]
SpreadSide = Literal["full", "left", "right"]
PiecePosition = Literal["top", "bottom", "full"]
SplitStatus = Literal[
    "auto_split",
    "valley_split",
    "manual_split",
    "unsplittable",
    "full_page",
    "raw_pdf",
]


@dataclass(frozen=True)
class SplitterConfig:
    zoom: float = 2.0
    default_rtl: bool = True
    auto_detect: bool = True
    auto_unspread: bool = True
    crop_to_content: bool = True
    crop_horizontal: bool = True
    content_padding_px: int = 16
    horizontal_padding_px: int = 18
    spread_aspect_threshold: float = 1.15
    search_min: float = 0.40
    search_max: float = 0.60
    gap: int = 24


@dataclass(frozen=True)
class PageMeta:
    rotation_cw: RotationAngle
    rtl: bool
    source: str


@dataclass(frozen=True)
class HalfPiece:
    order: int
    book_page_order: int
    position: PiecePosition
    image: Image.Image


@dataclass(frozen=True)
class SplitResult:
    side_by_side: Image.Image
    single_page: Image.Image
    pieces: tuple[Image.Image, ...]
    content_bounds_x: tuple[int, int]
    content_bounds_y: tuple[int, int]
    split_y: Optional[int]
    status: SplitStatus
    pdf_page_number: int
    spread_side: SpreadSide
    split_ratio: Optional[float] = None


@dataclass(frozen=True)
class PhysicalPageResult:
    pdf_page_number: int
    meta: PageMeta
    is_spread: bool
    book_pages: tuple[SplitResult, ...]
    pieces: tuple[HalfPiece, ...]


class SmartPageSplitter:
    """Auto-detects orientation/language, unspreads 2-up scans, removes edge artifacts, and splits smartly."""

    # Ink & contrast detection constants
    VERTICAL_MARGIN_RATIO = 0.06
    BLUR_RADIUS = 15
    LOCAL_CONTRAST_THRESHOLD = 20

    # Vertical content bounds (first line to last line)
    CONTENT_ROW_INK_MIN = 0.003
    EDGE_BORDER_MAX_RATIO_Y = 0.05
    EDGE_BORDER_INK_THRESHOLD = 0.15
    MIN_CONTENT_ROW_BAND_PX = 5
    MIN_CONTENT_HEIGHT_PX = 60

    # Horizontal content bounds & detached vertical edge-line / decorative border filtering
    CONTENT_COL_INK_MIN = 0.003
    CONTENT_COL_MIN_PIXELS = 5
    EDGE_BORDER_MAX_RATIO_X = 0.06
    OUTER_ARTIFACT_ZONE_RATIO = 0.16
    OUTER_ARTIFACT_MAX_WIDTH_RATIO = 0.065
    OUTER_ARTIFACT_MIN_GAP_RATIO = 0.009
    DECORATIVE_BORDER_ZONE_RATIO = 0.26
    DECORATIVE_BORDER_MAX_WIDTH_RATIO = 0.20
    DECORATIVE_BORDER_MIN_GAP_RATIO = 0.004
    DECORATIVE_BORDER_COVERAGE_MIN = 0.65
    DECORATIVE_BORDER_RUN_MIN = 0.45
    ARTIFACT_CLUSTER_MERGE_RATIO = 0.006
    VERTICAL_LINE_COVERAGE_MIN = 0.20
    MIN_CONTENT_COL_BAND_PX = 2
    MIN_CONTENT_WIDTH_PX = 80
    MIN_CONTENT_WIDTH_RATIO = 0.25

    # Whitespace split-band constants
    MIN_SPLIT_BAND_PX = 3
    STRICT_INK_H = 0.008
    VALLEY_MAX_INK_H = 0.025
    STRICT_INK_V = 0.015

    def __init__(
        self,
        pdf_path: str,
        config: Optional[SplitterConfig] = None,
        ocr_helper: Optional[OCRHelper] = None,
    ):
        self.pdf_path = pdf_path
        self._abs_path = os.path.abspath(pdf_path)
        self.config = config or SplitterConfig()
        self._doc = fitz.open(pdf_path)

        if ocr_helper is not None:
            self._ocr = ocr_helper
        elif self.config.auto_detect and OCRHelper is not None and OCRConfig is not None:
            self._ocr = OCRHelper(OCRConfig(default_rtl=self.config.default_rtl))
        else:
            self._ocr = None

        self._meta_cache: dict[int, PageMeta] = {}
        self._manual_overrides: dict[int, tuple[Optional[RotationAngle], Optional[bool]]] = {}

    def __enter__(self) -> SmartPageSplitter:
        return self

    def __exit__(self, exc_type, exc_val, exc_tb) -> None:
        self.close()

    @property
    def physical_page_count(self) -> int:
        return len(self._doc)

    @property
    def ocr_available(self) -> bool:
        return self._ocr is not None and self._ocr.is_tesseract_available

    def close(self) -> None:
        if not self._doc.is_closed:
            self._doc.close()

    def update_config(
        self,
        default_rtl: Optional[bool] = None,
        auto_detect: Optional[bool] = None,
        auto_unspread: Optional[bool] = None,
        crop_to_content: Optional[bool] = None,
        crop_horizontal: Optional[bool] = None,
    ) -> None:
        """Updates runtime config and clears cached auto-detected metadata."""
        self.config = replace(
            self.config,
            default_rtl=self.config.default_rtl if default_rtl is None else default_rtl,
            auto_detect=self.config.auto_detect if auto_detect is None else auto_detect,
            auto_unspread=self.config.auto_unspread if auto_unspread is None else auto_unspread,
            crop_to_content=self.config.crop_to_content if crop_to_content is None else crop_to_content,
            crop_horizontal=self.config.crop_horizontal if crop_horizontal is None else crop_horizontal,
        )
        self._meta_cache.clear()

    def set_page_override(
        self,
        pdf_index: int,
        rotation_cw: Optional[RotationAngle] = None,
        rtl: Optional[bool] = None,
    ) -> None:
        """Overrides auto-detected rotation or reading direction for a specific physical page."""
        prev_rot, prev_rtl = self._manual_overrides.get(pdf_index, (None, None))
        self._manual_overrides[pdf_index] = (
            prev_rot if rotation_cw is None else rotation_cw,
            prev_rtl if rtl is None else rtl,
        )
        self._meta_cache.pop(pdf_index, None)

    def clear_page_override(self, pdf_index: int) -> None:
        """Removes manual override for a physical page so auto-detection takes over again."""
        self._manual_overrides.pop(pdf_index, None)
        self._meta_cache.pop(pdf_index, None)

    def _resolve_page_meta(self, pdf_index: int) -> PageMeta:
        """Resolves orientation and RTL/LTR for one physical page lazily with caching."""
        if pdf_index in self._meta_cache:
            return self._meta_cache[pdf_index]

        rotation_cw: RotationAngle = 0
        rtl = self.config.default_rtl
        source = "default"

        if self.config.auto_detect and self._ocr is not None:
            ocr_res = self._ocr.analyze_fitz_page(
                self._doc[pdf_index],
                cache_key=(self._abs_path, pdf_index),
            )
            rotation_cw = ocr_res.rotation_cw
            rtl = ocr_res.rtl
            source = ocr_res.source

        if pdf_index in self._manual_overrides:
            ov_rot, ov_rtl = self._manual_overrides[pdf_index]
            if ov_rot is not None:
                rotation_cw = ov_rot
            if ov_rtl is not None:
                rtl = ov_rtl
            source = "manual_override"

        meta = PageMeta(rotation_cw=rotation_cw, rtl=rtl, source=source)
        self._meta_cache[pdf_index] = meta
        return meta

    def _render_physical_page(
        self,
        page: fitz.Page,
        rotation_cw: RotationAngle,
    ) -> tuple[Image.Image, tuple[int, int]]:
        """Renders a PDF page and applies clockwise rotation in-memory via Pillow."""
        matrix = fitz.Matrix(self.config.zoom, self.config.zoom)
        pix = page.get_pixmap(matrix=matrix, alpha=False)
        raw_img = Image.frombytes("RGB", [pix.width, pix.height], pix.samples)
        raw_size = raw_img.size

        rotated_img = self._rotate_image_cw(raw_img, rotation_cw)
        return rotated_img, raw_size

    @staticmethod
    def _rotate_image_cw(img: Image.Image, angle: RotationAngle) -> Image.Image:
        """Rotates a PIL image clockwise by 0, 90, 180, or 270 degrees."""
        if angle == 90:
            return img.transpose(Image.Transpose.ROTATE_270)
        if angle == 180:
            return img.transpose(Image.Transpose.ROTATE_180)
        if angle == 270:
            return img.transpose(Image.Transpose.ROTATE_90)
        return img

    @staticmethod
    def _rotate_bbox_cw(
        bbox: tuple[float, float, float, float],
        raw_size: tuple[int, int],
        angle: RotationAngle,
    ) -> tuple[float, float, float, float]:
        """Transforms a pixel bounding box to match clockwise image rotation."""
        x0, y0, x1, y1 = bbox
        raw_w, raw_h = raw_size

        if angle == 90:
            return (raw_h - y1, x0, raw_h - y0, x1)
        if angle == 180:
            return (raw_w - x1, raw_h - y1, raw_w - x0, raw_h - y0)
        if angle == 270:
            return (y0, raw_w - x1, y1, raw_w - x0)
        return bbox

    def _compute_ink_mask(self, img: Image.Image) -> np.ndarray:
        """Detects crisp text and lines via local contrast while ignoring smooth shadows."""
        gray_pil = img.convert("L")
        bg_pil = gray_pil.filter(ImageFilter.BoxBlur(radius=self.BLUR_RADIUS))

        gray_arr = np.array(gray_pil, dtype=np.int16)
        bg_arr = np.array(bg_pil, dtype=np.int16)

        local_ink = (bg_arr - gray_arr) > self.LOCAL_CONTRAST_THRESHOLD

        paper_level = int(np.percentile(gray_arr, 90))
        solid_dark_threshold = min(115, paper_level - 85)
        solid_ink = gray_arr < solid_dark_threshold

        return local_ink | solid_ink

    def _find_vertical_gutter_x(self, img: Image.Image) -> int:
        """Finds the cleanest vertical split column near the center of a 2-up spread."""
        ink_mask = self._compute_ink_mask(img)
        height, width = ink_mask.shape

        margin_y = max(1, int(height * self.VERTICAL_MARGIN_RATIO))
        cropped = ink_mask[margin_y : height - margin_y, :]
        col_ink_ratio = np.mean(cropped, axis=0)

        start_x = int(width * 0.44)
        end_x = int(width * 0.56)
        clean_cols = col_ink_ratio < self.STRICT_INK_V

        bands = self._extract_bands(clean_cols, start_x, end_x, min_px=self.MIN_SPLIT_BAND_PX)
        if bands:
            return self._pick_best_band_center(bands, center=width / 2.0, total_span=width)

        center_slice = col_ink_ratio[start_x:end_x]
        if center_slice.size > 0:
            return start_x + int(np.argmin(center_slice))

        return width // 2

    def _extract_single_page(
        self,
        physical_img: Image.Image,
        side: SpreadSide,
        gutter_x: Optional[int] = None,
    ) -> tuple[Image.Image, tuple[int, int]]:
        """Extracts one book page and returns its pixel x-bounds inside physical_img."""
        width, height = physical_img.size

        if side == "full":
            return physical_img, (0, width)

        split_x = gutter_x if gutter_x is not None else self._find_vertical_gutter_x(physical_img)
        if side == "left":
            return physical_img.crop((0, 0, split_x, height)), (0, split_x)

        return physical_img.crop((split_x, 0, width, height)), (split_x, width)

    def _get_native_content_boxes(
        self,
        page: fitz.Page,
        raw_size: tuple[int, int],
        rotated_height: int,
        x_bounds_px: tuple[int, int],
        rotation_cw: RotationAngle,
    ) -> list[tuple[int, int, int, int]]:
        """Returns local (x0, y0, x1, y1) pixel boxes of native PDF text lines and figures."""
        boxes: list[tuple[int, int, int, int]] = []
        page_x0, page_y0 = page.rect.x0, page.rect.y0
        x_min, x_max = x_bounds_px
        single_w = max(1, x_max - x_min)
        zoom = self.config.zoom

        try:
            blocks = page.get_text("dict").get("blocks", [])
        except Exception:
            return boxes

        has_text_blocks = any(b.get("type") == 0 and b.get("lines") for b in blocks)

        for block in blocks:
            b_type = block.get("type")

            if b_type == 0:
                for line in block.get("lines", []):
                    lx0, ly0, lx1, ly1 = line["bbox"]
                    raw_bbox = (
                        (lx0 - page_x0) * zoom,
                        (ly0 - page_y0) * zoom,
                        (lx1 - page_x0) * zoom,
                        (ly1 - page_y0) * zoom,
                    )
                    rx0, ry0, rx1, ry1 = self._rotate_bbox_cw(raw_bbox, raw_size, rotation_cw)
                    if rx1 <= x_min + 2 or rx0 >= x_max - 2:
                        continue
                    px0 = max(0, int(rx0 - x_min) - 1)
                    px1 = min(single_w - 1, int(rx1 - x_min) + 1)
                    py0 = max(0, int(ry0) - 1)
                    py1 = min(rotated_height - 1, int(ry1) + 1)
                    if px1 > px0 and py1 > py0:
                        boxes.append((px0, py0, px1, py1))

            elif b_type == 1 and has_text_blocks:
                bx0, by0, bx1, by1 = block["bbox"]
                raw_bbox = (
                    (bx0 - page_x0) * zoom,
                    (by0 - page_y0) * zoom,
                    (bx1 - page_x0) * zoom,
                    (by1 - page_y0) * zoom,
                )
                rx0, ry0, rx1, ry1 = self._rotate_bbox_cw(raw_bbox, raw_size, rotation_cw)
                if rx1 <= x_min + 2 or rx0 >= x_max - 2:
                    continue
                px0 = max(0, int(rx0 - x_min))
                px1 = min(single_w - 1, int(rx1 - x_min))
                py0 = max(0, int(ry0))
                py1 = min(rotated_height - 1, int(ry1))
                if px1 > px0 and 20 < (py1 - py0) < (rotated_height * 0.55):
                    boxes.append((px0, py0, px1, py1))

        return boxes

    def _strip_edge_scanner_borders(
        self,
        ink_ratio: np.ndarray,
        max_ratio: float,
    ) -> tuple[int, int]:
        """Excludes dark scanner strips directly touching outer edges along an axis."""
        length = len(ink_ratio)
        max_border = int(length * max_ratio)

        start = 0
        while start < max_border and ink_ratio[start] >= self.EDGE_BORDER_INK_THRESHOLD:
            start += 1

        end = length
        while end > length - max_border and ink_ratio[end - 1] >= self.EDGE_BORDER_INK_THRESHOLD:
            end -= 1

        return start, end

    @staticmethod
    def _merge_nearby_bands(
        bands: list[tuple[int, int]],
        max_gap: int,
    ) -> list[tuple[int, int]]:
        """Merges adjacent bands separated by tiny gaps (e.g., parallel page-stack edge lines)."""
        if not bands:
            return []

        merged = [bands[0]]
        for b_start, b_end in bands[1:]:
            prev_start, prev_end = merged[-1]
            if (b_start - prev_end) <= max_gap:
                merged[-1] = (prev_start, b_end)
            else:
                merged.append((b_start, b_end))
        return merged

    @staticmethod
    def _overlaps_native_x(
        c_start: int,
        c_end: int,
        native_boxes: list[tuple[int, int, int, int]],
    ) -> bool:
        """Checks if an x-interval overlaps any native PDF text or figure box."""
        return any(not (box[2] < c_start or box[0] > c_end) for box in native_boxes)

    def _is_vertical_line_artifact(
        self,
        content_slice: np.ndarray,
        c_start: int,
        c_end: int,
        width: int,
        gap_to_body: int,
        is_near_outer_edge: bool,
    ) -> bool:
        """Determines whether an isolated narrow outer cluster is a scanned vertical edge line."""
        strip = content_slice[:, c_start : c_end + 1]
        if strip.size == 0:
            return False

        vertical_coverage = float(np.mean(np.any(strip, axis=1)))
        if vertical_coverage >= self.VERTICAL_LINE_COVERAGE_MIN:
            return True

        if is_near_outer_edge:
            return True

        c_width = c_end - c_start + 1
        return c_width <= max(12, int(width * 0.02)) and gap_to_body >= max(18, int(width * 0.022))

    @staticmethod
    def _max_vertical_run_ratio(row_active: np.ndarray, max_gap: int = 3) -> float:
        """Returns longest contiguous True run fraction allowing tiny scan gaps."""
        n = int(row_active.size)
        if n == 0:
            return 0.0
        best = 0
        cur = 0
        gap = 0
        for val in row_active:
            if val:
                cur += gap + 1 if cur > 0 else 1
                gap = 0
                if cur > best:
                    best = cur
            else:
                if cur > 0:
                    gap += 1
                    if gap > max_gap:
                        cur = 0
                        gap = 0
        return best / float(n)

    def _is_decorative_side_border(
        self,
        content_slice: np.ndarray,
        c_start: int,
        c_end: int,
    ) -> bool:
        """Detects full-height decorative hatched margins / continuous vertical frames."""
        strip = content_slice[:, c_start : c_end + 1]
        if strip.size == 0 or strip.shape[0] < 40:
            return False
        row_active = np.any(strip, axis=1)
        coverage = float(np.mean(row_active))
        if coverage < self.DECORATIVE_BORDER_COVERAGE_MIN:
            return False
        max_gap = max(2, int(strip.shape[0] * 0.003))
        run_ratio = self._max_vertical_run_ratio(row_active, max_gap=max_gap)
        return run_ratio >= self.DECORATIVE_BORDER_RUN_MIN

    def _filter_outer_edge_artifacts(
        self,
        content_slice: np.ndarray,
        bands: list[tuple[int, int]],
        native_boxes: list[tuple[int, int, int, int]],
    ) -> tuple[list[tuple[int, int]], bool]:
        """Drops detached vertical scan lines, spine creases, and full-height decorative side borders."""
        if len(bands) <= 1:
            return bands, False

        width = content_slice.shape[1]
        merge_gap = max(4, int(width * self.ARTIFACT_CLUSTER_MERGE_RATIO))
        clusters = self._merge_nearby_bands(bands, max_gap=merge_gap)
        stripped_any = False

        outer_zone_px = int(width * self.OUTER_ARTIFACT_ZONE_RATIO)
        near_edge_px = int(width * 0.065)
        max_artifact_w = max(20, int(width * self.OUTER_ARTIFACT_MAX_WIDTH_RATIO))
        min_sep_gap = max(8, int(width * self.OUTER_ARTIFACT_MIN_GAP_RATIO))

        deco_zone_px = int(width * self.DECORATIVE_BORDER_ZONE_RATIO)
        deco_max_w = max(40, int(width * self.DECORATIVE_BORDER_MAX_WIDTH_RATIO))
        deco_min_gap = max(4, int(width * self.DECORATIVE_BORDER_MIN_GAP_RATIO))
        min_rem_w = int(width * 0.45)

        while len(clusters) > 1:
            c_start, c_end = clusters[0]
            next_start = clusters[1][0]
            rem_w = clusters[-1][1] - next_start + 1
            c_width = c_end - c_start + 1
            gap_to_next = next_start - c_end

            is_deco = (
                c_end <= deco_zone_px
                and c_width <= deco_max_w
                and gap_to_next >= deco_min_gap
                and rem_w >= min_rem_w
                and self._is_decorative_side_border(content_slice, c_start, c_end)
            )
            if is_deco:
                clusters.pop(0)
                stripped_any = True
                continue

            if self._overlaps_native_x(c_start, c_end, native_boxes):
                break
            if c_end > outer_zone_px or c_width > max_artifact_w or gap_to_next < min_sep_gap:
                break
            if not self._is_vertical_line_artifact(
                content_slice, c_start, c_end, width, gap_to_next, is_near_outer_edge=(c_end <= near_edge_px)
            ):
                break
            clusters.pop(0)
            stripped_any = True

        while len(clusters) > 1:
            c_start, c_end = clusters[-1]
            prev_end = clusters[-2][1]
            rem_w = prev_end - clusters[0][0] + 1
            c_width = c_end - c_start + 1
            gap_to_prev = c_start - prev_end

            is_deco = (
                c_start >= (width - deco_zone_px)
                and c_width <= deco_max_w
                and gap_to_prev >= deco_min_gap
                and rem_w >= min_rem_w
                and self._is_decorative_side_border(content_slice, c_start, c_end)
            )
            if is_deco:
                clusters.pop()
                stripped_any = True
                continue

            if self._overlaps_native_x(c_start, c_end, native_boxes):
                break
            if c_start < (width - outer_zone_px) or c_width > max_artifact_w or gap_to_prev < min_sep_gap:
                break
            if not self._is_vertical_line_artifact(
                content_slice,
                c_start,
                c_end,
                width,
                gap_to_prev,
                is_near_outer_edge=(c_start >= width - near_edge_px),
            ):
                break
            clusters.pop()
            stripped_any = True

        return clusters, stripped_any

    @staticmethod
    def _overlaps_native_y(
        c_start: int,
        c_end: int,
        native_boxes: list[tuple[int, int, int, int]],
    ) -> bool:
        return any(not (box[3] < c_start or box[1] > c_end) for box in native_boxes)

    def _filter_vertical_outer_artifacts(
        self,
        row_ink_ratio: np.ndarray,
        bands: list[tuple[int, int]],
        native_boxes: list[tuple[int, int, int, int]],
    ) -> list[tuple[int, int]]:
        """Drops detached horizontal scan lines, edge shadows, and speckles near top/bottom."""
        if len(bands) <= 1:
            return bands

        height = len(row_ink_ratio)
        merge_gap = max(4, int(height * 0.006))
        clusters = self._merge_nearby_bands(bands, max_gap=merge_gap)

        outer_zone_px = int(height * 0.12)
        max_artifact_h = max(14, int(height * 0.04))
        min_sep_gap = max(12, int(height * 0.015))

        while len(clusters) > 1:
            c_start, c_end = clusters[0]
            next_start = clusters[1][0]
            c_h = c_end - c_start + 1
            gap = next_start - c_end
            if self._overlaps_native_y(c_start, c_end, native_boxes):
                break
            if c_end > outer_zone_px or c_h > max_artifact_h or gap < min_sep_gap:
                break
            peak_ink = float(np.max(row_ink_ratio[c_start : c_end + 1]))
            # Very dense solid scan line OR very faint speckle near top edge
            if peak_ink >= 0.35 or peak_ink <= 0.012 or c_start <= int(height * 0.03):
                clusters.pop(0)
            else:
                break

        while len(clusters) > 1:
            c_start, c_end = clusters[-1]
            prev_end = clusters[-2][1]
            c_h = c_end - c_start + 1
            gap = c_start - prev_end
            if self._overlaps_native_y(c_start, c_end, native_boxes):
                break
            if c_start < (height - outer_zone_px) or c_h > max_artifact_h or gap < min_sep_gap:
                break
            peak_ink = float(np.max(row_ink_ratio[c_start : c_end + 1]))
            if peak_ink >= 0.35 or peak_ink <= 0.012 or c_end >= int(height * 0.97):
                clusters.pop()
            else:
                break

        return clusters

    def _find_content_vertical_bounds(
        self,
        row_ink_ratio: np.ndarray,
        native_boxes: list[tuple[int, int, int, int]],
    ) -> tuple[int, int]:
        """Locates vertical pixel span strictly from the first real content line to the last line."""
        height = len(row_ink_ratio)
        safe_top, safe_bottom = self._strip_edge_scanner_borders(
            row_ink_ratio, max_ratio=self.EDGE_BORDER_MAX_RATIO_Y
        )

        has_ink = row_ink_ratio >= self.CONTENT_ROW_INK_MIN
        raw_bands = self._extract_bands(
            has_ink, safe_top, safe_bottom, min_px=self.MIN_CONTENT_ROW_BAND_PX
        )
        ink_bands = self._filter_vertical_outer_artifacts(row_ink_ratio, raw_bands, native_boxes)

        top_candidates: list[int] = []
        bottom_candidates: list[int] = []

        if ink_bands:
            top_candidates.append(ink_bands[0][0])
            bottom_candidates.append(ink_bands[-1][1])

        if native_boxes:
            top_candidates.append(min(b[1] for b in native_boxes))
            bottom_candidates.append(max(b[3] for b in native_boxes))

        if not top_candidates or not bottom_candidates:
            return 0, height

        content_top = max(0, min(top_candidates))
        content_bottom = min(height, max(bottom_candidates) + 1)

        if (content_bottom - content_top) < self.MIN_CONTENT_HEIGHT_PX:
            return 0, height

        return content_top, content_bottom

    def _find_decorative_side_bounds(
        self,
        ink_mask: np.ndarray,
        y_start: int,
        y_end: int,
    ) -> tuple[int, int]:
        """Detects full-height hatched/patterned side margins even when a page emblem nearly touches text."""
        height, width = ink_mask.shape
        span_h = y_end - y_start
        if width < 200 or span_h < max(120, int(height * 0.30)):
            return 0, width

        inset = max(4, int(span_h * 0.02))
        sy0 = min(y_end - 1, y_start + inset)
        sy1 = max(sy0 + 1, y_end - inset)
        sub = ink_mask[sy0:sy1:2, :]
        sh = sub.shape[0]
        if sh < 50:
            return 0, width

        # Horizontal sliding window (~2.5% width) bridges diagonal hatch spacing while text inter-line gaps stay white
        win_w = max(16, int(width * 0.025))
        half_w = win_w // 2
        cs = np.pad(np.cumsum(sub.astype(np.int16), axis=1), ((0, 0), (1, 0)))
        xs = np.arange(width)
        x_lo = np.maximum(0, xs - half_w)
        x_hi = np.minimum(width, xs + half_w + 1)

        win_active = (cs[:, x_hi] - cs[:, x_lo]) > 0
        win_cov = np.mean(win_active, axis=0)

        cand_cols = np.flatnonzero(win_cov >= 0.58)
        if cand_cols.size == 0:
            return 0, width

        max_gap = max(2, int(sh * 0.006))
        is_deco = np.zeros(width, dtype=bool)
        for x in cand_cols:
            if self._max_vertical_run_ratio(win_active[:, x], max_gap=max_gap) >= 0.40:
                is_deco[x] = True

        # Guardrail: do not strip if the central 32% of the page also has full-height vertical ink (tables/diagrams)
        mid_l = int(width * 0.34)
        mid_r = int(width * 0.66)
        if np.any(is_deco[mid_l:mid_r]):
            return 0, width

        col_ink = np.mean(sub, axis=0)
        zone_w = int(width * 0.32)
        deco_left = 0
        deco_right = width

        # Left decorative margin (e.g. odd pages)
        left_hits = np.flatnonzero(is_deco[:zone_w])
        if left_hits.size >= 4:
            inner_edge = int(left_hits[-1])
            border_edge = inner_edge
            for x in range(inner_edge, max(0, inner_edge - win_w) - 1, -1):
                if float(col_ink[x]) >= 0.22:
                    border_edge = x
                    break
            search_lo = min(width - 1, border_edge + 1)
            search_hi = min(int(width * 0.38), border_edge + int(width * 0.05))
            if search_hi > search_lo:
                seg = col_ink[search_lo:search_hi]
                min_v = float(np.min(seg))
                if min_v <= 0.12:
                    near_min = np.flatnonzero(seg <= (min_v + 0.008))
                    deco_left = search_lo + int(near_min[0])

        # Right decorative margin (e.g. even pages)
        right_hits = np.flatnonzero(is_deco[width - zone_w :])
        if right_hits.size >= 4:
            inner_edge = (width - zone_w) + int(right_hits[0])
            border_edge = inner_edge
            for x in range(inner_edge, min(width - 1, inner_edge + win_w) + 1):
                if float(col_ink[x]) >= 0.22:
                    border_edge = x
                    break
            search_lo = max(int(width * 0.62), border_edge - int(width * 0.05))
            search_hi = max(search_lo + 1, border_edge)
            if search_hi > search_lo:
                seg = col_ink[search_lo:search_hi]
                min_v = float(np.min(seg))
                if min_v <= 0.12:
                    near_min = np.flatnonzero(seg <= (min_v + 0.008))
                    deco_right = search_lo + int(near_min[-1])

        if (deco_right - deco_left) < int(width * 0.48):
            return 0, width

        return deco_left, deco_right

    def _find_content_horizontal_bounds(
        self,
        ink_mask: np.ndarray,
        y_start: int,
        y_end: int,
        native_boxes: list[tuple[int, int, int, int]],
    ) -> tuple[int, int]:
        """Locates left/right text bounds while stripping dark borders, vertical scan lines, and hatched margins."""
        width = ink_mask.shape[1]
        span_h = y_end - y_start
        if span_h <= 0 or width == 0:
            return 0, width

        # Inset top/bottom slightly so a horizontal scanner border line never bridges side margins
        inset_y = max(3, int(span_h * 0.018)) if span_h > 140 else 0
        sy0 = min(y_end - 1, y_start + inset_y)
        sy1 = max(sy0 + 1, y_end - inset_y)
        content_slice = ink_mask[sy0:sy1, :]
        slice_h = content_slice.shape[0]
        if content_slice.size == 0:
            return 0, width

        col_ink_ratio = np.mean(content_slice, axis=0)
        safe_left, safe_right = self._strip_edge_scanner_borders(
            col_ink_ratio, max_ratio=self.EDGE_BORDER_MAX_RATIO_X
        )

        col_ink_pixels = np.sum(content_slice, axis=0)
        min_px_needed = max(self.CONTENT_COL_MIN_PIXELS, int(slice_h * 0.004))
        has_ink = (col_ink_pixels >= min_px_needed) | (col_ink_ratio >= self.CONTENT_COL_INK_MIN)
        raw_bands = self._extract_bands(
            has_ink, safe_left, safe_right, min_px=self.MIN_CONTENT_COL_BAND_PX
        )
        clean_bands, stripped_any = self._filter_outer_edge_artifacts(content_slice, raw_bands, native_boxes)

        left_candidates: list[int] = []
        right_candidates: list[int] = []

        if clean_bands:
            clean_l = clean_bands[0][0]
            clean_r = clean_bands[-1][1]
            left_candidates.append(clean_l)
            right_candidates.append(clean_r)
        else:
            clean_l, clean_r = 0, width - 1

        if native_boxes:
            # If outer artifacts were stripped, ignore stray OCR boxes sitting inside those stripped zones
            valid_native = [
                b for b in native_boxes
                if (not stripped_any) or (b[2] >= clean_l + 6 and b[0] <= clean_r - 6)
            ]
            if valid_native:
                nat_l = min(b[0] for b in valid_native)
                nat_r = max(b[2] for b in valid_native)
                if not stripped_any or nat_l >= clean_l - 12:
                    left_candidates.append(nat_l)
                if not stripped_any or nat_r <= clean_r + 12:
                    right_candidates.append(nat_r)

        if not left_candidates or not right_candidates:
            return 0, width

        content_left = max(0, min(left_candidates))
        content_right = min(width, max(right_candidates) + 1)

        min_valid_w = max(self.MIN_CONTENT_WIDTH_PX, int(width * self.MIN_CONTENT_WIDTH_RATIO))
        if (content_right - content_left) < min_valid_w:
            return 0, width

        return content_left, content_right

    def _compute_clean_split_row_ink(
        self,
        ink_mask: np.ndarray,
        content_left: int,
        content_right: int,
        content_top: int,
        content_bottom: int,
    ) -> np.ndarray:
        """Computes row ink ratio while masking out any surviving continuous vertical border columns."""
        body_slice = ink_mask[:, content_left:content_right]
        if body_slice.size == 0:
            return np.zeros(ink_mask.shape[0], dtype=np.float32)

        n_cols = body_slice.shape[1]
        sub = body_slice[content_top:content_bottom, :]
        if sub.shape[0] >= 60 and n_cols >= 40:
            col_cov = np.mean(sub, axis=0)
            # Flag only continuous vertical bars/borders near outer 22% (never touches short text lines)
            edge_w = int(n_cols * 0.22)
            keep_mask = np.ones(n_cols, dtype=bool)
            max_gap = max(2, int(sub.shape[0] * 0.003))
            for x in range(n_cols):
                if x >= edge_w and x < (n_cols - edge_w):
                    continue
                if col_cov[x] >= 0.45:
                    if self._max_vertical_run_ratio(sub[:, x], max_gap=max_gap) >= 0.40:
                        keep_mask[x] = False
            if int(np.sum(keep_mask)) >= int(n_cols * 0.50):
                return np.mean(body_slice[:, keep_mask], axis=1)

        return np.mean(body_slice, axis=1)

    def _find_horizontal_split_y(
        self,
        row_ink_ratio: np.ndarray,
        forbidden: np.ndarray,
        content_top: int,
        content_bottom: int,
    ) -> tuple[Optional[int], SplitStatus]:
        """Finds the safest horizontal split centered near 50% of the text block height."""
        content_h = content_bottom - content_top
        if content_h < self.MIN_CONTENT_HEIGHT_PX:
            return None, "unsplittable"

        text_center_y = (content_top + content_bottom) / 2.0
        kernel = np.ones(3, dtype=np.float32) / 3.0
        smoothed_ink = np.convolve(row_ink_ratio, kernel, mode="same")

        windows = [
            (self.config.search_min, self.config.search_max),
            (max(0.32, self.config.search_min - 0.08), min(0.68, self.config.search_max + 0.08)),
        ]

        for w_min, w_max in windows:
            start_y = content_top + int(content_h * w_min)
            end_y = content_top + int(content_h * w_max)
            if end_y <= start_y:
                continue

            strict_clean = (~forbidden) & (row_ink_ratio < self.STRICT_INK_H)
            bands = self._extract_bands(strict_clean, start_y, end_y, min_px=self.MIN_SPLIT_BAND_PX)
            if bands:
                best_y = self._pick_best_band_center(bands, center=text_center_y, total_span=content_h)
                return best_y, "auto_split"

            window_ink = row_ink_ratio[start_y:end_y]
            if window_ink.size == 0:
                continue

            typical_text_ink = float(np.percentile(window_ink, 80))
            valley_limit = min(self.VALLEY_MAX_INK_H, max(0.012, typical_text_ink * 0.22))
            valley_clean = (~forbidden) & (smoothed_ink < valley_limit)
            valley_bands = self._extract_bands(valley_clean, start_y, end_y, min_px=self.MIN_SPLIT_BAND_PX)
            if valley_bands:
                best_y = self._pick_best_band_center(valley_bands, center=text_center_y, total_span=content_h)
                return best_y, "valley_split"

        return None, "unsplittable"

    @staticmethod
    def _extract_bands(
        mask: np.ndarray,
        start: int,
        end: int,
        min_px: int,
    ) -> list[tuple[int, int]]:
        """Extracts contiguous True bands of length >= min_px within [start, end)."""
        bands: list[tuple[int, int]] = []
        in_band = False
        band_start = 0

        for idx in range(start, end):
            if mask[idx] and not in_band:
                in_band = True
                band_start = idx
            elif not mask[idx] and in_band:
                in_band = False
                if (idx - band_start) >= min_px:
                    bands.append((band_start, idx - 1))

        if in_band and (end - band_start) >= min_px:
            bands.append((band_start, end - 1))

        return bands

    @staticmethod
    def _pick_best_band_center(
        bands: list[tuple[int, int]],
        center: float,
        total_span: int,
    ) -> int:
        """Scores whitespace bands by thickness and proximity to the text midpoint."""
        best_mid = (bands[0][0] + bands[0][1]) // 2
        best_score = -1e9

        for b_start, b_end in bands:
            b_mid = (b_start + b_end) // 2
            b_size = b_end - b_start + 1
            dist_ratio = abs(b_mid - center) / max(total_span, 1)
            score = min(b_size, 35) - (dist_ratio * 160)

            if score > best_score:
                best_score = score
                best_mid = b_mid

        return best_mid

    @staticmethod
    def _estimate_paper_rgb(img: Image.Image) -> tuple[int, int, int]:
        """Estimates the dominant paper background RGB for seamless oblique mask fills."""
        arr = np.array(img.convert("RGB"), dtype=np.uint8)
        if arr.size == 0:
            return (255, 255, 255)
        return (
            int(np.percentile(arr[:, :, 0], 92)),
            int(np.percentile(arr[:, :, 1], 92)),
            int(np.percentile(arr[:, :, 2], 92)),
        )

    def _apply_polyline_split(
        self,
        trimmed_single: Image.Image,
        manual_points: Sequence[tuple[float, float]],
    ) -> tuple[Image.Image, Image.Image, float, tuple[int, int, int]]:
        """Splits a cropped page along a straight, tilted, or multi-point polyline."""
        width, height = trimmed_single.size
        bg_rgb = self._estimate_paper_rgb(trimmed_single)

        sorted_pts = sorted(
            (
                (max(0.0, min(1.0, float(x))), max(0.04, min(0.96, float(y))))
                for x, y in manual_points
            ),
            key=lambda p: p[0],
        )
        xs = np.arange(width, dtype=np.float32)
        px = np.array([p[0] * max(1, width - 1) for p in sorted_pts], dtype=np.float32)
        py = np.array([p[1] * height for p in sorted_pts], dtype=np.float32)
        y_curve = np.interp(xs, px, py)

        mean_ratio = float(np.mean(y_curve)) / max(1, height)

        # Fast exact crop when the polyline is effectively horizontal
        if float(np.max(y_curve) - np.min(y_curve)) < 1.5:
            cut_y = max(1, min(height - 1, int(round(float(np.mean(y_curve))))))
            top_half = trimmed_single.crop((0, 0, width, cut_y))
            bottom_half = trimmed_single.crop((0, cut_y, width, height))
            return top_half, bottom_half, mean_ratio, bg_rgb

        arr = np.array(trimmed_single.convert("RGB"), dtype=np.uint8)
        y_max = max(2, min(height, int(np.ceil(float(np.max(y_curve))))))
        y_min = max(0, min(height - 2, int(np.floor(float(np.min(y_curve))))))

        top_arr = arr[:y_max, :, :].copy()
        top_rows = np.arange(y_max, dtype=np.float32)[:, None]
        top_arr[top_rows >= y_curve[None, :]] = bg_rgb

        bot_arr = arr[y_min:, :, :].copy()
        bot_rows = (np.arange(height - y_min, dtype=np.float32) + y_min)[:, None]
        bot_arr[bot_rows < y_curve[None, :]] = bg_rgb

        return Image.fromarray(top_arr), Image.fromarray(bot_arr), mean_ratio, bg_rgb

    def _compose_side_by_side(
        self,
        top_half: Image.Image,
        bottom_half: Image.Image,
        rtl: bool,
        canvas_bg: tuple[int, int, int] = (255, 255, 255),
    ) -> Image.Image:
        """Places top and bottom halves side-by-side based on reading direction."""
        width = max(top_half.width, bottom_half.width)
        gap = self.config.gap
        canvas_w = (width * 2) + gap
        canvas_h = max(top_half.height, bottom_half.height)
        canvas = Image.new("RGB", (canvas_w, canvas_h), canvas_bg)

        if rtl:
            canvas.paste(top_half, (width + gap, 0))
            canvas.paste(bottom_half, (0, 0))
        else:
            canvas.paste(top_half, (0, 0))
            canvas.paste(bottom_half, (width + gap, 0))

        draw = ImageDraw.Draw(canvas)
        divider_x = width + (gap // 2)
        divider_rgb = tuple(max(0, c - 40) for c in canvas_bg)
        draw.line([(divider_x, 0), (divider_x, canvas_h)], fill=divider_rgb, width=2)
        return canvas

    def _split_extracted_page(
        self,
        page: fitz.Page,
        raw_size: tuple[int, int],
        single_img: Image.Image,
        x_bounds_px: tuple[int, int],
        pdf_page_number: int,
        side: SpreadSide,
        meta: PageMeta,
        force_full_page: bool = False,
        manual_ratio: Optional[float] = None,
        manual_points: Optional[Sequence[tuple[float, float]]] = None,
    ) -> SplitResult:
        """Removes edge artifacts, finds exact text bounds, and splits horizontally or along a polyline."""
        width, height = single_img.size
        ink_mask = self._compute_ink_mask(single_img)

        native_boxes = self._get_native_content_boxes(
            page=page,
            raw_size=raw_size,
            rotated_height=height,
            x_bounds_px=x_bounds_px,
            rotation_cw=meta.rotation_cw,
        )
        if not native_boxes and _ketab_engine is not None and self.config.auto_detect:
            try:
                native_boxes = _ketab_engine.detect_line_boxes(single_img)
            except Exception:
                native_boxes = []



        # Pass 1: Detect & mask full-height decorative side margins, then find clean left/right text bounds
        prelim_y0 = int(height * self.VERTICAL_MARGIN_RATIO)
        prelim_y1 = max(prelim_y0 + 1, height - prelim_y0)
        deco_left, deco_right = self._find_decorative_side_bounds(ink_mask, prelim_y0, prelim_y1)

        work_ink = ink_mask
        active_native = native_boxes
        if deco_left > 0 or deco_right < width:
            work_ink = ink_mask.copy()
            if deco_left > 0:
                work_ink[:, :deco_left] = False
            if deco_right < width:
                work_ink[:, deco_right:] = False
            active_native = [
                (max(deco_left, b[0]), b[1], min(deco_right - 1, b[2]), b[3])
                for b in native_boxes
                if b[2] > deco_left + 4 and b[0] < deco_right - 4
            ]

        prelim_left, prelim_right = self._find_content_horizontal_bounds(
            ink_mask=work_ink,
            y_start=prelim_y0,
            y_end=prelim_y1,
            native_boxes=active_native,
        )

        # Pass 2: Detect first-to-last text line strictly inside clean horizontal text bounds
        prelim_row_ink = np.mean(work_ink[:, prelim_left:prelim_right], axis=1)
        content_top, content_bottom = self._find_content_vertical_bounds(prelim_row_ink, active_native)

        # Pass 3: Refine decorative cut & horizontal bounds strictly inside [content_top..content_bottom]
        ref_dl, ref_dr = self._find_decorative_side_bounds(ink_mask, content_top, content_bottom)
        if ref_dl > deco_left or ref_dr < deco_right:
            deco_left = max(deco_left, ref_dl)
            deco_right = min(deco_right, ref_dr)
            work_ink = ink_mask.copy()
            if deco_left > 0:
                work_ink[:, :deco_left] = False
            if deco_right < width:
                work_ink[:, deco_right:] = False
            active_native = [
                (max(deco_left, b[0]), b[1], min(deco_right - 1, b[2]), b[3])
                for b in native_boxes
                if b[2] > deco_left + 4 and b[0] < deco_right - 4
            ]

        content_left, content_right = self._find_content_horizontal_bounds(
            ink_mask=work_ink,
            y_start=content_top,
            y_end=content_bottom,
            native_boxes=active_native,
        )

        if self.config.crop_to_content:
            pad_y = self.config.content_padding_px
            crop_top = max(0, content_top - pad_y)
            crop_bottom = min(height, content_bottom + pad_y)
        else:
            crop_top, crop_bottom = 0, height

        if self.config.crop_horizontal:
            pad_x = self.config.horizontal_padding_px
            crop_left = max(deco_left, content_left - pad_x)
            crop_right = min(deco_right, content_right + pad_x)
        else:
            crop_left, crop_right = 0, width

        trimmed_single = single_img.crop((crop_left, crop_top, crop_right, crop_bottom))
        trimmed_h = max(1, crop_bottom - crop_top)

        if force_full_page:
            return SplitResult(
                side_by_side=trimmed_single,
                single_page=trimmed_single,
                pieces=(trimmed_single,),
                content_bounds_x=(crop_left, crop_right),
                content_bounds_y=(crop_top, crop_bottom),
                split_y=None,
                status="full_page",
                pdf_page_number=pdf_page_number,
                spread_side=side,
                split_ratio=None,
            )

        # Custom multi-point / tilted polyline split from visual editor
        if manual_points and len(manual_points) >= 2:
            top_half, bottom_half, mean_ratio, bg_rgb = self._apply_polyline_split(
                trimmed_single, manual_points
            )
            composed = self._compose_side_by_side(top_half, bottom_half, rtl=meta.rtl, canvas_bg=bg_rgb)
            split_y_abs = crop_top + int(round(mean_ratio * trimmed_h))
            return SplitResult(
                side_by_side=composed,
                single_page=trimmed_single,
                pieces=(top_half, bottom_half),
                content_bounds_x=(crop_left, crop_right),
                content_bounds_y=(crop_top, crop_bottom),
                split_y=split_y_abs,
                status="manual_split",
                pdf_page_number=pdf_page_number,
                spread_side=side,
                split_ratio=mean_ratio,
            )

        # Standard horizontal split (manual scalar ratio or automatic detection)
        forbidden = np.zeros(height, dtype=bool)
        max_line_h = max(48, int(height * 0.16))
        for px0, py0, px1, py1 in active_native:
            if px1 <= content_left + 4 or px0 >= content_right - 4:
                continue
            if (py1 - py0) > max_line_h:
                continue
            forbidden[py0 : py1 + 1] = True

        refined_row_ink = self._compute_clean_split_row_ink(
            ink_mask=work_ink,
            content_left=content_left,
            content_right=content_right,
            content_top=content_top,
            content_bottom=content_bottom,
        )

        if manual_ratio is not None:
            clamped = max(0.05, min(0.95, manual_ratio))
            split_y: Optional[int] = crop_top + int(trimmed_h * clamped)
            status: SplitStatus = "manual_split"
        else:
            split_y, status = self._find_horizontal_split_y(
                row_ink_ratio=refined_row_ink,
                forbidden=forbidden,
                content_top=content_top,
                content_bottom=content_bottom,
            )

        if split_y is None or not (crop_top < split_y < crop_bottom):
            return SplitResult(
                side_by_side=trimmed_single,
                single_page=trimmed_single,
                pieces=(trimmed_single,),
                content_bounds_x=(crop_left, crop_right),
                content_bounds_y=(crop_top, crop_bottom),
                split_y=None,
                status="unsplittable" if split_y is not None else status,
                pdf_page_number=pdf_page_number,
                spread_side=side,
                split_ratio=None,
            )

        top_half = single_img.crop((crop_left, crop_top, crop_right, split_y))
        bottom_half = single_img.crop((crop_left, split_y, crop_right, crop_bottom))
        bg_rgb = self._estimate_paper_rgb(trimmed_single)
        composed = self._compose_side_by_side(top_half, bottom_half, rtl=meta.rtl, canvas_bg=bg_rgb)
        split_ratio = (split_y - crop_top) / float(trimmed_h)

        return SplitResult(
            side_by_side=composed,
            single_page=trimmed_single,
            pieces=(top_half, bottom_half),
            content_bounds_x=(crop_left, crop_right),
            content_bounds_y=(crop_top, crop_bottom),
            split_y=split_y,
            status=status,
            pdf_page_number=pdf_page_number,
            spread_side=side,
            split_ratio=split_ratio,
        )

    def process_physical_page(
        self,
        pdf_index: int,
        force_full_page: bool = False,
        raw_pdf_page: bool = False,
        manual_ratio: Optional[float] = None,
        manual_points: Optional[Sequence[tuple[float, float]]] = None,
        manual_points_by_sub: Optional[dict[int, Sequence[tuple[float, float]]]] = None,
    ) -> PhysicalPageResult:
        """Auto-rotates, auto-detects RTL/2-up, auto-crops margins, and splits into 2 or 4 pieces."""
        if not (0 <= pdf_index < self.physical_page_count):
            raise IndexError(f"PDF page must be between 1 and {self.physical_page_count}.")

        meta = self._resolve_page_meta(pdf_index)
        page = self._doc[pdf_index]
        physical_img, raw_size = self._render_physical_page(page, meta.rotation_cw)

        if raw_pdf_page:
            raw_res = SplitResult(
                side_by_side=physical_img,
                single_page=physical_img,
                pieces=(physical_img,),
                content_bounds_x=(0, physical_img.width),
                content_bounds_y=(0, physical_img.height),
                split_y=None,
                status="raw_pdf",
                pdf_page_number=pdf_index + 1,
                spread_side="full",
                split_ratio=None,
            )
            return PhysicalPageResult(
                pdf_page_number=pdf_index + 1,
                meta=meta,
                is_spread=False,
                book_pages=(raw_res,),
                pieces=(HalfPiece(1, 1, "full", physical_img),),
            )

        aspect_ratio = physical_img.width / max(physical_img.height, 1.0)
        is_spread = self.config.auto_unspread and (aspect_ratio >= self.config.spread_aspect_threshold)

        if not is_spread:
            sides: list[SpreadSide] = ["full"]
            gutter_x: Optional[int] = None
        else:
            gutter_x = self._find_vertical_gutter_x(physical_img)
            sides = ["right", "left"] if meta.rtl else ["left", "right"]

        book_pages: list[SplitResult] = []
        all_pieces: list[HalfPiece] = []
        piece_order = 1

        for book_idx, side in enumerate(sides, start=1):
            single_img, x_bounds_px = self._extract_single_page(physical_img, side, gutter_x)
            sub_points = (
                manual_points_by_sub.get(book_idx)
                if manual_points_by_sub is not None
                else manual_points
            )
            result = self._split_extracted_page(
                page=page,
                raw_size=raw_size,
                single_img=single_img,
                x_bounds_px=x_bounds_px,
                pdf_page_number=pdf_index + 1,
                side=side,
                meta=meta,
                force_full_page=force_full_page,
                manual_ratio=manual_ratio,
                manual_points=sub_points,
            )
            book_pages.append(result)

            if len(result.pieces) == 2:
                all_pieces.append(HalfPiece(piece_order, book_idx, "top", result.pieces[0]))
                piece_order += 1
                all_pieces.append(HalfPiece(piece_order, book_idx, "bottom", result.pieces[1]))
                piece_order += 1
            else:
                all_pieces.append(HalfPiece(piece_order, book_idx, "full", result.pieces[0]))
                piece_order += 1

        return PhysicalPageResult(
            pdf_page_number=pdf_index + 1,
            meta=meta,
            is_spread=is_spread,
            book_pages=tuple(book_pages),
            pieces=tuple(all_pieces),
        )