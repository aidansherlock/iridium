# Vendor brief: OpticOdds

Public docs read on 23 December 2026. Nothing was bought, no account or trial was opened, no data was pulled. This is not legal advice and it does not say Iridium has a licence.

**Recommendation: ask for a quote first. Of the three vendors this is the only one whose public docs show every missing input: per-quote update times, a suspension event, price history with open and close, order book levels for Kalshi and Polymarket, and grading. Do not build the adapter until the display rights below are answered in writing.**

## What it would add

Line movement (visual 2) gets each book's own change times, lock and unlock marks, and the opening and closing price, which Iridium today only has when its own scan happened to catch them. The venue ladder (3) gets one request with up to five books and a timestamp on every price. Execution (5) gets `[price, size]` levels for Kalshi and Polymarket without calling the venues' own gated APIs. CLV and the reliability diagram (6) get a closing price per selection and a graded result. The probability spectrum (1) gains nothing unless Pinnacle is on the key.

## Fields the visuals would use

| Need | Vendor field or endpoint | Visual | Source |
|---|---|---|---|
| Current two-sided prices, several books | `GET /api/v3/fixtures/odds`, at least 1 and at most 5 `sportsbook` per request | 1, 3 | https://developer.opticodds.com/reference/get_fixtures-odds |
| Price | `odds[].price` (`odds_format=DECIMAL`) | 1, 2, 3 | same page |
| Venue's own update time | `odds[].timestamp` (Unix seconds, fractional) | 2, 3 | same page; "when the exchange last updated": https://developer.opticodds.com/docs/opticodds-for-prediction-market-makers |
| Line and side identity | `odds[].points`, `selection_line`, `market_id`, `normalized_selection`, `grouping_key`, `is_main` | 3 | https://developer.opticodds.com/reference/get_fixtures-odds |
| Period and settlement identity | part of `market_id` / `market` (for example "1st Half Moneyline"); tie and overtime rule per market | 3 | market name seen in https://developer.opticodds.com/docs/odds-api-getting-started-guide; settlement rule text unconfirmed |
| Suspension | a price missing from `/fixtures/odds` is "for all intents and purposes suspended"; stream event `locked-odds` | 2 | https://developer.opticodds.com/reference/get_fixtures-odds, https://developer.opticodds.com/reference/get_stream-odds-sport |
| Live change feed | `GET /api/v3/stream/odds/{sport}` (server-sent events: `odds`, `locked-odds`, `fixture-status`, `ping`) | 2, 3 | https://developer.opticodds.com/reference/get_stream-odds-sport |
| Price history | `GET /api/v3/fixtures/odds/historical` with `include_timeseries`; `odds[].entries[]` = `price`, `timestamp`, `points`, `locked` | 2 | https://developer.opticodds.com/reference/get_fixtures-odds-historical |
| Opening and closing line | `odds[].olv` and `odds[].clv`, each `price` and `points` | 2, 6 | same page |
| Order book levels | `odds[].order_book` = list of `[price, size]`; `source_ids.market_id`, `source_ids.selection_id` | 5 | https://developer.opticodds.com/docs/opticodds-for-prediction-market-makers |
| Both sides of the book (bids and asks) | unconfirmed: the docs show one list per selection | 5 | same page |
| Max stake at a sportsbook | `odds[].limits.max` | 3 | https://developer.opticodds.com/reference/get_fixtures-odds |
| Scores | `GET /api/v3/fixtures/results` (`scores.home.total`, `scores.away.total`, `fixture.status`) | 6 | https://developer.opticodds.com/docs/odds-api-getting-started-guide |
| Graded result | `GET /api/v3/grader/odds` returns `result`: `Won`, `Lost`, `Refunded`, `Pending`, `Half Won`, `Half Lost` | 6 | same page |
| Pinnacle prices | unconfirmed. Pinnacle is named in prose as a reference book, but it was not in the part of the public book list that loaded | 1, 2, 6 | https://developer.opticodds.com/docs/opticodds-for-prediction-market-makers, https://opticodds.com/sportsbooks |

Limits stated in the docs: history is kept "on a rolling 2-month basis" and only up to just before the start; `include_timeseries` needs "a separate permission on your key"; historical endpoints allow 10 requests per 15 seconds. A longer backfill is unconfirmed.

## Adapter interface

```python
# iridium/data/opticodds.py   interface only: no network call is written until a contract is signed
from datetime import datetime
from typing import Any, Dict, List, Optional, Protocol

from ..models import Quote, Snapshot


class OpticOddsFeed(Protocol):
    def odds(self, league_key: str, books: List[str], markets: str = "h2h,spreads,totals") -> List[Snapshot]:
        """Current prices. Quote.source_ts = odds[].timestamp, Quote.captured_ts = fetch time,
        Snapshot.ingested_ts = stored time. A locked price is Quote.status "suspended", never dropped."""
    def history(self, league_key: str, event_id: str, book: str, market: str) -> List[Quote]:
        """Every recorded change for one book and market, oldest first, source_ts from entries[].timestamp."""
    def open_close(self, league_key: str, event_id: str, book: str, market: str) -> Dict[str, Optional[Quote]]:
        """{"open": Quote, "close": Quote} from olv and clv. A missing close is None, never a guess."""
    def order_book(self, venue: str, contract_id: str) -> Optional[Quote]:
        """One Quote with verification "book_read", size, and depth [(price, size), ...] cheapest first."""
    def result(self, league_key: str, event_id: str, market: str, outcome: str) -> Optional[str]:
        """"won" | "lost" | "push" | None while pending."""

# iridium/data/sources.py   gated until the vendor grants display rights in writing
# Source("opticodds", "OpticOdds", ("api.opticodds.com",), "odds, price history, order book levels and results",
#        NEEDS_PERMISSION, why="showing OpticOdds data to users needs a signed data agreement")
```

## Questions for the vendor

1. Price: tiers, monthly minimum, contract length, and what `include_timeseries`, `order_book` and the stream each add. List price: not published, ask.
2. Storage: may Iridium store quotes on a user's computer, and for how long? Its ledger is sealed and never deletes a row.
3. Display: may the data be shown to end users in a paid product? In a free beta? On a public web demo with no login?
4. Is delayed display priced differently from real time, and what delay counts?
5. May figures worked out from the data (no-vig probabilities, CLV, break-even) be shown or exported where raw odds may not?
6. What attribution wording is required, and where?
7. Caching and polling limits beyond the published rate limits.
8. Backfill: is anything older than two months available, and may it be kept?
9. On termination: must stored quotes and derived figures be deleted, and how is that proved?
10. Are Pinnacle odds on the key, with history and closing line, and may they be displayed? Same question for Kalshi and Polymarket order books: does OpticOdds hold the right to pass them on?

## What to buy

An API key with the historical time series permission, exchange order books and written display rights; without it the line chart shows only what Iridium's own scans caught, depth for Kalshi and Polymarket stays off in the paid build, and closing lines stay "unknown" whenever a scan missed the close.
