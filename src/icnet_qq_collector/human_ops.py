from __future__ import annotations

import random
import time
from contextlib import suppress
from typing import Any



def human_delay(min_ms: int, max_ms: int) -> None:
    time.sleep(random.uniform(min_ms, max_ms) / 1000.0)



def human_scroll_into_view(page: Any, locator: Any) -> None:
    with suppress(Exception):
        locator.scroll.to_see(center=True)
    with suppress(Exception):
        locator.scroll.to_center()
    human_delay(120, 260)



def human_hover(page: Any, locator: Any, min_steps: int = 18, max_steps: int = 42) -> None:
    human_scroll_into_view(page, locator)
    width, height = locator.rect.size
    offset_x = max(width / 2 + random.uniform(-min(width * 0.18, 6), min(width * 0.18, 6)), 1)
    offset_y = max(height / 2 + random.uniform(-min(height * 0.18, 6), min(height * 0.18, 6)), 1)
    duration = random.uniform(max(min_steps / 100.0, 0.18), max(max_steps / 100.0, 0.24))
    page.actions.move_to(locator, offset_x=offset_x, offset_y=offset_y, duration=duration)
    time.sleep(random.uniform(0.08, 0.22))



def human_click(page: Any, locator: Any) -> None:
    human_hover(page, locator)
    time.sleep(random.uniform(0.04, 0.16))
    page.actions.click()
    human_delay(150, 320)



def human_type(page: Any, locator: Any, text: str, min_ms: int = 90, max_ms: int = 220) -> None:
    human_click(page, locator)
    with suppress(Exception):
        locator.clear(by_js=True)
    with suppress(Exception):
        locator.focus()
    for char in text:
        page.actions.type(char)
        human_delay(min_ms, max_ms)
        if random.random() < 0.12:
            human_delay(40, 140)



def wait_for_stability(page: Any, min_ms: int = 600, max_ms: int = 1400) -> None:
    human_delay(min_ms, max_ms)
    with suppress(Exception):
        page.wait.doc_loaded(timeout=5)
    human_delay(150, 320)



def maybe_small_scroll(page: Any) -> None:
    delta = random.randint(120, 320)
    direction = -1 if random.random() < 0.35 else 1
    with suppress(Exception):
        page.actions.scroll(delta_y=direction * delta)
    human_delay(150, 280)
