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
        self._prefer_icnet_tab(page)
        return BrowserBundle(page=page, owns_browser=False)

    def _prefer_icnet_tab(self, page: ChromiumPage) -> None:
        preferred_tab = None
        fallback_tab = None
        for tab_id in getattr(page, 'tab_ids', []):
            with suppress(Exception):
                tab = page.get_tab(tab_id)
                url = str(getattr(tab, 'url', '') or '')
                if not url:
                    continue
                if self.config.site.is_search_results_url(url):
                    preferred_tab = tab
                    break
                if self.config.site.is_icnet_url(url) and fallback_tab is None:
                    fallback_tab = tab
        target = preferred_tab or fallback_tab
        if target is None:
            return
        with suppress(Exception):
            target.set.activate()
        with suppress(Exception):
            page.get_tab(target.tab_id)
