# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller specification for packaging Passport Photo Finder as a standalone Windows app."""

import sys
from pathlib import Path

project_root = Path(SPECPATH)
icon_file = project_root / "assets" / "app_icon.ico"
version_file = project_root / "installer" / "version_info.txt"

a = Analysis(
    [str(project_root / "main.py")],
    pathex=[str(project_root)],
    binaries=[],
    datas=[
        (str(project_root / "models" / "face_detection_yunet_2023mar.onnx"), "models"),
        (str(project_root / "models" / "face_recognition_sface_2021dec.onnx"), "models"),
        (str(project_root / "assets" / "app_icon.ico"), "assets"),
        (str(project_root / "assets" / "app_icon.png"), "assets"),
    ],
    hiddenimports=[
        "cv2",
        "numpy",
        "PIL",
        "PIL.ImageOps",
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=["tkinter", "matplotlib", "scipy", "pandas"],
    noarchive=False,
)

pyz = PYZ(a.pure, a.zipped_data)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="PassportPhotoFinder",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=False,
    disable_windowed_traceback=False,
    icon=str(icon_file) if icon_file.is_file() else None,
    version=str(version_file) if (sys.platform == "win32" and version_file.is_file()) else None,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name="PassportPhotoFinder",
)
