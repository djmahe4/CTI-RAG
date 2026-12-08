from __future__ import annotations

from typing import Sequence, Tuple

IMAGE_COVERAGE_THRESHOLD = 0.05
SPARSE_TEXT_WORD_LIMIT = 250


def calculate_image_coverage_ratio(
    page_rect: Tuple[float, float, float, float],
    image_rects: Sequence[Tuple[float, float, float, float]],
) -> float:
    """Compute ratio of page area covered by image bounding boxes, clamped to [0.0, 1.0]."""
    px0, py0, px1, py1 = page_rect
    page_area = max(0.0, px1 - px0) * max(0.0, py1 - py0)
    if page_area <= 0.0:
        return 0.0

    img_area = 0.0
    for x0, y0, x1, y1 in image_rects:
        img_area += max(0.0, x1 - x0) * max(0.0, y1 - y0)

    return min(1.0, img_area / page_area)


def should_use_vision(image_coverage_ratio: float, extracted_text: str) -> bool:
    """Mirror PdfVisionHelper.shouldUseVision heuristic for sparse or visual-heavy pages."""
    if image_coverage_ratio < IMAGE_COVERAGE_THRESHOLD:
        return False

    word_count = len([w for w in (extracted_text or "").strip().split() if w])
    if word_count < SPARSE_TEXT_WORD_LIMIT:
        return True

    if image_coverage_ratio >= 0.15 and word_count < 900:
        return True

    text_density_ratio = word_count / 1000.0
    if text_density_ratio > 0 and (image_coverage_ratio / text_density_ratio) >= 0.3:
        return True

    return False


import base64
from typing import Callable, Optional
from ..utils import logger


def build_vision_prompt(page_num: int = 1, page_text: str = "", doc_name: str = "") -> str:
    parts = [f"You are analyzing page {page_num}" + (f" of '{doc_name}'." if doc_name else ".")]
    if page_text and page_text.strip():
        parts.append(f'Surrounding page text:\n"""\n{page_text[:800]}\n"""')
    parts.append(
        "Extract all readable text, tables, IOCs (IPs, domains, hashes), and describe any charts or "
        "attack-flow diagrams concisely."
    )
    return "\n\n".join(parts)


class VisionPlugin:
    """Extracts text and visual context from images/rendered pages using a Vision LLM with OCR fallback."""

    def __init__(
        self,
        vision_callable: Optional[Callable[[str, str], str]] = None,
        ocr_fallback: Optional[Callable[[str], str]] = None,
    ) -> None:
        self._vision_callable = vision_callable
        self._ocr_fallback = ocr_fallback

    def _default_ocr(self, image_path: str) -> str:
        from ._ocr import ocr
        return ocr.process_image(image_path)

    def describe_image(
        self,
        image_path: str,
        page_text: str = "",
        page_num: int = 1,
        doc_name: str = "",
    ) -> str:
        prompt = build_vision_prompt(page_num=page_num, page_text=page_text, doc_name=doc_name)
        if self._vision_callable is not None:
            try:
                with open(image_path, "rb") as f:
                    b64 = base64.b64encode(f.read()).decode("ascii")
                data_url = f"data:image/png;base64,{b64}"
                response = self._vision_callable(data_url, prompt)
                if response and response.strip():
                    return response.strip()
            except Exception as exc:
                logger.warning(f"Vision LLM failed for {image_path}, falling back to OCR: {exc}")

        fallback = self._ocr_fallback or self._default_ocr
        try:
            return fallback(image_path)
        except Exception as exc:
            logger.error(f"OCR fallback failed for {image_path}: {exc}")
            return ""

