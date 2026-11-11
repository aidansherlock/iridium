"""
Iridium — run one scan and push new picks to your phone.
Schedule this in Windows Task Scheduler (e.g. every 30 minutes):
    Program:   python
    Arguments: "C:\path\to\Iridium\Scan and Alert.py"
"""
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))
os.chdir(ROOT)
sys.exit(subprocess.call([sys.executable, "-m", "iridium", "scan", "--alert"]))
