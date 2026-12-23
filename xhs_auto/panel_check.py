"""Verify generated panels before they are composited into final images.

The model has failure modes that are cheap to catch here and impossible to fix
once the images are uploaded:

  * the headline lands on a dark area - compose_titles.py draws in near-black
    (26,26,26), so a moody panel makes the title unreadable;
  * (dual layout only) no divider - without a real rule across the canvas the
    second headline is dropped at 0.5 and lands on top of the subject.

Measurement note: sample the bands where compose_titles.py actually puts the
text, not the image as a whole. A panel can have a bright paper border and
still be unreadable - one real failure had corners at (227,205,180) while the
lower title band sat at luma 60.

Anchors come from xhs_auto.layout, so the check follows whatever layout the run
asked for. Nothing here assumes two panels.

Kept in the package so `main.py --check-run` and `scripts/check_raw.py` share
exactly one implementation.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from PIL import Image

from .layout import BAND_HALF_HEIGHT, DUAL, load_layout, title_anchors

MIN_TITLE_BAND_LUMA = 180.0
MIN_DIVIDER_RATIO = 0.70
MAX_DIVIDER_POSITION = 0.62
SCAN_WIDTH, SCAN_HEIGHT = 120, 160


@dataclass
class PanelReport:
    path: Path
    size: tuple[int, int]
    divider_ratio: float
    divider_at: float
    bands: list[tuple[str, float, float]]  # (label, center, luma)
    problems: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.problems


def band_luma(image: Image.Image, center: float, half_height: float = BAND_HALF_HEIGHT) -> float:
    """Median luma of the horizontal strip where a headline will be drawn."""
    width, height = image.size
    top = max(0, int(height * (center - half_height)))
    bottom = min(height, int(height * (center + half_height)))
    if bottom <= top:
        return 0.0
    strip = image.convert("L").crop((0, top, width, bottom)).resize((SCAN_WIDTH, 24))
    values = sorted(strip.getdata())
    return float(values[len(values) // 2])


def divider_ratio(image: Image.Image) -> tuple[float, float]:
    """Same scan as compose_titles.find_divider(), but also report where it is."""
    small = image.convert("L").resize((SCAN_WIDTH, SCAN_HEIGHT))
    pixels = small.load()
    best_ratio, best_row = 0.0, 0.5
    for row in range(int(SCAN_HEIGHT * 0.30), int(SCAN_HEIGHT * 0.72)):
        dark = sum(1 for col in range(SCAN_WIDTH) if pixels[col, row] < 120) / SCAN_WIDTH
        if dark > best_ratio:
            best_ratio, best_row = dark, row
    return best_ratio, best_row / SCAN_HEIGHT


def pick_targets(run_dir: Path, stage: str = "auto") -> list[Path]:
    generated = run_dir / "generated"
    raws = sorted(generated.glob("raw_*.png")) + sorted(generated.glob("raw_*.jpg"))
    finals = sorted(generated.glob("note_image_*.jpg"))
    if stage == "raw":
        return raws
    if stage == "final":
        return finals
    return raws or finals


def check_panels(run_dir: Path, stage: str = "auto") -> list[PanelReport]:
    mode, plan = load_layout(run_dir)
    reports: list[PanelReport] = []

    for index, path in enumerate(pick_targets(run_dir, stage), 1):
        with Image.open(path) as handle:
            image = handle.convert("RGB")

        ratio, at = divider_ratio(image) if mode == DUAL else (0.0, 0.5)
        # compose_titles falls back to 0.5 when no divider is found - mirror that.
        effective_at = at if ratio >= MIN_DIVIDER_RATIO else 0.5

        entry = plan[index - 1] if index <= len(plan) else {}
        anchors = title_anchors(mode, entry, effective_at)
        bands: list[tuple[str, float, float]] = []
        problems: list[str] = []

        for position, (text, center) in enumerate(anchors, 1):
            if not text:
                continue
            label = f"标题{position}" if len(anchors) > 1 else "标题"
            luma = band_luma(image, center)
            bands.append((label, center, luma))
            if luma < MIN_TITLE_BAND_LUMA:
                problems.append(
                    f"{label}落点偏暗（{center:.2f} 处亮度 {luma:.0f} < {MIN_TITLE_BAND_LUMA:.0f}），"
                    "黑字会看不清 —— prompt 里要求「该位置留出干净浅色空白带」后重新生图"
                )

        if mode == DUAL:
            if ratio < MIN_DIVIDER_RATIO:
                problems.append(
                    f"分格线不明显（暗像素占比 {ratio:.2f} < {MIN_DIVIDER_RATIO:.2f}），标题会按 0.5 硬猜位置而压住主体 —— "
                    "prompt 里必须要求「横贯整个画布宽度的粗深棕色实线」后重新生图"
                )
            elif effective_at > MAX_DIVIDER_POSITION:
                problems.append(
                    f"分格线位置偏低（{effective_at:.2f}），上格会被挤扁，建议让模型把线放到画面正中"
                )

        reports.append(PanelReport(path, image.size, ratio, effective_at, bands, problems))
    return reports


def print_report(reports: list[PanelReport], stage: str) -> int:
    print(f"🔍 生图自检（{stage}）：共 {len(reports)} 张", flush=True)
    failed = 0
    for index, report in enumerate(reports, 1):
        if report.problems:
            failed += 1
            print(f"\n❌ [{index:02d}] {report.path.name}  {report.size}", flush=True)
            for item in report.problems:
                print(f"      - {item}", flush=True)
        else:
            bands = "  ".join(f"{label}落点 {luma:.0f}" for label, _, luma in report.bands)
            extra = ""
            if report.divider_ratio:
                extra = f"  分格线 {report.divider_ratio:.2f} @ {report.divider_at:.2f}"
            print(f"✅ [{index:02d}] {report.path.name}  {bands}{extra}", flush=True)

    if failed:
        print(
            f"\n❌ {failed}/{len(reports)} 张不达标。现在改 prompt 重生成，比上传后返工便宜得多。",
            flush=True,
        )
        return 1
    print(f"\n✅ {len(reports)} 张全部达标，可以跑 compose_titles.py 叠标题。", flush=True)
    return 0
