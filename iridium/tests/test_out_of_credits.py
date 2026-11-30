"""When The Odds API says the key has no credits left, the user reads a plain sentence and the credits count reads 0.
Audit finding 5 (docs/audit/PHASE0-2026-11-30.md). No network: the HTTP layer is a stand-in."""
import json

import pytest

from iridium.data.http import HttpError
from iridium.data.odds_api import OUT_OF_CREDITS, OddsAPI

BODY = json.dumps({"message": "Usage quota has been reached.", "error_code": "OUT_OF_USAGE_CREDITS",
                   "details_url": "https://the-odds-api.com/liveapi/guides/v4/api-error-codes.html#out-of-usage-credits"})


class Refusing:
    """Stands in for Http: every request is refused the way the feed refuses it."""
    def __init__(self, status, body, headers):
        self.status, self.body, self.last_headers, self.calls = status, body, {}, 0
        self._headers = headers

    def get_json(self, url, params=None, **_kw):
        self.calls += 1
        self.last_headers = dict(self._headers)
        raise HttpError(url, self.status, self.body)


def test_out_of_credits_reads_as_a_sentence_and_zero_credits():
    api = OddsAPI("not-a-real-key", http=Refusing(401, BODY, {"x-requests-remaining": "0", "x-requests-used": "500"}))
    with pytest.raises(HttpError) as e:
        api.odds("basketball_nba")
    said = str(e.value)
    assert said == OUT_OF_CREDITS
    assert "http" not in said.lower() and "{" not in said and "not-a-real-key" not in said
    assert api.remaining == 0 and api.used == 500


def test_out_of_credits_is_zero_even_without_the_header():
    api = OddsAPI("not-a-real-key", http=Refusing(401, BODY, {}))
    with pytest.raises(HttpError):
        api.scores("basketball_nba")
    assert api.remaining == 0


def test_any_other_refusal_is_left_as_it_was():
    api = OddsAPI("not-a-real-key", http=Refusing(401, json.dumps({"message": "API key is not valid", "error_code": "INVALID_KEY"}), {}))
    with pytest.raises(HttpError) as e:
        api.odds("basketball_nba")
    assert "INVALID_KEY" in str(e.value) and e.value.status == 401
    assert api.remaining is None
