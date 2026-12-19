from __future__ import annotations

import os
import re
import sys
import threading
from typing import Optional

import numpy as np
from PIL import Image


_LOCK = threading.Lock()
_OCR_INSTANCE = None

_VALID_CHAR_RE = re.compile(r"[\u0600-\u06FFa-zA-Z0-9\u06F0-\u06F9]")


def _find_local_model_cache() -> Optional[str]:
    """Finds bundled Hugging Face cache directory next to EXE, in _MEIPASS, or in project root."""
    base_dirs: list[str] = []
    if getattr(sys, "frozen", False):
        base_dirs.append(os.path.dirname(sys.executable))
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        base_dirs.append(meipass)
    base_dirs.append(os.path.dirname(os.path.abspath(__file__)))
    cwd = os.getcwd()
    if cwd not in base_dirs:
        base_dirs.append(cwd)

    for base in base_dirs:
        for sub in ("ketab_models", "bundled_ketab_models"):
            cand = os.path.join(base, sub)
            if os.path.isdir(cand) and os.listdir(cand):
                return cand
    return None


def get_ketab_ocr():
    """Returns a thread-safe lazy-loaded KetabOCR instance (offline-first)."""
    global _OCR_INSTANCE
    if _OCR_INSTANCE is not None:
        return _OCR_INSTANCE

    with _LOCK:
        if _OCR_INSTANCE is not None:
            return _OCR_INSTANCE

        cache_dir = _find_local_model_cache()
        if cache_dir:
            os.environ["HF_HUB_CACHE"] = cache_dir
            os.environ["HF_HUB_OFFLINE"] = "1"
            os.environ["HF_HUB_DISABLE_TELEMETRY"] = "1"

        from ketab_ocr import KetabOCR

        _OCR_INSTANCE = KetabOCR.from_hub()
        return _OCR_INSTANCE


def read_image(img: Image.Image, *, split: bool = True) -> str:
    """Runs Ketab OCR on a PIL Image (single-line or multi-line crop) and returns clean text."""
    if img.mode != "RGB":
        img = img.convert("RGB")
    ocr = get_ketab_ocr()
    try:
        text = ocr.read(img, split=split)
    except TypeError:
        text = ocr.read(img)
    return (text or "").strip()


_PERSIAN_COMMON_WORDS = frozenset({
    "در", "به", "از", "که", "را", "این", "است", "با", "برای", "آن", "یک",
    "می", "های", "شود", "شده", "باشد", "نیز", "یا", "تا", "بر", "هم",
    "ماده", "قانون", "دادگاه", "حکم", "دعوی", "حق", "عقد", "قرارداد",
    "خود", "هر", "دو", "وی", "او", "اگر", "اما", "ولی", "پس", "چون",
})
_ENGLISH_COMMON_WORDS = frozenset({
    "the", "and", "of", "to", "in", "is", "that", "for", "with", "as", "on", "are", "by", "be",
})
_WORD_RE = re.compile(r"[\u0600-\u06FF]{2,}|[a-zA-Z]{2,}")


def _text_readability_score(text: str) -> float:
    """Scores OCR output by real multi-letter words and common Persian/English words."""
    if not text:
        return 0.0
    words = _WORD_RE.findall(text)
    if not words:
        return 0.0

    score = 0.0
    for w in words:
        wl = w.lower()
        if wl in _PERSIAN_COMMON_WORDS or wl in _ENGLISH_COMMON_WORDS:
            score += 8.0
        elif 2 <= len(w) <= 10:
            score += 1.5
        else:
            score += 0.3

    compact = "".join(text.split())
    if compact:
        valid = len(_VALID_CHAR_RE.findall(compact))
        ratio = valid / len(compact)
        score *= (ratio ** 2)
    return score


def _candidate_angles_by_projection(sample: Image.Image) -> tuple[int, ...]:
    """
    Uses row vs column ink-variance to tell if text lines are horizontal (0/180)
    or vertical (90/270). Falls back to all 4 angles if ambiguous.
    """
    gray = np.asarray(sample.convert("L"), dtype=np.float32)
    thresh = min(float(gray.mean()) - 15.0, 210.0)
    ink = (gray < thresh).astype(np.float32)

    row_var = float(np.var(ink.mean(axis=1)))
    col_var = float(np.var(ink.mean(axis=0)))

    if row_var <= 1e-7 and col_var <= 1e-7:
        return (0, 90, 270, 180)

    ratio = (row_var + 1e-7) / (col_var + 1e-7)
    if ratio > 1.35:
        return (0, 180)
    if ratio < (1.0 / 1.35):
        return (90, 270)
    return (0, 90, 270, 180)


_LAST_GOOD_ANGLE: Optional[int] = None

_FA_COMMON_WORDS = {
    "??", "??", "??", "??", "??", "???", "???", "??", "????", "??",
    "??", "??", "???", "??", "??", "??", "??", "???", "????", "???",
    "????", "?????", "??????", "???", "??", "???", "???????", "????",
}


def _orientation_score(text: str) -> float:
    """Scores real upright Persian/English text while heavily penalizing upside-down OCR gibberish."""
    if not text or not text.strip():
        return 0.0

    tokens = text.split()
    score = 0.0
    fa_chars = 0
    garbage_chars = 0

    for tok in tokens:
        clean = "".join(ch for ch in tok if ch.isalnum())
        if not clean:
            continue
        fa_in_tok = sum(1 for ch in clean if "؀" <= ch <= "ۿ" and not ("۰" <= ch <= "۹" or "٠" <= ch <= "٩"))
        lat_in_tok = sum(1 for ch in clean if ("a" <= ch.lower() <= "z"))
        dig_in_tok = sum(1 for ch in clean if ch.isdigit())

        fa_chars += fa_in_tok
        # Mixed Persian + Latin/digits inside one token is a strong sign of upside-down gibberish
        if fa_in_tok > 0 and (lat_in_tok > 0 or dig_in_tok > 0):
            score -= 4.0
            garbage_chars += lat_in_tok + dig_in_tok
        elif fa_in_tok >= 3:
            score += 3.5 + min(fa_in_tok, 8) * 0.6
            if clean in _FA_COMMON_WORDS:
                score += 6.0
        elif fa_in_tok == 2:
            score += 4.5 if clean in _FA_COMMON_WORDS else 1.2
        elif fa_in_tok == 1:
            score -= 1.2
        elif lat_in_tok >= 3 and dig_in_tok == 0:
            score += 2.5
        elif dig_in_tok > 0 and fa_in_tok == 0 and lat_in_tok == 0:
            score += 0.2
        else:
            garbage_chars += len(clean)

    score -= garbage_chars * 0.8
    # Small tie-breaker from base readability score
    score += _text_readability_score(text) * 0.05
    return score


def _extract_single_line(img: Image.Image) -> Optional[Image.Image]:
    """Finds the cleanest, widest single text line using horizontal ink projection."""
    w, h = img.size
    gray = np.asarray(img.convert("L"), dtype=np.float32)
    thresh = min(float(gray.mean()) - 15.0, 210.0)
    row_ink = (gray < thresh).mean(axis=1)

    active = row_ink > max(0.015, float(row_ink.mean()) * 0.45)
    bands: list[tuple[int, int, float]] = []
    in_band = False
    start = 0

    for y, val in enumerate(active):
        if val and not in_band:
            start = y
            in_band = True
        elif not val and in_band:
            bh = y - start
            if 10 <= bh <= int(h * 0.12):
                bands.append((start, y, float(row_ink[start:y].sum())))
            in_band = False
    if in_band:
        bh = h - start
        if 10 <= bh <= int(h * 0.12):
            bands.append((start, h, float(row_ink[start:h].sum())))

    if not bands:
        return None

    y0, y1, _ = max(bands, key=lambda b: b[2])
    pad = max(4, int((y1 - y0) * 0.28))
    line_img = img.crop((0, max(0, y0 - pad), w, min(h, y1 + pad)))
    line_img.thumbnail((640, 96), Image.Resampling.LANCZOS)
    return line_img


def _extract_densest_strip(img: Image.Image, frac_h: float = 0.18) -> Image.Image:
    """Fallback: finds the horizontal band with the most text ink (~2-3 lines)."""
    w, h = img.size
    win = max(32, int(h * frac_h))
    if win >= h:
        return img

    gray = np.asarray(img.convert("L"), dtype=np.float32)
    thresh = min(float(gray.mean()) - 15.0, 210.0)
    row_ink = (gray < thresh).mean(axis=1)

    kernel = np.ones(win, dtype=np.float32)
    scores = np.convolve(row_ink, kernel, mode="valid")
    y0 = int(np.argmax(scores))
    strip = img.crop((0, y0, w, min(h, y0 + win)))
    strip.thumbnail((560, 170), Image.Resampling.LANCZOS)
    return strip


def detect_rotation_with_text(img: Image.Image) -> tuple[int, str]:
    """
    Fast & accurate rotation detection:
    1) Ink projection picks horizontal (0/180) vs vertical (90/270).
    2) Always compares BOTH opposite angles on a single line (no premature early exit).
    3) If the margin is close or ambiguous, verifies both angles on a 2-3 line strip.
    """
    global _LAST_GOOD_ANGLE
    w, h = img.size
    if w < 40 or h < 40:
        return 0, ""

    crop_box = (int(w * 0.15), int(h * 0.15), int(w * 0.85), int(h * 0.85))
    sample = img.crop(crop_box).convert("RGB")
    sample.thumbnail((640, 640), Image.Resampling.LANCZOS)

    candidates = list(_candidate_angles_by_projection(sample))

    # Pass 1: Compare BOTH opposite angles on a single extracted line (split=False)
    results: list[tuple[float, int, str]] = []
    for cw_angle in candidates:
        test_img = sample if cw_angle == 0 else sample.rotate(-cw_angle, expand=True)
        line_img = _extract_single_line(test_img)
        if line_img is None:
            results.append((-999.0, cw_angle, ""))
            continue
        try:
            txt = read_image(line_img, split=False)
        except Exception:
            txt = ""
        results.append((_orientation_score(txt), cw_angle, txt))

    results.sort(key=lambda item: item[0], reverse=True)
    best_score, best_angle, best_text = results[0]
    second_score = results[1][0] if len(results) > 1 else -999.0

    # Pass 2: Verify on a 2-3 line strip if single-line winner is weak or margin is narrow
    need_verify = (best_score < 14.0) or ((best_score - second_score) < 10.0)
    if need_verify:
        v_results: list[tuple[float, int, str]] = []
        for cw_angle in candidates:
            test_img = sample if cw_angle == 0 else sample.rotate(-cw_angle, expand=True)
            strip = _extract_densest_strip(test_img, frac_h=0.18)
            try:
                txt = read_image(strip, split=True)
            except Exception:
                txt = ""
            v_results.append((_orientation_score(txt), cw_angle, txt))
        v_results.sort(key=lambda item: item[0], reverse=True)
        best_score, best_angle, best_text = v_results[0]

    if best_score < 2.0:
        return 0, ""
    _LAST_GOOD_ANGLE = best_angle
    return best_angle, best_text


def detect_rotation(img: Image.Image) -> int:
    """Detects page rotation (0, 90, 180, 270 clockwise degrees)."""
    angle, _ = detect_rotation_with_text(img)
    return angle
