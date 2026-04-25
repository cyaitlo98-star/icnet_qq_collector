from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import datetime


@dataclass
class CompanyRecord:
    query_part_no: str
    page_no: int
    row_no: int
    company_name: str = ""
    company_badges: str = ""
    part_no: str = ""
    manufacturer: str = ""
    lot_no: str = ""
    quantity: str = ""
    package: str = ""
    warehouse: str = ""
    description: str = ""
    date_text: str = ""
    qq_number: str = ""
    qq_source: str = ""
    capture_status: str = "pending"
    capture_time: str = ""
    remark: str = ""
    raw_row_text: str = ""

    def mark_result(self, qq_number: str, qq_source: str, status: str, remark: str = "") -> None:
        self.qq_number = qq_number
        self.qq_source = qq_source
        self.capture_status = status
        self.capture_time = datetime.now().isoformat(timespec="seconds")
        self.remark = remark

    def to_dict(self) -> dict[str, str]:
        return asdict(self)


@dataclass
class HoverProbeResult:
    qq_number: str = ""
    source: str = ""
    remark: str = ""
    screenshot_path: str = ""

    @property
    def ok(self) -> bool:
        return bool(self.qq_number)
