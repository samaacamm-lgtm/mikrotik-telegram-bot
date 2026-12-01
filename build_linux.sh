#!/usr/bin/env bash
# Membuat satu file program (dist/MikroTikBot) dengan PyInstaller.
# Hasilnya hanya cocok untuk Linux dengan arsitektur dan versi glibc yang sama dengan mesin ini.
set -e
cd "$(dirname "$(readlink -f "$0")")"
python3 -c "import tkinter" 2>/dev/null || echo "PERINGATAN: tkinter tidak ditemukan, hasil build hanya bisa --nogui. Pasang python3-tk lalu ulangi kalau ingin GUI."
python3 -m venv .venv-build
.venv-build/bin/pip install -q requests routeros-api pyinstaller
.venv-build/bin/pyinstaller --onefile --name MikroTikBot mikrotik_bot.py
echo
echo "Selesai: dist/MikroTikBot  (GUI)   atau   dist/MikroTikBot --nogui  (tanpa GUI)"
