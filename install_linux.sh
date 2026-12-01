#!/usr/bin/env bash
# Pemasangan MikroTik Telegram Bot di Linux.
#   ./install_linux.sh            -> dengan GUI (butuh tkinter)
#   ./install_linux.sh --no-gui   -> hanya mode tanpa GUI (server / Raspberry Pi tanpa layar)
set -e
cd "$(dirname "$(readlink -f "$0")")"
GUI=1; [ "$1" = "--no-gui" ] && GUI=0
SUDO=""; [ "$(id -u)" -ne 0 ] && SUDO="sudo"

echo "== Memasang paket sistem =="
if command -v apt-get >/dev/null; then
  PKGS="python3 python3-venv python3-pip"; [ $GUI -eq 1 ] && PKGS="$PKGS python3-tk"
  $SUDO apt-get update -qq && $SUDO apt-get install -y -qq $PKGS
elif command -v dnf >/dev/null; then
  PKGS="python3 python3-pip"; [ $GUI -eq 1 ] && PKGS="$PKGS python3-tkinter"
  $SUDO dnf install -y $PKGS
elif command -v pacman >/dev/null; then
  PKGS="python python-pip"; [ $GUI -eq 1 ] && PKGS="$PKGS tk"
  $SUDO pacman -S --needed --noconfirm $PKGS
else
  echo "Distro tidak dikenali. Pasang manual: python3 (3.9+), venv, pip dan (untuk GUI) tkinter."
fi

python3 -c 'import sys; sys.exit(sys.version_info < (3, 9))' || { echo "Butuh Python 3.9 atau lebih baru."; exit 1; }

echo "== Membuat virtualenv dan memasang dependensi =="
python3 -m venv .venv
.venv/bin/pip install -q --upgrade pip
.venv/bin/pip install -q requests routeros-api
chmod +x run_gui.sh run_headless.sh install_service.sh build_linux.sh 2>/dev/null || true

echo
echo "Selesai. Langkah berikutnya:"
[ $GUI -eq 1 ] && echo "  Dengan GUI : ./run_gui.sh"
echo "  Tanpa GUI  : .venv/bin/python mikrotik_bot.py --setup    (isi pengaturan)"
echo "               .venv/bin/python mikrotik_bot.py --test     (tes koneksi)"
echo "               ./install_service.sh                        (jalan otomatis saat boot)"
