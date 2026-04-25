from __future__ import annotations

import logging
import os
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

LOGGER = logging.getLogger(__name__)
QQ_PATTERN = re.compile(r"\b\d{5,12}\b")
PHONE_PATTERN = re.compile(r"\b1[3-9]\d{9}\b")
DATE_FRAGMENT_PATTERN = re.compile(r"\b\d{2}-\d{2}\b")

try:
    import cv2
    import numpy as np
    import paddle
    from paddleocr import PaddleOCR
except Exception:  # pragma: no cover - optional dependency at runtime
    cv2 = None
    np = None
    paddle = None
    PaddleOCR = None


@dataclass
class OcrTextLine:
    text: str
    score: float
    points: list[tuple[int, int]]


class QQOcrEngine:
    def __init__(self) -> None:
        self._engine = None
        self._preprocess_scale = 2.0

    @property
    def available(self) -> bool:
        return PaddleOCR is not None and cv2 is not None and np is not None and paddle is not None

    def _get_engine(self):
        if not self.available:
            return None
        if self._engine is None:
            LOGGER.info("Initializing PaddleOCR")
            os.environ.setdefault("PADDLE_PDX_DISABLE_MODEL_SOURCE_CHECK", "True")
            try:
                self._engine = PaddleOCR(use_textline_orientation=False, lang="ch")
            except TypeError:
                self._engine = PaddleOCR(use_angle_cls=False, lang="ch")
        return self._engine

    def extract_lines(self, image_path: Path, preprocess: bool = False) -> list[OcrTextLine]:
        engine = self._get_engine()
        if engine is None:
            return []
        target_path = self._preprocess(image_path) if preprocess else image_path
        try:
            result = self._run_ocr(engine, target_path)
        except Exception as exc:
            LOGGER.warning("OCR failed for %s: %s", image_path, exc)
            return []
        lines = self._normalize_lines(result)
        if preprocess:
            lines = self._rescale_lines(lines, scale=1 / self._preprocess_scale)
        return lines

    def extract_from_image(self, image_path: Path) -> list[str]:
        candidates: list[str] = []
        for line in self.extract_lines(image_path, preprocess=True):
            candidates.extend(extract_qq_candidates(line.text))
        return list(dict.fromkeys(candidates))

    def _run_ocr(self, engine: Any, image_path: Path):
        try:
            return engine.ocr(str(image_path), cls=False)
        except TypeError as exc:
            if "unexpected keyword argument 'cls'" not in str(exc):
                raise
        return engine.ocr(str(image_path))

    def _normalize_lines(self, result: Any) -> list[OcrTextLine]:
        normalized: list[OcrTextLine] = []
        for item in result or []:
            if item is None:
                continue
            if hasattr(item, "keys") and "rec_texts" in item:
                normalized.extend(self._normalize_modern_result(item))
                continue
            if isinstance(item, (list, tuple)):
                normalized.extend(self._normalize_legacy_result(item))
        return normalized

    def _normalize_modern_result(self, result: Any) -> list[OcrTextLine]:
        texts = list(result.get("rec_texts") or [])
        scores = list(result.get("rec_scores") or [])
        polys = list(result.get("rec_polys") or [])
        lines: list[OcrTextLine] = []
        for index, text in enumerate(texts):
            text_value = str(text).strip()
            if not text_value:
                continue
            score = float(scores[index]) if index < len(scores) else 0.0
            points = self._normalize_points(polys[index] if index < len(polys) else [])
            lines.append(OcrTextLine(text=text_value, score=score, points=points))
        return lines

    def _normalize_legacy_result(self, result: list[Any] | tuple[Any, ...]) -> list[OcrTextLine]:
        lines: list[OcrTextLine] = []
        for line in result:
            if not isinstance(line, (list, tuple)) or len(line) < 2:
                continue
            points, meta = line[0], line[1]
            if isinstance(meta, (list, tuple)):
                text = str(meta[0]).strip() if meta else ""
                score = float(meta[1]) if len(meta) > 1 else 0.0
            else:
                text = str(meta).strip()
                score = 0.0
            if not text:
                continue
            lines.append(
                OcrTextLine(
                    text=text,
                    score=score,
                    points=self._normalize_points(points),
                )
            )
        return lines

    def _normalize_points(self, points: Any) -> list[tuple[int, int]]:
        if points is None:
            return []
        raw_points = points.tolist() if hasattr(points, "tolist") else points
        normalized: list[tuple[int, int]] = []
        for point in raw_points or []:
            if not isinstance(point, (list, tuple)) or len(point) < 2:
                continue
            try:
                normalized.append((int(point[0]), int(point[1])))
            except (TypeError, ValueError):
                continue
        return normalized

    def _rescale_lines(self, lines: list[OcrTextLine], scale: float) -> list[OcrTextLine]:
        rescaled: list[OcrTextLine] = []
        for line in lines:
            points = [(int(x * scale), int(y * scale)) for x, y in line.points]
            rescaled.append(OcrTextLine(text=line.text, score=line.score, points=points))
        return rescaled

    def _preprocess(self, image_path: Path) -> Path:
        if not self.available:
            return image_path
        image = cv2.imread(str(image_path))
        if image is None:
            return image_path
        gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
        scaled = cv2.resize(
            gray,
            None,
            fx=self._preprocess_scale,
            fy=self._preprocess_scale,
            interpolation=cv2.INTER_CUBIC,
        )
        binary = cv2.adaptiveThreshold(
            scaled,
            255,
            cv2.ADAPTIVE_THRESH_GAUSSIAN_C,
            cv2.THRESH_BINARY,
            35,
            11,
        )
        output_path = image_path.with_name(f"{image_path.stem}.processed{image_path.suffix}")
        cv2.imwrite(str(output_path), binary)
        return output_path


def extract_qq_candidates(text: str) -> list[str]:
    if not text:
        return []
    raw_text = str(text)
    cleaned = raw_text.replace(" ", "")
    matches = QQ_PATTERN.findall(cleaned)
    filtered: list[str] = []
    for candidate in matches:
        if not _looks_like_valid_qq(candidate, raw_text):
            continue
        if candidate not in filtered:
            filtered.append(candidate)
    return filtered


def _looks_like_valid_qq(candidate: str, raw_text: str) -> bool:
    if len(candidate) < 5 or len(candidate) > 10:
        return False
    if PHONE_PATTERN.fullmatch(candidate):
        return False
    normalized = raw_text.replace(" ", "")
    if DATE_FRAGMENT_PATTERN.search(candidate):
        return False
    lowered = normalized.lower()
    around_candidate = lowered[max(lowered.find(candidate) - 6, 0): lowered.find(candidate) + len(candidate) + 6] if candidate in lowered else lowered
    if any(marker in around_candidate for marker in ("微信", "手机", "电话", "tel", "wx")):
        return False
    if any(symbol in normalized for symbol in ("ICM-", "STM32", "LGA", "BGA", "QFN")) and candidate in normalized:
        if candidate == re.sub(r"\D", "", candidate):
            return False
    return True
