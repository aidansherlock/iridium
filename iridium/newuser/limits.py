"""2. Sportsbook limits.

Sportsbooks limit accounts that win, or that only ever take good prices, sometimes within days. Nobody tells a new bettor that.
So the user can mark a book as "limited" (Settings > Profile). A limited book is treated as a book the user cannot bet at:

  * the pricing bridge leaves its quotes out when it looks for the best usable price (markets.bridge.allowed), so from the
    next scan another book's price is used, or the row says none of your books price it;
  * the board's read-time overlay (engine.board.project_status) takes the stake off a stored decision whose best price was at
    that book, at once, without waiting for a scan;
  * the Lens's venue ladder (engine.lens) leaves the book out, so no stake is ever worked out there.

The book's prices are still in Research, where every book is shown: that page is the market, not a suggestion.
"""
from typing import Any, Dict, List

from ..journal import register_setting


def clean(v: Any) -> List[str]:
    if v is not None and not isinstance(v, (list, tuple)):
        raise TypeError("a list of books is expected")          # the save then keeps what was there (journal.save_settings)
    return sorted({str(x).strip().lower() for x in (v or []) if str(x).strip()})


register_setting("limited_books", [], clean)


def apply(s: Any, u: Dict[str, Any]) -> None:
    stored = u.get("limited_books")
    s.limited_books = clean(stored if isinstance(stored, (list, tuple)) else None)
