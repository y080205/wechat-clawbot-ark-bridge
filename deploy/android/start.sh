#!/data/data/com.termux/files/usr/bin/bash
# 幂等启动（Termux 用）：已在运行则什么都不做。
set -u
cd "$(dirname "$0")/../.." || exit 1
mkdir -p data
PIDFILE="data/bridge.pid"

if [ -f "$PIDFILE" ] && kill -0 "$(cat "$PIDFILE")" 2>/dev/null; then
  echo "已在运行，pid=$(cat "$PIDFILE")"
  exit 0
fi

command -v termux-wake-lock >/dev/null 2>&1 && termux-wake-lock
nohup bash deploy/keepalive-termux.sh >> data/bridge.log 2>&1 &
echo $! > "$PIDFILE"
sleep 3
if kill -0 "$(cat "$PIDFILE")" 2>/dev/null; then
  echo "已启动，pid=$(cat "$PIDFILE")"
else
  echo "启动失败，看 data/bridge.log"
  exit 1
fi
