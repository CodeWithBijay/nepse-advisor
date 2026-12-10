"""How many shares to buy. The smallest of three limits wins:
risk limit (most you accept losing if the stop is hit), one-stock cap, and cash kept back."""
import math

FEE_RATE = 0.004   # brokerage etc. each way, rough


def shares(cash, risk_pct, entry, stop, max_stock_pct, reserve_pct):
    if entry <= 0 or stop <= 0 or stop >= entry:
        return {"ok": False, "error": "The stop price must be lower than the buy price."}
    per = entry - stop
    by_risk = math.floor(cash * risk_pct / 100 / per)
    by_cap = math.floor(cash * max_stock_pct / 100 / entry)
    by_cash = math.floor(cash * (1 - reserve_pct / 100) / entry)
    n = max(0, min(by_risk, by_cap, by_cash))
    why = "your risk limit" if n == by_risk else "the one-stock limit" if n == by_cap else "the cash you keep back"
    return {"ok": True, "shares": n, "why": why, "by_risk": by_risk, "by_cap": by_cap, "by_cash": by_cash,
            "loss_per_share": round(per, 2), "max_loss": round(n * per, 2),
            "cost": round(n * entry * (1 + FEE_RATE), 2)}


def default_stop(entry, pct=7.0):
    """Stop 7% below the buy price unless set by hand."""
    return round(entry * (1 - pct / 100), 1)
