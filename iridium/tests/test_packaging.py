"""A pip install must ship every dashboard file. Audit finding 8 (docs/audit/PHASE0-2026-11-30.md)."""
import fnmatch
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def test_package_data_covers_every_static_file():
    text = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    globs = re.findall(r'"([^"]+)"', re.search(r"^iridium = \[(.+)\]$", text, re.M).group(1))
    pkg = ROOT / "iridium"
    files = [f.relative_to(pkg).as_posix() for f in (pkg / "dashboard" / "static").rglob("*") if f.is_file()]
    assert files
    # setuptools globs do not cross a folder: "js/*" is the files in js, not in js/pages
    missed = [f for f in files if not any(fnmatch.fnmatch(f, g) and f.count("/") == g.count("/") for g in globs)]
    assert not missed, f"not in package-data: {sorted({m.rsplit('/', 1)[0] for m in missed})}"
