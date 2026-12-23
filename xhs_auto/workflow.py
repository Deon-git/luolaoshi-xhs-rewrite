"""Two-stage workflow: parse with the user's own Chrome, then save the draft.

Stage 1 (`run_workflow`) only parses the note and downloads every source image.
The Agent then writes `rewritten.json` and produces `generated/note_image_NN.jpg`
with the built-in image model. Stage 2 (`resume_draft_from_run`) cleans the
images, uploads them and parks a draft in the creator center - never publishes.
"""

from __future__ import annotations

import json
import time
from pathlib import Path

from .browser import connect_local_chrome, prepare_background_browser
from .config import Settings
from .draft import save_draft
from .models import RewriteData
from .parser import ensure_parser_api, parse_note
from .privacy import display_path
from .watermark import clear_dark_watermarks


def create_run_dir(output_root: Path) -> Path:
    stamp = time.strftime("%Y%m%d-%H%M%S")
    run_dir = Path(output_root) / stamp
    counter = 1
    while run_dir.exists():
        counter += 1
        run_dir = Path(output_root) / f"{stamp}-{counter}"
    for child in ("source", "generated"):
        (run_dir / child).mkdir(parents=True, exist_ok=True)
    return run_dir


def _load_rewritten(run_dir: Path) -> RewriteData:
    rewritten_path = run_dir / "rewritten.json"
    if not rewritten_path.is_file():
        raise FileNotFoundError("恢复草稿失败：运行目录缺少 rewritten.json。")
    payload = json.loads(rewritten_path.read_text(encoding="utf-8"))
    rewritten = RewriteData(
        title=str(payload.get("title") or "").strip(),
        body=str(payload.get("body") or "").strip(),
        tags=[str(item).strip().strip("#") for item in (payload.get("tags") or []) if str(item).strip()][:10],
    )
    if not rewritten.title:
        raise RuntimeError("恢复草稿失败：rewritten.json 缺少标题。")
    return rewritten


def resume_draft_from_run(run_dir: Path) -> Path:
    settings = Settings.from_env()
    run_dir = Path(run_dir).expanduser().resolve()
    rewritten = _load_rewritten(run_dir)

    generated = sorted((run_dir / "generated").glob("note_image_*.jpg"))
    if not generated:
        raise FileNotFoundError("恢复草稿失败：运行目录没有已生成图片。")
    cleaned_dir = run_dir / "clean"
    cleaned = sorted(cleaned_dir.glob("note_image_*.jpg"))
    if len(cleaned) != len(generated):
        cleaned = clear_dark_watermarks(generated, cleaned_dir)

    print(f"[恢复草稿] 复用 {len(generated)} 张已生成图片，不重新解析、不重新改写、不重新生图。", flush=True)
    driver = connect_local_chrome(settings)
    prepare_background_browser(driver)
    if not save_draft(driver, cleaned, rewritten):
        raise RuntimeError("恢复草稿没有得到明确成功状态。")

    state_path = run_dir / "run_state.json"
    state_data: dict = {}
    if state_path.is_file():
        try:
            state_data = json.loads(state_path.read_text(encoding="utf-8"))
        except Exception:
            state_data = {}
    state_data.update({
        "title": rewritten.title,
        "image_mode": "external",
        "source_image_count": state_data.get("source_image_count") or len(generated),
        "generated_image_count": len(generated),
        "generated_images": [path.name for path in generated],
        "draft_saved": True,
        "published": False,
        "product_attached": False,
    })
    state_path.write_text(json.dumps(state_data, ensure_ascii=False, indent=2), encoding="utf-8")
    print("✅ 已从现有运行结果恢复并保存草稿；没有重新生图。", flush=True)
    return run_dir


def run_workflow(note_url: str, image_count: int = 0) -> Path:
    """Parse one note through the logged-in browser and stop for the Agent."""
    settings = Settings.from_env()
    run_dir = create_run_dir(settings.output_root)
    parser_process = None
    try:
        print("[1/2] 检查并解析笔记（走已登录的本机 Chrome）...", flush=True)
        parser_process = ensure_parser_api(settings)
        note = parse_note(note_url, run_dir / "source", settings, max_images=image_count)

        (run_dir / "PREPARE_NOTE.txt").write_text(
            "\n".join([
                "本目录已完成解析，等待 Agent 完成改写与生图。",
                "",
                f"笔记 ID：{note.note_id}",
                f"原标题：{note.title}",
                f"原图目录：{display_path(run_dir / 'source', settings.output_root.parent)}",
                f"原图数量：{len(note.source_images)} 张",
                "",
                f"需写入：{display_path(run_dir / 'rewritten.json', settings.output_root.parent)}（title / body / tags）",
                f"需写入：generated/note_image_01.jpg ... 共 {len(note.source_images)} 张，按原顺序",
                f"完成后执行：python main.py --resume-run \"{run_dir}\"",
            ]),
            encoding="utf-8",
        )
        print(f"✅ 已准备到解析阶段：{display_path(run_dir, settings.output_root.parent)}", flush=True)
        print(f"   原图 {len(note.source_images)} 张，等待 rewritten.json 与 generated/ 就绪。", flush=True)
        return run_dir
    finally:
        if parser_process is not None and parser_process.poll() is None:
            parser_process.terminate()
