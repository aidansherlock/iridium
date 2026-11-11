# -*- mode: python ; coding: utf-8 -*-
# PyInstaller recipe for a single-folder Iridium build (Iridium-dist/Iridium.exe).
#
# Build (from the app folder, on Windows):   pip install pyinstaller && pyinstaller packaging/Iridium.spec
#
# Read packaging/README.md first: an exe built this way is NOT code-signed, and Windows 11 Smart App Control
# blocks unsigned programs no matter who built them. It is only useful when you can sign it (a code-signing
# certificate or Azure Trusted Signing) or on a PC where Smart App Control is off. For everyday use the
# make_app.py launcher (a signed pythonw.exe copy) is the supported route.
from PyInstaller.utils.hooks import collect_data_files, collect_submodules

datas = collect_data_files("iridium", includes=["dashboard/static/**/*"])
datas += [("../Iridium.ico", "."), ("../.env.example", ".")]
hidden = collect_submodules("iridium")

a = Analysis(
    ["../iridium_launcher.py"],
    pathex=[".."],
    binaries=[],
    datas=datas,
    hiddenimports=hidden,
    hookspath=[],
    runtime_hooks=[],
    excludes=["tkinter", "unittest", "pytest"],
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="Iridium",
    icon="../Iridium.ico",
    console=False,          # no console window; the launcher logs to data/launcher.log
    disable_windowed_traceback=False,
    upx=False,
)
coll = COLLECT(exe, a.binaries, a.datas, strip=False, upx=False, name="Iridium-dist")
