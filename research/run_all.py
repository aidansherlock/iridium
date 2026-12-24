"""Run the four research scripts on one scratch database and write every result file.

    python run_all.py <path to a scratch iridium.sqlite> [--environment demo] [--copy-to ../docs/qa/model/research]
"""
from __future__ import annotations

import argparse
from pathlib import Path

import calibration
import clv_bootstrap
import devig_agreement
import quotes_asof


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("db")
    ap.add_argument("--environment", default="demo")
    ap.add_argument("--out", default=None)
    ap.add_argument("--copy-to", default=None, help="also copy the result files here, and write devig-agreement.md beside them")
    a = ap.parse_args()
    tail = (["--out", a.out] if a.out else []) + (["--copy-to", a.copy_to] if a.copy_to else [])
    db = [a.db, "--environment", a.environment] + tail
    codes = [quotes_asof.main(db), devig_agreement.main(tail + (["--markdown", str(Path(a.copy_to) / "devig-agreement.md")] if a.copy_to else [])),
             clv_bootstrap.main(db), calibration.main(db)]
    return max(codes)


if __name__ == "__main__":
    raise SystemExit(main())
