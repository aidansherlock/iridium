# Vendor brief: Sportradar (Odds Comparison)

Public docs read on 23 December 2026. Nothing was bought, no account or trial was opened, no data was pulled. This is not legal advice and it does not say Iridium has a licence.

**Recommendation: do not buy now. The US package has no Pinnacle, there is no price history beyond the opening and the last price, and the data is checked once a minute. Ask the questions below only if the owner wants a large, contract-backed vendor for display rights. For Iridium's visuals it adds less than OpticOdds.**

## What it would add

The venue ladder (visual 3) gets a clean book, market and outcome tree with stable IDs and the book's own market IDs. Line movement (2) gets only two fixed points per book, the opening price and the last price before the book took the market down, plus a suspended flag; the steps in between would still come from Iridium's own polling. CLV (6) gets a closing line for the books in the package. Nothing here feeds execution (5), and the probability spectrum (1) only if Pinnacle is in the global package.

## Fields the visuals would use

| Need | Vendor field or endpoint | Visual | Source |
|---|---|---|---|
| Prices for one game | "Sport Event Markets" feed, base `https://api.sportradar.com/oddscomparison-prematch/` | 1, 3 | https://developer.sportradar.com/odds/reference/oc-prematch-overview, https://developer.sportradar.com/odds/docs/oc-ig-api-basics |
| Price | `markets[].books[].outcomes[].odds_decimal` (also `odds_american`, `odds_fraction`) | 1, 2, 3 | https://developer.sportradar.com/odds/docs/oc-ig-overview |
| Line | `outcomes[].handicap`; totals line field name unconfirmed | 3 | same page |
| Opening line | `outcomes[].open_odds_decimal`, `open_handicap` | 2, 6 | same page |
| Closing line | the last price shown once the book carries `removed` = true after the game goes live "can be interpreted as the closing line" | 2, 6 | https://developer.sportradar.com/odds/reference/oc-prematch-faq |
| Suspension | `removed` at `book` level (market) and at `outcome` level (selection) | 2 | same page |
| Side and market identity | `markets[].id` (`sr:market:`), `outcomes[].type` (for example `home_handicap`), `outcomes[].id` | 3 | https://developer.sportradar.com/odds/docs/oc-ig-fundamentals |
| Book's own identifiers | `external_sport_event_id`, `external_market_id`, `external_outcome_id` | 3 | same page |
| Period identity | part of the market (the package lists period, half, quarter and inning splits) | 3 | https://developer.sportradar.com/odds/docs/oc-ig-overview |
| What changed, and when | "Sport Event Markets Change Log": events changed in the last 5 minutes, attribute `sport_event_markets_odds_change` | 2 | https://developer.sportradar.com/odds/reference/oc-prematch-faq |
| The book's own update time per price | unconfirmed: no per-outcome timestamp appears in the pages read | 2, 3 | https://developer.sportradar.com/odds/docs/oc-ig-fundamentals |
| Price history between open and close | unconfirmed: not described in the pages read | 2 | same |
| Refresh | "We check for changes to the data every 60 seconds" | 3 | https://developer.sportradar.com/odds/reference/oc-prematch-faq |
| Order book levels | not offered in this product | 5 | https://developer.sportradar.com/odds/reference/oc-prematch-overview |
| Settled results | not in Odds Comparison; a separate Sportradar sports API, unconfirmed | 6 | none |
| Pinnacle prices | not in the US package (its list: Consensus, MGM, DraftKings, FanDuel, BetRivers, PointsBet, Bet365.US.NJ, WilliamHillNewJersey, ESPNbetCom). In "OC Core" (140+ global bookmakers): unconfirmed | 1, 2, 6 | https://developer.sportradar.com/odds/reference/oc-prematch-overview, https://developer.sportradar.com/odds/reference/oc-core-overview |

## Adapter interface

```python
# iridium/data/sportradar.py   interface only: no network call is written until a contract is signed
from datetime import datetime
from typing import Dict, List, Optional, Protocol

from ..models import Quote, Snapshot


class SportradarOdds(Protocol):
    def odds(self, league_key: str, event_id: str) -> Optional[Snapshot]:
        """Current prices for one game. Quote.source_ts is None unless the vendor confirms a per-price
        clock (the change log time is per game, not per price); Quote.captured_ts = fetch time;
        Snapshot.ingested_ts = stored time. removed=true becomes Quote.status "suspended"."""
    def changed_since(self, league_key: str, since: datetime) -> List[str]:
        """Event ids whose odds changed (the change log covers 5 minutes; a longer gap is recorded as a gap)."""
    def open_close(self, league_key: str, event_id: str, book: str, market: str) -> Dict[str, Optional[Quote]]:
        """{"open": Quote from open_odds_decimal, "close": last price once the book is removed, else None}."""

# iridium/data/sources.py   gated until the vendor grants display rights in writing
# Source("sportradar", "Sportradar Odds Comparison", ("api.sportradar.com",),
#        "book prices with opening and closing lines", NEEDS_PERMISSION,
#        why="showing Sportradar data to users needs a signed data agreement")
```

## Questions for the vendor

1. Price: tiers, monthly or annual minimum, contract length, and whether US, Core, Player Props and Live are priced apart. List price: not published, ask.
2. Storage: may Iridium store prices on a user's computer, and for how long? Its ledger is sealed and never deletes a row.
3. Display: may the data be shown to end users in a paid product? In a free beta? On a public web demo with no login?
4. Is delayed display priced differently from real time? Is one-minute data already "delayed" in the contract's terms?
5. May figures worked out from the data (no-vig probabilities, CLV, break-even) be shown or exported where raw odds may not?
6. What attribution wording and logo are required, and where?
7. Caching: must the `cache-control` time on each feed be honoured as a hard limit?
8. Backfill: is there any historical odds archive (opening, closing, or full movement), from what date, and may it be kept?
9. On termination: must stored prices and derived figures be deleted, and how is that proved?
10. Is Pinnacle in OC Core, with opening and closing lines, and may Pinnacle prices be displayed? Is there a timestamp on each price?

## What to buy

An Odds Comparison Core licence that includes Pinnacle, plus display rights; without it nothing changes for Iridium, and even with it the stepped line history, order book depth and settled results stay impossible from this product alone.
