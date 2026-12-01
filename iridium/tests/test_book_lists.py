"""The two lists of sportsbooks a user keeps (the books they use, the books that limited them) are lists. One piece of
text, a number or a mapping sent in their place is not a list of books: what was saved stays, nothing is read letter by
letter, and the save does not fail."""
import pytest

from iridium.config import Settings
from iridium.dashboard.server import create_app
from iridium.data.store import Store
from iridium.journal import Journal
from iridium.newuser import limits

LISTS = ["my_books", "limited_books"]
NOT_A_LIST = ["draftkings", "draftkings,fanduel", "", 5, 0, True, {"draftkings": 1}]


@pytest.fixture
def journal(tmp_path):
    return Journal(Store(tmp_path / "d.sqlite"))


@pytest.mark.parametrize("key", LISTS)
@pytest.mark.parametrize("sent", NOT_A_LIST)
def test_anything_that_is_not_a_list_leaves_the_saved_books_alone(journal, key, sent):
    journal.save_settings({key: ["draftkings", "fanduel"]})
    assert journal.save_settings({key: sent})[key] == ["draftkings", "fanduel"]
    assert journal.settings()[key] == ["draftkings", "fanduel"]


@pytest.mark.parametrize("key", LISTS)
def test_a_list_is_saved_and_an_empty_list_or_nothing_clears_it(journal, key):
    assert journal.save_settings({key: [" DraftKings ", "fanduel"]})[key] == ["draftkings", "fanduel"]
    assert journal.save_settings({key: []})[key] == []
    journal.save_settings({key: ["draftkings"]})
    assert journal.save_settings({key: None})[key] == []


def test_the_rest_of_the_request_is_still_saved(journal):
    out = journal.save_settings({"my_books": "draftkings", "limited_books": 5, "bankroll": 2500})
    assert (out["bankroll"], out["my_books"], out["limited_books"]) == (2500.0, [], [])


def test_a_stored_value_that_is_not_a_list_reads_as_no_limited_books():
    s = Settings(odds_api_key="")
    limits.apply(s, {"limited_books": "draftkings"})
    assert getattr(s, "limited_books") == []
    limits.apply(s, {"limited_books": ["FanDuel"]})
    assert getattr(s, "limited_books") == ["fanduel"]


def test_the_settings_request_answers_and_changes_nothing(tmp_path):
    c = create_app(Settings(db_path=tmp_path / "iridium.sqlite", odds_api_key="")).client()
    c.post("/api/settings", json={"my_books": ["draftkings"], "limited_books": ["fanduel"]})
    for sent in NOT_A_LIST:
        r = c.post("/api/settings", json={"my_books": sent, "limited_books": sent})
        assert r.status_code == 200, (sent, r.status_code)
    saved = c.get("/api/settings").json()
    assert (saved["my_books"], saved["limited_books"]) == (["draftkings"], ["fanduel"])
