#!/bin/bash
set -u

LOG_FILE="${1:-}"
MAIN_PID="${2:-}"
DONE_FILE="${3:-}"

if [ -z "$LOG_FILE" ] || [ -z "$MAIN_PID" ] || [ -z "$DONE_FILE" ]; then
  echo "ERROR: monitor.command requires log path, process ID and completion marker."
  exit 2
fi

clear
echo "小红书图文笔记自动化 - 实时进度"
echo "日志：$LOG_FILE"
echo "关闭此窗口不会中止主流程。"
echo "============================================================"

touch "$LOG_FILE"
tail -n +1 -F "$LOG_FILE" &
TAIL_PID=$!

while kill -0 "$MAIN_PID" 2>/dev/null && [ ! -f "$DONE_FILE" ]; do
  sleep 1
done

sleep 1
kill "$TAIL_PID" 2>/dev/null || true
wait "$TAIL_PID" 2>/dev/null || true

echo ""
echo "============================================================"
echo "流程已结束，可以关闭此窗口。"
