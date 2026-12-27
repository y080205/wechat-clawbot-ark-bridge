#!/usr/bin/env bash
# 幂等启动：已在运行则什么都不做。重启机器后跑这一条即可。
set -euo pipefail
cd "$(dirname "$0")/.."

if pgrep -f "cli[.]py run" > /dev/null 2>&1; then
  echo "已在运行，跳过。"
  exit 0
fi

mkdir -p data
setsid nohup ./deploy/keepalive.sh < /dev/null >> data/keepalive.out 2>&1 &
sleep 2
if pgrep -f "cli[.]py run" > /dev/null 2>&1; then
  echo "已启动：$(pgrep -f 'cli[.]py run' | tr '\n' ' ')"
else
  echo "启动失败，看 data/keepalive.out 和 data/bridge.log"
  exit 1
fi
