#!/usr/bin/env bash
# 看护进程：桥接服务意外退出后自动拉起（本机没有可用的 systemd）
set -u
cd "$(dirname "$0")/.." || exit 1
LOG="data/bridge.log"
mkdir -p data

while true; do
  echo "[$(date '+%F %T')] 启动 wechat-bridge" >>"$LOG"
  ./.venv/bin/python cli.py run >>"$LOG" 2>&1
  code=$?
  echo "[$(date '+%F %T')] 进程退出 code=$code，5 秒后重启" >>"$LOG"
  sleep 5
done
