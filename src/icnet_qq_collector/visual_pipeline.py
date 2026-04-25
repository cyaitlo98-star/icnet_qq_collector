from __future__ import annotations

import csv
import logging
import re
import time
from dataclasses import dataclass
from pathlib import Path
from statistics import median

from openpyxl import Workbook
from PIL import Image

from .config import RuntimeConfig
from .desktop import DesktopController
from .ocr import extract_qq_candidates
from .schemas import CompanyRecord
from .vision import RowGroup, ScreenVision, TextBox


LOGGER = logging.getLogger(__name__)
COMPANY_KEYWORDS = ("公司", "电子", "半导体", "科技", "商行", "贸易")
SEARCH_INPUT_HINTS = ("请输入型号", "请输入型号或参数信息", "参数信息", "型号查询")
SEARCH_BUTTON_HINTS = ("查型号", "型号查询")
RESULT_SECTION_HINTS = ("供应信息", "库存信息", "现货信息")
POPUP_DISMISS_HINTS = ("暂不开通", "以后再说", "关闭")
NEXT_PAGE_HINTS = ("下一页", "下页")
NEXT_PAGE_DISABLED_HINTS = ("禁用", "不可点击", "最后页", "尾页", "末页")
PROFILE_POPUP_HINTS = ("企业档案", "会员年限", "电话", "档案")
COPY_HINT = "复制"


def _now_slug() -> str:
    return time.strftime("%Y%m%d_%H%M%S")


@dataclass
class VisualPipelineResult:
    records: list[CompanyRecord]
    csv_path: Path | None = None
    xlsx_path: Path | None = None
    screenshot_path: Path | None = None


@dataclass
class VisualPageContext:
    rows: list[RowGroup]
    contact_icon_x: int | None = None


class VisualCollectorPipeline:
    def __init__(self, config: RuntimeConfig):
        self.config = config
        self.desktop = DesktopController()
        self.vision = ScreenVision()

    def run(self, part_no: str, export: bool = True) -> VisualPipelineResult:
        screenshot_path, result_boxes = self._open_and_capture(part_no)
        records: list[CompanyRecord] = []
        last_screenshot_path = screenshot_path
        for page_no in range(1, self.config.max_pages + 1):
            row_groups = self._extract_visible_rows(result_boxes)
            page_records = self._resolve_visible_page(part_no, page_no, row_groups)
            records.extend(page_records)
            last_screenshot_path = screenshot_path
            if page_no >= self.config.max_pages:
                break
            if not self._goto_next_results_page(result_boxes, current_page_no=page_no):
                break
            self._scroll_results_page_into_view()
            screenshot_path, result_boxes = self._capture_results_snapshot(part_no, direct_page=True)
        csv_path = None
        xlsx_path = None
        if export:
            csv_path, xlsx_path = self._export(records, part_no)
        return VisualPipelineResult(
            records=records,
            csv_path=csv_path,
            xlsx_path=xlsx_path,
            screenshot_path=last_screenshot_path,
        )

    def _open_and_capture(self, part_no: str) -> tuple[Path, list[TextBox]]:
        if not self.vision.available:
            raise RuntimeError("PaddleOCR / OpenCV is required for visual mode")
        return self._open_from_homepage(part_no)

    def _open_from_homepage(self, part_no: str) -> tuple[Path, list[TextBox]]:
        self._activate_icnet_tab_or_homepage()
        current_url = self.desktop.current_tab_url()
        LOGGER.info("Current ICNET tab URL: %s", current_url)
        if self.config.site.is_login_url(current_url):
            raise RuntimeError("Current Chrome tab is on ICNET login page, not a searchable homepage/results page")
        if self.config.site.is_search_results_url(current_url, part_no):
            self._scroll_results_page_into_view()
            return self._capture_results_snapshot(part_no, direct_page=True)
        if not self.config.site.is_home_url(current_url):
            LOGGER.info("Current tab is not on ICNET homepage; opening homepage in the current front tab")
            self.desktop.open_url(self.config.site.base_url)
            self.desktop.sleep(2.2, 3.4)
            current_url = self.desktop.current_tab_url()
            if self.config.site.is_login_url(current_url):
                raise RuntimeError("ICNET homepage redirected to login page before search input became available")
        window_screenshot = self.config.screenshot_dir / f"window_home_{part_no}_{_now_slug()}.png"
        window_region = self._capture_window_snapshot(window_screenshot)
        search_region = self._build_region_from_window(
            window_region,
            self.config.home_search_region_left_ratio,
            self.config.home_search_region_top_ratio,
            self.config.home_search_region_width_ratio,
            self.config.home_search_region_height_ratio,
        )
        home_screenshot = self.config.screenshot_dir / f"home_search_{part_no}_{_now_slug()}.png"
        LOGGER.info("Capturing search region: %s", search_region)
        home_boxes = self._capture_region_boxes_from_window(window_screenshot, home_screenshot, search_region, preprocess=False)
        search_box = self._locate_search_input(home_boxes)
        if search_box is None:
            raise RuntimeError("Search input could not be located in the current Chrome window")
        search_button = self._locate_search_button(home_boxes)
        self._submit_homepage_search(part_no, search_region, search_box, search_button)
        self._scroll_results_page_into_view()
        return self._capture_results_snapshot(part_no, direct_page=True)

    def _submit_homepage_search(
        self,
        part_no: str,
        search_region: tuple[int, int, int, int],
        search_box: TextBox,
        search_button: TextBox | None,
    ) -> None:
        self.desktop.click(search_box.center_x, search_box.center_y)
        self.desktop.sleep(0.10, 0.20)
        self.desktop.hotkey("command", "a")
        self.desktop.sleep(0.05, 0.10)
        self.desktop.press("delete")
        self.desktop.sleep(0.05, 0.10)
        self.desktop.human_type_text(part_no)
        self.desktop.sleep(0.15, 0.25)
        if search_button is not None:
            self.desktop.click(search_button.center_x, search_button.center_y)
        else:
            fallback_x = search_region[0] + int(search_region[2] * 0.92)
            fallback_y = search_box.center_y
            LOGGER.info("Search button OCR missed; clicking fallback point (%s, %s)", fallback_x, fallback_y)
            self.desktop.click(fallback_x, fallback_y)
        self.desktop.sleep(1.6, 2.2)
        current_url = self.desktop.current_tab_url()
        if self.config.site.is_search_results_url(current_url, part_no):
            return
        LOGGER.info("Search button did not open results page; retrying with Enter key")
        self.desktop.click(search_box.center_x, search_box.center_y)
        self.desktop.sleep(0.05, 0.10)
        self.desktop.press("enter")
        self.desktop.sleep(2.4, 3.4)
        self._assert_search_results_page(part_no)

    def _capture_results_snapshot(self, part_no: str, direct_page: bool) -> tuple[Path, list[TextBox]]:
        window_screenshot = self.config.screenshot_dir / f"window_results_{part_no}_{_now_slug()}.png"
        window_region = self._capture_window_snapshot(window_screenshot)
        if direct_page:
            results_region = self._build_region_from_window(
                window_region,
                self.config.direct_results_region_left_ratio,
                self.config.direct_results_region_top_ratio,
                self.config.direct_results_region_width_ratio,
                self.config.direct_results_region_height_ratio,
            )
        else:
            results_region = self._build_region_from_window(
                window_region,
                self.config.results_region_left_ratio,
                self.config.results_region_top_ratio,
                self.config.results_region_width_ratio,
                self.config.results_region_height_ratio,
            )
        screenshot_path = self.config.screenshot_dir / f"results_{part_no}_{_now_slug()}.png"
        LOGGER.info("Capturing results region: %s", results_region)
        result_boxes = self._capture_region_boxes_from_window(
            window_screenshot,
            screenshot_path,
            results_region,
            preprocess=True,
        )
        result_boxes = self._dismiss_interfering_popup_if_present(result_boxes, screenshot_path, results_region)
        return screenshot_path, result_boxes

    def _scroll_current_page_to_top(self) -> None:
        window_left, window_top, window_right, _ = self.desktop.front_window_bounds()
        focus_x = window_left + min(500, max(int((window_right - window_left) * 0.35), 200))
        focus_y = window_top + 220
        self.desktop.click(focus_x, focus_y)
        self.desktop.hotkey("command", "up")
        self.desktop.sleep(0.9, 1.3)

    def _activate_icnet_tab_or_homepage(self) -> None:
        current_url = self.desktop.current_tab_url()
        if self.config.site.is_icnet_url(current_url):
            LOGGER.info("Using current front ICNET tab: %s", current_url)
            return
        if self.config.site.is_login_url(current_url):
            LOGGER.info("Current front tab is ICNET login page; searching for another logged-in ICNET tab")
            if self.desktop.activate_existing_icnet_working_tab():
                LOGGER.info("Activated an existing logged-in ICNET tab")
                return
            raise RuntimeError(
                "ICNET redirected Chrome to the login page. Visual mode requires an already logged-in ICNET tab in the current Chrome window."
            )
        LOGGER.info("Current tab is not ICNET; searching for an existing logged-in ICNET tab")
        if self.desktop.activate_existing_icnet_working_tab():
            LOGGER.info("Activated an existing logged-in ICNET tab")
            return
        LOGGER.info("No existing logged-in ICNET tab found; opening homepage in the current front tab")
        self.desktop.open_url(self.config.site.base_url)
        self.desktop.sleep(2.2, 3.4)
        redirected_url = self.desktop.current_tab_url()
        if self.config.site.is_login_url(redirected_url):
            raise RuntimeError(
                "ICNET homepage redirected to login page. Please keep a logged-in ICNET tab open in Chrome before running visual mode."
            )

    def _scroll_results_page_into_view(self) -> None:
        self._scroll_current_page_to_top()
        window_left, window_top, window_right, window_bottom = self.desktop.front_window_bounds()
        focus_x = window_left + max(int((window_right - window_left) * 0.55), 300)
        focus_y = window_top + max(int((window_bottom - window_top) * 0.60), 320)
        self.desktop.click(focus_x, focus_y)
        self.desktop.sleep(0.10, 0.18)

    def _goto_next_results_page(self, boxes: list[TextBox], current_page_no: int) -> bool:
        next_page_box = self._find_next_page_box(boxes, current_page_no=current_page_no)
        if next_page_box is None:
            LOGGER.info("No next-page control detected in OCR results")
            return False
        LOGGER.info("Clicking next-page control at (%s, %s)", next_page_box.center_x, next_page_box.center_y)
        self.desktop.click(next_page_box.center_x, next_page_box.center_y)
        self.desktop.sleep(2.0, 3.2)
        return True

    def _find_next_page_box(self, boxes: list[TextBox], current_page_no: int) -> TextBox | None:
        normalized_headers = {"供货商", "型号", "厂商", "批号", "数量", "封装", "仓库", "说明", "日期", "日期2", "询价"}
        header_boxes = [box for box in boxes if box.text.replace(" ", "") in normalized_headers]
        pagination_cutoff = max(box.bottom for box in boxes)
        if header_boxes:
            header_rows: list[list[TextBox]] = []
            for box in sorted(header_boxes, key=lambda item: item.center_y):
                if not header_rows:
                    header_rows.append([box])
                    continue
                row_center = sum(item.center_y for item in header_rows[-1]) / len(header_rows[-1])
                if abs(box.center_y - row_center) <= 24:
                    header_rows[-1].append(box)
                else:
                    header_rows.append([box])
            best_header_row = max(header_rows, key=lambda row: (len(row), sum(item.center_y for item in row) / len(row)))
            pagination_cutoff = min(box.top for box in best_header_row)
        numeric_candidates: list[tuple[int, TextBox]] = []
        for box in boxes:
            normalized = box.text.replace(" ", "")
            if not normalized.isdigit():
                continue
            if box.bottom >= pagination_cutoff:
                continue
            value = int(normalized)
            if 1 <= value <= 99:
                numeric_candidates.append((value, box))
        if numeric_candidates:
            exact_match = [box for value, box in numeric_candidates if value == current_page_no + 1]
            if exact_match:
                return min(exact_match, key=lambda item: (item.left, item.top))
            greater_matches = [(value, box) for value, box in numeric_candidates if value > current_page_no]
            if greater_matches:
                value, box = min(greater_matches, key=lambda item: (item[0], item[1].left, item[1].top))
                return box
        candidates = [
            box
            for box in boxes
            if any(hint in box.text.replace(" ", "") for hint in NEXT_PAGE_HINTS)
        ]
        if not candidates:
            return None
        candidates.sort(key=lambda item: (item.top, item.left))
        footer_threshold = max(box.bottom for box in boxes) - 140
        footer_candidates = [box for box in candidates if box.top >= footer_threshold]
        pool = footer_candidates or candidates
        for box in sorted(pool, key=lambda item: (item.left, item.top), reverse=True):
            normalized = box.text.replace(" ", "")
            if any(hint in normalized for hint in NEXT_PAGE_DISABLED_HINTS):
                continue
            return box
        return None


    def _assert_search_results_page(self, part_no: str) -> None:
        current_url = self.desktop.current_tab_url()
        LOGGER.info("Current search result URL: %s", current_url)
        if not self.config.site.is_search_results_url(current_url, part_no):
            raise RuntimeError(f"Expected search results page for {part_no}, got {current_url}")

    def _locate_search_input(self, boxes: list[TextBox]) -> TextBox | None:
        for box in boxes:
            text = box.text.replace(" ", "")
            if any(hint in text for hint in SEARCH_INPUT_HINTS):
                return box
        keyword_boxes = [box for box in boxes if "型号" in box.text or "参数" in box.text]
        if keyword_boxes:
            return max(keyword_boxes, key=lambda item: (item.right - item.left, item.score))
        return None

    def _locate_search_button(self, boxes: list[TextBox]) -> TextBox | None:
        for box in boxes:
            text = box.text.replace(" ", "")
            if any(hint in text for hint in SEARCH_BUTTON_HINTS):
                return box
        return None

    def _extract_visible_rows(self, boxes: list[TextBox]) -> list[RowGroup]:
        if not self.vision.available:
            raise RuntimeError("PaddleOCR / OpenCV is required for visual mode")
        content_boxes = self._filter_results_content_boxes(boxes)
        row_groups = self.vision.group_rows(content_boxes, tolerance_px=self.config.row_group_tolerance_px)
        filtered: list[RowGroup] = []
        for row in row_groups:
            texts = row.ordered_texts
            joined = " ".join(texts)
            if "供应商" in joined and "型号" in joined:
                continue
            if len(row.boxes) < 4:
                continue
            has_company = any(keyword in joined for keyword in COMPANY_KEYWORDS)
            has_date_or_numeric = bool(re.search(r"\d{2}-\d{2}|\d{3,}", joined))
            has_part_like = bool(re.search(r"[A-Za-z]{2,}\s*[-/]?\s*[A-Za-z0-9]{2,}", joined))
            if has_company and has_date_or_numeric and has_part_like:
                filtered.append(row)
        return filtered

    def _filter_results_content_boxes(self, boxes: list[TextBox]) -> list[TextBox]:
        if not boxes:
            return boxes
        section_headers = [
            box for box in boxes if any(hint in box.text.replace(" ", "") for hint in RESULT_SECTION_HINTS)
        ]
        threshold = min((box.bottom + 12 for box in section_headers), default=min(box.top for box in boxes))
        filtered = [box for box in boxes if box.top >= threshold]
        if not filtered:
            filtered = boxes

        normalized_headers = {"供货商", "型号", "厂商", "批号", "数量", "封装", "仓库", "说明", "日期", "日期2", "询价"}
        header_boxes = [box for box in filtered if box.text.replace(" ", "") in normalized_headers]
        if not header_boxes:
            return filtered

        header_rows: list[list[TextBox]] = []
        for box in sorted(header_boxes, key=lambda item: item.center_y):
            if not header_rows:
                header_rows.append([box])
                continue
            row_center = sum(item.center_y for item in header_rows[-1]) / len(header_rows[-1])
            if abs(box.center_y - row_center) <= 24:
                header_rows[-1].append(box)
            else:
                header_rows.append([box])
        best_header_row = max(header_rows, key=lambda row: (len(row), -sum(item.left for item in row)))
        top_bound = max(box.bottom for box in best_header_row) + 6
        left_bound = max(min(box.left for box in best_header_row) - 120, 0)
        right_bound = max(box.right for box in best_header_row) + 180
        bounded = [
            box for box in filtered
            if box.top >= top_bound and box.right >= left_bound and box.left <= right_bound
        ]
        return bounded or filtered

    def _resolve_visible_page(self, part_no: str, page_no: int, row_groups: list[RowGroup]) -> list[CompanyRecord]:
        records: list[CompanyRecord] = []
        if not row_groups:
            return records
        page_context = VisualPageContext(
            rows=row_groups,
            contact_icon_x=self._estimate_contact_icon_column_x(row_groups),
        )
        for index, row in enumerate(row_groups, start=1):
            if index > self.config.max_rows:
                break
            record = self._row_to_record(part_no, page_no, index, row)
            if not record.company_name:
                continue
            hover_points = self._estimate_qq_hover_points(row, record, page_context)
            qq_number = self._hover_and_capture_qq(hover_points, page_no=page_no, row_no=index)
            if qq_number:
                record.mark_result(qq_number=qq_number, qq_source="ocr", status="success", remark="visual hover OCR")
            else:
                record.mark_result("", "", "manual_review", "visual hover OCR failed")
            records.append(record)
            self.desktop.sleep(0.55, 1.10)
        return records

    def _estimate_qq_hover_points(
        self,
        row: RowGroup,
        record: CompanyRecord,
        page_context: VisualPageContext,
    ) -> list[tuple[int, int]]:
        date_box = self._find_date_box(row)
        base_y = date_box.center_y if date_box is not None else row.center_y
        base_x = page_context.contact_icon_x
        if base_x is None and date_box is not None:
            base_x = date_box.right + 18
        if base_x is None:
            base_x = max(row.right - 48, 0)
        row_center_candidates = [
            (base_x - 12, base_y),
            (base_x - 6, base_y),
            (base_x, base_y),
            (base_x + 6, base_y),
            (base_x + 12, base_y),
            (base_x + 18, base_y),
            (base_x + 24, base_y),
            (base_x, base_y - 8),
            (base_x, base_y + 8),
            (base_x + 12, base_y - 8),
            (base_x + 12, base_y + 8),
        ]
        unique: list[tuple[int, int]] = []
        for x, y in row_center_candidates:
            point = (max(x, 0), max(y, 0))
            if point not in unique:
                unique.append(point)
        return unique

    def _estimate_contact_icon_column_x(self, row_groups: list[RowGroup]) -> int | None:
        if not row_groups:
            return None
        candidates: list[int] = []
        for row in row_groups[: min(len(row_groups), 8)]:
            date_box = self._find_date_box(row)
            if date_box is not None:
                candidates.append(date_box.right + 18)
        if not candidates:
            return None
        return int(median(candidates))

    def _find_date_box(self, row: RowGroup) -> TextBox | None:
        candidates = []
        for box in row.boxes:
            normalized = box.text.replace(" ", "")
            if re.search(r"\d{2}-\d{2}", normalized):
                candidates.append(box)
        if candidates:
            return max(candidates, key=lambda item: item.right)
        return None

    def _row_to_record(self, part_no: str, page_no: int, row_no: int, row: RowGroup) -> CompanyRecord:
        record = CompanyRecord(query_part_no=part_no, page_no=page_no, row_no=row_no)
        record.raw_row_text = " | ".join(row.ordered_texts)

        company_boxes = self._company_boxes(row)
        record.company_name = self._join_box_texts(company_boxes)
        company_right = max((box.right for box in company_boxes), default=min((box.left for box in row.boxes), default=0))

        remaining = [box for box in row.boxes if box not in company_boxes]
        left_extras = [box for box in remaining if box.left <= company_right + 40]
        record.company_badges = self._join_box_texts(left_extras)

        value_boxes = [box for box in remaining if box not in left_extras]
        columns = self._cluster_boxes_by_column(value_boxes)
        column_texts = [self._join_box_texts(column) for column in columns]

        if len(column_texts) >= 1:
            record.part_no = column_texts[0]
        if len(column_texts) >= 2:
            record.manufacturer = column_texts[1]
        if len(column_texts) >= 3:
            record.lot_no = column_texts[2]
        if len(column_texts) >= 4:
            record.quantity = column_texts[3]
        if len(column_texts) >= 5:
            record.package = column_texts[4]
        if len(column_texts) >= 6:
            record.warehouse = column_texts[5]
        if len(column_texts) >= 7:
            record.description = column_texts[6]
        if len(column_texts) >= 8:
            record.date_text = column_texts[7]
        return record

    def _company_boxes(self, row: RowGroup) -> list[TextBox]:
        company_boxes = [box for box in row.boxes if any(keyword in box.text for keyword in COMPANY_KEYWORDS)]
        if company_boxes:
            return sorted(company_boxes, key=lambda item: (item.top, item.left))
        if row.boxes:
            return [min(row.boxes, key=lambda item: item.left)]
        return []

    def _cluster_boxes_by_column(self, boxes: list[TextBox], merge_gap_px: int = 120) -> list[list[TextBox]]:
        clusters: list[list[TextBox]] = []
        for box in sorted(boxes, key=lambda item: item.center_x):
            if not clusters:
                clusters.append([box])
                continue
            last_cluster = clusters[-1]
            cluster_center = sum(item.center_x for item in last_cluster) / len(last_cluster)
            if abs(box.center_x - cluster_center) <= merge_gap_px:
                last_cluster.append(box)
            else:
                clusters.append([box])
        return [sorted(cluster, key=lambda item: (item.top, item.left)) for cluster in clusters]

    def _join_box_texts(self, boxes: list[TextBox]) -> str:
        if not boxes:
            return ""
        pieces: list[str] = []
        for box in sorted(boxes, key=lambda item: (item.top, item.left)):
            text = box.text.strip()
            if not text:
                continue
            if text not in pieces:
                pieces.append(text)
        return " ".join(pieces)

    def _hover_and_capture_qq(self, hover_points: list[tuple[int, int]], page_no: int, row_no: int) -> str:
        for attempt_no, (hover_x, hover_y) in enumerate(hover_points, start=1):
            LOGGER.info("Hover attempt %s for row %s at (%s, %s)", attempt_no, row_no, hover_x, hover_y)
            self.desktop.human_hover_point(hover_x, hover_y)
            self.desktop.sleep(0.9, 1.4)
            for region_index, region in enumerate(self._build_tooltip_regions(hover_x, hover_y), start=1):
                screenshot_path = self.config.screenshot_dir / (
                    f"tooltip_page{page_no}_row{row_no}_try{attempt_no}_region{region_index}_{_now_slug()}.png"
                )
                self.desktop.screenshot(screenshot_path, region=region)
                text_boxes = self.vision.ocr_boxes(screenshot_path, preprocess=True)
                candidate = self._extract_qq_from_tooltip_boxes(text_boxes)
                if candidate:
                    return candidate
        return ""

    def _extract_qq_from_tooltip_boxes(self, text_boxes: list[TextBox]) -> str:
        if not text_boxes:
            return ""
        if self._looks_like_profile_popup(text_boxes):
            return ""

        copy_boxes = [box for box in text_boxes if COPY_HINT in box.text]
        if not copy_boxes:
            return ""

        for copy_box in sorted(copy_boxes, key=lambda item: (item.top, item.left)):
            row_boxes = self._boxes_near_copy_row(text_boxes, copy_box)
            row_candidate = self._extract_qq_from_copy_row(row_boxes)
            if row_candidate:
                return row_candidate

            nearby_boxes = self._boxes_left_of_copy(text_boxes, copy_box)
            nearby_candidate = self._extract_qq_from_copy_row(nearby_boxes)
            if nearby_candidate:
                return nearby_candidate
        return ""

    def _looks_like_profile_popup(self, text_boxes: list[TextBox]) -> bool:
        joined = " ".join(box.text.replace(" ", "") for box in text_boxes)
        return any(hint in joined for hint in PROFILE_POPUP_HINTS)

    def _boxes_near_copy_row(self, text_boxes: list[TextBox], copy_box: TextBox) -> list[TextBox]:
        return [
            box for box in text_boxes
            if abs(box.center_y - copy_box.center_y) <= 26
        ]

    def _boxes_left_of_copy(self, text_boxes: list[TextBox], copy_box: TextBox) -> list[TextBox]:
        return [
            box for box in text_boxes
            if box.left < copy_box.left + 12 and abs(box.center_y - copy_box.center_y) <= 56
        ]

    def _extract_qq_from_copy_row(self, boxes: list[TextBox]) -> str:
        if not boxes:
            return ""
        ordered = sorted(boxes, key=lambda item: item.left)
        row_text = " ".join(box.text for box in ordered)
        candidates = extract_qq_candidates(row_text)
        if candidates:
            return candidates[-1]

        numeric_boxes = []
        for box in reversed(ordered):
            candidates = extract_qq_candidates(box.text)
            if candidates:
                numeric_boxes.extend(candidates)
        return numeric_boxes[0] if numeric_boxes else ""

    def _capture_window_snapshot(self, output_path: Path) -> tuple[int, int, int, int]:
        window_left, window_top, window_right, window_bottom = self.desktop.front_window_bounds()
        region = (window_left, window_top, window_right - window_left, window_bottom - window_top)
        self.desktop.screenshot(output_path, region=region)
        return region

    def _capture_region_boxes_from_window(
        self,
        window_screenshot_path: Path,
        screenshot_path: Path,
        region: tuple[int, int, int, int],
        preprocess: bool = False,
    ) -> list[TextBox]:
        window_left, window_top, _, _ = self.desktop.front_window_bounds()
        crop_left = region[0] - window_left
        crop_top = region[1] - window_top
        crop_right = crop_left + region[2]
        crop_bottom = crop_top + region[3]
        with Image.open(window_screenshot_path) as image:
            cropped = image.crop((crop_left, crop_top, crop_right, crop_bottom))
            screenshot_path.parent.mkdir(parents=True, exist_ok=True)
            cropped.save(screenshot_path)
        region_x, region_y, _, _ = region
        return [
            box.translated(region_x, region_y)
            for box in self.vision.ocr_boxes(screenshot_path, preprocess=preprocess)
        ]

    def _dismiss_interfering_popup_if_present(
        self,
        boxes: list[TextBox],
        screenshot_path: Path,
        region: tuple[int, int, int, int],
    ) -> list[TextBox]:
        dismiss_box = self._find_popup_dismiss_box(boxes)
        if dismiss_box is None:
            return boxes
        LOGGER.info("Detected blocking popup; clicking dismiss control: %s", dismiss_box.text)
        self.desktop.click(dismiss_box.center_x, dismiss_box.center_y)
        self.desktop.sleep(1.2, 1.8)
        window_screenshot_path = screenshot_path.with_name(f"{screenshot_path.stem}.window{screenshot_path.suffix}")
        self._capture_window_snapshot(window_screenshot_path)
        return self._capture_region_boxes_from_window(
            window_screenshot_path,
            screenshot_path,
            region,
            preprocess=True,
        )

    def _find_popup_dismiss_box(self, boxes: list[TextBox]) -> TextBox | None:
        matches = [
            box for box in boxes if any(hint in box.text.replace(" ", "") for hint in POPUP_DISMISS_HINTS)
        ]
        if not matches:
            return None
        return max(matches, key=lambda item: item.score)

    def _build_region_from_window(
        self,
        window_region: tuple[int, int, int, int],
        left_ratio: float,
        top_ratio: float,
        width_ratio: float,
        height_ratio: float,
    ) -> tuple[int, int, int, int]:
        window_left, window_top, window_width, window_height = window_region
        x = window_left + int(window_width * left_ratio)
        y = window_top + int(window_height * top_ratio)
        width = int(window_width * width_ratio)
        height = int(window_height * height_ratio)
        return x, y, width, height

    def _build_tooltip_regions(self, hover_x: int, hover_y: int) -> list[tuple[int, int, int, int]]:
        window_left, window_top, window_right, window_bottom = self.desktop.front_window_bounds()
        region_specs = [
            (hover_x - 180, hover_y - 18, 170, 70),
            (hover_x - 220, hover_y - 24, 220, 82),
            (hover_x - 260, hover_y - 28, 280, 96),
            (hover_x - 210, hover_y - 50, 240, 104),
        ]
        unique: list[tuple[int, int, int, int]] = []
        for raw_x, raw_y, width, height in region_specs:
            x = max(raw_x, window_left)
            y = max(raw_y, window_top)
            if x + width > window_right:
                x = max(window_right - width, window_left)
            if y + height > window_bottom:
                y = max(window_bottom - height, window_top)
            region = (x, y, width, height)
            if region not in unique:
                unique.append(region)
        return unique

    def _export(self, records: list[CompanyRecord], part_no: str) -> tuple[Path, Path]:
        slug = _now_slug()
        csv_path = self.config.output_dir / f"{part_no}_{slug}.csv"
        xlsx_path = self.config.output_dir / f"{part_no}_{slug}.xlsx"
        fieldnames = list(CompanyRecord(query_part_no="", page_no=0, row_no=0).to_dict().keys())

        with csv_path.open("w", newline="", encoding="utf-8-sig") as handle:
            writer = csv.DictWriter(handle, fieldnames=fieldnames)
            writer.writeheader()
            for record in records:
                writer.writerow(record.to_dict())

        workbook = Workbook()
        sheet = workbook.active
        sheet.title = "results"
        sheet.append(fieldnames)
        for record in records:
            sheet.append([record.to_dict()[name] for name in fieldnames])
        workbook.save(xlsx_path)
        return csv_path, xlsx_path
