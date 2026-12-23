#!/usr/bin/env bash
# 统一的命令入口：自动清代理 + 检查 .venv，剩下的参数原样转给 main.py。
#
#   bash scripts/xhs.sh --preflight
#   bash scripts/xhs.sh --note-url "<链接>"
#   bash scripts/xhs.sh --resume-run "outputs/<时间戳>"
#   bash scripts/xhs.sh --check-run  "outputs/<时间戳>"
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

# 不请代理，127.0.0.1 会被拦截，连不上本机 Chrome 调试端口。
unset HTTP_PROXY HTTPS_PROXY http_proxy https_proxy ALL_PROXY all_proxy
export NO_PROXY="127.0.0.1,localhost,::1"
export no_proxy="127.0.0.1,localhost,::1"

PY=".venv/Scripts/python.exe"
[ -x "$PY" ] || PY=".venv/bin/python"

if [ ! -x "$PY" ]; then
  echo "[ERROR] 还没有虚拟环境。先跑一次：bash scripts/bootstrap.sh"
  exit 1
fi

exec "$PY" main.py "$@"
