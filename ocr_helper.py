from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Literal, Optional

import fitz  # PyMuPDF
from PIL import Image

try:
    import ketab_engine
except ImportError:
    ketab_engine = None  # type: ignore[assignment]

RotationAngle = Literal[0, 90, 180, 270]
AnalysisSource = Literal["pdf_text", "ketab_ocr", "tesseract_osd", "hybrid", "fallback"]

RTL_SCRIPTS = frozenset({"Arabic", "Hebrew", "Syriac", "Thaana"})


@dataclass(frozen=True)
class OCRConfig:
    tesseract_cmd: Optional[str] = None  # Kept for backward compatibility
    default_rtl: bool = True
    render_zoom: float = 1.5
    max_image_dim: int = 1800
    min_orientation_conf: float = 1.5
    min_script_conf: float = 1.0
    min_native_letters: int = 20


@dataclass(frozen=True)
class OCRAnalysisResult:
    rotation_cw: RotationAngle
    rtl: bool
    script: str
    orientation_confidence: float
    script_confidence: float
    source: AnalysisSource
    message: str


class OCRHelper:
    """Detects page orientation (0/90/180/270) and RTL/LTR script using Ketab OCR with safe fallback."""

    def __init__(self, config: Optional[OCRConfig] = None):
        self.config = config or OCRConfig()
        self._cache: dict[tuple[str, int], OCRAnalysisResult] = {}
        self._engine_available = self._check_ketab_available()

    @staticmethod
    def _check_ketab_available() -> bool:
        if ketab_engine is None:
            return False
        try:
            import ketab_ocr  # noqa: F401
            return True
        except ImportError:
            return False

    @property
    def is_ocr_available(self) -> bool:
        return self._engine_available

    @property
    def is_tesseract_available(self) -> bool:
        """Backward-compatible alias indicating the active OCR engine (Ketab OCR) is ready."""
        return self._engine_available

    @property
    def tesseract_path(self) -> Optional[str]:
        """Backward-compatible property returning the local Ketab OCR model cache path if present."""
        if ketab_engine is None:
            return None
        return ketab_engine._find_local_model_cache()

    def clear_cache(self) -> None:
        self._cache.clear()

    @staticmethod
    def _is_rtl_char(ch: str) -> bool:
        """Checks whether a Unicode character belongs to Persian, Arabic, or Hebrew ranges."""
        code = ord(ch)
        return (
            0x0590 <= code <= 0x05FF  # Hebrew
            or 0x0600 <= code <= 0x06FF  # Arabic / Persian
            or 0x0750 <= code <= 0x077F  # Arabic Supplement
            or 0x08A0 <= code <= 0x08FF  # Arabic Extended-A
            or 0xFB50 <= code <= 0xFDFF  # Presentation Forms-A
            or 0xFE70 <= code <= 0xFEFF  # Presentation Forms-B
        )

    @staticmethod
    def _is_latin_char(ch: str) -> bool:
        code = ord(ch)
        return (0x0041 <= code <= 0x005A) or (0x0061 <= code <= 0x007A)

    def _detect_script_from_text(self, text: str, min_letters: int = 1) -> Optional[tuple[bool, str]]:
        rtl_count = 0
        latin_count = 0

        for ch in text:
            if self._is_rtl_char(ch):
                rtl_count += 1
            elif self._is_latin_char(ch):
                latin_count += 1

        total = rtl_count + latin_count
        if total < min_letters:
            return None

        if rtl_count >= latin_count:
            return True, "Arabic"
        return False, "Latin"

    def _detect_native_pdf_script(self, page: fitz.Page) -> Optional[tuple[bool, str]]:
        """Detects RTL/LTR directly from the PDF text layer without invoking OCR."""
        try:
            text = page.get_text("text") or ""
        except Exception:
            return None
        return self._detect_script_from_text(text, min_letters=self.config.min_native_letters)

    def _prepare_image_for_ocr(self, img: Image.Image) -> Image.Image:
        """Converts image to RGB and downscales oversized pages for fast Ketab OCR analysis."""
        rgb = img.convert("RGB")
        max_dim = self.config.max_image_dim
        if max(rgb.size) > max_dim:
            rgb.thumbnail((max_dim, max_dim), Image.Resampling.LANCZOS)
        return rgb

    @staticmethod
    def _normalize_angle(raw_angle: int) -> RotationAngle:
        normalized = raw_angle % 360
        if normalized in (0, 90, 180, 270):
            return normalized  # type: ignore[return-value]
        return 0

    def _fallback_result(
        self,
        reason: str,
        rtl: Optional[bool] = None,
        script: str = "Unknown",
        source: AnalysisSource = "fallback",
    ) -> OCRAnalysisResult:
        return OCRAnalysisResult(
            rotation_cw=0,
            rtl=self.config.default_rtl if rtl is None else rtl,
            script=script,
            orientation_confidence=0.0,
            script_confidence=0.0,
            source=source,
            message=reason,
        )

    def analyze_image(self, img: Image.Image) -> OCRAnalysisResult:
        """Runs Ketab OCR orientation & script detection on a PIL image."""
        if not self._engine_available or ketab_engine is None:
            return self._fallback_result("Ketab OCR not installed or ketab_engine missing.")

        prepared = self._prepare_image_for_ocr(img)

        try:
            raw_angle, sample_text = ketab_engine.detect_rotation_with_text(prepared)
            rotation_cw = self._normalize_angle(raw_angle)
        except Exception as exc:
            return self._fallback_result(f"Ketab OCR skipped: {str(exc).splitlines()[0]}")

        detected = self._detect_script_from_text(sample_text, min_letters=5)
        if detected is not None:
            is_rtl, detected_script = detected
            script_conf = 90.0
        else:
            is_rtl = self.config.default_rtl
            detected_script = "Arabic" if is_rtl else "Latin"
            script_conf = 0.0

        return OCRAnalysisResult(
            rotation_cw=rotation_cw,
            rtl=is_rtl,
            script=detected_script,
            orientation_confidence=10.0 if sample_text else 0.0,
            script_confidence=script_conf,
            source="ketab_ocr",
            message="OK",
        )

    def analyze_fitz_page(
        self,
        page: fitz.Page,
        cache_key: Optional[tuple[str, int]] = None,
        run_osd_on_text_pdf: bool = True,
    ) -> OCRAnalysisResult:
        """Analyzes a PyMuPDF page using native text first, then Ketab OCR."""
        if cache_key is not None and cache_key in self._cache:
            return self._cache[cache_key]

        native_script = self._detect_native_pdf_script(page)

        if native_script is not None and (not run_osd_on_text_pdf or not self._engine_available):
            is_rtl, script_name = native_script
            result = self._fallback_result(
                reason="Detected script from native PDF text layer.",
                rtl=is_rtl,
                script=script_name,
                source="pdf_text",
            )
            if cache_key is not None:
                self._cache[cache_key] = result
            return result

        if not self._engine_available:
            result = self._fallback_result("Ketab OCR unavailable; using safe defaults.")
            if cache_key is not None:
                self._cache[cache_key] = result
            return result

        matrix = fitz.Matrix(self.config.render_zoom, self.config.render_zoom)
        pix = page.get_pixmap(matrix=matrix, alpha=False)
        img = Image.frombytes("RGB", [pix.width, pix.height], pix.samples)
        ocr_result = self.analyze_image(img)

        if native_script is not None:
            is_rtl, script_name = native_script
            result = OCRAnalysisResult(
                rotation_cw=ocr_result.rotation_cw,
                rtl=is_rtl,
                script=script_name,
                orientation_confidence=ocr_result.orientation_confidence,
                script_confidence=100.0,
                source="hybrid" if ocr_result.source == "ketab_ocr" else "pdf_text",
                message=ocr_result.message,
            )
        else:
            result = ocr_result

        if cache_key is not None:
            self._cache[cache_key] = result
        return result

    def analyze_pdf_page(self, pdf_path: str, pdf_index: int) -> OCRAnalysisResult:
        """Convenience method to analyze a single physical page by file path."""
        cache_key = (os.path.abspath(pdf_path), pdf_index)
        if cache_key in self._cache:
            return self._cache[cache_key]

        with fitz.open(pdf_path) as doc:
            if not (0 <= pdf_index < len(doc)):
                raise IndexError(f"PDF page must be between 1 and {len(doc)}.")
            return self.analyze_fitz_page(doc[pdf_index], cache_key=cache_key)


def _rotate_image_cw(img: Image.Image, angle: RotationAngle) -> Image.Image:
    """Rotates a PIL image clockwise for visual verification in CLI test."""
    if angle == 90:
        return img.transpose(Image.Transpose.ROTATE_270)
    if angle == 180:
        return img.transpose(Image.Transpose.ROTATE_180)
    if angle == 270:
        return img.transpose(Image.Transpose.ROTATE_90)
    return img


def _clean_cli_path(raw_path: str) -> str:
    """Removes quotes and PowerShell drag-and-drop prefixes from a file path."""
    cleaned = raw_path.strip()
    if cleaned.startswith("& "):
        cleaned = cleaned[2:].strip()
    return cleaned.strip("'\"")


def _prompt_int(prompt: str, min_val: int, max_val: int, default: int) -> int:
    while True:
        raw = input(f"{prompt} ({min_val}-{max_val}) [default {default}]: ").strip()
        if not raw:
            return default
        if raw.isdigit():
            val = int(raw)
            if min_val <= val <= max_val:
                return val
        print(f"Invalid input. Enter a number between {min_val} and {max_val}.")


def _run_cli_test() -> None:
    helper = OCRHelper()
    print("--- Ketab OCR Engine Status ---")
    print(f"Ketab OCR available : {helper.is_ocr_available}")
    print(f"Local model cache   : {helper.tesseract_path}")
    print()

    pdf_path = _clean_cli_path(input("PDF path (drag & drop here): "))
    with fitz.open(pdf_path) as doc:
        total_pages = len(doc)
        print(f"Physical PDF pages  : {total_pages}")
        page_num = _prompt_int("Enter physical PDF page to analyze", 1, total_pages, default=1)
        page = doc[page_num - 1]
        result = helper.analyze_fitz_page(page)

        pix = page.get_pixmap(matrix=fitz.Matrix(1.5, 1.5), alpha=False)
        raw_img = Image.frombytes("RGB", [pix.width, pix.height], pix.samples)
        corrected_img = _rotate_image_cw(raw_img, result.rotation_cw)

    os.makedirs("test_output", exist_ok=True)
    out_path = os.path.join("test_output", f"ocr_corrected_page_{page_num}.png")
    corrected_img.save(out_path)

    print("\n--- Ketab OCR Module Test Result ---")
    print(f"Analysis source        : {result.source}")
    print(f"Status message         : {result.message}")
    print(f"Suggested rotation CW  : {result.rotation_cw} deg")
    print(f"Detected script        : {result.script}")
    print(f"Reading direction      : {'RTL (Persian/Arabic)' if result.rtl else 'LTR (English)'}")
    print(f"Preview saved          : {out_path}")

    if os.name == "nt":
        os.startfile(out_path)


if __name__ == "__main__":
    _run_cli_test()