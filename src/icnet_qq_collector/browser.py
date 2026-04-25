from __future__ import annotations

import logging
from contextlib import suppress
from dataclasses import dataclass

from DrissionPage import ChromiumOptions, ChromiumPage

from .config import RuntimeConfig


LOGGER = logging.getLogger(__name__)


@dataclass
class BrowserBundle:
    page: ChromiumPage
    owns_browser: bool

    def close(self) -> None:
        with suppress(Exception):
            if self.owns_browser:
                self.page.quit(timeout=5, force=True, del_data=False)
            else:
                self.page.disconnect()


class BrowserManager:
    def __init__(self, config: RuntimeConfig):
        self.config = config

    def open(self) -> BrowserBundle:
        if not self.config.chrome_debug_address:
            raise RuntimeError(
                "Drission mode only supports attaching to an existing logged-in Chrome session. "
                "Start Chrome with remote debugging enabled, then pass --chrome-debug-address "
                "127.0.0.1:9222 or set ICNET_CHROME_DEBUG_ADDRESS."
            )

        LOGGER.info("Attaching to existing Chrome via DrissionPage: %s", self.config.chrome_debug_address)
        opts = ChromiumOptions(read_file=False)
        opts.set_address(self.config.chrome_debug_address)
        page = ChromiumPage(addr_or_opts=opts)
        return BrowserBundle(page=page, owns_browser=False)
