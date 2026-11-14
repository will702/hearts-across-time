#!/usr/bin/env python3
"""Ekspor semua art-src/**/*.aseprite menjadi sheet PNG + JSON bertag di assets/art/.

  .venv/bin/python scripts/build_pixel_art.py [--force]   (atau: npm run art:build)

Contoh: art-src/characters/elena.aseprite -> assets/art/characters/elena.png + elena.json.
Format JSON: json-array, nama frame = indeks ("0", "1", ...), tag di meta.frameTags;
persis yang dibaca Phaser `load.aseprite` dan animasi tag. Frame tidak di-trim.
Hanya lapis terlihat yang diekspor; lapis bernama `reference`/`guide` atau berawalan `ref` dilewati.
Setelah ekspor, tiap piksel harus transparan penuh atau buram penuh dengan warna dari art-src/palette.gpl
(sumber boleh RGB atau terindeks); pelanggaran mencetak warna dan jumlah piksel lalu keluar dengan kode non-nol.
Env ASEPRITE menimpa lokasi biner Aseprite.
"""
import argparse
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "art-src"
OUT = ROOT / "assets" / "art"
DEFAULT_ASEPRITE = "/Applications/Aseprite.app/Contents/MacOS/aseprite"
SHEET_COLUMNS = 8


def write_if_changed(path: Path, data: bytes) -> bool:
    if path.exists() and path.read_bytes() == data:
        return False
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return True


def normalize_json(raw: dict, png_name: str) -> bytes:
    """Buang data yang berubah antar-mesin (jalur absolut, versi aplikasi) agar ekspor deterministik."""
    meta = raw["meta"]
    meta.pop("app", None)
    meta.pop("version", None)
    meta["image"] = png_name
    return (json.dumps(raw, indent=2, ensure_ascii=False) + "\n").encode("utf-8")


IGNORED_LAYER_PREFIX = "ref"
IGNORED_LAYER_NAMES = {"reference", "guide"}
PALETTE_PATH = SRC / "palette.gpl"
HIDE_LUA = ROOT / "scripts" / "aseprite" / "hide_layers.lua"


def is_ignored_layer(name: str) -> bool:
    lowered = name.strip().lower()
    return lowered in IGNORED_LAYER_NAMES or lowered.startswith(IGNORED_LAYER_PREFIX)


def load_palette_set() -> set[tuple[int, int, int]]:
    if not PALETTE_PATH.is_file():
        sys.exit(f"berkas palet tidak ditemukan: {PALETTE_PATH}")
    colors = set()
    for line in PALETTE_PATH.read_text().splitlines():
        parts = line.split()
        if len(parts) >= 3 and all(p.isdigit() for p in parts[:3]):
            colors.add((int(parts[0]), int(parts[1]), int(parts[2])))
    if not colors:
        sys.exit(f"palet kosong atau tidak terbaca: {PALETTE_PATH}")
    return colors


def check_png(source: Path, png: Path, palette: set[tuple[int, int, int]]) -> list[str]:
    """Pastikan tiap piksel transparan penuh atau buram penuh, dan warna buram ada di palet induk."""
    try:
        import numpy as np
        from PIL import Image
    except ImportError:
        sys.exit("Pillow dan numpy dibutuhkan untuk pemeriksaan palet: "
                 "python3 -m venv .venv && .venv/bin/pip install pillow numpy (lalu jalankan lewat npm run art:build)")
    arr = np.asarray(Image.open(png).convert("RGBA"))
    alpha = arr[..., 3]
    problems = []
    partial = int(((alpha != 0) & (alpha != 255)).sum())
    if partial:
        problems.append(f"{partial} piksel semi-transparan (alpha harus 0 atau 255)")
    opaque = arr[alpha != 0][:, :3]
    if len(opaque):
        colors, counts = np.unique(opaque, axis=0, return_counts=True)
        bad = [(tuple(int(v) for v in c), int(n)) for c, n in zip(colors, counts)
               if tuple(int(v) for v in c) not in palette]
        if bad:
            bad.sort(key=lambda item: -item[1])
            shown = ", ".join(f"#{r:02x}{g:02x}{b:02x} x{n}" for (r, g, b), n in bad[:6])
            more = f" (+{len(bad) - 6} warna lain)" if len(bad) > 6 else ""
            problems.append(f"{len(bad)} warna di luar palet induk: {shown}{more}")
    return [f"{source.relative_to(ROOT)}: {problem}" for problem in problems]


def run_aseprite(cmd: list[str], source: Path) -> subprocess.CompletedProcess:
    try:
        res = subprocess.run(cmd, capture_output=True, text=True)
    except FileNotFoundError:
        sys.exit(f"biner Aseprite tidak ditemukan: {cmd[0]} (setel env ASEPRITE)")
    if res.returncode != 0:
        sys.exit(f"Aseprite gagal untuk {source}:\n{res.stdout}\n{res.stderr}")
    return res


def layers_to_ignore(aseprite: str, source: Path, tmp: Path) -> list[str]:
    """Nama lapis terlihat yang harus dilewati (reference, guide, awalan ref). Lapis tersembunyi sudah dilewati Aseprite."""
    data = tmp / "layers.json"
    run_aseprite([aseprite, "-b", str(source), "--data", str(data), "--format", "json-array",
                  "--list-layers"], source)
    if not data.exists():
        return []
    names = [layer.get("name", "") for layer in json.loads(data.read_text()).get("meta", {}).get("layers", [])]
    return sorted({name for name in names if is_ignored_layer(name)})


def touch(*paths: Path) -> None:
    for path in paths:
        os.utime(path, None)


def export_one(aseprite: str, source: Path, palette: set[tuple[int, int, int]]) -> tuple[Path, bool]:
    rel = source.relative_to(SRC).with_suffix("")
    png_out = OUT / rel.with_suffix(".png")
    json_out = OUT / rel.with_suffix(".json")
    with tempfile.TemporaryDirectory() as tmp_name:
        tmp = Path(tmp_name)
        png_tmp, json_tmp = tmp / "sheet.png", tmp / "sheet.json"
        export_source = source
        hide = layers_to_ignore(aseprite, source, tmp)
        if hide:  # --ignore-layer tidak menjangkau lapis di dalam grup, jadi sembunyikan lewat salinan sementara
            export_source = tmp / "visible.aseprite"
            run_aseprite([aseprite, "-b", str(source), "--script-param", f"hide={';'.join(hide)}",
                          "--script-param", f"out={export_source}", "--script", str(HIDE_LUA)], source)
            if not export_source.exists():
                sys.exit(f"gagal menyembunyikan lapis reference untuk {source}")
        cmd = [aseprite, "-b", str(export_source),
               "--sheet", str(png_tmp), "--data", str(json_tmp),
               "--format", "json-array", "--filename-format", "{frame}",
               "--sheet-type", "rows", "--sheet-columns", str(SHEET_COLUMNS),
               "--list-tags", "--list-slices"]
        run_aseprite(cmd, source)
        if not png_tmp.exists() or not json_tmp.exists():
            sys.exit(f"Aseprite tidak menghasilkan sheet untuk {source}")
        problems = check_png(source, png_tmp, palette)
        if problems:
            print("\n".join(problems), file=sys.stderr)
            sys.exit(f"art:build gagal: {source.relative_to(ROOT)} melanggar palet/alpha; tidak ditulis ke assets/art/")
        raw = json.loads(json_tmp.read_text())
        changed = write_if_changed(png_out, png_tmp.read_bytes())
        changed |= write_if_changed(json_out, normalize_json(raw, png_out.name))
        if not changed:
            touch(png_out, json_out)  # cap waktu terbaru agar sumber tidak diekspor ulang tiap run
    return png_out, changed


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--force", action="store_true", help="bangun ulang semua, abaikan cap waktu")
    args = ap.parse_args()
    aseprite = os.environ.get("ASEPRITE", DEFAULT_ASEPRITE)
    palette = load_palette_set()

    sources = sorted(SRC.rglob("*.aseprite"))
    built = skipped = 0
    for source in sources:
        rel = source.relative_to(SRC).with_suffix("")
        png, js = OUT / rel.with_suffix(".png"), OUT / rel.with_suffix(".json")
        if not args.force and png.exists() and js.exists() \
                and min(png.stat().st_mtime, js.stat().st_mtime) >= source.stat().st_mtime:
            skipped += 1
            continue
        out, changed = export_one(aseprite, source, palette)
        built += 1
        print(f"{'diekspor' if changed else 'tidak berubah'}: {out.relative_to(ROOT)}")
    print(f"art:build selesai: {built} diproses, {skipped} dilewati, {len(sources)} sumber")


if __name__ == "__main__":
    main()
