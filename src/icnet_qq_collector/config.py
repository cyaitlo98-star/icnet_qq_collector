from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlparse


PROJECT_ROOT = Path(__file__).resolve().parents[2]


@dataclass
class SiteConfig:
    base_url: str = "https://ic.net.cn"
    search_url_template: str | None = None
    allowed_hosts: tuple[str, ...] = ("ic.net.cn", "www.ic.net.cn")
    login_hosts: tuple[str, ...] = ("member.ic.net.cn",)
    search_input_candidates: list[str] = field(
        default_factory=lambda: [
            "css:input.head_searchInput",
            "css:input[placeholder*='型号或参数']",
            "css:input[placeholder*='型号']",
            "css:input[name='keyword']",
            "css:input[name='wd']",
            "css:input[placeholder*='搜索']",
            "css:input[type='text']",
        ]
    )
    search_button_candidates: list[str] = field(
        default_factory=lambda: [
            "css:input.search_bigbtn[value='查型号']",
            "css:input.search_bigbtn",
            "xpath://input[@type='button' and contains(@value, '查型号')]",
            "xpath://button[contains(normalize-space(.), '查询')]",
            "css:input[value='查询']",
            "css:.search-btn",
            "css:button[type='submit']",
        ]
    )
    table_candidates: list[str] = field(
        default_factory=lambda: [
            "css:table[width='100%']",
            "css:table",
            "css:.result-table",
            "css:.list-table",
            "css:.offer-list",
            "css:.mianTable",
        ]
    )
    row_candidates: list[str] = field(
        default_factory=lambda: [
            "css:tbody > tr",
            "css:tr",
        ]
    )
    company_name_candidates: list[str] = field(
        default_factory=lambda: [
            "css:a[href*='company']",
            "css:a[href*='shop']",
            "css:a[href*='compro']",
            "css:.company",
            "css:.supplier-name",
            "css:td:nth-child(1) a",
            "css:td:nth-child(2) a",
        ]
    )
    qq_icon_candidates: list[str] = field(
        default_factory=lambda: [
            "css:img[src*='qq']",
            "css:img[src*='QQ']",
            "css:img[alt*='QQ']",
            "css:img[title*='QQ']",
            "css:a[title*='QQ']",
            "css:a[onclick*='qq']",
            "css:[class*='qq']",
            "xpath:.//*[contains(@title, 'QQ') or contains(@class, 'qq') or contains(@src, 'qq') or contains(@alt, 'QQ') or contains(@onclick, 'qq')]",
        ]
    )
    tooltip_candidates: list[str] = field(
        default_factory=lambda: [
            "css:.layui-layer-content",
            "css:.tooltip",
            "css:.qtip-content",
            "css:.popover",
            "css:.tippy-box",
            "css:[role='tooltip']",
            "css:.tips",
            "css:.qq-tip",
        ]
    )
    next_page_candidates: list[str] = field(
        default_factory=lambda: [
            "xpath://a[contains(normalize-space(.), '下一页')]",
            "xpath://button[contains(normalize-space(.), '下一页')]",
            "css:a.next",
            "css:.pagination a.next",
            "css:.page a.next",
        ]
    )

    def is_icnet_url(self, url: str) -> bool:
        host = urlparse(url).netloc.lower()
        return host in self.allowed_hosts

    def is_login_url(self, url: str) -> bool:
        parsed = urlparse(url)
        host = parsed.netloc.lower()
        path = parsed.path.lower()
        return host in self.login_hosts and ("login" in path or path.endswith("login.php"))

    def is_home_url(self, url: str) -> bool:
        if not self.is_icnet_url(url):
            return False
        return "/search/" not in urlparse(url).path.lower()

    def is_search_results_url(self, url: str, part_no: str = "") -> bool:
        if not self.is_icnet_url(url):
            return False
        path = urlparse(url).path.lower()
        if "/search/" not in path:
            return False
        return not part_no or part_no.lower() in url.lower()


@dataclass
class RuntimeConfig:
    project_root: Path = PROJECT_ROOT
    data_dir: Path = PROJECT_ROOT / "data"
    screenshot_dir: Path = PROJECT_ROOT / "data" / "screenshots"
    output_dir: Path = PROJECT_ROOT / "data" / "output"
    chrome_executable_path: str = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
    chrome_user_data_dir: Path = Path.home() / "Library" / "Application Support" / "Google" / "Chrome"
    automation_user_data_dir: Path = PROJECT_ROOT / ".chrome-profile"
    profile_directory: str = "Default"
    chrome_debug_address: str | None = None
    headless: bool = False
    slow_mo_ms: int = 0
    default_timeout_ms: int = 15000
    hover_wait_ms: int = 1200
    between_rows_min_ms: int = 650
    between_rows_max_ms: int = 1400
    typing_min_ms: int = 90
    typing_max_ms: int = 220
    mouse_min_steps: int = 18
    mouse_max_steps: int = 42
    row_group_tolerance_px: int = 18
    qq_hover_offset_px: int = 110
    qq_icon_left_offset_px: int = 18
    tooltip_region_width_px: int = 480
    tooltip_region_height_px: int = 180
    home_search_region_left_ratio: float = 0.38
    home_search_region_top_ratio: float = 0.16
    home_search_region_width_ratio: float = 0.46
    home_search_region_height_ratio: float = 0.18
    direct_results_region_left_ratio: float = 0.11
    direct_results_region_top_ratio: float = 0.18
    direct_results_region_width_ratio: float = 0.87
    direct_results_region_height_ratio: float = 0.74
    results_region_left_ratio: float = 0.20
    results_region_top_ratio: float = 0.50
    results_region_width_ratio: float = 0.72
    results_region_height_ratio: float = 0.35
    max_pages: int = 0
    max_rows: int = 3
    use_ocr_fallback: bool = True
    save_failed_screenshots: bool = True
    prefer_direct_search_url: bool = False
    site: SiteConfig = field(default_factory=SiteConfig)

    @property
    def default_timeout_seconds(self) -> float:
        return max(self.default_timeout_ms / 1000.0, 1.0)

    @property
    def hover_wait_seconds(self) -> float:
        return max(self.hover_wait_ms / 1000.0, 0.1)

    def ensure_dirs(self) -> None:
        self.screenshot_dir.mkdir(parents=True, exist_ok=True)
        self.output_dir.mkdir(parents=True, exist_ok=True)
        self.automation_user_data_dir.mkdir(parents=True, exist_ok=True)



def load_runtime_config(
    chrome_debug_address: str | None = None, max_pages: int = 0, max_rows: int = 3
) -> RuntimeConfig:
    config = RuntimeConfig(
        chrome_debug_address=chrome_debug_address or os.getenv("ICNET_CHROME_DEBUG_ADDRESS"),
        max_pages=max_pages,
        max_rows=max_rows,
    )
    config.ensure_dirs()
    return config
