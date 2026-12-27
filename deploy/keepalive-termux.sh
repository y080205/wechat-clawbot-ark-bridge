#!/data/data/com.termux/files/usr/bin/bash
# Termux 版看护：python 用系统的，不依赖 .venv；进程退出 5 秒后重启
set -u
cd "$(dirname "$0")/.." || exit 1
LOG="data/bridge.log"
mkdir -p data

while true; do
  echo "[$(date '+%F %T')] 启动 wechat-bridge (termux)" >>"$LOG"
  python cli.py run >>"$LOG" 2>&1
  code=$?
  echo "[$(date '+%F %T')] 进程退出 code=$code，5 秒后重启" >>"$LOG"
  sleep 5
done
