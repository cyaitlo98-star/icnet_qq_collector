from __future__ import annotations

from pathlib import Path

from icnet_qq_collector.config import load_runtime_config
from icnet_qq_collector.extractor import IcNetExtractor, _csv_fieldnames, _write_csv
from icnet_qq_collector.schemas import CompanyRecord


class FakeStates:
    def __init__(self, displayed: bool = True, enabled: bool = True):
        self.is_displayed = displayed
        self.is_enabled = enabled


class FakeElement:
    def __init__(
        self,
        text: str = "",
        *,
        raw_text: str | None = None,
        displayed: bool = True,
        enabled: bool = True,
        attrs: dict[str, str] | None = None,
    ):
        self.text = text
        self.raw_text = raw_text if raw_text is not None else text
        self.states = FakeStates(displayed=displayed, enabled=enabled)
        self._attrs = attrs or {}

    def attr(self, name: str):
        return self._attrs.get(name)


class DummyPage:
    def __init__(self, url: str = "https://www.ic.net.cn/search/ICM-42688-P.html"):
        self.url = url


def make_extractor() -> IcNetExtractor:
    config = load_runtime_config(chrome_debug_address="127.0.0.1:9222", max_pages=0, max_rows=3)
    return IcNetExtractor(config, DummyPage())


def test_csv_fieldnames_include_qq_fields():
    fieldnames = _csv_fieldnames()
    assert "company_name" in fieldnames
    assert "qq_number" in fieldnames
    assert "capture_status" in fieldnames
    assert "raw_row_text" in fieldnames


def test_write_csv_persists_records(tmp_path: Path):
    csv_path = tmp_path / "results.csv"
    records = [
        CompanyRecord(
            query_part_no="ICM-42688-P",
            page_no=1,
            row_no=1,
            company_name="深圳市赛尔通科技有限公司",
            qq_number="3573598807",
            qq_source="dom",
            capture_status="success",
        ),
        CompanyRecord(
            query_part_no="ICM-42688-P",
            page_no=1,
            row_no=2,
            company_name="深圳市福田区兄弟行电子销售部",
            qq_number="2858715315",
            qq_source="dom",
            capture_status="success",
        ),
    ]

    _write_csv(csv_path, records)

    content = csv_path.read_text(encoding="utf-8-sig")
    assert "深圳市赛尔通科技有限公司" in content
    assert "3573598807" in content
    assert "深圳市福田区兄弟行电子销售部" in content
    assert "2858715315" in content


def test_extract_qqtip_candidates_accepts_dom_tip_text():
    extractor = make_extractor()
    assert extractor._extract_qqtip_candidates("3573598807复制") == ["3573598807"]
    assert extractor._extract_qqtip_candidates("2858715315复制") == ["2858715315"]


def test_extract_qqtip_candidates_rejects_profile_popup_markers():
    extractor = make_extractor()
    assert extractor._extract_qqtip_candidates("企业档案 电话：0755-23900189") == []
    assert extractor._extract_qqtip_candidates("会员年限:4 电话：12345678") == []


def test_current_page_number_reads_current_pagepicker_anchor(monkeypatch):
    extractor = make_extractor()

    monkeypatch.setattr(
        extractor,
        "_first_visible",
        lambda scope, selectors: FakeElement(text="3", displayed=True),
    )

    assert extractor._current_page_number() == 3


def test_max_visible_page_number_uses_displayed_numeric_items(monkeypatch):
    extractor = make_extractor()
    items = [
        FakeElement(text="1", displayed=True),
        FakeElement(text="2", displayed=True),
        FakeElement(text="10", displayed=True),
        FakeElement(text="", displayed=True),
        FakeElement(text="9", displayed=False),
    ]

    monkeypatch.setattr(extractor, "_eles", lambda scope, selector: items)

    assert extractor._max_visible_page_number() == 10


def test_find_numeric_page_link_matches_text_or_onclick(monkeypatch):
    extractor = make_extractor()
    items = [
        FakeElement(text="8", displayed=True, attrs={"onclick": "javascript:pageTo(8)"}),
        FakeElement(text="9", displayed=True, attrs={"onclick": "javascript:pageTo(9)"}),
    ]

    monkeypatch.setattr(extractor, "_eles", lambda scope, selector: items)
    monkeypatch.setattr(extractor, "_is_displayed", lambda item: item.states.is_displayed)
    monkeypatch.setattr(extractor, "_is_disabled", lambda item: False)

    found = extractor._find_numeric_page_link(9)
    assert found is items[1]


def test_build_results_page_url_builds_page_one_and_page_n():
    extractor = make_extractor()
    assert extractor._build_results_page_url("ICM-42688-P", 1) == "https://www.ic.net.cn/search/ICM-42688-P.html"
    assert extractor._build_results_page_url("ICM-42688-P", 9) == "https://www.ic.net.cn/search/ICM-42688-P.html?page=9"


def test_detect_total_pages_uses_visible_numbers_when_no_next_group(monkeypatch):
    extractor = make_extractor()
    monkeypatch.setattr(extractor, "_current_page_number", lambda: 1)
    monkeypatch.setattr(extractor, "_max_visible_page_number", lambda: 10)
    monkeypatch.setattr(extractor, "_find_next_group_button", lambda max_seen: None)

    assert extractor._detect_total_pages() == 10


def test_extract_part_no_prefers_first_token_from_product_box(monkeypatch):
    extractor = make_extractor()
    product_box = FakeElement(text="ICM-42688-P   ICM-42688-P")
    monkeypatch.setattr(extractor, "_first_visible", lambda row, selectors: product_box)

    assert extractor._extract_part_no(object()) == "ICM-42688-P"


def test_text_from_first_skips_hidden_nodes(monkeypatch):
    extractor = make_extractor()
    items = [
        FakeElement(text="hidden", displayed=False),
        FakeElement(text="visible", displayed=True),
    ]
    monkeypatch.setattr(extractor, "_eles", lambda row, selector: items)

    assert extractor._text_from_first(object(), "css:any") == "visible"
