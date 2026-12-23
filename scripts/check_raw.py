"""CLI wrapper: python scripts/check_raw.py --run "<run dir>" [--stage raw|final|auto]

Run this after generating raw_NN.png and before compose_titles.py.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from xhs_auto.panel_check import check_panels, pick_targets, print_report  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description="生图自检：背景亮度与分格线")
    parser.add_argument("--run", default=".", help="运行目录，默认当前目录")
    parser.add_argument("--stage", choices=("auto", "raw", "final"), default="auto")
    args = parser.parse_args()

    run_dir = Path(args.run).expanduser().resolve()
    if not pick_targets(run_dir, args.stage):
        print(f"error: {run_dir / 'generated'} 下没有 raw_*.png 或 note_image_*.jpg", file=sys.stderr)
        return 2

    return print_report(check_panels(run_dir, args.stage), args.stage)


if __name__ == "__main__":
    raise SystemExit(main())
