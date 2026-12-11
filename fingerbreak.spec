# -*- mode: python ; coding: utf-8 -*-
# fingerbreak.spec — PyInstaller build config (DUAL BUILD)
# Build: pyinstaller --clean --noconfirm fingerbreak.spec
# Output:
#   dist/fingerbreak.exe     → GUI (windowed, NOL console)  ← dobel-klik ini
#   dist/fingerbreak-cli.exe → CLI (console)
#
# NB: ffmpeg.exe + ffprobe.exe + fpcalc.exe di-bundle ke dalam exe via binaries[],
#     di-resolve runtime oleh _which() yang cek sys._MEIPASS.

import sys, os
from PyInstaller.utils.hooks import collect_data_files, collect_submodules

block_cipher = None

hidden = []
hidden += collect_submodules('customtkinter')
hidden += collect_submodules('darkdetect')

datas = collect_data_files('customtkinter')

# --- bundle ffmpeg + ffprobe + fpcalc (dari folder bin/ kalau ada) ---
# NB: spec dijalankan dengan cwd = folder spec, jadi 'bin' relatif aman.
binaries = []
_bin_dir = os.path.join(os.getcwd(), 'bin')
if not os.path.isdir(_bin_dir):
    _bin_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)) if '__file__' in dir() else '.', 'bin')
if os.path.isdir(_bin_dir):
    for fn in os.listdir(_bin_dir):
        p = os.path.join(_bin_dir, fn)
        if os.path.isfile(p) and (fn.lower().endswith('.exe') or
                                  fn.lower().endswith('.dll') or '.' not in fn):
            binaries.append((p, '.'))

COMMON = dict(
    pathex=['.'],
    binaries=binaries,
    datas=datas,
    hiddenimports=hidden,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=['unittest', 'pydoc', 'test', 'pytest'],
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=False,
)

# ============================================================
# 1) GUI BUILD — windowed
# ============================================================
a_gui = Analysis(['fingerbreak_gui.py'], **COMMON)
pyz_gui = PYZ(a_gui.pure, a_gui.zipped_data, cipher=block_cipher)

exe_gui = EXE(
    pyz_gui,
    a_gui.scripts,
    a_gui.binaries,
    a_gui.zipfiles,
    a_gui.datas,
    [],
    name='fingerbreak',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=None,
)

# ============================================================
# 2) CLI BUILD — console
# ============================================================
a_cli = Analysis(['fingerbreak.py'], **COMMON)
pyz_cli = PYZ(a_cli.pure, a_cli.zipped_data, cipher=block_cipher)

exe_cli = EXE(
    pyz_cli,
    a_cli.scripts,
    a_cli.binaries,
    a_cli.zipfiles,
    a_cli.datas,
    [],
    name='fingerbreak-cli',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=True,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=None,
)
