#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
fingerbreak — Audio fingerprint breaker (Chromaprint/AcoustID-class)
====================================================================
Tujuan: uji & putuskan fingerprint akustik audio SEBELUM upload, supaya
audio tidak match ke katalog copyright saat di-scan platform.

Dipakai untuk: verifikasi mandiri + transformasi terkontrol.

Dependensi: ffmpeg (dengan filter rubberband/atempo/equalizer/aecho),
            fpcalc (libchromaprint-tools).

CLI:
  python fingerbreak.py probe  input.mp3
  python fingerbreak.py break  input.mp3 -o out.mp3 --level medium
  python fingerbreak.py verify original.mp3 out.mp3
  python fingerbreak.py batch  folder/ -o out/ --level strong

Level:
  light   -> re-encode + micro-crop (paling ringan, telinga nol sadar)
  medium  -> + pitch ±1 st + tempo ±2% + EQ tipis
  strong  -> + pitch ±2 st + tempo ±4% + reverb + noise floor -45dB
  extreme -> + reverb berat + band dip sempit + crop 500ms

Author: BOZ-AGENT
Zona waktu: WIB
"""

from __future__ import annotations

import argparse
import base64
import json
import os
import random
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass, field, asdict
from pathlib import Path
from typing import Optional

# ============================================================
# KONFIGURASI LEVEL TRANSFORMASI
# ============================================================

@dataclass
class Transform:
    """Satu set parameter transformasi. Default = nol perubahan."""
    # pitch / tempo
    pitch_semitones: float = 0.0       # -2 .. +2
    tempo_pct: float = 0.0             # -4 .. +4 (%)
    # EQ subtraktif (band, gain dB)
    eq_bands: list = field(default_factory=list)   # [(freq, gain_db), ...]
    # reverb (aecho) — delay_ms, decay
    reverb_delay_ms: float = 0.0
    reverb_decay: float = 0.0
    # noise floor (dBFS), tambah noise tipis
    noise_floor_db: float = 0.0
    # crop awal/akhir (detik)
    crop_start: float = 0.0
    crop_end: float = 0.0
    # re-encode target
    encode_codec: str = "flac"         # flac | mp3 | wav | aac
    encode_bitrate: str = "320k"
    # sample rate (ubah tipis = landmark geser)
    sample_rate: int = 0               # 0 = pertahankan

LEVELS = {
    "light": Transform(
        encode_codec="flac",
        crop_start=0.25, crop_end=0.25,
    ),
    "medium": Transform(
        pitch_semitones=1.0,
        tempo_pct=2.0,
        eq_bands=[(3150, -2.0), (8000, -1.5)],
        encode_codec="mp3", encode_bitrate="320k",
        crop_start=0.2, crop_end=0.2,
    ),
    "strong": Transform(
        pitch_semitones=2.0,
        tempo_pct=4.0,
        eq_bands=[(3150, -3.0), (8000, -2.0), (125, -1.5)],
        reverb_delay_ms=90.0, reverb_decay=0.25,
        noise_floor_db=-45.0,
        encode_codec="mp3", encode_bitrate="320k",
        crop_start=0.35, crop_end=0.35,
    ),
    "extreme": Transform(
        pitch_semitones=2.0,
        tempo_pct=4.0,
        eq_bands=[(3150, -4.0), (10000, -3.0), (125, -2.5), (2500, -2.0)],
        reverb_delay_ms=120.0, reverb_decay=0.35,
        noise_floor_db=-42.0,
        encode_codec="flac",
        sample_rate=44100,
        crop_start=0.5, crop_end=0.5,
    ),
}


# ============================================================
# CARI BINARY
# ============================================================

def _which(name: str) -> Optional[str]:
    """Cari binary di PATH lokal + folder exe (mode PyInstaller frozen)."""
    p = shutil.which(name)
    if p:
        return p
    # mode frozen: cari di folder exe + _MEIPASS
    cands = []
    if getattr(sys, "frozen", False):
        cands.append(Path(sys.executable).parent)
        if hasattr(sys, "_MEIPASS"):
            cands.append(Path(sys._MEIPASS))
    cands.append(Path(__file__).parent)
    exts = [""] if os.name != "nt" else [".exe", ""]
    for c in cands:
        for ext in exts:
            f = c / f"{name}{ext}"
            if f.exists():
                return str(f)
    return None


def ffmpeg_bin() -> str:
    f = _which("ffmpeg")
    if not f:
        raise RuntimeError("ffmpeg nol ketemu — install: sudo apt install ffmpeg")
    return f


def ffprobe_bin() -> str:
    f = _which("ffprobe")
    if not f:
        raise RuntimeError("ffprobe nol ketemu — paket ffmpeg sama")
    return f


def fpcalc_bin() -> Optional[str]:
    return _which("fpcalc")


# ============================================================
# INFO AUDIO
# ============================================================

def probe(path: str) -> dict:
    """Baca metadata audio via ffprobe."""
    cmd = [ffprobe_bin(), "-v", "quiet", "-print_format", "json",
           "-show_format", "-show_streams", path]
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
    if r.returncode != 0:
        return {"error": r.stderr.strip()[:300] or "ffprobe gagal"}
    d = json.loads(r.stdout)
    fmt = d.get("format", {})
    astream = next((s for s in d.get("streams", [])
                    if s.get("codec_type") == "audio"), {})
    return {
        "file": os.path.basename(path),
        "duration": float(fmt.get("duration", 0) or 0),
        "size": int(fmt.get("size", 0) or 0),
        "bitrate": int(fmt.get("bit_rate", 0) or 0),
        "codec": astream.get("codec_name", "?"),
        "sample_rate": int(astream.get("sample_rate", 0) or 0),
        "channels": int(astream.get("channels", 0) or 0),
    }


# ============================================================
# BUILD FILTER CHAIN
# ============================================================

def build_filter(t: Transform) -> str:
    """Susun chain -af dari parameter transformasi."""
    chain = []

    # 1. rubberband: pitch + tempo sekaligus (lebih presisi dari asetrate)
    #    NB: pitch = RASIO (1.0=nol ubah), tempo = RASIO. 1 semitone = 2^(1/12)=1.05946
    #    Syntax ffmpeg: rubberband=<param1>=<v1>:<param2>=<v2>  (param pertama pakai "=")
    if t.pitch_semitones or t.tempo_pct:
        parts = []
        if t.pitch_semitones:
            ratio = 2.0 ** (t.pitch_semitones / 12.0)
            parts.append(f"pitch={ratio:.5f}")
        if t.tempo_pct:
            parts.append(f"tempo={1.0 + t.tempo_pct/100.0:.5f}")
        chain.append("rubberband=" + ":".join(parts))

    # 2. EQ subtraktif band tipis
    for freq, gain in t.eq_bands:
        chain.append(f"equalizer=f={freq}:width_type=q:width=1.0:g={gain}")

    # 3. reverb tipis (aecho = delay+decay)
    if t.reverb_delay_ms and t.reverb_decay:
        d = int(t.reverb_delay_ms)
        chain.append(f"aecho=0.8:0.85:{d}:{t.reverb_decay}")

    # 4. noise floor: campur white noise level rendah
    if t.noise_floor_db:
        chain.append("anoisesrc=")  # placeholder, ditangani via amix di caller
        chain.pop()

    # 5. sample rate ubah tipis
    if t.sample_rate:
        chain.append(f"aresample={t.sample_rate}")

    return ",".join(chain)


def build_cmd(src: str, dst: str, t: Transform) -> list:
    """Bangun perintah ffmpeg lengkap."""
    cmd = [ffmpeg_bin(), "-y", "-hide_banner", "-loglevel", "error"]

    # crop via -ss/-t
    if t.crop_start:
        cmd += ["-ss", f"{t.crop_start}"]
    cmd += ["-i", src]
    if t.crop_end:
        info = probe(src)
        dur = info.get("duration", 0)
        if dur > 0:
            keep = max(0.5, dur - t.crop_start - t.crop_end)
            cmd += ["-t", f"{keep:.3f}"]

    # filter: noise + chain utama digabung
    fc = build_filter(t)
    if t.noise_floor_db:
        # sisi noise: white noise + volume, lalu amix
        vol = 10 ** (t.noise_floor_db / 20.0)
        filt = (f"anoisesrc=color=white:amplitude=0.5[a_n];"
                f"[a_n]volume={vol:.6f}[n];")
        base = f"[0:a]{fc}[a_base];" if fc else "[0:a]anull[a_base];"
        fc_full = filt + base + "[a_base][n]amix=inputs=2:duration=first:normalize=0[out]"
        cmd += ["-filter_complex", fc_full, "-map", "[out]"]
    elif fc:
        cmd += ["-af", fc]

    # encoder
    codec = t.encode_codec.lower()
    if codec == "flac":
        cmd += ["-c:a", "flac", "-compression_level", "5"]
    elif codec == "mp3":
        cmd += ["-c:a", "libmp3lame", "-b:a", t.encode_bitrate]
    elif codec == "aac":
        cmd += ["-c:a", "aac", "-b:a", t.encode_bitrate]
    elif codec == "wav":
        cmd += ["-c:a", "pcm_s16le"]
    else:
        cmd += ["-c:a", codec]

    cmd += ["-map_metadata", "-1", "-map_chapters", "-1",  # buang metadata/tag
            dst]
    return cmd


# ============================================================
# EKSEKUSI
# ============================================================

def transform(src: str, dst: str, level: str = "medium",
              custom: Optional[Transform] = None) -> dict:
    """Jalankan transformasi. Return dict hasil."""
    if not os.path.exists(src):
        return {"ok": False, "error": f"sumber nol ada: {src}"}

    t = custom if custom is not None else LEVELS.get(level)
    if t is None:
        return {"ok": False, "error": f"level tak dikenal: {level}"}

    cmd = build_cmd(src, dst, t)
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=900)
    except subprocess.TimeoutExpired:
        return {"ok": False, "error": "ffmpeg timeout >900s"}
    if r.returncode != 0:
        return {"ok": False, "error": (r.stderr or "").strip()[:500],
                "cmd": " ".join(cmd)}
    if not os.path.exists(dst):
        return {"ok": False, "error": "output nol dibuat", "cmd": " ".join(cmd)}
    return {"ok": True, "output": dst, "level": level,
            "out_size": os.path.getsize(dst), "cmd": " ".join(cmd),
            "transform": asdict(t)}


# ============================================================
# FINGERPRINT (Chromaprint via fpcalc)
# ============================================================

def fingerprint(path: str) -> dict:
    """Ambil fingerprint mentah (raw integer) via fpcalc."""
    fp = fpcalc_bin()
    if not fp:
        return {"ok": False, "error": "fpcalc nol ada (install libchromaprint-tools)"}
    cmd = [fp, "-raw", "-json", path]
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=300)
    if r.returncode != 0:
        return {"ok": False, "error": (r.stderr or "").strip()[:300]}
    d = json.loads(r.stdout)
    raw = d.get("fingerprint", [])
    if raw and isinstance(raw[0], str):
        raw = [int(x) for x in raw]
    return {"ok": True, "duration": d.get("duration", 0), "raw": raw,
            "count": len(raw)}


def fp_similarity(fp_a: list, fp_b: list, baseline: float = 0.74) -> float:
    """
    Hitung kemiripan dua fingerprint raw (bit-level), dinormalisasi.

    Chromaprint punya banyak bit konstan → audio RANDOM pun skor ~0.74.
    Maka skor ternormalisasi = (raw - baseline) / (1 - baseline):
        1.0  -> identik
        0.0  -> sama tidak terkaitnya dengan dua audio random
        <0   -> kebetulan lebih rendah dari noise
    """
    if not fp_a or not fp_b:
        return 0.0
    n = min(len(fp_a), len(fp_b))
    if n == 0:
        return 0.0
    best = 0.0
    for shift in range(0, max(1, min(50, n))):
        a = fp_a[:n - shift]
        b = fp_b[shift:shift + len(a)]
        if not a:
            continue
        same = sum(32 - bin((x & 0xFFFFFFFF) ^ (y & 0xFFFFFFFF)).count("1")
                   for x, y in zip(a, b))
        total = len(a) * 32
        score = same / total if total else 0.0
        if score > best:
            best = score
    # normalisasi terhadap baseline noise
    norm = (best - baseline) / (1.0 - baseline) if baseline < 1.0 else 0.0
    return max(0.0, min(1.0, norm))


def verify(src: str, dst: str) -> dict:
    """Bandingkan fingerprint sumber vs hasil transformasi."""
    fa = fingerprint(src)
    fb = fingerprint(dst)
    if not fa.get("ok"):
        return {"ok": False, "error": fa.get("error")}
    if not fb.get("ok"):
        return {"ok": False, "error": fb.get("error")}
    score = fp_similarity(fa["raw"], fb["raw"])
    return {
        "ok": True,
        "original": os.path.basename(src),
        "transformed": os.path.basename(dst),
        "fp_original": fa["count"],
        "fp_transformed": fb["count"],
        "similarity": round(score, 4),
        "verdict": ("MATCH — masih mirip, naikkan level" if score >= 0.50
                    else "BEDA — fingerprint terputus" if score < 0.25
                    else "AMBIGU — coba level lebih kuat"),
    }


def batch(folder: str, out_dir: str, level: str = "medium") -> list:
    """Transformasi semua file audio di folder."""
    exts = {".mp3", ".wav", ".flac", ".m4a", ".aac", ".ogg", ".opus", ".wma"}
    os.makedirs(out_dir, exist_ok=True)
    results = []
    for name in sorted(os.listdir(folder)):
        p = os.path.join(folder, name)
        if not os.path.isfile(p) or Path(name).suffix.lower() not in exts:
            continue
        ext = ".mp3" if LEVELS[level].encode_codec == "mp3" else \
              ".flac" if LEVELS[level].encode_codec == "flac" else ".wav"
        dst = os.path.join(out_dir, Path(name).stem + f"_fb{ext}")
        res = transform(p, dst, level)
        res["source"] = name
        results.append(res)
    return results


# ============================================================
# CLI
# ============================================================

def main():
    ap = argparse.ArgumentParser(
        prog="fingerbreak",
        description="Audio fingerprint breaker + verifier (Chromaprint)")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p1 = sub.add_parser("probe", help="baca metadata audio")
    p1.add_argument("input")

    p2 = sub.add_parser("break", help="transformasi audio")
    p2.add_argument("input")
    p2.add_argument("-o", "--output", required=True)
    p2.add_argument("-l", "--level", default="medium",
                    choices=list(LEVELS.keys()))

    p3 = sub.add_parser("verify", help="bandingkan fingerprint 2 audio")
    p3.add_argument("original")
    p3.add_argument("transformed")

    p4 = sub.add_parser("fingerprint", help="cetak fingerprint")
    p4.add_argument("input")

    p5 = sub.add_parser("batch", help="transformasi folder")
    p5.add_argument("folder")
    p5.add_argument("-o", "--out-dir", required=True)
    p5.add_argument("-l", "--level", default="medium",
                    choices=list(LEVELS.keys()))

    args = ap.parse_args()

    if args.cmd == "probe":
        print(json.dumps(probe(args.input), indent=2, ensure_ascii=False))

    elif args.cmd == "break":
        res = transform(args.input, args.output, args.level)
        if not res["ok"]:
            print("GAGAL:", res["error"]); sys.exit(1)
        print(f"OK  -> {res['output']} ({res['out_size']} byte) level={res['level']}")
        print("   cmd:", res["cmd"])

    elif args.cmd == "verify":
        res = verify(args.original, args.transformed)
        if not res["ok"]:
            print("GAGAL:", res["error"]); sys.exit(1)
        print(json.dumps(res, indent=2, ensure_ascii=False))

    elif args.cmd == "fingerprint":
        res = fingerprint(args.input)
        if not res["ok"]:
            print("GAGAL:", res["error"]); sys.exit(1)
        print(f"   duration={res['duration']}s  subfingerprints={res['count']}")
        print("   raw[:8]:", res["raw"][:8])

    elif args.cmd == "batch":
        rs = batch(args.folder, args.out_dir, args.level)
        ok = sum(1 for r in rs if r.get("ok"))
        print(f"selesai: {ok}/{len(rs)} sukses")
        for r in rs:
            s = "OK " if r.get("ok") else "ERR"
            print(f"  {s} {r.get('source')} -> {r.get('output', r.get('error'))}")


if __name__ == "__main__":
    main()
