# Art Bible — Hearts Across Time

Kontrak seni piksel untuk seluruh game. Dokumen ini menggantikan aturan gaya watercolor-storybook. Semua aset baru wajib mengikuti ukuran, palet, dan tag di bawah agar pipeline Aseprite dan loader Phaser bekerja tanpa angka frame di kode.

## Prinsip

1. **Satu gaya.** Karakter, latar, prop, dan UI adalah seni piksel dengan palet yang sama. Tidak ada lukisan yang diperkecil menjadi ikon.
2. **Satu kerapatan piksel.** Semua aset digambar pada setengah resolusi dan ditampilkan tepat 2×. Tidak ada skala pecahan dan tidak ada aset yang diregangkan.
3. **Data, bukan angka di kode.** Animasi dibaca dari tag Aseprite. Kode memanggil nama tag, bukan indeks frame.
4. **Sumber ikut di-versioning.** File `.aseprite` di `art-src/` adalah sumber kebenaran; PNG dan JSON di `assets/art/` adalah hasil ekspor.

## Ukuran

Kanvas logis game tetap 960×540. Kolom "digambar" adalah ukuran di Aseprite.

| Aset | Digambar | Di layar | Catatan |
| --- | --- | --- | --- |
| Layar penuh | 480×270 | 960×540 | Judul, papan mini-game, end card |
| Karakter | 48×64 | 96×128 | Telapak kaki di tengah-bawah kanvas, menghadap kanan |
| Potret dialog | 64×64 | 128×128 | Setengah badan, menghadap kanan |
| Prop kecil | 32×32 | 64×64 | Bayangan tanah digambar di sprite |
| Prop besar | 48×48 | 96×96 | Bayangan tanah digambar di sprite |
| Ikon UI dan inventori | 16×16 | 32×32 | Satu atlas |
| Panel UI | nine-slice, sudut 8 px | sudut 16 px | |
| Latar 1944 | 725×270 per lapis | 1450×540 | Lapis `far`, `mid`, `fg` |
| Latar 1968 | 600×270 per lapis | 1200×540 | Varian A dan B |
| Latar 1999 | 550×270 per lapis | 1100×540 | |

Garis tanah berada di y = 222 pada kanvas 270 (y = 444 di layar). Semua lapis latar digambar setinggi penuh 270 px; lapis yang lebih pendek tidak diperbolehkan karena meninggalkan sambungan terhadap latar belakang.

## Palet

Palet induk 48 warna ada di `art-src/palette.gpl`. Nilai inti tinta, kertas, merah, hijau, emas, dan kuningan sama dengan `src/game/ui/theme.ts`.

- Warna hanya dari palet induk; `npm run art:build` memeriksanya dan gagal bila ada piksel di luar palet. Sumber `.aseprite` boleh bermode RGB atau terindeks. Piksel harus transparan penuh atau buram penuh: tanpa dithering otomatis dan tanpa anti-alias terhadap latar transparan.
- Garis luar memakai `tinta-1`, bukan hitam murni.
- Suasana era berasal dari filter warna kamera, bukan dari palet terpisah. Jangan menggambar ulang sprite yang sama dengan warna berbeda untuk tiap era.
- Ramp `ungu` hanya untuk bonus 2088. Ramp `krio` hanya untuk 1999 dan efek es. Ramp `api` hanya untuk ledakan, suar, dan lampu.

## Karakter

Karakter: `elena`, `arthur-muda`, `arthur-dewasa`, `arthur-buron`, `arthur-tua`. Proporsi chibi sekitar 2,5 kepala; tinggi gambar 52–56 px di dalam kanvas 48×64. Keempat Arthur memakai proporsi dan bentuk kepala yang sama, dibedakan oleh kostum, rambut, dan postur.

### Kontrak tag

| Tag | Frame | Arah | Dipakai untuk |
| --- | --- | --- | --- |
| `idle` | 4 | forward, loop | Diam di dunia (napas halus) |
| `walk` | 8 | forward, loop | Berjalan dan berlari (kecepatan lewat `timeScale`); hanya Elena dan Arthur tua yang wajib |
| `expr-neutral` | 2 | forward | Dialog |
| `expr-smile` | 2 | forward | Dialog |
| `expr-sad` | 2 | forward | Dialog |
| `expr-shock` | 2 | forward | Dialog |
| `expr-angry` | 2 | forward | Dialog |
| `expr-mad` | 2 | forward | Dialog |
| `expr-warm` | 2 | forward | Dialog |
| `expr-happy` | 2 | forward | Dialog |
| `expr-closed` | 2 | forward | Dialog (mata terpejam) |

Setiap tag `expr-*` berisi tepat dua frame: frame pertama mulut tertutup, frame kedua mulut terbuka. Helper animasi memutar tag `expr-*` sekali secara bawaan, jadi pemanggil harus memberi `repeat: -1` saat baris dialog sedang diketik; saat selesai, sprite berhenti di frame pertama. Tag `walk` wajib hanya untuk aset dengan `requiresWalk: true` di `ASEPRITE_ASSETS`. Nama ekspresi mengikuti tipe `Expression` di `src/game/narrative/storyScript.ts`.

Posisi telapak kaki dan tinggi kepala harus sama di semua frame agar sprite tidak bergeser saat ekspresi berganti.

## Prop

Prop beranimasi memakai satu tag `loop` (3–6 frame). Prop statis adalah satu frame tanpa tag. Key aset berawalan `px-` (mis. `px-elena`) dan dideklarasikan eksplisit di `ASEPRITE_ASSETS` pada `src/game/assetManifest.ts`; key tidak diturunkan dari nama file dan tidak boleh sama dengan key watercolor lama (`elena`, `arthur-tua`, dst.).

## Alur kerja

**Karakter** digambar langsung di Aseprite (mode RGB, warna hanya dari palet induk), tanpa `pixelize.py`; lanjut ke langkah 4. **Latar dan prop** yang diturunkan dari gambar hasil generasi memakai langkah 1 sampai 4.

1. Bahan dasar dibuat oleh skrip `scripts/gen_*.py` ke `assets/gen/` (di-gitignore).
2. `scripts/pixelize.py` (untuk latar dan prop) membuang latar, memperkecil ke grid di atas dengan reduksi area (BOX) lalu alpha dibiner hidup/mati, memetakan warna ke palet induk tanpa dithering (jarak Lab), dan menulis file `.aseprite` terindeks ke `art-src/` lewat Aseprite batch.
3. Frame dirapikan dengan tangan di Aseprite: garis luar, mata, tangan, dan konsistensi antar-frame.
4. `npm run art:build` mengekspor sheet PNG dan JSON bertag ke `assets/art/` (json-array, nama frame = indeks, frame tidak di-trim). Hanya lapis terlihat yang diekspor; lapis bernama `reference` atau `guide`, atau berawalan `ref`, tidak diekspor (juga di dalam grup). Setelah ekspor, tiap piksel diperiksa: transparan penuh atau buram penuh, dengan warna dari palet induk; pelanggaran dicetak (file, warna heks, jumlah piksel) dan build keluar non-nol.

### Perintah

Persiapan sekali: `python3 -m venv .venv && .venv/bin/pip install pillow numpy`. Lokasi Aseprite dapat ditimpa dengan env `ASEPRITE` (bawaan: `/Applications/Aseprite.app/Contents/MacOS/aseprite`).

```sh
# Satu gambar per frame, berurutan. Karakter: jangkar tengah-bawah, tag per rentang frame (0-based).
.venv/bin/python scripts/pixelize.py frame0.png frame1.png ... \
  --out art-src/characters/elena.aseprite --size 48x64 --anchor bottom \
  --tags "idle:0-3,walk:4-11,expr-neutral:12-13" --duration 120 --pad-bottom 4

# Latar atau layar penuh; --key hanya membuang latar magenta yang tersambung ke tepi (flood_key),
# bukan putih/abu datar. Alpha masukan dipertahankan. Dengan --key atau transparansi, alpha dibiner.
.venv/bin/python scripts/pixelize.py bg.png --out art-src/backgrounds/bg1944-far.aseprite --size 725x270 --anchor fill

# Ekspor semua art-src/**/*.aseprite ke assets/art/ (lewati yang sudah baru; --force membangun ulang semua).
npm run art:build
npm run art:build -- --force
```

Dengan `--anchor bottom`, semua frame harus berukuran sama; semua frame dipotong ke persegi isi gabungan yang sama, diperkecil dengan satu skala, dan ditempel di offset yang sama (tengah, tepi bawah isi di `tinggi - pad-bottom`) sehingga kaki tidak bergeser. Setelah ekspor, daftarkan aset di `ASEPRITE_ASSETS` pada `src/game/assetManifest.ts` dengan key `px-*` eksplisit (kategori `character`, `animated-prop`, atau `static`; `requiresWalk` untuk karakter yang wajib `walk`), masukkan ke pack lewat `aseprites`, lalu daftarkan animasinya dengan `registerAsepriteAnims(scene, key)`; key animasi berbentuk `<key>:<tag>` (mis. `elena:idle`) dan dibuat dengan `asepriteAnimKey`. `registerAsepriteAnims` juga mengatur filter NEAREST pada tekstur aset piksel. Unit test `tests/unit/aseprite-contract.test.ts` memeriksa tag wajib dan bahwa tidak ada key yang bentrok dengan daftar aset lain.

Hasil AI tidak pernah langsung masuk ke `assets/art/`; semuanya melewati langkah 2 sampai 4.

## Daftar periksa sebelum aset diterima

- Ukuran kanvas sesuai tabel dan semua warna dari palet induk (`npm run art:build` lolos).
- Tidak ada halo, piksel yatim, atau tepi semi-transparan.
- Kaki tetap di jangkar tengah-bawah pada semua frame.
- Semua tag wajib ada dan jumlah frame sesuai.
- Terbaca jelas pada 960×540 di atas latar eranya.
