#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
if [ ! -d .venv ]; then
  python3 -m venv .venv
fi
# 预装镜像里的 .venv 可能不带 pip；依赖已随镜像装好时跳过安装，避免启动被 pip 缺失卡住。
if .venv/bin/python -m pip --version >/dev/null 2>&1; then
  .venv/bin/python -m pip install -q -r requirements.txt
elif [ -x .venv/bin/pip ]; then
  .venv/bin/pip install -q -r requirements.txt
else
  echo "[run.sh] .venv 中没有 pip，跳过依赖安装（假定 requirements 已预装）"
fi
exec .venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8000
