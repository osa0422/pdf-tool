# -*- mode: python ; coding: utf-8 -*-
import os
from PyInstaller.utils.hooks import collect_data_files, collect_dynamic_libs

datas = []
binaries = []
hiddenimports = []

# customtkinter: テーマ/アセットデータのみ収集（バイナリ不要）
datas += collect_data_files('customtkinter')

# tkinterdnd2: データ＋プラットフォーム固有DLLが必要
# 不要なアーキテクチャ(arm64, x86)を除外してx64のみ残す
all_dnd_data = collect_data_files('tkinterdnd2')
datas += [(src, dst) for src, dst in all_dnd_data
          if 'win-arm64' not in src and 'win-x86' not in src
          and 'linux' not in src and 'osx' not in src]
binaries += collect_dynamic_libs('tkinterdnd2')

# 不要モジュールを除外してサイズ削減
excludes = [
    'unittest', 'test', 'tests',
    'pytest', 'setuptools', 'distutils', 'pip',
    'email', 'http', 'xmlrpc', 'pydoc',
    'doctest', 'argparse', 'optparse',
    'calendar', 'pdb', 'profile', 'cProfile',
    'lib2to3', 'ensurepip',
    'numpy', 'PIL', 'pandas', 'matplotlib',
    'multiprocessing',
    # SSL/ネットワーク関連（このアプリでは不要）
    'ssl', '_ssl',
    # PyMuPDF: fitz_new は不要（pymupdf は fitz 経由で必要）
    'fitz_new',
]

a = Analysis(
    ['main.py'],
    pathex=[],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=excludes,
    noarchive=False,
    optimize=2,
)
# UPX パス
import shutil
UPX_DIR = r'C:\Users\osa04\AppData\Local\Microsoft\WinGet\Packages\UPX.UPX_Microsoft.Winget.Source_8wekyb3d8bbwe\upx-5.1.1-win64'

# libcrypto/libssl はこのアプリでは不要なので除外
a.binaries = [b for b in a.binaries
              if not any(x in b[0].lower() for x in ['libcrypto', 'libssl', '_ssl'])]

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name='PDF_Tool',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=['vcruntime140.dll', 'python312.dll'],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)
