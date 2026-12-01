#!/usr/bin/env bash
# Memasang bot sebagai service systemd: jalan otomatis saat boot dan hidup lagi kalau berhenti.
set -e
DIR="$(cd "$(dirname "$(readlink -f "$0")")" && pwd)"
USER_NAME="${SUDO_USER:-$USER}"
SUDO=""; [ "$(id -u)" -ne 0 ] && SUDO="sudo"
[ -x "$DIR/.venv/bin/python" ] || { echo "Jalankan ./install_linux.sh dulu."; exit 1; }
[ -f "$DIR/config.json" ] || { echo "config.json belum ada. Jalankan: $DIR/.venv/bin/python $DIR/mikrotik_bot.py --setup"; exit 1; }
sed -e "s|__USER__|$USER_NAME|g" -e "s|__DIR__|$DIR|g" "$DIR/mikrotik-bot.service" \
  | $SUDO tee /etc/systemd/system/mikrotik-bot.service >/dev/null
$SUDO systemctl daemon-reload
$SUDO systemctl enable --now mikrotik-bot
echo "Service aktif.  Status: systemctl status mikrotik-bot   Log: journalctl -u mikrotik-bot -f"
