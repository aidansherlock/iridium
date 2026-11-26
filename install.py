"""
Iridium: one-time setup. Double-click this file (or run:  python install.py).

Iridium needs nothing but Python 3.10 or newer; there are no packages to download.
This script:
  1. creates your settings file (.env) from the example,
  2. checks the installation (python -m iridium doctor),
  3. builds Iridium.exe and a desktop shortcut (see make_app.py for how, and why it is safe with Smart App Control).
No batch or PowerShell scripts are used anywhere.
"""
import os
import shutil
import sys
from pathlib import Path

ROOT = os.path.dirname(os.path.abspath(__file__))
os.chdir(ROOT)
sys.path.insert(0, ROOT)

BANNER = r"""
        o
       //
      //     IRIDIUM  -  setup
     //      find the edge
"""


def main() -> int:
    print(BANNER)
    if sys.version_info < (3, 10):
        print(f"  Python {sys.version.split()[0]} is too old. Install Python 3.10 or newer from https://www.python.org/downloads/")
        print("  In the installer tick \"Add python.exe to PATH\", then open this folder in Terminal and run:  py -3 install.py")
        return 1
    print(f"  Using Python {sys.version.split()[0]} at {sys.executable}\n")

    # Install funnel stamp (IRI-70): lives in data/install_funnel.json even before the first launch.
    try:
        from iridium.features import funnel
        funnel.stamp("install_started")
        root = Path(ROOT)
        if funnel.mark_of_the_web(root / "install.py") or funnel.mark_of_the_web(root / "README.md"):
            print("  Windows still has the download mark on these files.")
            print("  Right-click the original iridium-<version>.zip you downloaded > Properties > tick Unblock > OK, then unzip into a new folder.")
            print("  Continuing anyway.\n")
    except Exception as e:
        print(f"  (funnel stamp skipped: {e.__class__.__name__})")

    print("  [1/3] Your settings file")
    if not os.path.exists(".env"):
        shutil.copy(".env.example", ".env")
        print("        Created .env. Without a key Iridium runs in demo mode. To go live, paste your Odds API key in the dashboard (Settings > Data Connections).")
    else:
        print("        .env already exists, leaving it alone.")

    print("\n  [2/3] Checking the installation (technical details below; 'ODDS_API_KEY missing' just means demo mode, which is normal)")
    from iridium.cli import main as cli_main
    try:
        cli_main(["doctor", "--no-banner"])          # this script already printed its own banner
    except SystemExit:
        pass

    print("\n  [3/3] Building Iridium.exe and the desktop shortcut")
    if os.name == "nt":
        import make_app
        rc = make_app.build(standalone=False)       # this script prints the one "Done." below
        if rc != 0:
            print("\n  Iridium.exe could not be built, but nothing is broken: double-click  Iridium.pyw  (no window) or  Start Iridium.py  (with a window) to run it.")
            print("  If those also fail, open this folder in Terminal (Shift+right-click) and run:  py -3 install.py")
    else:
        print("        (Windows only.) Start Iridium with:  python -m iridium serve --open")

    print("\n  Done. Next: double-click the Iridium shortcut on your Desktop, then press Scan (top right). Demo works with no API key.")
    return 0


if __name__ == "__main__":
    code = main()
    if sys.stdin is not None and sys.stdin.isatty():
        try:
            input("\n  Press Enter to close...")
        except EOFError:
            pass
    sys.exit(code)
