"""Family ledger: transactions in, holdings out. Pure functions, no I/O, easy to test."""
TYPES = ("Buy", "Sell", "Bonus", "Right", "Dividend")


def holdings(txns):
    """Return {(person, symbol): {"qty": int, "wacc": float}} from transactions in order."""
    h = {}
    for t in txns:
        k = (t["person"], t["symbol"])
        cur = h.get(k, {"qty": 0, "wacc": 0.0})
        q, p, ty = t["qty"], t.get("price", 0) or 0, t["type"]
        if ty in ("Buy", "Right", "Bonus"):
            cost = 0 if ty == "Bonus" else p
            nq = cur["qty"] + q
            cur = {"qty": nq, "wacc": (cur["qty"] * cur["wacc"] + q * cost) / nq}
        elif ty == "Sell":
            cur = {"qty": cur["qty"] - q, "wacc": cur["wacc"]}
        h[k] = cur
    return {k: v for k, v in h.items() if v["qty"] > 0}


def validate(txn, people, txns):
    """Return an error message, or None if the transaction is fine."""
    if txn.get("person") not in people:
        return "Pick a family member from the list."
    if txn.get("type") not in TYPES:
        return "Unknown transaction type."
    sym = str(txn.get("symbol", "")).strip().upper()
    if not sym or not sym.isalnum() or len(sym) > 12:
        return "Enter a stock symbol using letters and numbers."
    try:
        q = int(txn.get("qty"))
    except (TypeError, ValueError):
        return "Shares must be a whole number."
    if q <= 0:
        return "Enter how many shares."
    try:
        p = float(txn.get("price") or 0)
    except (TypeError, ValueError):
        return "Price must be a number."
    if txn["type"] in ("Buy", "Sell", "Right") and p <= 0:
        return "Enter the price per share."
    if p < 0:
        return "Price cannot be negative."
    if txn["type"] == "Sell":
        held = holdings(txns).get((txn["person"], sym), {"qty": 0})["qty"]
        if q > held:
            return f'{txn["person"]} holds only {held} shares of {sym}. You cannot sell more than that.'
    return None


def clean(txn):
    return {"date": txn.get("date"), "person": txn["person"], "type": txn["type"],
            "symbol": str(txn["symbol"]).strip().upper(), "qty": int(txn["qty"]),
            "price": float(txn.get("price") or 0)}
