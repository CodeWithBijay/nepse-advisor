"""Practice account: pretend money, real closing prices, the app's own suggestions.
Rules (fixed in advance, never tuned afterwards):
  buy   the top-scored stocks rated Buy or Watch (score 6+), up to MAX_POS at once,
        sized like the real advice (risk limit, one-stock cap, cash kept back), at the day's close
  sell  when the close hits the stop (7% below entry), the score falls to Reduce or Sell, or after HOLD_DAYS days
Costs: 0.4% fee each way and the capital gains tax on profit, so results are not flattered.
Each trading day is processed once, so refreshing the same day twice changes nothing."""
import math

import sizing as S

MAX_POS = 5
HOLD_DAYS = 10
FEE = 0.004


def new_state(cash):
    return {"start_cash": float(cash), "cash": float(cash), "positions": {}, "closed": [], "curve": [], "last_date": None, "mkt": 100.0}


def _equity(st, prices):
    return st["cash"] + sum(p["qty"] * (prices.get(s, {}).get("close", p["entry"])) for s, p in st["positions"].items())


def step(st, today, settings):
    date, prices = today.get("date"), today.get("prices", {})
    if not date or (st["last_date"] and date <= st["last_date"]):
        return st
    picks = {p["symbol"]: p for p in today.get("picks", [])}
    cgt = settings["cgt"] / 100
    sold_today = set()
    for sym, pos in list(st["positions"].items()):
        pr = prices.get(sym)
        if not pr:
            continue
        pos["age"] += 1
        close = pr["close"]
        band = picks.get(sym, {}).get("band")
        reason = "stop hit" if close <= pos["stop"] else "score fell" if band in ("Reduce", "Sell") else "held 10 days" if pos["age"] >= HOLD_DAYS else None
        if reason:
            gross = pos["qty"] * close
            proceeds = gross * (1 - FEE)
            basis = pos["qty"] * pos["entry"] * (1 + FEE)
            tax = max(0.0, proceeds - basis) * cgt
            st["cash"] += proceeds - tax
            st["closed"].append({"symbol": sym, "opened": pos["opened"], "closed": date, "qty": pos["qty"], "entry": pos["entry"], "exit": close,
                                 "pnl": round(proceeds - tax - basis, 2), "reason": reason})
            sold_today.add(sym)
            del st["positions"][sym]
    equity = _equity(st, prices)
    for p in sorted(today.get("picks", []), key=lambda x: -x["score"]):
        if len(st["positions"]) >= MAX_POS:
            break
        sym = p["symbol"]
        if p["band"] not in ("Buy", "Watch") or sym in st["positions"] or sym in sold_today or sym not in prices:
            continue
        entry = prices[sym]["close"]
        r = S.shares(equity, settings["risk"], entry, S.default_stop(entry, settings["stop_pct"]), settings["max_stock"], settings["reserve"])
        n = min(r.get("shares", 0), math.floor(st["cash"] / (entry * (1 + FEE))))
        if r.get("ok") and n >= 1:
            st["cash"] -= n * entry * (1 + FEE)
            st["positions"][sym] = {"qty": n, "entry": entry, "stop": S.default_stop(entry, settings["stop_pct"]), "opened": date, "age": 0, "score": p["score"]}
    liquid = [prices[s]["change_pct"] for s in picks if s in prices]
    if st["curve"] and liquid:
        st["mkt"] *= 1 + (sum(liquid) / len(liquid)) / 100
    st["curve"].append({"date": date, "equity": round(_equity(st, prices), 2), "market": round(st["mkt"], 3)})
    st["last_date"] = date
    return st


def summary(st, today):
    prices = today.get("prices", {})
    eq = _equity(st, prices) if st["curve"] else st["cash"]
    peak, dd = 0.0, 0.0
    for c in st["curve"]:
        peak = max(peak, c["equity"]); dd = max(dd, (peak - c["equity"]) / peak if peak else 0)
    wins = [t for t in st["closed"] if t["pnl"] > 0]
    pos = [{"symbol": s, "qty": p["qty"], "entry": p["entry"], "stop": p["stop"], "price": prices.get(s, {}).get("close", p["entry"]),
            "days": p["age"], "opened": p["opened"]} for s, p in st["positions"].items()]
    return {"start": st["start_cash"], "equity": round(eq), "cash": round(st["cash"]), "return_pct": round((eq / st["start_cash"] - 1) * 100, 2),
            "market_pct": round(st["mkt"] - 100, 2) if st["curve"] else 0.0, "days": len(st["curve"]), "closed": len(st["closed"]),
            "win_rate": round(len(wins) / len(st["closed"]), 2) if st["closed"] else None,
            "max_drawdown_pct": round(dd * 100, 1), "positions": pos, "trades": st["closed"][-12:][::-1],
            "curve": [{"d": c["date"], "e": round(c["equity"] / st["start_cash"] * 100, 2), "m": c["market"]} for c in st["curve"]][-250:],
            "last_date": st["last_date"]}
