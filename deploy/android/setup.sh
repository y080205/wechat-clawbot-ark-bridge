#!/data/data/com.termux/files/usr/bin/bash
# 在 Termux 里、项目根目录下执行：bash deploy/android/setup.sh
set -eu
cd "$(dirname "$0")/../.."

echo "==> 1/4 安装系统依赖"
pkg update -y >/dev/null 2>&1 || true
pkg install -y python termux-api >/dev/null 2>&1 || pkg install -y python

echo "==> 2/4 安装 Python 依赖"
pip install --upgrade pip >/dev/null 2>&1 || true
pip install -r requirements.txt

echo "==> 3/4 注册开机自启（需要已安装 Termux:Boot）"
mkdir -p "$HOME/.termux/boot"
cp deploy/android/boot.sh "$HOME/.termux/boot/wechat-bridge.sh"
chmod +x "$HOME/.termux/boot/wechat-bridge.sh" deploy/android/*.sh deploy/keepalive-termux.sh

echo "==> 4/4 检查配置"
if [ ! -f .env ]; then
  cp .env.example .env
  chmod 600 .env
  echo "！已生成 .env，请填 ARK_API_KEY 后重跑 setup.sh"
  exit 1
fi
chmod 600 .env
if ! grep -Eq '^ARK_API_KEY=.+$' .env; then
  echo "！.env 里还没有 ARK_API_KEY，请填写后重跑 setup.sh"
  exit 1
fi
python cli.py status || true

echo
echo "完成。下一步："
echo "  首次绑定（若 data/account.json 不在）：python cli.py login"
echo "  启动：bash deploy/android/start.sh"
