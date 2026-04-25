from __future__ import annotations

import logging
from dataclasses import dataclass
from pathlib import Path

from .ocr import QQOcrEngine


LOGGER = logging.getLogger(__name__)


@dataclass
class TextBox:
    text: str
    left: int
    top: int
    right: int
    bottom: int
    score: float

    @property
    def center_y(self) -> int:
        return int((self.top + self.bottom) / 2)

    @property
    def center_x(self) -> int:
        return int((self.left + self.right) / 2)

    def translated(self, dx: int = 0, dy: int = 0) -> "TextBox":
        return TextBox(
            text=self.text,
            left=self.left + dx,
            top=self.top + dy,
            right=self.right + dx,
            bottom=self.bottom + dy,
            score=self.score,
        )


@dataclass
class RowGroup:
    boxes: list[TextBox]

    @property
    def center_y(self) -> int:
        return int(sum(box.center_y for box in self.boxes) / len(self.boxes))

    @property
    def right(self) -> int:
        return max(box.right for box in self.boxes)

    @property
    def ordered_texts(self) -> list[str]:
        ordered = sorted(self.boxes, key=lambda box: box.left)
        return [box.text for box in ordered if box.text.strip()]


class ScreenVision:
    def __init__(self) -> None:
        self.ocr_engine = QQOcrEngine()

    @property
    def available(self) -> bool:
        return self.ocr_engine.available

    def ocr_boxes(self, image_path: Path, preprocess: bool = False) -> list[TextBox]:
        boxes: list[TextBox] = []
        for line in self.ocr_engine.extract_lines(image_path, preprocess=preprocess):
            if not line.text or not line.points:
                continue
            xs = [point[0] for point in line.points]
            ys = [point[1] for point in line.points]
            boxes.append(
                TextBox(
                    text=line.text,
                    left=min(xs),
                    top=min(ys),
                    right=max(xs),
                    bottom=max(ys),
                    score=line.score,
                )
            )
        return boxes

    def group_rows(self, boxes: list[TextBox], tolerance_px: int = 18) -> list[RowGroup]:
        sorted_boxes = sorted(boxes, key=lambda item: item.center_y)
        groups: list[list[TextBox]] = []
        for box in sorted_boxes:
            if not groups:
                groups.append([box])
                continue
            current_center = sum(item.center_y for item in groups[-1]) / len(groups[-1])
            if abs(box.center_y - current_center) <= tolerance_px:
                groups[-1].append(box)
            else:
                groups.append([box])
        return [RowGroup(boxes=sorted(group, key=lambda item: item.left)) for group in groups]
