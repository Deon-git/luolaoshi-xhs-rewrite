"""Turn raw generated panels into Xiaohongshu-ready 3:4 images with titles.

The image model cannot render Chinese reliably, so every panel is generated
text-free and the headline is drawn here with a real font.

Layout is chosen per run in titles.json - see xhs_auto/layout.py:

    [{"top": "...", "bottom": "..."}]                       two-panel (legacy)
    {"layout": "dual",   "items": [{"top": "...", "bottom": "..."}]}
    {"layout": "single", "items": [{"text": "...", "at": "top|center|bottom"}]}

Convention
    <run>/generated/raw_01.png, raw_02.png ...     raw model output, in order
    <run>/titles.json                              layout + headline texts
    <run>/generated/note_image_01.jpg ...          final 1080x1440 JPEGs

Usage
    python scripts/compose_titles.py --run "<run dir>"
    python scripts/compose_titles.py --run "<run dir>" --no-text
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from xhs_auto.layout import DUAL, load_layout, title_anchors  # noqa: E402

W, H = 1080, 1440
SIZE = (W, H)
FONT_CANDIDATES = (
    "C:/Windows/Fonts/msyhbd.ttc",
    "C:/Windows/Fonts/simhei.ttf",
    "C:/Windows/Fonts/msyh.ttc",
)
MAX_TEXT_WIDTH = int(W * 0.86)


def pick_font() -> str:
    for candidate in FONT_CANDIDATES:
        if Path(candidate).is_file():
            return candidate
    raise SystemExit("找不到中文字体：需要 msyhbd.ttc / simhei.ttf / msyh.ttc 之一。")


def fit_font(text: str, path: str) -> ImageFont.FreeTypeFont:
    size = min(132, int(MAX_TEXT_WIDTH / max(1, len(text))))
    return ImageFont.truetype(path, max(62, size))


def find_divider(image: Image.Image) -> float:
    """Locate the thick horizontal rule between the two panels."""
    small = image.convert("L").resize((120, 160))
    pixels = small.load()
    best_ratio, best_row = 0.0, None
    for row in range(int(160 * 0.30), int(160 * 0.72)):
        dark = sum(1 for col in range(120) if pixels[col, row] < 120) / 120
        if dark > best_ratio:
            best_ratio, best_row = dark, row
    if best_row is None or best_ratio < 0.7:
        return 0.5
    return best_row / 160


def strip_corner_mark(image: Image.Image) -> Image.Image:
    """Cover the model's bottom-right 'AI generated' corner mark with neighbours."""
    x0, x1 = int(W * 0.82), W
    y0, y1 = int(H * 0.950), H
    height = y1 - y0
    patch = image.crop((x0, y0 - height - 4, x1, y0 - 4))
    image.paste(patch, (x0, y0))
    return image


def draw_title(draw: ImageDraw.ImageDraw, text: str, center_ratio: float, font_path: str) -> None:
    if not text:
        return
    font = fit_font(text, font_path)
    left, top, right, bottom = draw.textbbox((0, 0), text, font=font)
    x = (W - (right - left)) / 2 - left
    y = center_ratio * H - (bottom - top) / 2 - top
    draw.text((x, y), text, font=font, fill=(26, 26, 26))


def main() -> int:
    parser = argparse.ArgumentParser(description="合成 1080x1440 图文（含中文标题）")
    parser.add_argument("--run", default=".", help="运行目录，默认当前目录")
    parser.add_argument("--titles", default="", help="titles.json 路径，默认 <run>/titles.json")
    parser.add_argument("--no-text", action="store_true", help="只缩放与去角标，不叠任何文字")
    args = parser.parse_args()

    run_dir = Path(args.run).expanduser().resolve()
    generated = run_dir / "generated"
    raws = sorted(generated.glob("raw_*.png")) + sorted(generated.glob("raw_*.jpg"))
    if not raws:
        print(f"error: {generated} 下没有 raw_01.png 之类的原始生图", file=sys.stderr)
        return 2

    mode, plan = load_layout(run_dir)
    if not args.no_text and len(plan) < len(raws):
        print(
            f"error: 生图 {len(raws)} 张，但 titles.json 只有 {len(plan)} 条；"
            "补全后再跑，或用 --no-text 跳过标题",
            file=sys.stderr,
        )
        return 2

    font_path = pick_font()
    for index, source in enumerate(raws, 1):
        image = Image.open(source).convert("RGB").resize(SIZE, Image.LANCZOS)
        image = strip_corner_mark(image)
        if not args.no_text:
            divider = find_divider(image) if mode == DUAL else 0.5
            draw = ImageDraw.Draw(image)
            for text, anchor in title_anchors(mode, plan[index - 1], divider):
                draw_title(draw, text, anchor, font_path)
        target = generated / f"note_image_{index:02d}.jpg"
        image.save(target, "JPEG", quality=93, optimize=True)
        print(f"✅ {target.name}  {image.size}  {target.stat().st_size // 1024} KB", flush=True)

    label = "上下双格" if mode == DUAL else "单幅"
    print(f"✅ 完成 {len(raws)} 张（{label}版式；raw_*.png 保留，改字可直接重跑，不必重新生图）。", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
