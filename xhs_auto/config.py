from __future__ import annotations

import os
import sys
from dataclasses import dataclass
from pathlib import Path


def load_env_file(path: Path) -> None:
    """Load simple KEY=VALUE pairs without adding a third-party dotenv dependency."""
    if not path.is_file():
        return
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


def _clean(value: str | None, default: str = "") -> str:
    return str(value or default).strip()


PROJECT_ROOT = Path(__file__).resolve().parent.parent


def _config_path(value: str | None, default_relative: str) -> Path:
    raw = _clean(value)
    path = Path(raw).expanduser() if raw else PROJECT_ROOT / default_relative
    if not path.is_absolute():
        path = PROJECT_ROOT / path
    return path


@dataclass(frozen=True)
class Settings:
    """Only the knobs this skill still uses.

    The upstream project also supported BitBrowser and OpenAI-compatible image
    APIs; both are intentionally gone here - the browser is always the user's
    own Chrome, and images always come from the Agent's image model.
    """

    parser_api: str
    parser_dir: Path | None
    parser_python: str
    rewrite_prompt_file: Path
    image_prompt_file: Path
    output_root: Path
    browser_mode: str
    chrome_debug: str
    chrome_profile: Path | None

    @classmethod
    def from_env(cls) -> "Settings":
        configured_output = _clean(os.getenv("XHS_OUTPUT_DIR"))
        output_root = (
            Path(configured_output).expanduser()
            if configured_output
            else Path.cwd() / "outputs"
        )
        parser_dir_raw = _clean(os.getenv("XHS_DOWNLOADER_DIR"))
        profile_raw = _clean(os.getenv("XHS_CHROME_PROFILE"))
        return cls(
            parser_api=_clean(
                os.getenv("XHS_DOWNLOADER_API"),
                "http://127.0.0.1:5556/xhs/detail",
            ),
            parser_dir=Path(parser_dir_raw).expanduser() if parser_dir_raw else None,
            parser_python=_clean(os.getenv("XHS_DOWNLOADER_PYTHON"), sys.executable),
            rewrite_prompt_file=_config_path(
                os.getenv("XHS_REWRITE_PROMPT_FILE"),
                "prompts/rewrite_note.txt",
            ),
            image_prompt_file=_config_path(
                os.getenv("XHS_IMAGE_PROMPT_FILE"),
                "prompts/redesign_image.txt",
            ),
            output_root=output_root,
            browser_mode=_clean(os.getenv("XHS_BROWSER_MODE"), "cdp").lower(),
            chrome_debug=_clean(os.getenv("XHS_CHROME_DEBUG"), "http://127.0.0.1:9222"),
            chrome_profile=Path(profile_raw).expanduser() if profile_raw else None,
        )
