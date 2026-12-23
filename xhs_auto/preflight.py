from __future__ import annotations

import platform
import sys

from .browser import connect_local_chrome, prepare_background_browser
from .config import Settings
from .draft import open_publish_page
from .parser import ensure_parser_api
from .prompt_loader import load_prompt
from .watermark import ensure_dark_watermark_tool


def run_preflight() -> None:
    """Check the minimum environment required before a real run.

    Image generation is not checked here: it is done by the Agent with the
    built-in image model, not by any backend this script can probe.
    """
    settings = Settings.from_env()
    parser_process = None
    try:
        print("[预检 1/6] 检查系统与 Python...", flush=True)
        print(f"✅ 系统：{platform.system()} {platform.release()}", flush=True)
        print(f"✅ Python：{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}", flush=True)
        if sys.version_info < (3, 10):
            raise RuntimeError("需要 Python 3.10 或更高版本。")

        print("[预检 2/6] 检查提示词文件...", flush=True)
        load_prompt(settings.rewrite_prompt_file)
        load_prompt(settings.image_prompt_file)
        print("✅ 文案与图片提示词文件可用。", flush=True)

        print("[预检 3/6] 检查暗水印清理工具...", flush=True)
        ensure_dark_watermark_tool()

        print("[预检 4/6] 检查笔记解析服务...", flush=True)
        parser_process = ensure_parser_api(settings)
        print("✅ 笔记解析服务可用。", flush=True)

        print(f"[预检 5/6] 连接本机 Chrome（{settings.chrome_debug}）...", flush=True)
        driver = connect_local_chrome(settings)
        prepare_background_browser(driver)
        print("✅ 本机 Chrome 连接成功；本次运行的全部读写都走这个浏览器。", flush=True)

        print("[预检 6/6] 检查小红书创作者中心登录状态...", flush=True)
        open_publish_page(driver)
        print("✅ 小红书创作者中心已登录，可进入图文发布页。", flush=True)

        print("\n✅ 启动前预检全部通过。", flush=True)
    finally:
        if parser_process is not None and parser_process.poll() is None:
            parser_process.terminate()
