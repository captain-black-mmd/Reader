from __future__ import annotations

import os
from dataclasses import dataclass, replace
from typing import Literal, Optional

import numpy as np
from PIL import Image, ImageEnhance

ThemePreset = Literal[
    "original",
    "sepia",
    "green_day",
    "dark",
    "warm_night",
    "green_night",
    "eink",
]
ALL_PRESETS: tuple[ThemePreset, ...] = (
    "original",
    "sepia",
    "green_day",
    "dark",
    "warm_night",
    "green_night",
    "eink",
)


@dataclass(frozen=True)
class DisplayConfig:
    preset: ThemePreset = "original"
    brightness: float = 1.0  # 0.30 to 1.60
    contrast: float = 1.0    # 0.50 to 2.00
    warmth: float = 0.0      # 0.00 to 1.00 (blue-light filter)
    sharpness: float = 1.0   # 0.50 to 2.00


class DisplayFilter:
    """Applies calibrated reading themes, halation-free dark palettes, and optical controls."""

    BRIGHTNESS_BOUNDS = (0.30, 1.60)
    CONTRAST_BOUNDS = (0.50, 2.00)
    WARMTH_BOUNDS = (0.00, 1.00)
    SHARPNESS_BOUNDS = (0.50, 2.00)

    # Calibrated paper & ink RGB targets matching the UI window palettes
    SEPIA_PAPER_RGB = np.array([244.0, 239.0, 230.0], dtype=np.float32)       # #F4EFE6
    SEPIA_INK_RGB = np.array([43.0, 36.0, 30.0], dtype=np.float32)            # #2B241E

    GREEN_DAY_PAPER_RGB = np.array([230.0, 239.0, 230.0], dtype=np.float32)   # #E6EFE6
    GREEN_DAY_INK_RGB = np.array([30.0, 43.0, 34.0], dtype=np.float32)        # #1E2B22

    SLATE_DARK_BG_RGB = np.array([26.0, 29.0, 36.0], dtype=np.float32)        # #1A1D24
    SLATE_DARK_FG_RGB = np.array([216.0, 222.0, 233.0], dtype=np.float32)     # #D8DEE9

    ESPRESSO_BG_RGB = np.array([28.0, 25.0, 23.0], dtype=np.float32)          # #1C1917
    ESPRESSO_FG_RGB = np.array([221.0, 211.0, 198.0], dtype=np.float32)       # #DDD3C6

    GREEN_NIGHT_BG_RGB = np.array([22.0, 30.0, 25.0], dtype=np.float32)       # #161E19
    GREEN_NIGHT_FG_RGB = np.array([206.0, 219.0, 210.0], dtype=np.float32)    # #CEDBD2

    # Canvas background colors seamlessly aligned with each UI theme's `bg`
    BASE_CANVAS_RGB: dict[ThemePreset, tuple[int, int, int]] = {
        "original": (245, 244, 240),      # #F5F4F0 Warm Alabaster
        "sepia": (234, 227, 214),         # #EAE3D6 Kindle Parchment
        "green_day": (218, 229, 218),     # #DAE5DA Eye-Care Green Day
        "dark": (20, 23, 29),             # #14171D Nord / Slate Dark
        "warm_night": (23, 20, 18),       # #171412 Espresso Dark
        "green_night": (18, 24, 20),      # #121814 Eye-Care Green Night
        "eink": (245, 244, 240),          # #F5F4F0 Warm Alabaster
    }

    def __init__(self, config: Optional[DisplayConfig] = None):
        self.config = self._sanitize_config(config or DisplayConfig())

    @staticmethod
    def _clamp(value: float, bounds: tuple[float, float]) -> float:
        return max(bounds[0], min(bounds[1], float(value)))

    def _sanitize_config(self, cfg: DisplayConfig) -> DisplayConfig:
        """Clamps numeric filter settings into safe visual bounds."""
        return DisplayConfig(
            preset=cfg.preset if cfg.preset in ALL_PRESETS else "original",
            brightness=self._clamp(cfg.brightness, self.BRIGHTNESS_BOUNDS),
            contrast=self._clamp(cfg.contrast, self.CONTRAST_BOUNDS),
            warmth=self._clamp(cfg.warmth, self.WARMTH_BOUNDS),
            sharpness=self._clamp(cfg.sharpness, self.SHARPNESS_BOUNDS),
        )

    def update_config(
        self,
        preset: Optional[ThemePreset] = None,
        brightness: Optional[float] = None,
        contrast: Optional[float] = None,
        warmth: Optional[float] = None,
        sharpness: Optional[float] = None,
    ) -> DisplayConfig:
        """Updates one or more display parameters safely and returns the active config."""
        updated = replace(
            self.config,
            preset=self.config.preset if preset is None else preset,
            brightness=self.config.brightness if brightness is None else brightness,
            contrast=self.config.contrast if contrast is None else contrast,
            warmth=self.config.warmth if warmth is None else warmth,
            sharpness=self.config.sharpness if sharpness is None else sharpness,
        )
        self.config = self._sanitize_config(updated)
        return self.config

    def reset(self) -> DisplayConfig:
        """Resets all visual adjustments back to neutral defaults."""
        self.config = DisplayConfig()
        return self.config

    def get_canvas_rgb(self) -> tuple[int, int, int]:
        """Returns a matching UI canvas color softly adjusted by active brightness and warmth."""
        r, g, b = self.BASE_CANVAS_RGB[self.config.preset]
        warmth = self.config.warmth
        bright = self.config.brightness

        # Keep surrounding canvas calm when users boost brightness slightly
        effective_bright = min(bright, 1.08)
        r_adj = int(np.clip(r * effective_bright, 12, 250))
        g_adj = int(np.clip(g * (1.0 - 0.08 * warmth) * effective_bright, 12, 250))
        b_adj = int(np.clip(b * (1.0 - 0.24 * warmth) * effective_bright, 12, 250))
        return (r_adj, g_adj, b_adj)

    @staticmethod
    def _apply_tone_map(
        img: Image.Image,
        paper_rgb: np.ndarray,
        ink_rgb: np.ndarray,
        invert: bool = False,
        chroma_strength: float = 0.80,
    ) -> Image.Image:
        """Maps paper/ink luminance to exact target RGBs while preserving diagram/chart hues."""
        arr = np.array(img, dtype=np.float32)
        luma = (0.299 * arr[:, :, 0]) + (0.587 * arr[:, :, 1]) + (0.114 * arr[:, :, 2])

        if invert:
            # White paper (luma=255) -> paper_rgb (dark), black ink (luma=0) -> ink_rgb (soft light)
            t = (255.0 - luma) / 255.0
            mapped = paper_rgb + t[:, :, None] * (ink_rgb - paper_rgb)
        else:
            # Black ink (luma=0) -> ink_rgb (dark), white paper (luma=255) -> paper_rgb (tinted paper)
            t = luma / 255.0
            mapped = ink_rgb + t[:, :, None] * (paper_rgb - ink_rgb)

        if chroma_strength > 0.0:
            chroma = arr - luma[:, :, None]
            mapped = mapped + (chroma * chroma_strength)

        return Image.fromarray(np.clip(mapped, 0, 255).astype(np.uint8))

    @staticmethod
    def _apply_eink(img: Image.Image) -> Image.Image:
        """Converts page to high-clarity paper-white grayscale while whitening dull scan backgrounds."""
        gray = np.array(img.convert("L"), dtype=np.float32)
        low = float(np.percentile(gray, 2))
        high = float(np.percentile(gray, 92))

        if (high - low) > 15.0:
            stretched = (gray - low) * (244.0 / (high - low))
        else:
            stretched = gray

        # Soft alabaster paper ceiling (246) and deep charcoal ink floor (22) to reduce glare
        out = np.clip(stretched, 22.0, 246.0).astype(np.uint8)
        return Image.fromarray(out).convert("RGB")

    @staticmethod
    def _apply_warmth(img: Image.Image, warmth: float) -> Image.Image:
        """Reduces blue light proportionally to warmth (0.0 to 1.0)."""
        arr = np.array(img, dtype=np.float32)
        arr[:, :, 1] *= 1.0 - (0.09 * warmth)
        arr[:, :, 2] *= 1.0 - (0.28 * warmth)
        return Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8))

    def apply(self, img: Image.Image) -> Image.Image:
        """Applies the active reading preset and fine-tuned optical adjustments to a PIL image."""
        result = img.convert("RGB")
        cfg = self.config

        # 1. Apply calibrated reading theme preset
        if cfg.preset == "sepia":
            result = self._apply_tone_map(
                result, self.SEPIA_PAPER_RGB, self.SEPIA_INK_RGB, invert=False, chroma_strength=0.82
            )
        elif cfg.preset == "green_day":
            result = self._apply_tone_map(
                result, self.GREEN_DAY_PAPER_RGB, self.GREEN_DAY_INK_RGB, invert=False, chroma_strength=0.80
            )
        elif cfg.preset == "dark":
            result = self._apply_tone_map(
                result, self.SLATE_DARK_BG_RGB, self.SLATE_DARK_FG_RGB, invert=True, chroma_strength=0.72
            )
        elif cfg.preset == "warm_night":
            result = self._apply_tone_map(
                result, self.ESPRESSO_BG_RGB, self.ESPRESSO_FG_RGB, invert=True, chroma_strength=0.70
            )
        elif cfg.preset == "green_night":
            result = self._apply_tone_map(
                result, self.GREEN_NIGHT_BG_RGB, self.GREEN_NIGHT_FG_RGB, invert=True, chroma_strength=0.70
            )
        elif cfg.preset == "eink":
            result = self._apply_eink(result)

        # 2. Apply optional blue-light warmth filter
        if cfg.warmth > 0.001:
            result = self._apply_warmth(result, cfg.warmth)

        # 3. Apply contrast, brightness, and sharpness adjustments
        if abs(cfg.contrast - 1.0) > 0.001:
            result = ImageEnhance.Contrast(result).enhance(cfg.contrast)
        if abs(cfg.brightness - 1.0) > 0.001:
            result = ImageEnhance.Brightness(result).enhance(cfg.brightness)
        if abs(cfg.sharpness - 1.0) > 0.001:
            result = ImageEnhance.Sharpness(result).enhance(cfg.sharpness)

        return result


def _clean_cli_path(raw_path: str) -> str:
    cleaned = raw_path.strip()
    if cleaned.startswith("& "):
        cleaned = cleaned[2:].strip()
    return cleaned.strip("'\"")


def _run_cli_test() -> None:
    img_path = _clean_cli_path(input("Image path to test: "))
    src_img = Image.open(img_path)
    out_dir = os.path.join("test_output", "display_filter")
    os.makedirs(out_dir, exist_ok=True)

    print("\n--- Module 2 Calibrated Theme Previews ---")
    for preset in ALL_PRESETS:
        flt = DisplayFilter(DisplayConfig(preset=preset))
        out_path = os.path.join(out_dir, f"preview_{preset}.png")
        flt.apply(src_img).save(out_path)
        print(f"  Saved [{preset:12s}] -> {out_path} (canvas RGB: {flt.get_canvas_rgb()})")

    if os.name == "nt":
        os.startfile(out_dir)


if __name__ == "__main__":
    _run_cli_test()