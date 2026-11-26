"""
Iridium: build Iridium.exe. Double-click this file (or run:  python make_app.py).

What it does, in plain words
----------------------------
Windows 11's Smart App Control only lets code-signed programs run, and Iridium itself is not
signed. So instead of building a new .exe, this script makes Iridium.exe out of a program that IS
signed: the official pythonw.exe from your Python installation (signed by the Python Software
Foundation). A copy of it is placed in this folder under the name Iridium.exe, together with the
signed Python runtime DLLs it needs. Copying a signed program does not break its signature.

Next to Iridium.exe it writes two small text files that tell that copy of Python what to run:
  * Iridium._pth        where the Python standard library lives, plus this folder
  * iridium_app.pth     "import iridium_launcher"  (the launcher starts the dashboard and opens your browser)

Finally it puts a shortcut with the Iridium logo on your Desktop (and one in this folder).
Iridium.exe itself keeps the Python icon: changing the icon would break the signature that
Smart App Control checks.

Nothing here downloads anything, installs anything system-wide or touches your Python installation.
Iridium never places bets.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys

APP_DIR = os.path.dirname(os.path.abspath(__file__))
os.chdir(APP_DIR)
EXE_NAME = "Iridium.exe"
RUNTIME_DLLS = ["python3.dll", "vcruntime140.dll", "vcruntime140_1.dll"]


def say(msg: str = "") -> None:
    print("  " + msg if msg else "")


def base_python() -> tuple[str, str]:
    """(install dir, pythonw.exe) of the Python this script runs under (through a venv if needed)."""
    base = getattr(sys, "base_prefix", sys.prefix)
    pyw = os.path.join(base, "pythonw.exe")
    if not os.path.exists(pyw):
        alt = os.path.join(os.path.dirname(sys.executable), "pythonw.exe")
        if os.path.exists(alt):
            base, pyw = os.path.dirname(alt), alt
    return base, pyw


def is_store_python(path: str) -> bool:
    return "WindowsApps" in path.replace("/", "\\")


# ------------------------------------------------------------------ shortcuts (COM through ctypes, no extra packages)
def desktop_dir() -> str:
    try:
        import ctypes
        buf = ctypes.create_unicode_buffer(1024)
        if ctypes.windll.shell32.SHGetFolderPathW(None, 0x10, None, 0, buf) == 0 and buf.value:   # CSIDL_DESKTOPDIRECTORY
            return buf.value
    except Exception:
        pass
    return os.path.join(os.path.expanduser("~"), "Desktop")


def create_shortcut(link_path: str, target: str, workdir: str, icon: str, description: str, arguments: str = "") -> None:
    import ctypes
    from ctypes import wintypes

    class GUID(ctypes.Structure):
        _fields_ = [("Data1", wintypes.DWORD), ("Data2", wintypes.WORD), ("Data3", wintypes.WORD), ("Data4", wintypes.BYTE * 8)]

    ole32 = ctypes.windll.ole32

    def guid(text: str) -> GUID:
        g = GUID()
        if ole32.CLSIDFromString(ctypes.c_wchar_p(text), ctypes.byref(g)) != 0:
            raise OSError("bad GUID " + text)
        return g

    def check(hr: int, what: str) -> None:
        if hr < 0:
            raise OSError(f"{what} failed (HRESULT 0x{hr & 0xFFFFFFFF:08X})")

    def method(obj, index: int, *argtypes):
        vtable = ctypes.cast(ctypes.cast(obj, ctypes.POINTER(ctypes.c_void_p))[0], ctypes.POINTER(ctypes.c_void_p))
        return ctypes.WINFUNCTYPE(ctypes.HRESULT, ctypes.c_void_p, *argtypes)(vtable[index])

    CLSID_ShellLink = guid("{00021401-0000-0000-C000-000000000046}")
    IID_IShellLinkW = guid("{000214F9-0000-0000-C000-000000000046}")
    IID_IPersistFile = guid("{0000010B-0000-0000-C000-000000000046}")
    ole32.CoInitialize(None)
    link = ctypes.c_void_p()
    pfile = ctypes.c_void_p()
    try:
        check(ole32.CoCreateInstance(ctypes.byref(CLSID_ShellLink), None, 1, ctypes.byref(IID_IShellLinkW), ctypes.byref(link)), "CoCreateInstance")
        # IShellLinkW vtable: 7 SetDescription, 9 SetWorkingDirectory, 11 SetArguments, 17 SetIconLocation, 20 SetPath
        check(method(link, 20, ctypes.c_wchar_p)(link, target), "SetPath")
        check(method(link, 9, ctypes.c_wchar_p)(link, workdir), "SetWorkingDirectory")
        check(method(link, 7, ctypes.c_wchar_p)(link, description), "SetDescription")
        if arguments:
            check(method(link, 11, ctypes.c_wchar_p)(link, arguments), "SetArguments")
        if icon and os.path.exists(icon):
            check(method(link, 17, ctypes.c_wchar_p, ctypes.c_int)(link, icon, 0), "SetIconLocation")
        check(method(link, 0, ctypes.POINTER(GUID), ctypes.POINTER(ctypes.c_void_p))(link, ctypes.byref(IID_IPersistFile), ctypes.byref(pfile)), "QueryInterface")
        # IPersistFile vtable: 6 Save(path, remember)
        check(method(pfile, 6, ctypes.c_wchar_p, wintypes.BOOL)(pfile, link_path, True), "Save")
    finally:
        for obj in (pfile, link):
            if obj.value:
                method(obj, 2)(obj)          # Release
        ole32.CoUninitialize()


# ------------------------------------------------------------------ build
def build(standalone: bool = True) -> int:
    say("Building Iridium.exe")
    say()
    if os.name != "nt":
        say("Iridium.exe is a Windows launcher. On this system just run:  python -m iridium serve --open")
        return 1
    if sys.version_info < (3, 10):
        say(f"Python {sys.version.split()[0]} is too old. Install Python 3.10 or newer from https://www.python.org/downloads/ and run this again.")
        return 1

    base, pyw = base_python()
    say(f"Python {sys.version.split()[0]} in {base}")
    icon = os.path.join(APP_DIR, "Iridium.ico")

    if is_store_python(base) or not os.path.exists(pyw):
        # The Microsoft Store Python keeps its files in a protected folder that cannot be copied.
        # A shortcut that runs pythonw with the launcher works there, so make that instead.
        say("This Python comes from the Microsoft Store, so its files cannot be copied into an Iridium.exe.")
        pyw_alias = shutil.which("pythonw") or pyw
        target = pyw_alias if pyw_alias and os.path.exists(pyw_alias) else sys.executable
        for dest in (os.path.join(APP_DIR, "Iridium.lnk"), os.path.join(desktop_dir(), "Iridium.lnk")):
            create_shortcut(dest, target, APP_DIR, icon, "Iridium: find the edge", f'"{os.path.join(APP_DIR, "iridium_launcher.py")}"')
            say(f"Created shortcut  {dest}")
        say("Double-click the Iridium shortcut (Desktop or this folder) to start. Iridium.pyw does the same.")
        return 0

    maj, mnr = sys.version_info[:2]
    needed = [f"python{maj}{mnr}.dll"] + RUNTIME_DLLS
    for name in needed:
        src = os.path.join(base, name)
        if os.path.exists(src):
            shutil.copy2(src, os.path.join(APP_DIR, name))
            say(f"copied  {name}")
        elif name.startswith("python"):
            say(f"{name} was not found in {base}; cannot build.")
            return 1
    exe = os.path.join(APP_DIR, EXE_NAME)
    shutil.copy2(pyw, exe)
    say(f"copied  pythonw.exe  ->  {EXE_NAME}  (the signature travels with it)")

    lib, dlls = os.path.join(base, "Lib"), os.path.join(base, "DLLs")
    for d in (lib, dlls):
        if not os.path.isdir(d):
            say(f"{d} is missing; this Python installation looks incomplete.")
            return 1
    pth_lines = [lib, dlls, ".", "import site", ""]
    # Python reads "<exe name>._pth" next to the exe, or "<dll name>._pth" next to the DLL; write both, same content.
    for name in ("Iridium._pth", f"python{maj}{mnr}._pth"):
        with open(os.path.join(APP_DIR, name), "w", encoding="utf-8") as f:
            f.write("\n".join(pth_lines))
    say("wrote   Iridium._pth")

    # smoke test before the launcher hook exists, so nothing starts: just check the runtime can load Iridium
    hook = os.path.join(APP_DIR, "iridium_app.pth")
    for h in (hook, os.path.join(APP_DIR, "Lib", "site-packages", "iridium_app.pth")):
        if os.path.exists(h):
            os.remove(h)
    say("checking the new Iridium.exe ...")
    env = dict(os.environ, IRIDIUM_LAUNCHER_NOAUTORUN="1")
    code = subprocess.call([exe, "-c", "import sqlite3, ssl, json, http.server, iridium; from iridium.dashboard.server import create_app"], cwd=APP_DIR, env=env)
    if code != 0:
        say(f"Iridium.exe could not load Iridium (exit code {code}). Nothing else was changed. Start Iridium.py still works.")
        return code
    say("ok: Iridium.exe can load Python and Iridium")
    # Python treats both this folder and this folder's Lib\site-packages as "site" folders when this folder is
    # the prefix; the hook goes in both so it runs whichever one this Python version scans.
    sp = os.path.join(APP_DIR, "Lib", "site-packages")
    os.makedirs(sp, exist_ok=True)
    for h in (hook, os.path.join(sp, "iridium_app.pth")):
        with open(h, "w", encoding="utf-8") as f:
            f.write("import iridium_launcher\n")
    say("wrote   iridium_app.pth  (this line is what starts the launcher)")

    for dest in (os.path.join(APP_DIR, "Iridium (shortcut).lnk"), os.path.join(desktop_dir(), "Iridium.lnk")):
        try:
            create_shortcut(dest, exe, APP_DIR, icon, "Iridium: find the edge")
            say(f"created shortcut  {dest}")
        except Exception as e:
            say(f"shortcut {dest} could not be created ({e}); Iridium.exe works without it")
    say()
    if standalone:                                   # install.py prints its own single "Done." line
        say("Done. Double-click the Iridium shortcut on your Desktop (or \"Iridium (shortcut)\" in this folder) to start.")
    say("Iridium.exe keeps the Python icon on purpose: changing it would break the signature Smart App Control checks.")
    say("Re-run make_app.py after you update or reinstall Python.")
    return 0


if __name__ == "__main__":
    rc = build()
    if sys.stdin is not None and sys.stdin.isatty():
        try:
            input("\n  Press Enter to close...")
        except EOFError:
            pass
    sys.exit(rc)
