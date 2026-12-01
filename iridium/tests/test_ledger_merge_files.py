"""Reading testers' export files for the ledger merge (iridium/engine/ledger_merge.py load). A line that is not a ledger
row stops the merge and is named by file and line: a damaged export is found and corrected, never skipped or guessed at."""
import json

import pytest

from iridium import cli
from iridium.engine import ledger_merge as lm

GOOD = json.dumps({"schema_version": "prereg-1", "install_id": "install-a", "order_id": 1})


def write(tmp_path, name, *lines):
    f = tmp_path / name
    f.write_text("".join(line + "\n" for line in lines), encoding="utf-8")
    return f


def test_whole_files_load_and_blank_lines_are_skipped(tmp_path):
    write(tmp_path, "a.jsonl", GOOD, "", GOOD, "   ")
    write(tmp_path, "b.jsonl", GOOD)
    assert len(lm.load([str(tmp_path)])) == 3


@pytest.mark.parametrize("broken", [GOOD[:30], "{not json}", "[1, 2]", "5", '"text"', "null"])
def test_a_line_that_is_not_a_row_stops_the_load_and_is_named_by_file_and_line(tmp_path, broken):
    write(tmp_path, "a.jsonl", GOOD)
    bad = write(tmp_path, "week-2.jsonl", GOOD, "", broken, GOOD)          # the blank line counts: it is line 3 in the file
    with pytest.raises(ValueError) as e:
        lm.load([str(tmp_path)])
    msg = str(e.value)
    assert bad.name in msg and "line 3" in msg and "a.jsonl" not in msg


def test_a_file_that_is_not_text_is_named(tmp_path):
    bad = tmp_path / "export.jsonl"
    bad.write_bytes(GOOD.encode("utf-8") + b"\n\xff\xfe\x00\x01 not text \x80\n")
    with pytest.raises(ValueError) as e:
        lm.load([str(bad)])
    assert bad.name in str(e.value) and "codec" not in str(e.value)


def test_the_command_names_the_file_and_line_and_writes_nothing(tmp_path, capsys):
    src, out = tmp_path / "exports", tmp_path / "out"
    src.mkdir()
    bad = write(src, "week-2.jsonl", GOOD, GOOD[:30])
    assert cli.main(["ledger-merge", str(src), "--out", str(out)]) == 2
    printed = capsys.readouterr().out
    assert "Ledger merge stopped." in printed and bad.name in printed and "line 2" in printed and "Traceback" not in printed
    assert not out.exists() or not list(out.iterdir())
