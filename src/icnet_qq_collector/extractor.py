from __future__ import annotations

import csv
import json
import logging
import re
import time
from contextlib import suppress
from pathlib import Path
from typing import Any
from urllib.parse import quote

from .config import RuntimeConfig
from .human_ops import human_click, human_delay, human_hover, human_type, maybe_small_scroll, wait_for_stability
from .ocr import QQOcrEngine, extract_qq_candidates
from .schemas import CompanyRecord, HoverProbeResult


LOGGER = logging.getLogger(__name__)
COMPANY_KEYWORDS = ("公司", "电子", "半导体", "科技", "贸易", "商行", "器件")
PROFILE_POPUP_HINTS = ("企业档案", "会员年限", "电话", "档案")


def _now_slug() -> str:
    return time.strftime("%Y%m%d_%H%M%S")


def _csv_fieldnames() -> list[str]:
    return list(CompanyRecord(query_part_no="", page_no=0, row_no=0).to_dict().keys())


def _write_csv(csv_path: Path, records: list[CompanyRecord]) -> None:
    fieldnames = _csv_fieldnames()
    with csv_path.open("w", newline="", encoding="utf-8-sig") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for record in records:
            writer.writerow(record.to_dict())


class HoverNetworkProbe:
    def __init__(self, page: Any, hover_wait_seconds: float):
        self.page = page
        self.hover_wait_seconds = hover_wait_seconds
        self._armed = False

    def __enter__(self) -> "HoverNetworkProbe":
        self.page.listen.start(targets=True, method=True, res_type=True)
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        with suppress(Exception):
            self.page.listen.stop()

    def arm(self) -> None:
        with suppress(Exception):
            self.page.listen.clear()
        self._armed = True

    def disarm(self) -> None:
        self._armed = False
        with suppress(Exception):
            self.page.listen.clear()

    def qq_candidates(self) -> list[str]:
        if not self._armed:
            return []
        with suppress(Exception):
            self.page.listen.wait_silent(timeout=min(self.hover_wait_seconds, 1.5), limit=0)
        payloads = self._drain_packets()
        return extract_qq_candidates("\n".join(payloads))

    def _drain_packets(self) -> list[str]:
        payloads: list[str] = []
        end_time = time.perf_counter() + max(self.hover_wait_seconds, 0.2)
        while time.perf_counter() < end_time:
            remaining = max(end_time - time.perf_counter(), 0.05)
            packet = self.page.listen.wait(count=1, timeout=min(remaining, 0.2), fit_count=False)
            if not packet:
                break
            text = self._packet_to_text(packet)
            if text:
                payloads.append(text)
        return payloads

    def _packet_to_text(self, packet: Any) -> str:
        url = getattr(packet, "url", "") or ""
        response = getattr(packet, "response", None)
        headers = getattr(response, "headers", {}) if response else {}
        content_type = str(headers.get("content-type", ""))
        body = getattr(response, "body", None) if response else None
        body_text = self._normalize_body(body)
        if not body_text and not re.search(r"qq|chat|contact|im", url, re.I):
            return ""
        if not (
            re.search(r"qq|chat|contact|im", url, re.I)
            or re.search(r"qq|联系|客服", body_text, re.I)
            or "json" in content_type.lower()
        ):
            return ""
        return f"{url}\n{body_text}"

    @staticmethod
    def _normalize_body(body: Any) -> str:
        if body is None:
            return ""
        if isinstance(body, bytes):
            return body.decode("utf-8", errors="ignore")
        if isinstance(body, (dict, list)):
            return json.dumps(body, ensure_ascii=False)
        return str(body)


class IcNetExtractor:
    def __init__(self, config: RuntimeConfig, page: Any):
        self.config = config
        self.page = page
        self.ocr = QQOcrEngine()

    def open_search_page(self, part_no: str) -> None:
        if self.config.site.is_search_results_url(self.page.url, part_no):
            page_one_url = self._build_results_page_url(part_no=part_no, page_no=1)
            if self.page.url.rstrip('/') != page_one_url.rstrip('/'):
                LOGGER.info("Resetting to page 1 results URL: %s", page_one_url)
                self.page.get(page_one_url, timeout=self.config.default_timeout_seconds)
            wait_for_stability(self.page)
            return
        if self.config.prefer_direct_search_url:
            if self.config.site.search_url_template:
                url = self.config.site.search_url_template.format(part_no=part_no)
                LOGGER.info("Opening search URL override: %s", url)
                self.page.get(url, timeout=self.config.default_timeout_seconds)
                wait_for_stability(self.page)
                if self.config.site.is_login_url(self.page.url):
                    raise RuntimeError("Attached Chrome is not logged into ICNET")
                return
            LOGGER.warning("Direct search URL is enabled but no search_url_template is configured; falling back to homepage")
        LOGGER.info("Opening base URL: %s", self.config.site.base_url)
        self.page.get(self.config.site.base_url, timeout=self.config.default_timeout_seconds)
        wait_for_stability(self.page)
        if self.config.site.is_login_url(self.page.url):
            raise RuntimeError("Attached Chrome is not logged into ICNET")
        search_input = self._first_visible(self.page, self.config.site.search_input_candidates)
        if search_input is None:
            raise RuntimeError(f"Search input not found on {self.page.url}")
        human_type(
            self.page,
            search_input,
            part_no,
            min_ms=self.config.typing_min_ms,
            max_ms=self.config.typing_max_ms,
        )
        search_button = self._first_visible(self.page, self.config.site.search_button_candidates)
        before_url = self.page.url
        if search_button is not None:
            human_click(self.page, search_button)
        else:
            LOGGER.warning("Search button not found; submitting with Enter key")
            with suppress(Exception):
                search_input.focus()
            with suppress(Exception):
                self.page.actions.type('\n')
        self._wait_after_navigation(before_url)

    def collect(self, part_no: str, max_pages: int, csv_path: Path | None = None) -> list[CompanyRecord]:
        self.open_search_page(part_no)
        auto_max_pages = self._detect_total_pages() if max_pages <= 0 else max_pages
        results: list[CompanyRecord] = []
        for page_no in range(1, auto_max_pages + 1):
            LOGGER.info("Collecting page %s", page_no)
            page_records = self.collect_current_page(part_no=part_no, page_no=page_no)
            results.extend(page_records)
            if csv_path is not None:
                _write_csv(csv_path, results)
                LOGGER.info("Persisted CSV after page %s: %s", page_no, csv_path)
            if page_no >= auto_max_pages:
                break
            if not self.goto_next_page(part_no=part_no):
                break
        return results

    def collect_current_page(self, part_no: str, page_no: int) -> list[CompanyRecord]:
        rows = self._get_data_rows()
        results: list[CompanyRecord] = []
        with HoverNetworkProbe(self.page, hover_wait_seconds=self.config.hover_wait_seconds) as probe:
            for row_index, row in enumerate(rows, start=1):
                if row_index > self.config.max_rows:
                    break
                record = self._extract_base_row(row, part_no=part_no, page_no=page_no, row_no=row_index)
                if not record.company_name:
                    continue
                hover_result = self._probe_row_qq(row, record, probe)
                if hover_result.ok:
                    record.mark_result(
                        qq_number=hover_result.qq_number,
                        qq_source=hover_result.source,
                        status="success",
                        remark=hover_result.remark,
                    )
                else:
                    record.mark_result("", "", "manual_review", hover_result.remark or "QQ not resolved")
                results.append(record)
                human_delay(self.config.between_rows_min_ms, self.config.between_rows_max_ms)
        return results

    def goto_next_page(self, part_no: str = "") -> bool:
        button = self._find_next_page_button()
        before_signature = self._page_signature()
        target_page = (self._current_page_number() or 1) + 1
        try:
            if button is not None:
                human_click(self.page, button)
                if self._wait_for_page_turn(before_signature):
                    maybe_small_scroll(self.page)
                    return True
            if part_no:
                fallback_url = self._build_results_page_url(part_no=part_no, page_no=target_page)
                LOGGER.info("Falling back to direct page URL: %s", fallback_url)
                before_url = self.page.url
                self.page.get(fallback_url, timeout=self.config.default_timeout_seconds)
                self._wait_after_navigation(before_url)
                maybe_small_scroll(self.page)
                return True
            return False
        except Exception as exc:
            LOGGER.warning("Failed to go to next page: %s", exc)
            return False

    def _build_results_page_url(self, part_no: str, page_no: int) -> str:
        encoded_part = quote(part_no, safe='-_.')
        if page_no <= 1:
            return f"https://www.ic.net.cn/search/{encoded_part}.html"
        return f"https://www.ic.net.cn/search/{encoded_part}.html?page={page_no}"

    def export(self, records: list[CompanyRecord], part_no: str, csv_path: Path | None = None) -> Path:
        target_path = csv_path or (self.config.output_dir / f"{part_no}_{_now_slug()}.csv")
        _write_csv(target_path, records)
        return target_path

    def _probe_row_qq(self, row: Any, record: CompanyRecord, probe: HoverNetworkProbe) -> HoverProbeResult:
        qq_icon = self._find_qq_icon(row)
        if qq_icon is None:
            return HoverProbeResult(remark="QQ icon not found")
        try:
            probe.arm()
            human_hover(
                self.page,
                qq_icon,
                min_steps=self.config.mouse_min_steps,
                max_steps=self.config.mouse_max_steps,
            )
            time.sleep(self.config.hover_wait_seconds)

            qq_tip_text = self._extract_row_qq_tip_text(row)
            qq_tip_candidates = self._extract_qqtip_candidates(qq_tip_text)
            if qq_tip_candidates:
                return HoverProbeResult(
                    qq_number=qq_tip_candidates[0],
                    source="dom",
                    remark=f"qq tip text: {qq_tip_text[:80]}",
                )

            tooltip_text = self._extract_tooltip_text()
            tooltip_candidates = self._valid_tooltip_candidates(tooltip_text)
            if tooltip_candidates:
                return HoverProbeResult(
                    qq_number=tooltip_candidates[0],
                    source="tooltip",
                    remark=f"tooltip text: {tooltip_text[:80]}",
                )

            network_candidates = probe.qq_candidates()
            if network_candidates:
                return HoverProbeResult(
                    qq_number=network_candidates[0],
                    source="network",
                    remark="captured from hover response",
                )

            if self.config.use_ocr_fallback:
                screenshot_path = self._capture_hover_region(qq_icon, record)
                ocr_candidates = self.ocr.extract_from_image(screenshot_path)
                if ocr_candidates:
                    return HoverProbeResult(
                        qq_number=ocr_candidates[0],
                        source="ocr",
                        remark="resolved from hover screenshot",
                        screenshot_path=str(screenshot_path),
                    )
                return HoverProbeResult(
                    remark=f"OCR failed: {screenshot_path.name}",
                    screenshot_path=str(screenshot_path),
                )
            return HoverProbeResult(remark="DOM and network extraction failed")
        except Exception as exc:
            return HoverProbeResult(remark=f"hover probe failed: {exc}")
        finally:
            probe.disarm()

    def _extract_row_qq_tip_text(self, row: Any) -> str:
        texts: list[str] = []
        for item in self._eles(row, 'css:div.result_askPrice span.qqNumTips'):
            if not self._is_displayed(item):
                continue
            text = self._normalize_cell_text(self._element_text(item))
            if text:
                texts.append(text)
        return ' | '.join(dict.fromkeys(texts))

    def _extract_qqtip_candidates(self, text: str) -> list[str]:
        if not text:
            return []
        normalized = text.replace(' ', '')
        if any(hint in normalized for hint in PROFILE_POPUP_HINTS):
            return []
        candidates = [
            candidate for candidate in re.findall(r'(?<!\d)\d{5,12}(?!\d)', normalized)
            if 5 <= len(candidate) <= 10
        ]
        unique: list[str] = []
        for candidate in candidates:
            if candidate not in unique:
                unique.append(candidate)
        return unique

    def _valid_tooltip_candidates(self, dom_text: str) -> list[str]:
        normalized = dom_text.replace(" ", "")
        if any(hint in normalized for hint in PROFILE_POPUP_HINTS):
            return []
        return extract_qq_candidates(dom_text)

    def _capture_hover_region(self, qq_icon: Any, record: CompanyRecord) -> Path:
        left, top = qq_icon.rect.location
        width, height = qq_icon.rect.size
        clip_left = max(int(left - 260), 0)
        clip_top = max(int(top - 36), 0)
        clip_right = int(left + width + 120)
        clip_bottom = int(top + max(height, 32) + 110)
        filename = f"qq_page{record.page_no}_row{record.row_no}_{_now_slug()}.png"
        saved_path = self.page.get_screenshot(
            path=str(self.config.screenshot_dir),
            name=filename,
            full_page=False,
            left_top=(clip_left, clip_top),
            right_bottom=(clip_right, clip_bottom),
        )
        return Path(saved_path)

    def _extract_tooltip_text(self) -> str:
        texts: list[str] = []
        for selector in self.config.site.tooltip_candidates:
            for item in self._eles(self.page, selector):
                if not self._is_displayed(item):
                    continue
                text = self._element_text(item)
                if text:
                    texts.append(text)
        return " | ".join(dict.fromkeys(texts))

    def _find_qq_icon(self, row: Any) -> Any | None:
        icons = [item for item in self._eles(row, 'css:div.result_askPrice a.qqicon') if self._is_displayed(item)]
        if icons:
            return icons[0]
        return self._first_visible(row, self.config.site.qq_icon_candidates)

    def _get_data_rows(self) -> list[Any]:
        rows: list[Any] = []
        for row in self._eles(self.page, 'css:div.right_results ul > li.stair_tr'):
            if not self._is_displayed(row):
                continue
            row_texts = self._extract_row_texts(row)
            if self._looks_like_offer_row(row_texts):
                rows.append(row)
        return rows

    def _extract_base_row(self, row: Any, part_no: str, page_no: int, row_no: int) -> CompanyRecord:
        record = CompanyRecord(query_part_no=part_no, page_no=page_no, row_no=row_no)
        record.company_name = self._extract_company_name(row)
        record.company_badges = self._extract_company_badges(row)
        record.part_no = self._extract_part_no(row)
        record.manufacturer = self._text_from_first(row, 'css:div.result_factory')
        record.lot_no = self._text_from_first(row, 'css:div.result_batchNumber')
        record.quantity = self._text_from_first(row, 'css:div.result_totalNumber')
        record.package = self._text_from_first(row, 'css:div.result_pakaging')
        record.warehouse = self._text_from_first(row, 'css:div.result_kwplace, css:div.result_position')
        record.description = self._text_from_first(row, 'css:div.result_prompt, css:div.result_explain')
        record.date_text = self._text_from_first(row, 'css:div.result_date')
        record.raw_row_text = ' | '.join(self._extract_row_texts(row))
        return record

    def _extract_part_no(self, row: Any) -> str:
        product_box = self._first_visible(row, ['css:div.result_id div.product_number_box'])
        text = self._normalize_cell_text(self._element_text(product_box))
        if text:
            candidates = [candidate for candidate in re.split(r'\s+', text) if candidate]
            if candidates:
                return candidates[0]
        return self._text_from_first(row, 'css:div.result_id')

    def _extract_company_badges(self, row: Any) -> str:
        texts: list[str] = []
        for item in self._eles(row, 'css:div.result_supply p.result_icons a'):
            if not self._is_displayed(item):
                continue
            text = self._normalize_cell_text(self._element_text(item))
            if text:
                texts.append(text)
                continue
            class_name = str(item.attr('class') or '')
            if 'icon500' in class_name:
                texts.append('500强')
        return ' '.join(dict.fromkeys(texts))

    def _extract_company_name(self, row: Any) -> str:
        locator = self._first_visible(row, ['css:div.result_supply a.result_goCompany'] + self.config.site.company_name_candidates)
        candidate = self._element_text(locator) if locator is not None else ''
        if candidate:
            return self._normalize_company_name(candidate)
        for text in self._extract_row_texts(row):
            normalized = self._normalize_company_name(text)
            if any(keyword in normalized for keyword in COMPANY_KEYWORDS):
                return normalized
        return ''

    def _extract_row_texts(self, row: Any) -> list[str]:
        selectors = [
            'css:div.result_supply a.result_goCompany',
            'css:div.result_id div.product_number_box',
            'css:div.result_factory',
            'css:div.result_batchNumber',
            'css:div.result_totalNumber',
            'css:div.result_pakaging',
            'css:div.result_kwplace',
            'css:div.result_position',
            'css:div.result_prompt',
            'css:div.result_explain',
            'css:div.result_date',
        ]
        texts: list[str] = []
        for selector in selectors:
            value = self._text_from_first(row, selector)
            if value:
                texts.append(value)
        return texts

    def _text_from_first(self, row: Any, selector: str) -> str:
        for item in self._eles(row, selector):
            if not self._is_displayed(item):
                continue
            normalized = self._normalize_cell_text(self._element_text(item))
            if normalized:
                return normalized
        return ''

    def _find_next_page_button(self) -> Any | None:
        current_page = self._current_page_number()
        if current_page is not None:
            target_page = current_page + 1
            page_link = self._find_numeric_page_link(target_page)
            if page_link is not None:
                return page_link
        for selector in self.config.site.next_page_candidates:
            for item in self._eles(self.page, selector):
                if not self._is_displayed(item):
                    continue
                if self._is_disabled(item):
                    continue
                text = self._element_text(item)
                if "下一页" in text or "next" in text.lower() or not text:
                    return item
        return None

    def _detect_total_pages(self) -> int:
        current_page = self._current_page_number() or 1
        max_seen = self._max_visible_page_number() or current_page
        while True:
            next_group = self._find_next_group_button(max_seen=max_seen)
            if next_group is None:
                break
            before_signature = self._page_signature()
            human_click(self.page, next_group)
            if not self._wait_for_page_turn(before_signature):
                break
            current_visible_max = self._max_visible_page_number() or max_seen
            if current_visible_max <= max_seen:
                break
            max_seen = current_visible_max
        if current_page != 1:
            first_page_url = self._build_results_page_url(part_no=self._current_part_no(), page_no=1)
            before_url = self.page.url
            self.page.get(first_page_url, timeout=self.config.default_timeout_seconds)
            self._wait_after_navigation(before_url)
        return max_seen

    def _current_part_no(self) -> str:
        match = re.search(r'/search/([^./?]+)\.html', self.page.url)
        if not match:
            return ''
        return match.group(1)

    def _max_visible_page_number(self) -> int | None:
        numbers: list[int] = []
        for item in self._eles(self.page, 'css:div.pagepicker li a, css:div.pagepicker li'):
            if not self._is_displayed(item):
                continue
            text = self._normalize_cell_text(self._element_text(item))
            if text.isdigit():
                numbers.append(int(text))
        return max(numbers) if numbers else None

    def _find_next_group_button(self, max_seen: int) -> Any | None:
        candidates = self._eles(self.page, 'css:div.pagepicker a')
        visible = [item for item in candidates if self._is_displayed(item)]
        for item in reversed(visible):
            text = self._normalize_cell_text(self._element_text(item))
            onclick = str(item.attr('onclick') or '')
            class_name = str(item.attr('class') or '').lower()
            if self._is_disabled(item):
                continue
            if text.isdigit():
                continue
            if 'pageTo' in onclick:
                nums = [int(n) for n in re.findall(r'pageTo\((\d+)\)', onclick)]
                if nums and max(nums) > max_seen:
                    return item
            if any(flag in class_name for flag in ('next', 'more', 'lastpage', 'nextpage')):
                return item
        return None

    def _current_page_number(self) -> int | None:
        current = self._first_visible(self.page, ['css:div.pagepicker li.current a', 'css:div.pagepicker li.current'])
        if current is None:
            return None
        text = self._normalize_cell_text(self._element_text(current))
        return int(text) if text.isdigit() else None

    def _find_numeric_page_link(self, target_page: int) -> Any | None:
        target = str(target_page)
        for item in self._eles(self.page, 'css:div.pagepicker li a'):
            if not self._is_displayed(item):
                continue
            text = self._normalize_cell_text(self._element_text(item))
            onclick = str(item.attr('onclick') or '')
            if text == target or f'pageTo({target_page})' in onclick:
                if not self._is_disabled(item):
                    return item
        return None

    def _is_disabled(self, item: Any) -> bool:
        class_name = str(item.attr("class") or "").lower()
        disabled = str(item.attr("disabled") or "").lower()
        aria_disabled = str(item.attr("aria-disabled") or "").lower()
        if disabled in {"disabled", "true"} or aria_disabled == "true":
            return True
        if any(flag in class_name for flag in ("disabled", "layui-disabled", "page-disabled")):
            return True
        with suppress(Exception):
            if not item.states.is_enabled:
                return True
        return False

    def _wait_after_navigation(self, before_url: str) -> None:
        with suppress(Exception):
            self.page.wait.url_change(before_url, exclude=True, timeout=self.config.default_timeout_seconds)
        wait_for_stability(self.page)

    def _wait_for_page_turn(self, before_signature: str) -> bool:
        end_time = time.perf_counter() + self.config.default_timeout_seconds
        while time.perf_counter() < end_time:
            with suppress(Exception):
                self.page.wait.doc_loaded(timeout=0.6)
            wait_for_stability(self.page, min_ms=120, max_ms=260)
            current_signature = self._page_signature()
            if current_signature and current_signature != before_signature:
                return True
            time.sleep(0.15)
        return False

    def _page_signature(self) -> str:
        rows = self._get_data_rows()[:3]
        tokens = [self.page.url]
        for row in rows:
            tokens.extend(self._extract_row_texts(row)[:3])
        return ' || '.join(token for token in tokens if token)

    @staticmethod
    def _normalize_cell_text(text: str) -> str:
        parts = [line.strip() for line in str(text).splitlines()]
        parts = [part for part in parts if part]
        return ' '.join(parts)

    @staticmethod
    def _normalize_company_name(text: str) -> str:
        text = text.strip()
        text = re.sub(r"\s+", "", text)
        return text

    @staticmethod
    def _looks_like_offer_row(cell_texts: list[str]) -> bool:
        if len(cell_texts) < 5:
            return False
        joined = ' '.join(cell_texts)
        if '型号' in joined and '厂商' in joined:
            return False
        return any(keyword in joined for keyword in COMPANY_KEYWORDS) and bool(re.search(r"\d{2}-\d{2}|\d+", joined))

    @staticmethod
    def _element_text(element: Any | None) -> str:
        if not element:
            return ""
        for attr in ('text', 'raw_text'):
            value = getattr(element, attr, '')
            if isinstance(value, str) and value.strip():
                return value.strip()
        return ''

    @staticmethod
    def _is_displayed(element: Any) -> bool:
        if not element:
            return False
        with suppress(Exception):
            return bool(element.states.is_displayed)
        return False

    @staticmethod
    def _eles(scope: Any, selector: str) -> list[Any]:
        selectors = [part.strip() for part in selector.split(',') if part.strip()]
        items: list[Any] = []
        for single in selectors:
            with suppress(Exception):
                items.extend([item for item in scope.eles(single, timeout=0.4) if item])
        return items

    @classmethod
    def _first_visible(cls, scope: Any, selectors: list[str]) -> Any | None:
        for selector in selectors:
            for item in cls._eles(scope, selector):
                if cls._is_displayed(item):
                    return item
        return None


def dump_debug_payload(path: Path, payload: dict) -> None:
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding='utf-8')
