"""Browser layer: always the user's own Chrome, reached over CDP.

BitBrowser and ChatGPT-web support are gone on purpose. The whole skill shares
one browser session - the one the user started with
`scripts/start_chrome_debug.bat` - because reading a note page and saving a
draft both need that login state.
"""

from __future__ import annotations

import os
import time
from contextlib import contextmanager
from typing import Callable, TypeVar
from urllib.parse import urlparse

import requests
from selenium import webdriver
from selenium.webdriver.chrome.options import Options

from .config import Settings

T = TypeVar("T")
PROXY_ENV_KEYS = (
    "HTTP_PROXY",
    "HTTPS_PROXY",
    "ALL_PROXY",
    "http_proxy",
    "https_proxy",
    "all_proxy",
)


@contextmanager
def _direct_loopback_connection():
    """Keep Agent-injected proxies away from the local ChromeDriver handshake."""
    previous = {key: os.environ.get(key) for key in (*PROXY_ENV_KEYS, "NO_PROXY", "no_proxy")}
    no_proxy_items = ["127.0.0.1", "localhost", "::1"]
    for key in ("NO_PROXY", "no_proxy"):
        existing = [item.strip() for item in os.environ.get(key, "").split(",") if item.strip()]
        os.environ[key] = ",".join(dict.fromkeys([*existing, *no_proxy_items]))
    for key in PROXY_ENV_KEYS:
        os.environ.pop(key, None)
    try:
        yield
    finally:
        for key, value in previous.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value


def wait_until(predicate: Callable[[], T | None], timeout: int, message: str, interval: float = 0.5) -> T:
    deadline = time.time() + timeout
    last_error: Exception | None = None
    while time.time() < deadline:
        try:
            result = predicate()
            if result:
                return result
        except Exception as exc:
            last_error = exc
        time.sleep(interval)
    suffix = f" 最后错误：{last_error}" if last_error else ""
    raise TimeoutError(message + suffix)


def normalize_debug_address(raw: str) -> str:
    """Accept http://host:port or host:port and return the CDP debugger address."""
    value = str(raw or "").strip().rstrip("/")
    if not value:
        return ""
    if "://" in value:
        parsed = urlparse(value)
        host = parsed.hostname or "127.0.0.1"
        port = parsed.port or 9222
        return f"{host}:{port}"
    return value


def connect_local_chrome(settings: Settings) -> webdriver.Chrome:
    """Attach Selenium to the user's Chrome that exposes a CDP port.

    Start that Chrome with scripts/start_chrome_debug.bat and log in to the
    Xiaohongshu creator center once; the dedicated profile keeps the session for
    later runs. Never launch a browser from here - a Chrome started inside an
    Agent command gets killed when the command ends.
    """
    address = normalize_debug_address(settings.chrome_debug)
    if not address:
        raise RuntimeError("未配置本机 Chrome 调试地址（XHS_CHROME_DEBUG）。")
    host, _, port = address.partition(":")
    try:
        with requests.Session() as session:
            session.trust_env = False
            version = session.get(f"http://{host}:{port or 9222}/json/version", timeout=5)
        version.raise_for_status()
    except requests.RequestException as exc:
        raise RuntimeError(
            "连不上本机 Chrome 调试端口。请先双击 scripts/start_chrome_debug.bat "
            "（或手动用 --remote-debugging-port=9222 启动 Chrome），并在该窗口登录小红书创作者中心。"
        ) from exc

    options = Options()
    options.add_experimental_option("debuggerAddress", address)
    with _direct_loopback_connection():
        return webdriver.Chrome(options=options)


def prepare_background_browser(driver: webdriver.Chrome) -> None:
    try:
        driver.set_window_size(1440, 1000)
        driver.minimize_window()
        print("✅ 浏览器已切到后台自动化模式。", flush=True)
    except Exception:
        pass
