#!/usr/bin/env bash
# 首次拿到技能包时跑一次：建 .venv 并装依赖。
# 用法：bash scripts/bootstrap.sh
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

# Agent 会话注入的代理会拦掉 pip 和本地回环，先清掉。
unset HTTP_PROXY HTTPS_PROXY http_proxy https_proxy ALL_PROXY all_proxy
export NO_PROXY="127.0.0.1,localhost,::1"
export no_proxy="127.0.0.1,localhost,::1"

PYTHON="${1:-}"
if [ -z "$PYTHON" ]; then
  for candidate in \
    "C:/Users/Administrator/.workbuddy/binaries/python/versions/3.13.12/python.exe" \
    "$HOME/.workbuddy/binaries/python/versions/3.13.12/python.exe" \
    "python3" "python"
  do
    if [ -x "$candidate" ] || command -v "$candidate" >/dev/null 2>&1; then
      PYTHON="$candidate"
      break
    fi
  done
fi

if [ -z "$PYTHON" ]; then
  echo "[ERROR] 找不到 python，请把解释器路径作为参数传入："
  echo "        bash scripts/bootstrap.sh /path/to/python.exe"
  exit 1
fi

echo "Python: $PYTHON"

if [ ! -x ".venv/Scripts/python.exe" ] && [ ! -x ".venv/bin/python" ]; then
  echo "正在创建虚拟环境 .venv ..."
  "$PYTHON" -m venv .venv
else
  echo ".venv 已存在，跳过创建。"
fi

PY=".venv/Scripts/python.exe"
[ -x "$PY" ] || PY=".venv/bin/python"

echo "正在安装依赖（只需要这一次）..."
"$PY" -m pip install -q --disable-pip-version-check -r requirements.txt

echo
echo "✅ 环境就绪。接下来："
echo "   1) 双击 scripts/start_chrome_debug.bat 并在弹出的 Chrome 里登录创作者中心"
echo "   2) bash scripts/xhs.sh --preflight"
