from __future__ import annotations

import logging
import random
import subprocess
import time
from pathlib import Path


LOGGER = logging.getLogger(__name__)

try:
    import pyautogui
except Exception:  # pragma: no cover - optional dependency at runtime
    pyautogui = None


class DesktopUnavailableError(RuntimeError):
    pass


class DesktopController:
    def __init__(self) -> None:
        if pyautogui is None:
            raise DesktopUnavailableError("pyautogui is not installed")
        pyautogui.FAILSAFE = True
        pyautogui.PAUSE = 0.02

    def activate_chrome(self) -> None:
        script = 'tell application "Google Chrome" to activate'
        subprocess.run(["osascript", "-e", script], check=True)
        self.sleep(0.8, 1.4)

    def open_url(self, url: str) -> None:
        safe_url = url.replace('"', "%22")
        script = (
            'tell application "Google Chrome"\n'
            "activate\n"
            'if (count of windows) = 0 then error "No existing Google Chrome window is available."\n'
            f'set URL of active tab of front window to "{safe_url}"\n'
            "end tell"
        )
        subprocess.run(["osascript", "-e", script], check=True)
        self.sleep(1.8, 2.8)

    def activate_existing_tab_containing(self, url_fragment: str) -> bool:
        safe_fragment = url_fragment.replace('"', '\\"')
        script = f'''
        tell application "Google Chrome"
            repeat with w in windows
                set tabIndex to 0
                repeat with t in tabs of w
                    set tabIndex to tabIndex + 1
                    if URL of t contains "{safe_fragment}" then
                        set active tab index of w to tabIndex
                        set index of w to 1
                        activate
                        return true
                    end if
                end repeat
            end repeat
            return false
        end tell
        '''
        completed = subprocess.run(["osascript", "-e", script], check=True, capture_output=True, text=True)
        found = completed.stdout.strip().lower() == "true"
        if found:
            self.sleep(0.8, 1.2)
        return found

    def activate_existing_icnet_working_tab(self) -> bool:
        script = '''
        tell application "Google Chrome"
            repeat with w in windows
                set tabIndex to 0
                repeat with t in tabs of w
                    set tabIndex to tabIndex + 1
                    set tabUrl to URL of t
                    if ((tabUrl starts with "https://ic.net.cn" or tabUrl starts with "https://www.ic.net.cn") and tabUrl does not contain "/login" and tabUrl does not contain "login.php") then
                        set active tab index of w to tabIndex
                        set index of w to 1
                        activate
                        return true
                    end if
                end repeat
            end repeat
            return false
        end tell
        '''
        completed = subprocess.run(["osascript", "-e", script], check=True, capture_output=True, text=True)
        found = completed.stdout.strip().lower() == "true"
        if found:
            self.sleep(0.8, 1.2)
        return found

    def current_tab_url(self) -> str:
        script = 'tell application "Google Chrome" to get URL of active tab of front window'
        completed = subprocess.run(["osascript", "-e", script], check=True, capture_output=True, text=True)
        return completed.stdout.strip()

    def front_window_bounds(self) -> tuple[int, int, int, int]:
        script = 'tell application "Google Chrome" to get bounds of front window'
        completed = subprocess.run(["osascript", "-e", script], check=True, capture_output=True, text=True)
        parts = [item.strip() for item in completed.stdout.strip().split(",") if item.strip()]
        if len(parts) != 4:
            raise DesktopUnavailableError(f"Unexpected Chrome window bounds: {completed.stdout!r}")
        left, top, right, bottom = (int(part) for part in parts)
        return left, top, right, bottom

    def screen_size(self) -> tuple[int, int]:
        size = pyautogui.size()
        return int(size.width), int(size.height)

    def screenshot(self, output_path: Path, region: tuple[int, int, int, int] | None = None) -> Path:
        output_path.parent.mkdir(parents=True, exist_ok=True)
        if region is not None:
            try:
                image = pyautogui.screenshot(region=region)
                image.save(output_path)
                return output_path
            except Exception as exc:
                LOGGER.warning("pyautogui region screenshot failed, falling back to screencapture: %s", exc)
        cmd = ["screencapture", "-x"]
        if region is not None:
            x, y, width, height = region
            cmd.extend(["-R", f"{x},{y},{width},{height}"])
        cmd.append(str(output_path))
        try:
            subprocess.run(cmd, check=True, capture_output=True, text=True)
            return output_path
        except subprocess.CalledProcessError as exc:
            LOGGER.warning("screencapture failed, falling back to pyautogui screenshot: %s", exc.stderr or exc)
        try:
            if region is None:
                image = pyautogui.screenshot()
            else:
                image = pyautogui.screenshot(region=region)
            image.save(output_path)
            return output_path
        except Exception as exc:
            raise DesktopUnavailableError(
                "Screen capture failed. Grant Screen Recording permission to Terminal/Python and retry."
            ) from exc

    def hotkey(self, *keys: str) -> None:
        pyautogui.hotkey(*keys)

    def press(self, key: str) -> None:
        pyautogui.press(key)

    def human_type_text(self, text: str, min_interval: float = 0.08, max_interval: float = 0.21) -> None:
        for char in text:
            pyautogui.write(char, interval=random.uniform(min_interval, max_interval))
            if random.random() < 0.08:
                self.sleep(0.03, 0.10)

    def human_move_to(self, x: int, y: int, duration: float | None = None) -> None:
        if duration is None:
            duration = random.uniform(0.28, 0.72)
        pyautogui.moveTo(x, y, duration=duration, tween=pyautogui.easeInOutQuad)

    def human_hover_point(self, x: int, y: int) -> None:
        self.human_move_to(x, y)
        self.sleep(0.15, 0.40)

    def click(self, x: int | None = None, y: int | None = None) -> None:
        if x is not None and y is not None:
            self.human_move_to(x, y)
        pyautogui.click()
        self.sleep(0.15, 0.35)

    def move_wheel(self, clicks: int) -> None:
        pyautogui.scroll(clicks)
        self.sleep(0.18, 0.40)

    @staticmethod
    def sleep(min_seconds: float, max_seconds: float) -> None:
        time.sleep(random.uniform(min_seconds, max_seconds))
