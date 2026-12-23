from __future__ import annotations

import hashlib
import os
import platform
import shutil
import subprocess
import tempfile
import urllib.request
import zipfile
from pathlib import Path

from PIL import Image


WMR_VERSION = "v1.16.11"
WMR_RELEASE_BASE = (
    "https://github.com/froggeric/gemini-watermark-and-synthid-remover/releases/download/"
    f"{WMR_VERSION}"
)
WMR_RELEASES = {
    ("Darwin", "arm64"): (
        "wmr-macos-arm64.zip",
        "12b01c3d34ab88492f8e80a8c4c0ee27cca6d97b792b012abf96f57f825d42b5",
    ),
    ("Darwin", "x86_64"): (
        "wmr-macos-x86_64.zip",
        "3e582a697372bb222ab69f178e4134d5396e3824f4fb719308530fff444b9dcb",
    ),
    ("Windows", "AMD64"): (
        "wmr-windows-x86_64.zip",
        "586b9b972293c7ef3dcb72155f929ae1770aa9eccd9de4479a3138cac09a9a02",
    ),
}


def download_wmr() -> Path:
    release = WMR_RELEASES.get((platform.system(), platform.machine()))
    if not release:
        raise FileNotFoundError("当前系统不支持自动准备暗水印清理工具，请通过 XHS_WMR_PATH 指定。")

    archive_name, expected_sha256 = release
    executable_name = "wmr.exe" if os.name == "nt" else "wmr"
    target_dir = Path(__file__).resolve().parents[1] / "cache" / "wmr" / WMR_VERSION
    target = target_dir / executable_name
    if target.is_file():
        return target

    target_dir.mkdir(parents=True, exist_ok=True)
    print("首次运行，正在准备暗水印清理工具（约 55–69 MB）...", flush=True)
    with tempfile.TemporaryDirectory(prefix="xhs-wmr-") as temp_dir:
        archive = Path(temp_dir) / archive_name
        urllib.request.urlretrieve(f"{WMR_RELEASE_BASE}/{archive_name}", archive)
        digest = hashlib.sha256(archive.read_bytes()).hexdigest()
        if digest != expected_sha256:
            raise RuntimeError("暗水印清理工具下载校验失败。")

        with zipfile.ZipFile(archive) as package:
            member = next(
                (name for name in package.namelist() if Path(name).name == executable_name),
                None,
            )
            if not member:
                raise RuntimeError("暗水印清理工具安装包内容不完整。")
            with package.open(member) as source, target.open("wb") as destination:
                shutil.copyfileobj(source, destination)

    if os.name != "nt":
        target.chmod(0o755)
    print("✅ 暗水印清理工具已准备完成。", flush=True)
    return target


def find_wmr() -> Path:
    configured = str(os.getenv("XHS_WMR_PATH") or "").strip()
    if configured:
        path = Path(configured).expanduser()
        if path.is_file():
            return path
        raise FileNotFoundError("配置的暗水印清理工具不可用。")

    found = shutil.which("wmr")
    if found:
        return Path(found)

    names = ("wmr.exe", "wmr") if os.name == "nt" else ("wmr",)
    candidates = []
    for name in names:
        candidates.extend((
            Path.home() / ".local" / "bin" / name,
            Path.home() / "bin" / name,
        ))
    for candidate in candidates:
        if candidate.is_file():
            return candidate

    return download_wmr()


def ensure_dark_watermark_tool() -> Path:
    path = find_wmr()
    print("✅ 暗水印清理工具可用。", flush=True)
    return path


def clear_dark_watermarks(images: list[Path], output_dir: Path) -> list[Path]:
    if not images:
        return []

    wmr = find_wmr()
    output_dir.mkdir(parents=True, exist_ok=True)
    cleaned: list[Path] = []
    total = len(images)

    print(f"[清除暗水印] 共 {total} 张图片，开始处理。", flush=True)
    for index, image in enumerate(images, 1):
        source = Path(image)
        if not source.is_file():
            raise FileNotFoundError(f"第 {index}/{total} 张待处理图片不存在。")

        output = output_dir / source.name
        print(f"🧹 正在清除第 {index}/{total} 张图片暗水印...", flush=True)

        # wmr 在 Windows 上遇到非 ASCII 路径会 abort（0xC0000409 栈溢出），
        # 所以统一走纯 ASCII 的临时目录中转，处理完再搬回目标位置。
        with tempfile.TemporaryDirectory(prefix="xhs-wmr-run-") as relay_dir:
            relay_in = Path(relay_dir) / f"in_{index:02d}{source.suffix or '.img'}"
            relay_out = Path(relay_dir) / f"out_{index:02d}{source.suffix or '.img'}"
            shutil.copyfile(source, relay_in)

            result = subprocess.run(
                [
                    str(wmr),
                    "metadata",
                    str(relay_in),
                    "--strip-all",
                    "--no-update-check",
                    "--no-progress",
                    "-o",
                    str(relay_out),
                ],
                capture_output=True,
                text=True,
                check=False,
            )
            if result.returncode != 0 or not relay_out.is_file():
                raise RuntimeError(f"第 {index}/{total} 张图片暗水印清除失败。")
            shutil.copyfile(relay_out, output)

        try:
            with Image.open(output) as verified:
                verified.verify()
        except Exception as exc:
            output.unlink(missing_ok=True)
            raise RuntimeError(f"第 {index}/{total} 张图片清除暗水印后校验失败。") from exc

        cleaned.append(output)
        print(f"✅ 第 {index}/{total} 张图片暗水印已清除。", flush=True)

    print(f"✅ 暗水印清除完成：{len(cleaned)}/{total} 张。", flush=True)
    return cleaned
