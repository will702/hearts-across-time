#!/usr/bin/env python3
"""Gambar mentah -> file .aseprite terindeks dengan palet induk (art-src/palette.gpl).

Contoh:
  .venv/bin/python scripts/pixelize.py FRAME0.png FRAME1.png ... \\
      --out art-src/characters/elena.aseprite --size 48x64 --anchor bottom \\
      --key --tags "idle:0-3,walk:4-11" --duration 120

Tiap gambar masukan menjadi satu frame. Pemrosesan per frame:
  1. (--key) buang latar magenta tersambung-tepi dengan flood_key dari scripts/build_sheets.py
     (putih/abu datar tidak dibuang; alpha masukan dipertahankan)
  2. bottom: potong semua frame ke persegi isi gabungan yang sama, perkecil dengan reduksi area (BOX)
     pada alpha-premultiplied, tempel di offset sama (tengah, tepi bawah isi di tinggi - pad-bottom)
     fill: perkecil/potong tengah; premultiplied bila ada --key atau transparansi
  3. alpha dibiner (hidup/mati), tanpa tepi semi-transparan (fill tanpa transparansi tetap buram)
  4. petakan tiap piksel buram ke warna palet terdekat (ruang Lab, tanpa dithering)
  5. Aseprite (mode batch + scripts/aseprite/build_sprite.lua) menulis file terindeks bertag
Env ASEPRITE menimpa lokasi biner Aseprite.
"""
import argparse
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))

DEFAULT_ASEPRITE = "/Applications/Aseprite.app/Contents/MacOS/aseprite"
PALETTE_PATH = ROOT / "art-src" / "palette.gpl"
LUA_PATH = ROOT / "scripts" / "aseprite" / "build_sprite.lua"
ALPHA_THRESHOLD = 128


def load_palette(path: Path = PALETTE_PATH) -> np.ndarray:
    if not path.is_file():
        raise SystemExit(f"berkas palet tidak ditemukan: {path}")
    colors = []
    for line in path.read_text().splitlines():
        parts = line.split()
        if len(parts) >= 3 and all(p.isdigit() for p in parts[:3]):
            colors.append([int(p) for p in parts[:3]])
    if not colors:
        raise SystemExit(f"palet kosong atau tidak terbaca: {path}")
    return np.array(colors, dtype=np.uint8)


def _rgb_to_lab(rgb: np.ndarray) -> np.ndarray:
    c = rgb.astype(np.float64) / 255.0
    c = np.where(c > 0.04045, ((c + 0.055) / 1.055) ** 2.4, c / 12.92)
    m = np.array([[0.4124564, 0.3575761, 0.1804375],
                  [0.2126729, 0.7151522, 0.0721750],
                  [0.0193339, 0.1191920, 0.9503041]])
    xyz = c @ m.T / np.array([0.95047, 1.0, 1.08883])
    f = np.where(xyz > 0.008856, np.cbrt(xyz), 7.787 * xyz + 16 / 116)
    return np.stack([116 * f[..., 1] - 16, 500 * (f[..., 0] - f[..., 1]), 200 * (f[..., 1] - f[..., 2])], axis=-1)


def remap_to_palette(rgb: np.ndarray, palette: np.ndarray) -> np.ndarray:
    """Petakan hanya warna unik (hemat memori untuk lapis besar seperti 725x270)."""
    lab_pal = _rgb_to_lab(palette)
    uniq, inverse = np.unique(rgb.reshape(-1, 3), axis=0, return_inverse=True)
    dist = ((_rgb_to_lab(uniq)[:, None, :] - lab_pal[None, :, :]) ** 2).sum(axis=2)
    return palette[dist.argmin(axis=1)][inverse.reshape(-1)].reshape(rgb.shape)


def parse_size(text: str) -> tuple[int, int]:
    m = re.fullmatch(r"(\d+)x(\d+)", text.strip().lower())
    if not m or int(m.group(1)) < 1 or int(m.group(2)) < 1:
        raise SystemExit(f"--size tidak valid: {text!r} (contoh: 48x64)")
    return int(m.group(1)), int(m.group(2))


def parse_tags(spec: str, frame_count: int) -> list[tuple[str, int, int]]:
    tags = []
    seen = set()
    for part in filter(None, (p.strip() for p in spec.split(","))):
        m = re.fullmatch(r"([^:]+):(\d+)(?:-(\d+))?", part)
        if not m:
            raise SystemExit(f"--tags tidak valid: {part!r} (format nama:dari-ke, contoh idle:0-3)")
        name, start = m.group(1).strip(), int(m.group(2))
        end = int(m.group(3)) if m.group(3) is not None else start
        if start > end:
            raise SystemExit(f"tag {name!r}: rentang terbalik {start}-{end}")
        if end >= frame_count:
            raise SystemExit(f"tag {name!r}: rentang {start}-{end} di luar jumlah frame ({frame_count})")
        if name in seen:
            raise SystemExit(f"nama tag ganda: {name!r}")
        seen.add(name)
        tags.append((name, start, end))
    return tags


def area_resize_rgba(im: Image.Image, size: tuple[int, int]) -> Image.Image:
    """Reduksi area pada RGB premultiplied lalu alpha dibiner pada 50%: tanpa halo dan tanpa tepi lembut."""
    arr = np.asarray(im.convert("RGBA")).astype(np.float32)
    a = arr[..., 3:4] / 255.0
    pre_arr = np.dstack([arr[..., :3] * a, arr[..., 3:4]])
    # Resize per kanal float agar presisi tidak hilang pada premultiply.
    chans = [np.asarray(Image.fromarray(pre_arr[..., i], "F").resize(size, Image.Resampling.BOX)) for i in range(4)]
    out = np.stack(chans, axis=-1)
    alpha = out[..., 3:4]
    rgb = np.where(alpha > 0, out[..., :3] / np.maximum(alpha / 255.0, 1e-6), 0)
    mask = (alpha[..., 0] >= ALPHA_THRESHOLD)
    result = np.zeros((size[1], size[0], 4), dtype=np.uint8)
    result[..., :3] = np.clip(rgb, 0, 255).astype(np.uint8)
    result[..., 3] = np.where(mask, 255, 0)
    return Image.fromarray(result, "RGBA")


def content_bbox(im: Image.Image):
    a = np.asarray(im)[..., 3]
    ys, xs = np.where(a >= ALPHA_THRESHOLD)
    if len(xs) == 0:
        return None
    return int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1


def has_transparency(images: list[Image.Image]) -> bool:
    return any((np.asarray(im.convert("RGBA"))[..., 3] < 255).any() for im in images)


def prepare_frames(images: list[Image.Image], size, anchor, pad_bottom, alpha_aware=False):
    cw, ch = size
    if anchor == "fill":
        frames = []
        for im in images:
            iw, ih = im.size
            scale = max(cw / iw, ch / ih)
            sw, sh = max(cw, round(iw * scale)), max(ch, round(ih * scale))
            if abs((iw / ih) / (cw / ch) - 1) > 0.03:
                print(f"peringatan: rasio {iw}x{ih} != {cw}x{ch}, dipotong tengah", file=sys.stderr)
            if alpha_aware:
                big = area_resize_rgba(im, (sw, sh))
            else:
                big = im.convert("RGBA").resize((sw, sh), Image.Resampling.BOX)
            left, top = (sw - cw) // 2, (sh - ch) // 2
            frames.append(big.crop((left, top, left + cw, top + ch)))
        return frames
    # bottom: satu persegi isi gabungan, satu skala, satu offset untuk semua frame
    # agar kaki tidak bergeser dan tepi bawah isi tepat di ch - pad_bottom.
    boxes = [content_bbox(im) for im in images]
    if any(b is None for b in boxes):
        raise SystemExit("ada frame kosong setelah pembuangan latar")
    if len({im.size for im in images}) != 1:
        raise SystemExit("anchor bottom butuh semua frame berukuran sama (jangkar bersama)")
    avail_h = ch - pad_bottom
    if avail_h < 1:
        raise SystemExit("--pad-bottom terlalu besar untuk tinggi kanvas")
    union = (min(b[0] for b in boxes), min(b[1] for b in boxes),
             max(b[2] for b in boxes), max(b[3] for b in boxes))
    uw, uh = union[2] - union[0], union[3] - union[1]
    scale = min(cw / uw, avail_h / uh)
    tw, th = min(cw, max(1, round(uw * scale))), min(avail_h, max(1, round(uh * scale)))
    x, y = (cw - tw) // 2, avail_h - th
    out = []
    for im in images:
        small = area_resize_rgba(im.crop(union), (tw, th))
        canvas = Image.new("RGBA", (cw, ch), (0, 0, 0, 0))
        canvas.paste(small, (x, y))
        out.append(canvas)
    return out


def finalize(frame: Image.Image, palette: np.ndarray, binarize: bool) -> Image.Image:
    arr = np.asarray(frame.convert("RGBA")).copy()
    if binarize:
        arr[..., 3] = np.where(arr[..., 3] >= ALPHA_THRESHOLD, 255, 0)
    else:
        arr[..., 3] = 255
    arr[..., :3] = remap_to_palette(arr[..., :3], palette)
    arr[arr[..., 3] == 0] = 0
    return Image.fromarray(arr, "RGBA")


def key_keep_alpha(im: Image.Image, flood_key) -> Image.Image:
    """Alpha akhir = minimum(alpha masukan, alpha hasil key)."""
    rgba = im.convert("RGBA")
    keyed = np.asarray(flood_key(rgba)).copy()
    keyed[..., 3] = np.minimum(keyed[..., 3], np.asarray(rgba)[..., 3])
    return Image.fromarray(keyed, "RGBA")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("frames", nargs="+", help="satu gambar per frame, berurutan")
    ap.add_argument("--out", required=True, help="tujuan .aseprite (biasanya di art-src/)")
    ap.add_argument("--size", required=True, help="ukuran kanvas, mis. 48x64")
    ap.add_argument("--anchor", choices=["bottom", "fill"], default="bottom",
                    help="bottom: tengah-bawah (karakter, prop); fill: isi penuh (latar)")
    ap.add_argument("--key", action="store_true",
                    help="buang latar magenta yang tersambung ke tepi (flood_key); latar putih/abu datar TIDAK dibuang. "
                         "Alpha masukan dipertahankan (alpha akhir = minimum)")
    ap.add_argument("--tags", default="", help='mis. "idle:0-3,walk:4-11" (indeks frame 0-based)')
    ap.add_argument("--duration", type=int, default=100, help="durasi frame dalam ms")
    ap.add_argument("--pad-bottom", type=int, default=0, help="margin piksel di bawah kaki (anchor bottom)")
    ap.add_argument("--palette", default=str(PALETTE_PATH))
    args = ap.parse_args()

    size = parse_size(args.size)
    palette = load_palette(Path(args.palette))
    tags = parse_tags(args.tags, len(args.frames))

    aseprite = os.environ.get("ASEPRITE", DEFAULT_ASEPRITE)
    if not (os.path.isfile(aseprite) and os.access(aseprite, os.X_OK)) and not shutil.which(aseprite):
        sys.exit(f"biner Aseprite tidak ditemukan: {aseprite} (setel env ASEPRITE)")
    try:
        images = [Image.open(p).convert("RGBA") for p in args.frames]
    except OSError as e:
        sys.exit(f"gagal membuka gambar: {e}")
    if args.key:
        from build_sheets import flood_key
        images = [key_keep_alpha(im, flood_key) for im in images]
    alpha_aware = args.key or has_transparency(images)
    frames = prepare_frames(images, size, args.anchor, args.pad_bottom, alpha_aware)
    frames = [finalize(f, palette, binarize=(args.anchor != "fill" or alpha_aware)) for f in frames]

    out = Path(args.out).resolve()
    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        paths = []
        for i, f in enumerate(frames):
            p = Path(tmp) / f"frame{i:03d}.png"
            f.save(p)
            paths.append(str(p))
        cmd = [aseprite, "-b", "--script-param", f"frames={';'.join(paths)}",
               "--script-param", f"palette={args.palette}",
               "--script-param", f"out={out}",
               "--script-param", f"width={size[0]}", "--script-param", f"height={size[1]}",
               "--script-param", f"duration={args.duration}",
               "--script-param", "tags=" + ";".join(f"{n}:{a + 1}:{b + 1}" for n, a, b in tags),
               "--script", str(LUA_PATH)]
        res = subprocess.run(cmd, capture_output=True, text=True)
        if res.returncode != 0 or not out.exists():
            sys.exit(f"Aseprite gagal:\n{res.stdout}\n{res.stderr}")
    print(f"ditulis {out} ({len(frames)} frame, {size[0]}x{size[1]}, {len(tags)} tag)")


if __name__ == "__main__":
    main()
