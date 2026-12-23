from __future__ import annotations

import atexit
import os
import platform
import shlex
import subprocess
import sys
import tempfile
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from typing import Iterator, TextIO


class _TeeStream:
    def __init__(self, original: TextIO, log_file: TextIO) -> None:
        self.original = original
        self.log_file = log_file

    def write(self, text: str) -> int:
        written = self.original.write(text)
        self.log_file.write(text)
        self.log_file.flush()
        return written

    def flush(self) -> None:
        self.original.flush()
        self.log_file.flush()

    def __getattr__(self, name: str):
        return getattr(self.original, name)


def _already_in_terminal() -> bool:
    terminal = os.environ.get("TERM_PROGRAM", "").lower()
    return terminal in {"apple_terminal", "iterm.app", "warpterminal", "vscode"}


@contextmanager
def external_terminal_monitor(project_root: Path) -> Iterator[None]:
    """Mirror Agent output to a log and show it in a separate terminal window."""
    system = platform.system()
    if system not in {"Darwin", "Windows"}:
        yield
        return

    logs_dir = project_root / "logs"
    logs_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    log_path = logs_dir / f"agent-{stamp}-{os.getpid()}.log"
    monitor_dir = Path(tempfile.mkdtemp(prefix="xhs-terminal-monitor-"))
    done_path = monitor_dir / "done"

    log_file = log_path.open("a", encoding="utf-8", buffering=1)
    original_stdout, original_stderr = sys.stdout, sys.stderr
    sys.stdout = _TeeStream(original_stdout, log_file)
    sys.stderr = _TeeStream(original_stderr, log_file)

    def mark_done() -> None:
        try:
            done_path.touch(exist_ok=True)
        except OSError:
            pass

    atexit.register(mark_done)
    try:
        launch_external = (
            os.environ.get("XHS_EXTERNAL_TERMINAL", "").strip() == "1"
            and os.environ.get("XHS_MONITOR_ATTACHED", "").strip() != "1"
            and os.environ.get("XHS_NO_EXTERNAL_TERMINAL", "").strip() != "1"
            and not (system == "Darwin" and _already_in_terminal())
        )
        if not launch_external:
            print(f"📝 运行日志：{log_path}", flush=True)
        elif system == "Darwin":
            monitor_command = project_root / "scripts" / "monitor.command"
            shell_command = " ".join(
                shlex.quote(value)
                for value in (
                    "/bin/bash",
                    str(monitor_command),
                    str(log_path),
                    str(os.getpid()),
                    str(done_path),
                )
            )
            launch_command = [
                "osascript",
                "-e", "on run argv",
                "-e", 'tell application "Terminal"',
                "-e", "activate",
                "-e", "do script (item 1 of argv)",
                "-e", "end tell",
                "-e", "end run",
                shell_command,
            ]
        elif system == "Windows":
            monitor_bat = project_root / "scripts" / "monitor.bat"
            launch_command = [
                "cmd.exe", "/d", "/s", "/c", "start", "",
                "cmd.exe", "/d", "/k", "call", str(monitor_bat),
                str(log_path), str(os.getpid()), str(done_path),
            ]
        if launch_external:
            result = subprocess.run(
                launch_command,
                check=False,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.PIPE,
                text=True,
                timeout=10,
            )
            if result.returncode == 0:
                window_name = "Terminal" if system == "Darwin" else "CMD"
                print(f"✅ 已打开独立 {window_name} 实时监控窗口；日志：{log_path}", flush=True)
            else:
                print(f"⚠️ 无法打开外置监控窗口；日志仍保存在：{log_path}", flush=True)
        yield
    except (OSError, subprocess.TimeoutExpired):
        print("⚠️ 无法自动打开 Terminal，进度仍会显示在当前 Agent 终端。", flush=True)
        yield
    finally:
        mark_done()
        sys.stdout, sys.stderr = original_stdout, original_stderr
        log_file.close()
        try:
            atexit.unregister(mark_done)
        except Exception:
            pass
