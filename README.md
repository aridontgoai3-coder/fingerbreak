# fingerbreak — Audio Fingerprint Breaker

Putus **fingerprint akustik** audio (Chromaprint/AcoustID-class) sebelum upload,
supaya audio tidak match ke katalog copyright saat di-scan platform.

**Ini untuk verifikasi mandiri + transformasi terkontrol, bukan menjamin bypass.**

---

## Apa Itu Fingerprint?

Fingerprint akustik = "sidik jari" audio. Dibuat dari pola **peak spektral**
di posisi waktu tertentu (dipakai Shazam, YouTube Content ID, AcoustID).
Karena bergantung pada koordinat waktu-frekuensi yang presisi, mengubah audio
sedikit saja (pitch/tempo/kompresi) membuat hash-nya jatuh — **fingerprint itu rapuh**.

Tool ini:
1. **Transformasi** audio dengan 4 level (ringan → extreme)
2. **Verifikasi** seberapa putus fingerprint-nya (pakai `fpcalc`)

---

## Install

Butuh: `ffmpeg` + `fpcalc` (libchromaprint).

```bash
# Debian/Ubuntu
sudo apt install ffmpeg libchromaprint-tools

# macOS
brew install ffmpeg chromaprint

# Windows
# - ffmpeg: https://www.gyan.dev/ffmpeg/builds/
# - fpcalc: https://github.com/acoustid/chromaprint/releases
```

Versi portable Windows sudah bundel semua (ffmpeg + ffprobe + fpcalc) di dalam zip.

---

## Pakai — GUI

Dobel-klik `fingerbreak.exe`:

```
1. Pilih Audio      → file sumber
2. Level            → light / medium / strong / extreme
3. Simpan hasil     → output (default: <nama>_fb.mp3)
4. ⚡ BREAK          → transformasi + auto-verify
```

---

## Pakai — CLI

```bash
fingerbreak-cli probe  lagu.mp3                  # metadata
fingerbreak-cli break  lagu.mp3 -o out.mp3 -l medium
fingerbreak-cli verify lagu.mp3 out.mp3          # similarity score
fingerbreak-cli batch  folder/ -o out/ -l strong # semua file
```

---

## Level Transformasi

| Level | Yang dilakukan | Efek telinga |
|---|---|---|
| `light` | re-encode + crop 250ms | nol sadar |
| `medium` | + pitch ±1 st + tempo ±2% + EQ tipis | hampir nol sadar |
| `strong` | + pitch ±2 st + tempo ±4% + reverb + noise -45dB | tipis |
| `extreme` | semua maks + reverb berat + crop 500ms | kadang terasa |

**Rekomendasi: `medium`.** Cukup memutus fingerprint di hampir semua kasus,
nol merusak pengalaman dengar.

---

## Baca Hasil Verifikasi

Skor `similarity` **ternormalisasi** (0.0 – 1.0):

| Skor | Arti | Aksi |
|---|---|---|
| `≥ 0.50` | masih mirip | naikkan level |
| `0.25 – 0.50` | ambigu | coba level lebih kuat |
| `< 0.25` | **putus** ✅ | aman |

Baseline noise (dua audio random) ≈ `0.01`. Self-match = `1.0`.

**Penting:** re-encode saja **nol memutus** fingerprint (skor tetap 1.0).
Yang benar-benar bekerja = **pitch/tempo shift**.

---

## Catatan

- **Nol metode abadi.** Platform update classifier terus. Uji ulang sebelum upload.
- **Untuk konten yang kamu punya haknya.** Tool ini untuk verifikasi transformasi mandiri.
- Sumber audio sintetis dalam test = `ffmpeg lavfi`, bukan lagu berlisensi.

---

Author: BOZ-AGENT · WIB (UTC+7)
