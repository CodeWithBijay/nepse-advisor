"""Daily job: check data is fresh, score stocks, optionally rate news with Gemini, write data/today.json.
Suggestions only. This script never trades and never touches any broker or MeroShare login."""
import json, os, sys, datetime as dt
sys.path.insert(0, "src")
from data import load_panel, freshness
from features import factor_readings, rules_score, DEFAULT_W

WHY_UP = {"trend": "price is above its 50-day average", "rsi": "it has been sold down recently",
          "macd": "momentum is turning up", "volume": "trading volume is rising with the price",
          "range": "price is near the low of its 60-day range"}
WHY_DN = {"trend": "price is below its 50-day average", "rsi": "it has run up fast recently",
          "macd": "momentum is turning down", "volume": "volume is rising while the price falls",
          "range": "price is near the high of its 60-day range"}


def band(s):
    return "Buy" if s >= 7 else "Watch" if s >= 6 else "Hold" if s >= 4.5 else "Reduce" if s > 3 else "Sell"


def main(folder, out_path="data/today.json", today=None):
    panel = load_panel(folder)
    today = today or dt.date.today()
    last, age, ok = freshness(panel, today)
    if not ok:
        print(f"STOP: newest data is {last.date()} ({age} days old). No suggestions today.")
        return 1
    f = factor_readings(panel["px"], panel["vol"])
    liquid = panel["turn"].rolling(60, min_periods=40).median() >= 1_000_000
    raw, score = rules_score(f)
    row, liq = score.iloc[-1], liquid.iloc[-1]
    close, ret = panel["close"].iloc[-1], panel["ret"].iloc[-1]
    verdict = open("data/verdict.txt").read().strip() if os.path.exists("data/verdict.txt") else "unknown"

    picks, prices = [], {}
    for sym in panel["px"].columns:
        c = close.get(sym)
        if c == c and c:  # not NaN, recent trade only
            if panel["ret"][sym].iloc[-30:].notna().any():
                prices[sym] = {"close": round(float(c), 2), "change_pct": round(float(ret.get(sym) or 0) * 100, 2)}
        if not liq.get(sym) or row.get(sym) != row.get(sym):
            continue
        contrib = {k: DEFAULT_W[k] * float(f[k][sym].iloc[-1]) if f[k][sym].iloc[-1] == f[k][sym].iloc[-1] else 0.0 for k in DEFAULT_W}
        ups = [k for k, v in sorted(contrib.items(), key=lambda kv: -kv[1]) if v > 1.0][:2]
        dns = [k for k, v in sorted(contrib.items(), key=lambda kv: kv[1]) if v < -1.0][:2]
        why = [WHY_UP[k] for k in ups] + [WHY_DN[k] for k in dns]
        s = float(row[sym])
        picks.append({"symbol": sym, "score": round(s, 1), "band": band(s), "why": why})
    picks.sort(key=lambda p: -p["score"])

    news = {}
    key = os.environ.get("GEMINI_API_KEY")
    if key:
        try:
            from news import rate_news
            news = rate_news(key)
        except Exception as e:      # never let news failure break the run
            news = {"error": str(e)}

    out = {"date": str(last.date()), "model_verdict": verdict,
           "note": "Rules-based score. Not a price prediction. Not financial advice.",
           "picks": picks, "prices": prices, "news": news}
    json.dump(out, open(out_path, "w"), indent=1)
    print("wrote", out_path, len(picks), "scored,", len(prices), "priced, data date", last.date(), "verdict:", verdict)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
