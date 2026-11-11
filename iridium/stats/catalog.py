"""
The Stat Catalog: a single place to ask "what does Iridium track for this
sport?": used by the dashboard, the docs generator, and the trend engine.
"""
from __future__ import annotations

from typing import Dict, List, Optional

from .. import sports
from ..sports.base import StatDef


def for_sport(sport: str) -> List[StatDef]:
    return sports.get(sport).stats


def by_category(sport: str) -> Dict[str, List[StatDef]]:
    return sports.get(sport).stats_by_category()


def find(sport: str, key: str) -> Optional[StatDef]:
    return next((s for s in for_sport(sport) if s.key == key), None)


def as_rows(sport: str) -> List[Dict[str, object]]:
    return [
        {"key": s.key, "label": s.label, "entity": s.entity, "category": s.category,
         "higher_is_better": s.higher_is_better, "unit": s.unit, "source": s.source, "description": s.description}
        for s in for_sport(sport)
    ]


def coverage_summary() -> Dict[str, object]:
    out = {}
    for k, spec in sports.SPECS.items():
        cats = spec.stats_by_category()
        out[k] = {"name": spec.name, "total": len(spec.stats), "by_category": {c: len(v) for c, v in cats.items()},
                  "live_sources": sorted({s.source for s in spec.stats if s.source not in ("external", "derived")}),
                  "external_needed": sum(1 for s in spec.stats if s.source == "external")}
    out["_total"] = sports.total_stat_count()
    return out


def markdown_table(sport: str) -> str:
    spec = sports.get(sport)
    lines = [f"## {spec.name}: {len(spec.stats)} stats", "", "| Category | Stat | Who | Better | Source | Note |", "|---|---|---|---|---|---|"]
    for c, items in spec.stats_by_category().items():
        for s in items:
            hib = "higher" if s.higher_is_better else ("lower" if s.higher_is_better is False else "neutral")
            lines.append(f"| {c} | {s.label} | {s.entity} | {hib} | {s.source} | {s.description} |")
    return "\n".join(lines)
