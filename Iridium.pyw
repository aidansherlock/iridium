"""
Iridium: start the dashboard with no console window.

Double-click this file if you do not have Iridium.exe yet (make_app.py builds it).
Windows runs .pyw files with pythonw.exe, so nothing pops up: the dashboard simply opens in your browser.
Everything the launcher does is written to data/launcher.log.
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
os.environ["IRIDIUM_LAUNCHER_NOAUTORUN"] = "1"

import iridium_launcher  # noqa: E402

sys.exit(iridium_launcher.main())
