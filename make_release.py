"""
Build the beta release archive from an ALLOWLIST and print its SHA-256.

    python make_release.py            -> dist/iridium-<version>.zip and dist/iridium-<version>.sha256

Only the paths below go in. Nothing else does: no `.env`, no `data/` (databases, backups), no caches, no screenshots, no
test databases. Review the printed manifest before sharing the archive; the checksum goes in the invitation.
"""
from __future__ import annotations

import hashlib
import io
import re
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
VERSION = re.search(r'__version__\s*=\s*"([^"]+)"', (ROOT / "iridium" / "__init__.py").read_text(encoding="utf-8")).group(1)
ALLOW_FILES = ["README.md", "pyproject.toml", "requirements.txt", ".env.example", "Iridium.ico", "Iridium.pyw", "Start Iridium.py", "Scan and Alert.py", "install.py", "iridium_launcher.py", "make_app.py", "make_release.py"]
ALLOW_DIRS = {"iridium": {".py", ".html", ".css", ".js", ".mjs", ".svg", ".png", ".ico", ".woff2", ".woff", ".json", ".txt", ".webmanifest", ".m4a"},
              "docs": {".md", ".py", ".png", ".jpg", ".webm"}, "packaging": {".md", ".spec", ".yml"}}
DENY_TOP = {"data", "dist", "showcase"}            # top-level only: iridium/data is the data-source package and must ship
DENY_PARTS = {"__pycache__", ".pytest_cache", "backups", "shots", "node_modules", ".git", "tests"}
DENY_NAMES = {".env", ".DS_Store"}
DENY_SUFFIX = {".sqlite", ".sqlite-journal", ".db", ".pyc", ".log"}


def wanted(p: Path) -> bool:
    rel = p.relative_to(ROOT)
    if rel.parts[0] in DENY_TOP or any(part in DENY_PARTS for part in rel.parts) or p.name in DENY_NAMES or p.suffix.lower() in DENY_SUFFIX:
        return False
    top = rel.parts[0]
    if len(rel.parts) == 1:
        return p.name in ALLOW_FILES
    return top in ALLOW_DIRS and p.suffix.lower() in ALLOW_DIRS[top]


def build(dist: Path = ROOT / "dist") -> tuple[Path, str, list[str]]:
    dist.mkdir(exist_ok=True)
    files = sorted(p for p in ROOT.rglob("*") if p.is_file() and wanted(p))
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for p in files:
            info = zipfile.ZipInfo(f"iridium-{VERSION}/{p.relative_to(ROOT).as_posix()}", date_time=(2026, 1, 1, 0, 0, 0))   # fixed timestamps: the same tree gives the same checksum
            info.compress_type = zipfile.ZIP_DEFLATED
            z.writestr(info, p.read_bytes())
    data = buf.getvalue()
    out = dist / f"iridium-{VERSION}.zip"
    out.write_bytes(data)
    digest = hashlib.sha256(data).hexdigest()
    (dist / f"iridium-{VERSION}.sha256").write_text(f"{digest}  {out.name}\n", encoding="utf-8")
    return out, digest, [p.relative_to(ROOT).as_posix() for p in files]


if __name__ == "__main__":
    out, digest, manifest = build()
    print("\n".join(manifest))
    print(f"\n{len(manifest)} files -> {out} ({out.stat().st_size:,} bytes)\nSHA-256 {digest}")
    bad = [m for m in manifest if m.endswith(".sqlite") or m == ".env" or m.startswith("data/")]
    if "iridium/data/store.py" not in manifest:      # 0.10.0 shipped without the iridium/data package and would not start
        bad.append("MISSING iridium/data/store.py")
    sys.exit(1 if bad else 0)
