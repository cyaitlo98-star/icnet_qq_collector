from __future__ import annotations

import logging
from dataclasses import dataclass
from pathlib import Path

from .browser import BrowserManager
from .config import RuntimeConfig
from .extractor import IcNetExtractor
from .schemas import CompanyRecord


LOGGER = logging.getLogger(__name__)


@dataclass
class PipelineResult:
    records: list[CompanyRecord]
    csv_path: Path | None = None


class CollectorPipeline:
    def __init__(self, config: RuntimeConfig):
        self.config = config

    def run(self, part_no: str, export: bool = True) -> PipelineResult:
        browser = BrowserManager(self.config).open()
        try:
            extractor = IcNetExtractor(self.config, browser.page)
            csv_path = extractor.export([], part_no=part_no) if export else None
            records = extractor.collect(part_no=part_no, max_pages=self.config.max_pages, csv_path=csv_path)
            if not export:
                return PipelineResult(records=records)
            csv_path = extractor.export(records, part_no=part_no, csv_path=csv_path)
            LOGGER.info("Exported CSV: %s", csv_path)
            return PipelineResult(records=records, csv_path=csv_path)
        finally:
            browser.close()
