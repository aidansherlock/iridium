"""
The AI analyst: explains a decision from its verified inputs, and only from them.

Numbers (probabilities, EV, stakes) come from the deterministic, versioned code and are passed to the
analyst as a packet of timestamped inputs, each with an id. The explanation must cite those ids, name
what is unknown, and give the strongest counterargument. It never invents an injury report, liquidity
or a calibrated probability: the packet is the whole world it can talk about.

With no language-model key configured (ANTHROPIC_API_KEY), the deterministic writer below renders the
same packet into plain English. With a key, the model is asked to write from the packet under those
rules; its text is returned next to the packet so every claim can be checked against an input.
"""
from __future__ import annotations

import json
import os
from typing import Any, Dict, List, Optional

from ..core.odds import fmt_american
from ..models import REASON_TEXT

ANALYST_VERSION = "analyst/1"


def packet(pick: Dict[str, Any], event_view: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """The sourced inputs behind one decision: each item has an id, a value, a source and a timestamp."""
    items: List[Dict[str, Any]] = []
    n = 0

    def add(kind: str, value: Any, source: str, ts: Optional[str], note: str = "") -> str:
        nonlocal n
        n += 1
        iid = f"i{n}"
        items.append({"id": iid, "kind": kind, "value": value, "source": source, "ts": ts, "note": note})
        return iid
    ev = pick.get("event", {})
    v = pick.get("best_venue")
    fr = pick.get("freshness") or {}
    cur = pick.get("current") or {}
    add("selection", f"{pick.get('side')} {pick.get('market')} {pick.get('point') if pick.get('point') is not None else ''}".strip(), "decision snapshot", pick.get("scan_at"), f"{ev.get('away')} @ {ev.get('home')}, starts {ev.get('commence')}")
    add("reference_probability", pick.get("fair_prob"), f"{pick.get('fair_source')} (vig removed)", (fr.get("reference") or {}).get("age_min") and pick.get("scan_at"), f"reference status {(fr.get('reference') or {}).get('status')}")
    if v:
        add("offer", {"venue": v.get("venue"), "decimal": v.get("decimal"), "american": fmt_american(v["decimal"]) if v.get("decimal") and v["decimal"] > 1 else None, "raw_price": v.get("raw_price"), "size": v.get("size"), "fee": v.get("fee"), "fee_known": v.get("fee_known")},
            f"{v.get('verification')} at {v.get('venue')}", v.get("captured_ts"), f"price changed {v.get('source_ts')}; status {v.get('quote_status')}")
    add("net_ev", pick.get("ev"), "deterministic cash-flow EV at the quoted price after fees", pick.get("scan_at"))
    add("edge_points", pick.get("edge"), "reference minus implied probability", pick.get("scan_at"))
    pf = pick.get("portfolio") or {}
    add("stake", {"approved": pick.get("stake"), "unconstrained_kelly": pf.get("unconstrained_stake"), "binding": pf.get("binding")}, "quarter Kelly, capped, fitted under exposure limits", pick.get("scan_at"))
    if pick.get("model_prob") is not None:
        add("model_probability", pick.get("model_prob"), f"experimental model ({pick.get('model_status')}), not used for stakes", pick.get("scan_at"))
    for s in (pick.get("signals") or [])[:8]:
        add("signal", {"family": s.get("family"), "type": s.get("type"), "score": s.get("score"), "side": s.get("side"), "point": s.get("point")}, "signal ledger", s.get("fired_at"), (s.get("explanation") or [""])[0])
    for c in pick.get("conflicts") or []:
        add("conflict", c, "signals on the other side", pick.get("scan_at"))
    for code in pick.get("reason_codes") or []:
        add("reason", code, "eligibility policy", pick.get("scan_at"), REASON_TEXT.get(code, code))
    if cur:
        add("current_status", {"eligibility": cur.get("eligibility"), "actionable": cur.get("actionable"), "reasons": cur.get("reasons")}, "read-time projection", cur.get("as_of"))
    cov = (event_view or {}).get("coverage") or {}
    if cov:
        add("coverage", {"profiles": cov.get("profiles"), "player_logs": cov.get("player_logs"), "model_inputs_missing": cov.get("model_inputs_missing")}, "scan coverage", pick.get("scan_at"))
    unknown = []
    if not v:
        unknown.append("no usable price")
    elif v.get("raw_price") is not None and v.get("verification") != "book_read":
        unknown.append("venue order book not read: size and executable price unknown")
    if not cov or (cov.get("player_logs") or {}).get("home", 0) == 0:
        unknown.append("no player game logs for at least one team; lineups and injuries are not observed")
    unknown.append("injury reports, weather and lineups are not in the inputs unless a signal above names them")
    return {"version": ANALYST_VERSION, "selection_key": pick.get("selection_key"), "policy_version": pick.get("policy_version"), "items": items, "unknowns": unknown}


def write_deterministic(pk: Dict[str, Any]) -> str:
    by = {i["id"]: i for i in pk["items"]}
    get = lambda kind: next((i for i in pk["items"] if i["kind"] == kind), None)
    sel, ref, off, evi, stake = get("selection"), get("reference_probability"), get("offer"), get("net_ev"), get("stake")
    lines = []
    if sel:
        lines.append(f"Selection: {sel['value']} ({sel['note']}) [{sel['id']}].")
    if ref and ref["value"] is not None:
        lines.append(f"The reference estimate is {100*float(ref['value']):.1f}% from {ref['source']} [{ref['id']}]; {ref['note']}.")
    if off:
        o = off["value"]
        price = (f"${o['raw_price']:.2f} a share" if o.get("raw_price") is not None else (o.get("american") or f"{o.get('decimal')}"))
        lines.append(f"The offer is {price} at {o['venue']}, {off['source']}, verified at {off['ts']} [{off['id']}]" + (f", {o['size']:.0f} shares on the book" if o.get("size") else "") + (", fee unknown" if o.get("fee_known") is False else "") + ".")
    if evi and evi["value"] is not None:
        lines.append(f"Net expected value at that price is {100*float(evi['value']):+.2f}% of the money risked after fees [{evi['id']}].")
    if stake:
        sv = stake["value"]
        lines.append(f"Approved stake {sv.get('approved')} (unconstrained Kelly {sv.get('unconstrained_kelly')}" + (f", limited by the {sv['binding']} cap" if sv.get("binding") else "") + f") [{stake['id']}].")
    sigs = [i for i in pk["items"] if i["kind"] == "signal"]
    if sigs:
        lines.append("Evidence for: " + "; ".join(f"{s['value']['family']} {s['value']['type']} scored {s['value']['score']:.0f} at {s['ts']} [{s['id']}]" for s in sigs[:4]) + ".")
    cons = [i for i in pk["items"] if i["kind"] == "conflict"]
    if cons:
        lines.append("Strongest counterargument: " + cons[0]["value"] + f" [{cons[0]['id']}].")
    else:
        lines.append("Strongest counterargument: no signal on the other side was recorded; absence of a counter-signal is not confirmation.")
    reasons = [i for i in pk["items"] if i["kind"] == "reason"]
    if reasons:
        lines.append("Why it is not actionable: " + "; ".join(f"{r['note']} [{r['id']}]" for r in reasons) + ".")
    cur = get("current_status")
    if cur:
        lines.append(f"Right now: {cur['value'].get('eligibility')} as of {cur['ts']} [{cur['id']}].")
    lines.append("Unknown: " + "; ".join(pk["unknowns"]) + ".")
    lines.append("Every number above comes from a timestamped input in the packet; the model estimate, where shown, is experimental and never sizes a stake.")
    return "\n".join(lines)


SYSTEM = ("You are Iridium's analyst. You explain a sports-betting decision using ONLY the inputs in the packet. Every factual claim must cite an input id in square "
          "brackets. Do not invent injuries, lineups, weather, liquidity or probabilities. Keep the numbers exactly as given. State what is unknown. Give the strongest "
          "counterargument. Plain English, no hype, at most 180 words. Never tell the user to bet; describe the decision state.")


EXTERNAL_HOST = "api.anthropic.com"


def external_packet(pk: Dict[str, Any]) -> Dict[str, Any]:
    """The packet as it leaves the machine: the stake and bankroll-derived amounts are omitted; the decision inputs stay."""
    out = dict(pk)
    out["items"] = [dict(i, value="[omitted: financial detail is not sent]") if i.get("kind") == "stake" else i for i in pk.get("items", [])]
    return out


def write_with_model(pk: Dict[str, Any], settings: Any) -> Optional[str]:
    """Ask a language model to write from the packet. Returns None when no key is configured or the call fails.
    The call leaves the machine (EXTERNAL_HOST); the packet it carries is `external_packet(pk)`."""
    key = os.environ.get("ANTHROPIC_API_KEY") or getattr(settings, "anthropic_api_key", "")
    if not key:
        return None
    import urllib.request
    body = {"model": os.environ.get("IRIDIUM_LLM_MODEL", "claude-sonnet-4-5"), "max_tokens": 400, "system": SYSTEM,
            "messages": [{"role": "user", "content": "Packet:\n" + json.dumps(external_packet(pk), default=str) + "\n\nWrite the explanation."}]}
    req = urllib.request.Request("https://api.anthropic.com/v1/messages", data=json.dumps(body).encode("utf-8"), method="POST",
                                 headers={"x-api-key": key, "anthropic-version": "2023-06-01", "content-type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            data = json.loads(r.read().decode("utf-8"))
        text = "".join(part.get("text", "") for part in data.get("content", []) if part.get("type") == "text").strip()
        return text or None
    except Exception:
        return None


def explain(pick: Dict[str, Any], event_view: Optional[Dict[str, Any]], settings: Any) -> Dict[str, Any]:
    pk = packet(pick, event_view)
    text = write_with_model(pk, settings)
    source = "language model, from the packet only"
    if not text:
        text, source = write_deterministic(pk), "deterministic writer (no language-model key configured)"
    cited = {c for c in __import__("re").findall(r"\[(i\d+)\]", text)}
    external = source.startswith("language")
    return {"text": text, "source": source, "packet": pk, "cited": sorted(cited), "uncited_claims_possible": external and not cited,
            "external": external, "external_host": EXTERNAL_HOST if external else None,
            "disclosure": (f"This explanation was written by an external language model at {EXTERNAL_HOST} from the evidence packet shown; the packet sent omitted your stake and bankroll."
                           if external else "This explanation was written on this machine by the deterministic writer; nothing left the computer.")}
