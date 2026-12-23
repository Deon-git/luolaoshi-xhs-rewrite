"""罗老师小红书二创 - CLI entry point.

Two stages only:
  stage 1  python main.py --note-url "<URL>"            parse + download source images
  stage 2  python main.py --resume-run "<run dir>"      clean + upload + save draft

Everything between the two stages (copy and images) is produced by the Agent.
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

from xhs_auto.config import load_env_file
from xhs_auto.privacy import redact_runtime_text, scan_repository
from xhs_auto.terminal_monitor import external_terminal_monitor


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="小红书二创：解析公开笔记 -> Agent 改写与生图 -> 保存创作者中心草稿（不发布）"
    )
    parser.add_argument("--note-url", default="", help="小红书笔记链接（explore / discovery/item 均可）")
    parser.add_argument(
        "--image-count",
        type=int,
        default=0,
        help="0=下载全部原图；正整数=只下载前 N 张（调试用）",
    )
    parser.add_argument(
        "--chrome-debug",
        default="",
        help="本机 Chrome 调试地址，默认 http://127.0.0.1:9222",
    )
    parser.add_argument(
        "--resume-run",
        default="",
        help="从已有运行目录恢复：清暗水印 + 上传 + 存草稿，不会重新生图",
    )
    parser.add_argument(
        "--check-run",
        default="",
        help="生图自检：检查背景亮度与分格线是否达标，生图之后、叠标题之前跑",
    )
    parser.add_argument("--preflight", action="store_true", help="启动前检查环境、浏览器与创作者中心登录态")
    parser.add_argument("--privacy-check", action="store_true", help="扫描仓库文本里是否含私密路径或密钥")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    project_root = Path(__file__).resolve().parent
    load_env_file(project_root / ".env")

    if args.privacy_check:
        findings = scan_repository(project_root)
        if findings:
            print("Privacy check failed:")
            for item in findings:
                print(f" - {item}")
            return 2
        print("Privacy check passed: no common private path or secret pattern found.")
        return 0

    with external_terminal_monitor(project_root):
        return run_command(args)


def run_command(args: argparse.Namespace) -> int:
    if args.chrome_debug:
        os.environ["XHS_CHROME_DEBUG"] = args.chrome_debug
    # Browser layer is fixed to the user's own Chrome; BitBrowser is not supported.
    os.environ["XHS_BROWSER_MODE"] = "cdp"

    if args.check_run.strip():
        from xhs_auto.panel_check import check_panels, pick_targets, print_report

        run_dir = Path(args.check_run.strip()).expanduser().resolve()
        if not pick_targets(run_dir):
            print(
                f"Check failed: {run_dir / 'generated'} 下没有 raw_*.png 或 note_image_*.jpg",
                file=sys.stderr,
            )
            return 2
        return print_report(check_panels(run_dir), "auto")

    if args.preflight:
        from xhs_auto.preflight import run_preflight
        try:
            run_preflight()
            return 0
        except Exception as exc:
            print(f"Preflight failed: {redact_runtime_text(exc)}", file=sys.stderr)
            return 1

    if args.resume_run.strip():
        from xhs_auto.workflow import resume_draft_from_run
        try:
            resume_draft_from_run(Path(args.resume_run.strip()))
            return 0
        except Exception as exc:
            print(f"Resume draft failed: {redact_runtime_text(exc)}", file=sys.stderr)
            return 1

    if not args.note_url.strip():
        print("error: --note-url is required", file=sys.stderr)
        return 2
    if args.image_count < 0:
        print("error: --image-count must be 0 or a positive integer", file=sys.stderr)
        return 2

    from xhs_auto.workflow import run_workflow

    try:
        run_workflow(note_url=args.note_url.strip(), image_count=args.image_count)
        return 0
    except KeyboardInterrupt:
        print("Interrupted.", file=sys.stderr)
        return 130
    except Exception as exc:
        print(f"Workflow failed: {redact_runtime_text(exc)}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
