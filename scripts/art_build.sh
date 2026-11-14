#!/bin/sh
# Pembungkus npm run art:build: pakai .venv bila ada (Pillow + numpy), jika tidak python3 sistem.
cd "$(dirname "$0")/.." || exit 1
PY=python3
[ -x .venv/bin/python ] && PY=.venv/bin/python
exec "$PY" scripts/build_pixel_art.py "$@"
