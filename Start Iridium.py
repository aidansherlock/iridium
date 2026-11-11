"""
Iridium: start the dashboard WITH a console window (handy for seeing what it is doing).
Double-click this file, or run:  python "Start Iridium.py"
Keep the window open while you use Iridium; close it (or press Ctrl+C) to stop.

Prefer Iridium.exe or the Iridium shortcut for everyday use (no window). make_app.py builds them.
"""
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))
os.chdir(ROOT)

if sys.version_info < (3, 10):
    print(f"  Python {sys.version.split()[0]} is too old. Install Python 3.10 or newer from https://www.python.org/downloads/")
    input("  Press Enter to close...")
    sys.exit(1)

sys.exit(subprocess.call([sys.executable, "-m", "iridium", "serve", "--open"]))
