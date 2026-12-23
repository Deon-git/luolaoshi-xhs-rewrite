from __future__ import annotations

import re
from pathlib import Path


PLACEHOLDER_RE = re.compile(r"\{\{([a-zA-Z0-9_]+)\}\}")


def load_prompt(path: Path) -> str:
    prompt_path = Path(path)
    if not prompt_path.is_file():
        raise FileNotFoundError(f"提示词文件不存在：{prompt_path.name}")
    text = prompt_path.read_text(encoding="utf-8").strip()
    if not text:
        raise RuntimeError(f"提示词文件为空：{prompt_path.name}")
    return text


def render_prompt(template: str, values: dict[str, object]) -> str:
    rendered = str(template)
    for key, value in values.items():
        rendered = rendered.replace("{{" + key + "}}", str(value or ""))

    unresolved = sorted(set(PLACEHOLDER_RE.findall(rendered)))
    if unresolved:
        names = ", ".join(unresolved)
        raise RuntimeError(f"提示词中存在未识别占位符：{names}")
    return rendered
