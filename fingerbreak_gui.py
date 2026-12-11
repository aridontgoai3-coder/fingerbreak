#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
fingerbreak GUI — Audio fingerprint breaker (desktop)
======================================================
GUI dobel-klik. Pilih audio -> pilih level -> BREAK -> verifikasi.

Author: BOZ-AGENT
"""

from __future__ import annotations

import os
import sys
import threading
import webbrowser
from pathlib import Path
from tkinter import filedialog, messagebox

import customtkinter as ctk

# import engine
sys.path.insert(0, str(Path(__file__).parent))
import fingerbreak as _fb
LEVELS = _fb.LEVELS
probe = _fb.probe
transform = _fb.transform
verify = _fb.verify
batch = _fb.batch
fingerprint = _fb.fingerprint

ctk.set_appearance_mode("dark")
ctk.set_default_color_theme("dark-blue")

BG = "#0b0e14"
CARD = "#141a24"
ACCENT = "#00e5a0"
ACCENT2 = "#1f9eff"
TXT = "#e6edf3"
DIM = "#7d8da1"
WARN = "#ff6b6b"

LEVEL_DESC = {
    "light":   "Re-encode + micro-crop — paling ringan, telinga nol sadar",
    "medium":  "Pitch ±1 st + tempo ±2% + EQ tipis  ← REKOMENDASI",
    "strong":  "Pitch ±2 st + tempo ±4% + reverb + noise -45dB",
    "extreme": "Semua maks + reverb berat + crop 500ms",
}


class App(ctk.CTk):
    def __init__(self):
        super().__init__()
        self.title("fingerbreak — Audio Fingerprint Breaker")
        self.geometry("980x720")
        self.minsize(880, 640)
        self.configure(fg_color=BG)

        self.src: str | None = None
        self.out: str | None = None
        self.busy = False

        self._build()

    # ---------------- UI ----------------
    def _build(self):
        # header
        hdr = ctk.CTkFrame(self, fg_color=CARD, corner_radius=0)
        hdr.pack(fill="x")
        ctk.CTkLabel(hdr, text="🎧  fingerbreak",
                     font=ctk.CTkFont("Segoe UI", 26, "bold"),
                     text_color=ACCENT).pack(side="left", padx=22, pady=14)
        ctk.CTkLabel(hdr, text="putus fingerprint audio sebelum upload",
                     font=ctk.CTkFont("Segoe UI", 12), text_color=DIM
                     ).pack(side="left", padx=(0, 20), pady=(22, 14))

        body = ctk.CTkFrame(self, fg_color="transparent")
        body.pack(fill="both", expand=True, padx=18, pady=14)

        # ---- file input ----
        c1 = ctk.CTkFrame(body, fg_color=CARD, corner_radius=12)
        c1.pack(fill="x", pady=(0, 12))
        ctk.CTkLabel(c1, text="1 · Audio sumber",
                     font=ctk.CTkFont("Segoe UI", 14, "bold"),
                     text_color=ACCENT2).pack(anchor="w", padx=16, pady=(12, 6))
        row = ctk.CTkFrame(c1, fg_color="transparent")
        row.pack(fill="x", padx=16, pady=(0, 14))
        self.lbl_src = ctk.CTkEntry(row, placeholder_text="belum ada file...",
                                    font=ctk.CTkFont("Consolas", 11))
        self.lbl_src.pack(side="left", fill="x", expand=True)
        ctk.CTkButton(row, text="Pilih Audio", width=110, fg_color=ACCENT2,
                      command=self.pick_src).pack(side="left", padx=(8, 0))

        # ---- level ----
        c2 = ctk.CTkFrame(body, fg_color=CARD, corner_radius=12)
        c2.pack(fill="x", pady=(0, 12))
        ctk.CTkLabel(c2, text="2 · Level transformasi",
                     font=ctk.CTkFont("Segoe UI", 14, "bold"),
                     text_color=ACCENT2).pack(anchor="w", padx=16, pady=(12, 6))
        self.level = ctk.StringVar(value="medium")
        lrow = ctk.CTkFrame(c2, fg_color="transparent")
        lrow.pack(fill="x", padx=16)
        for lv in LEVELS:
            ctk.CTkRadioButton(lrow, text=lv.upper(), variable=self.level,
                               value=lv, fg_color=ACCENT,
                               command=self._upd_desc).pack(side="left", padx=(0, 18))
        self.lbl_desc = ctk.CTkLabel(c2, text=LEVEL_DESC["medium"],
                                     font=ctk.CTkFont("Segoe UI", 11),
                                     text_color=DIM)
        self.lbl_desc.pack(anchor="w", padx=16, pady=(4, 12))

        # ---- output ----
        c3 = ctk.CTkFrame(body, fg_color=CARD, corner_radius=12)
        c3.pack(fill="x", pady=(0, 12))
        ctk.CTkLabel(c3, text="3 · Simpan hasil",
                     font=ctk.CTkFont("Segoe UI", 14, "bold"),
                     text_color=ACCENT2).pack(anchor="w", padx=16, pady=(12, 6))
        orow = ctk.CTkFrame(c3, fg_color="transparent")
        orow.pack(fill="x", padx=16, pady=(0, 14))
        self.lbl_out = ctk.CTkEntry(orow, placeholder_text="otomatis di folder sumber",
                                    font=ctk.CTkFont("Consolas", 11))
        self.lbl_out.pack(side="left", fill="x", expand=True)
        ctk.CTkButton(orow, text="Pilih Output", width=110, fg_color=ACCENT2,
                      command=self.pick_out).pack(side="left", padx=(8, 0))

        # ---- action ----
        arow = ctk.CTkFrame(body, fg_color="transparent")
        arow.pack(fill="x", pady=(0, 12))
        self.btn_break = ctk.CTkButton(arow, text="⚡  BREAK FINGERPRINT",
                                       height=46, fg_color=ACCENT,
                                       text_color="#04120c",
                                       font=ctk.CTkFont("Segoe UI", 15, "bold"),
                                       command=self.run_break)
        self.btn_break.pack(side="left", fill="x", expand=True)
        self.btn_verify = ctk.CTkButton(arow, text="🔍  VERIFY", width=140,
                                        height=46, fg_color=CARD,
                                        border_width=1, border_color=ACCENT2,
                                        text_color=ACCENT2,
                                        command=self.run_verify)
        self.btn_verify.pack(side="left", padx=(10, 0))

        # ---- log ----
        c4 = ctk.CTkFrame(body, fg_color=CARD, corner_radius=12)
        c4.pack(fill="both", expand=True)
        ctk.CTkLabel(c4, text="Log",
                     font=ctk.CTkFont("Segoe UI", 13, "bold"),
                     text_color=ACCENT2).pack(anchor="w", padx=16, pady=(10, 4))
        self.log = ctk.CTkTextbox(c4, font=ctk.CTkFont("Consolas", 11),
                                  fg_color="#0a0d13", text_color=TXT,
                                  wrap="word")
        self.log.pack(fill="both", expand=True, padx=16, pady=(0, 14))

        self._say("fingerbreak siap. Pilih audio -> pilih level -> BREAK.")
        self._say("Level medium sudah cukup untuk memutus fingerprint di hampir semua kasus.")

    # ---------------- helpers ----------------
    def _say(self, msg: str):
        self.log.insert("end", msg + "\n")
        self.log.see("end")

    def _upd_desc(self):
        self.lbl_desc.configure(text=LEVEL_DESC.get(self.level.get(), ""))

    def pick_src(self):
        p = filedialog.askopenfilename(
            title="Pilih audio",
            filetypes=[("Audio", "*.mp3 *.wav *.flac *.m4a *.aac *.ogg *.opus"),
                       ("Semua", "*.*")])
        if p:
            self.src = p
            self.lbl_src.delete(0, "end")
            self.lbl_src.insert(0, p)
            self._say(f"\n[sumber] {p}")
            info = probe(p)
            if "error" not in info:
                self._say(f"  durasi {info['duration']:.1f}s · {info['codec']} "
                          f"· {info['sample_rate']} Hz · {info['channels']}ch")

    def pick_out(self):
        ext = ".mp3" if LEVELS[self.level.get()].encode_codec == "mp3" else \
              ".flac" if LEVELS[self.level.get()].encode_codec == "flac" else ".wav"
        p = filedialog.asksaveasfilename(title="Simpan hasil",
                                         defaultextension=ext,
                                         filetypes=[("Audio", f"*{ext}")])
        if p:
            self.out = p
            self.lbl_out.delete(0, "end")
            self.lbl_out.insert(0, p)

    def _lock(self, on: bool):
        self.busy = on
        st = "disabled" if on else "normal"
        self.btn_break.configure(state=st)
        self.btn_verify.configure(state=st)

    # ---------------- aksi ----------------
    def run_break(self):
        if self.busy:
            return
        if not self.src:
            messagebox.showwarning("fingerbreak", "Pilih audio sumber dulu.")
            return
        level = self.level.get()
        out = self.lbl_out.get().strip()
        if not out:
            ext = ".mp3" if LEVELS[level].encode_codec == "mp3" else \
                  ".flac" if LEVELS[level].encode_codec == "flac" else ".wav"
            out = str(Path(self.src).with_name(Path(self.src).stem + f"_fb{ext}"))
        self._lock(True)
        self._say(f"\n⚡ BREAK level={level}")
        self._say(f"   output: {out}")
        threading.Thread(target=self._do_break, args=(level, out),
                         daemon=True).start()

    def _do_break(self, level: str, out: str):
        try:
            res = transform(self.src, out, level)
            if not res.get("ok"):
                self._say(f"❌ GAGAL: {res.get('error')}")
                return
            self.out = res["output"]
            self._say(f"✅ OK → {res['output']} ({res['out_size']:,} byte)")
            # auto verify
            self._say("\n🔍 verifikasi fingerprint...")
            v = verify(self.src, res["output"])
            if v.get("ok"):
                s = v["similarity"]
                mark = "✅ PUTUS" if s < 0.25 else ("⚠️ AMBIGU" if s < 0.5 else "❌ MASIH MIRIP")
                self._say(f"   similarity = {s:.4f}  →  {mark}")
                self._say(f"   {v['verdict']}")
                if s >= 0.25:
                    self._say("   saran: naikkan level (strong/extreme)")
            else:
                self._say(f"   verify gagal: {v.get('error')}")
        finally:
            self._lock(False)

    def run_verify(self):
        if self.busy or not self.src:
            messagebox.showwarning("fingerbreak", "Pilih audio sumber dulu.")
            return
        out = self.lbl_out.get().strip() or self.out
        if not out:
            messagebox.showwarning("fingerbreak", "Belum ada hasil untuk dibanding.")
            return
        self._lock(True)
        self._say(f"\n🔍 VERIFY: {Path(self.src).name} vs {Path(out).name}")
        threading.Thread(target=self._do_verify, args=(out,), daemon=True).start()

    def _do_verify(self, out: str):
        try:
            v = verify(self.src, out)
            if not v.get("ok"):
                self._say(f"❌ {v.get('error')}")
                return
            self._say(f"   similarity = {v['similarity']:.4f}")
            self._say(f"   {v['verdict']}")
        finally:
            self._lock(False)


def main():
    app = App()
    app.mainloop()


if __name__ == "__main__":
    main()
