# -*- mode: python ; coding: utf-8 -*-
# Gera dist\EDMD-Cover-Tools.exe (arquivo unico, sem console).
#   python -m PyInstaller EDMD-Cover-Tools.spec --noconfirm

a = Analysis(
    ['tools/edmd_cover_tools_gui.py'],
    pathex=['tools'],
    binaries=[],
    datas=[('tools/app.ico', '.')],
    hiddenimports=[],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=['capstone', 'numpy'],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name='EDMD-Cover-Tools',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    icon=['tools/app.ico'],
)
