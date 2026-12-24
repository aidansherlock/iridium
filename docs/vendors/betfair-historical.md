# Vendor brief: Betfair Historical Data (BASIC, ADVANCED, PRO)

Public docs read on 23 December 2026. Nothing was bought, no account was opened, no data was pulled. This is not legal advice and it does not say Iridium has a licence.

**Recommendation: buy nothing for the product yet. Every package is sold "for personal, internal use only", so none of it may appear in the paid build, the beta or the public demo without a commercial licence. If the owner already holds a Betfair account, the free BASIC files are enough to test the adapter on the owner's own machine. PRO is the only package with the full ladder the depth curve needs.**

## What it would add

Execution (visual 5) gets a real exchange ladder to draw the cumulative depth curve and the average cost at size: PRO carries every level, ADVANCED only the best few, BASIC none. Line movement (2) gets a traded-price history with the market's own status changes, including suspensions. CLV and the reliability diagram (6) get the Betfair Starting Price and the settled winner per runner. It is an archive: files appear "5 days after the event settlement time", so it never feeds the live venue ladder (3), and it holds no Pinnacle price, so the probability spectrum (1) gains nothing.

## What each package carries

| Package | Frequency | Ladder | Volume | Source |
|---|---|---|---|---|
| BASIC | 1 minute | none: last traded price only | no | https://historicdata.betfair.com/files/Betfair-Historical-Data-Feed-Specification.pdf |
| ADVANCED | 1 second | best offers only (`batb`, `batl`); "top 3" levels per Betfair's own data team | yes | same PDF; https://betfair-datascientists.github.io/data/usingHistoricDataSite/ |
| PRO | tick (50 ms) | all levels (`atb`, `atl`) | yes | same |

## Fields the visuals would use

| Need | Vendor field | Package | Visual | Source |
|---|---|---|---|---|
| Venue's own time of each change | `pt` (published time, milliseconds since epoch) | all | 2, 5 | specification PDF above |
| Market and event identity | `mc[].id` (marketId), `marketDefinition.eventId`, `eventName`, `name`, `marketType`, `bettingType` | all | 2, 5 | same |
| Start time | `marketDefinition.marketTime`, `openDate` | all | 2, 6 | same |
| Suspension and close | `marketDefinition.status` (`OPEN`, `SUSPENDED`, `CLOSED`), `inPlay`, `suspendTime` | all | 2 | same |
| Runner identity and line | runner `id` (selectionId), `name`, `hc` (handicap) | all | 2, 5 | same |
| Last traded price | `rc[].ltp` | all | 2 | same |
| Best back and lay levels | `rc[].batb`, `rc[].batl` (level, price, size; size 0 removes) | ADVANCED | 5 | same |
| Full back and lay ladder | `rc[].atb`, `rc[].atl` (price, size; size 0 removes) | PRO | 5 | same |
| Traded size by price | `rc[].trd`; market total `tv` | ADVANCED, PRO | 5 | same |
| Closing reference | runner `bsp` (Betfair Starting Price), where `bspMarket` is true | all | 6 | same |
| Settled result | runner `status` (`WINNER`, `LOSER`, `REMOVED`, `PLACED`) | all | 6 | same |
| Commission for cost after fees | `marketDefinition.marketBaseRate` | all | 5 | same |
| US leagues (NFL, NBA, MLB, NHL) coverage and depth | unconfirmed: they would fall under "Other Sports" | | 5 | https://historicdata.betfair.com/ |
| Pinnacle prices | not included: this is Betfair Exchange data only | | 1 | same |

The PDF marks runner-level `tv` as present in ADVANCED and absent in PRO, which looks odd; treat it as unconfirmed.

Published prices, as listed on https://historicdata.betfair.com/ on 23 December 2026: BASIC free for every sport; ADVANCED £69 (horse racing, soccer), £49 (tennis, cricket, greyhounds), £39 (golf, other sports); PRO £230, £230, £150, £150, £150, £99, £79 in the same order. The unit (per month of data, per sport) is unconfirmed on the page as read. Data from May 2015 to April 2016 is free. The service is for "registered Betfair customers"; whether a US resident can register is unconfirmed.

## Adapter interface

```python
# iridium/data/betfair_historical.py   interface only. It reads files the owner downloaded (like LAHMAN_DIR):
# Iridium makes no request to Betfair, so the registry entry has no host.
from datetime import datetime
from pathlib import Path
from typing import Iterator, List, Optional, Protocol

from ..models import Quote


class BetfairArchive(Protocol):
    def markets(self, folder: Path) -> List[str]:
        """Market ids found in the downloaded files."""
    def history(self, folder: Path, market_id: str, selection_id: str) -> Iterator[Quote]:
        """One Quote per change, oldest first. Quote.source_ts = pt, Quote.captured_ts = the file's read time,
        stored time is set by the Store. status "suspended" while marketDefinition.status is SUSPENDED."""
    def book_at(self, folder: Path, market_id: str, selection_id: str, at: datetime) -> Optional[Quote]:
        """The ladder rebuilt at one moment: verification "book_read", size, depth [(price, size), ...] best first.
        None for a BASIC file (no ladder); never a ladder padded beyond the levels the package carries."""
    def settled(self, folder: Path, market_id: str, selection_id: str) -> Optional[str]:
        """"won" | "lost" | "void" | None when the file has no settlement."""

# iridium/data/sources.py   personal mode only until Betfair grants a commercial licence
# Source("betfair_historical", "Betfair Historical Data", (), "exchange price history, ladder depth and settlement "
#        "from files you downloaded", NEEDS_PERMISSION,
#        why="Betfair sells this data for personal use only; showing it to users needs a commercial licence")
```

## Questions for the vendor

1. Price of a commercial licence: tiers, minimum, term. The download prices above are personal-use prices. Commercial price: not published, ask.
2. Storage: may the files and rebuilt ladders be stored on a user's computer, and for how long?
3. Display: may the data be shown to end users in a paid product? In a free beta? On a public web demo with no login?
4. All of it is at least five days old. Does that delay change the display terms compared with live Exchange data?
5. May figures worked out from the data (average cost at size, CLV against the starting price, no-vig probabilities) be shown where raw prices may not?
6. What attribution and copyright wording is required? The terms say notices must not be changed.
7. Caching and download limits on the historic data site and its download API.
8. Backfill: is the whole archive from May 2015 licensable in one purchase, and what do the bulk discounts cover?
9. On termination: must downloaded files, rebuilt ladders and derived figures be deleted? The terms let Betfair end the service "at any time".
10. Which US leagues have markets with real depth, and in which package? Pinnacle is not part of this product; confirm nothing here may be labelled as a Pinnacle or reference price.

## What to buy

Nothing for the product until Betfair quotes a commercial licence; for the owner's own research, the free BASIC files (price path and settlement) or PRO for one sport (full ladder). Without PRO and a commercial licence, a historical exchange depth curve stays impossible in anything a user sees.
