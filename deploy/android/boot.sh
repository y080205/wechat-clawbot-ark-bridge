#!/data/data/com.termux/files/usr/bin/bash
# 放到 ~/.termux/boot/ 里，配合 Termux:Boot 应用实现开机自启
sleep 15
termux-wake-lock 2>/dev/null
cd "$HOME/wechat-ark-bridge" || exit 1
bash deploy/android/start.sh >> data/boot.log 2>&1
