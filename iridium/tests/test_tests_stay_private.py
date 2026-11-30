"""The suite itself is on trial here: no test may reach the developer's data folder or inherit a key from the developer's
.env, whichever folder the suite is run from. The guard is the autouse fixture `private_desk` in conftest.py."""
import os
import re
import sys
from dataclasses import fields
from pathlib import Path

from iridium import config
from iridium.config import Settings
from iridium.data import licensed
from iridium.features import funnel

os.environ.setdefault("IRIDIUM_LAUNCHER_NOAUTORUN", "1")          # import the launcher without starting it
if str(config.ROOT) not in sys.path:
    sys.path.insert(0, str(config.ROOT))
import iridium_launcher as launcher  # noqa: E402

CREDENTIAL = re.compile(r"(_key|_token|_topic|_user|_chat_id|webhook|secret|password)$")


def test_every_default_path_is_inside_the_test_run_folder(tmp_path_factory):
    base = tmp_path_factory.getbasetemp().resolve()
    paths = {"config.DATA_DIR": config.DATA_DIR, "a new Settings().db_path": Settings().db_path, "the app's default settings": config.settings.db_path,
             "the install funnel file": funnel.file_path(), "the launcher log": launcher._log_path(), "the source cache": licensed.cache_dir()}
    outside = [what for what, p in paths.items() if base not in Path(p).resolve().parents]
    assert outside == []


def test_no_credential_reaches_a_test():
    names = [f.name for f in fields(Settings) if CREDENTIAL.search(f.name)]
    assert "odds_api_key" in names and len(names) >= 9          # the pattern still finds them
    for which, s in (("a new Settings()", Settings()), ("the app's default settings", config.settings)):
        assert [n for n in names if getattr(s, n)] == [], which
