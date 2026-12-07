#!/usr/bin/env bash
# เปิดโปรแกรม (ต้อง conda activate smartphylo ก่อน หรือใช้สคริปต์นี้)
cd "$(dirname "$0")"
if command -v conda >/dev/null 2>&1; then
  eval "$(conda shell.bash hook)"
  conda activate smartphylo
fi
python -m smartphylo_build
