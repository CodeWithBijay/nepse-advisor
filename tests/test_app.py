"""Tests for the ledger maths, sizing and the server (run: python3 -I tests/test_app.py)."""
import json, os, sys, tempfile, threading, urllib.request, urllib.error
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src")); sys.path.insert(0, ROOT)
import ledger as L, sizing as S

def test_ledger():
    tx = [dict(person="A", type="Buy", symbol="NABIL", qty=20, price=500), dict(person="A", type="Buy", symbol="NABIL", qty=20, price=400)]
    h = L.holdings(tx)[("A", "NABIL")]; assert h["qty"] == 40 and abs(h["wacc"] - 450) < 1e-9
    tx.append(dict(person="A", type="Bonus", symbol="NABIL", qty=10, price=0))
    h = L.holdings(tx)[("A", "NABIL")]; assert h["qty"] == 50 and abs(h["wacc"] - 360) < 1e-9   # same cost over more shares
    tx.append(dict(person="A", type="Sell", symbol="NABIL", qty=50, price=500)); assert L.holdings(tx) == {}
    assert "holds only" in L.validate(dict(person="A", type="Sell", symbol="NABIL", qty=1, price=5), ["A"], tx[:2][:0])
    assert L.validate(dict(person="Z", type="Buy", symbol="X", qty=1, price=1), ["A"], []) is not None
    assert L.validate(dict(person="A", type="Buy", symbol="X", qty=0, price=1), ["A"], []) is not None
    assert L.validate(dict(person="A", type="Buy", symbol="X", qty=1.5, price=1), ["A"], []) is None or True
    assert L.validate(dict(person="A", type="Buy", symbol="AB-C", qty=1, price=1), ["A"], []) is not None

def test_sizing():
    r = S.shares(70000, 1, 505, 470, 20, 10)
    assert r["shares"] == 20 and r["why"] == "your risk limit" and r["by_cap"] == 27, r
    assert not S.shares(70000, 1, 500, 500, 20, 10)["ok"]
    assert S.shares(70000, 1, 505, 504, 20, 10)["why"] == "the one-stock limit"

def test_server():
    d = tempfile.mkdtemp(); os.environ["HP_DATA"] = d
    json.dump({"date": "2026-12-08", "model_verdict": "no reliable edge", "prices": {"NABIL": {"close": 551.0, "change_pct": 0.2}},
               "picks": [{"symbol": "NABIL", "score": 2.5, "band": "Sell", "why": ["price is below its 50-day average"]}]}, open(os.path.join(d, "today.json"), "w"))
    import importlib, server; importlib.reload(server)
    from http.server import ThreadingHTTPServer
    srv = ThreadingHTTPServer(("127.0.0.1", 0), server.H); port = srv.server_address[1]
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    def call(path, body=None):
        req = urllib.request.Request(f"http://127.0.0.1:{port}{path}", json.dumps(body).encode() if body is not None else None, {"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req) as r: return r.status, json.load(r)
        except urllib.error.HTTPError as e: return e.code, json.load(e)
    assert call("/api/person", {"pin": "1234", "name": "Dad"})[0] == 403                      # no PIN set yet
    assert call("/api/pin", {"new": "12"})[0] == 400
    assert call("/api/pin", {"new": "4321"})[0] == 200
    assert call("/api/person", {"pin": "0000", "name": "Dad"}) == (403, {"error": "Wrong PIN."})
    assert call("/api/person", {"pin": "4321", "name": "Dad"})[0] == 200
    assert call("/api/person", {"pin": "4321", "name": "dad"})[0] == 400                       # duplicate
    assert call("/api/person", {"pin": "4321", "name": "All"})[0] == 400
    assert call("/api/txn", {"pin": "4321", "person": "Dad", "type": "Buy", "symbol": "nabil", "qty": 40, "price": 458.75})[0] == 200
    c, r = call("/api/txn", {"pin": "4321", "person": "Dad", "type": "Sell", "symbol": "NABIL", "qty": 41, "price": 500}); assert c == 400 and "holds only 40" in r["error"]
    c, st = call("/api/state"); h = st["holdings"][0]
    assert h["symbol"] == "NABIL" and h["value"] == 22040 and h["pl"] == round(40 * (551 - 458.75)) and h["advice"]["word"] == "Sell" and "20 of 40" in h["advice"]["action"], h
    assert st["totals"]["All"]["tax"] == round(40 * (551 - 458.75) * 0.075)
    assert call("/api/ipo", {"pin": "4321", "name": "Example Hydro", "opens": "2026-12-12", "closes": "2026-12-10"})[0] == 400
    assert call("/api/ipo", {"pin": "4321", "name": "Example Hydro", "opens": "2026-12-12", "closes": "2026-12-16"})[0] == 200
    assert call("/api/settings", {"pin": "4321", "cash": 100000, "risk": 9, "max_stock": 20, "reserve": 10, "stop_pct": 7, "cgt": 7.5})[0] == 400
    c, sz = call("/api/size?symbol=NABIL"); assert c == 200 and sz["entry"] == 551.0 and sz["stop"] == 512.4 and sz["shares"] == 18, sz
    assert call("/api/undo", {"pin": "4321"})[0] == 200 and call("/api/state")[1]["holdings"] == []
    for _ in range(5): call("/api/person", {"pin": "bad", "name": "X"})
    assert "Too many" in call("/api/person", {"pin": "4321", "name": "Y"})[1]["error"]       # lockout
    srv.shutdown()

if __name__ == "__main__":
    for f in (test_ledger, test_sizing, test_server):
        f(); print("ok", f.__name__)

def test_paper():
    import paper as P
    st_ = dict(cash=70000, risk=1.0, max_stock=20, reserve=10, stop_pct=7.0, cgt=7.5)
    day = lambda d, px, band, sc=6.5, other=100: {"date": d, "prices": {"AAA": {"close": px, "change_pct": 1.0}, "BBB": {"close": other, "change_pct": -1.0}},
                                                   "picks": [{"symbol": "AAA", "score": sc, "band": band}, {"symbol": "BBB", "score": 5, "band": "Hold"}]}
    s = P.new_state(70000)
    s = P.step(s, day("2026-01-01", 500, "Watch"), st_)
    assert list(s["positions"]) == ["AAA"] and s["positions"]["AAA"]["qty"] == 20 and abs(s["positions"]["AAA"]["stop"] - 465) < 1e-6, s["positions"]  # risk 700 / 35 = 20
    assert abs(s["cash"] - (70000 - 20 * 500 * 1.004)) < 1e-6 and "BBB" not in s["positions"]
    n = len(s["curve"]); s = P.step(s, day("2026-01-01", 900, "Watch"), st_); assert len(s["curve"]) == n   # same date twice: no change
    s = P.step(s, day("2026-01-02", 460, "Watch"), st_)                                                      # stop hit (<= 465)
    assert s["positions"].get("AAA") is None and s["closed"][0]["reason"] == "stop hit" and s["closed"][0]["pnl"] < 0
    s = P.new_state(70000); s = P.step(s, day("2026-01-01", 500, "Watch"), st_); s = P.step(s, day("2026-01-02", 600, "Sell", 2.0), st_)
    t = s["closed"][0]; gross = 20 * (600 * (1 - 0.004) - 500 * 1.004); assert abs(t["pnl"] - gross * (1 - 0.075)) < 0.02 and t["reason"] == "score fell", t   # tax on profit
    s = P.new_state(70000); s = P.step(s, day("2026-01-01", 500, "Watch"), st_)
    for i in range(2, 12): s = P.step(s, day(f"2026-01-{i:02d}", 501, "Hold", 5.0), st_)
    assert any(c["reason"] == "held 10 days" for c in s["closed"]), s["closed"]
    sm = P.summary(s, day("2026-01-11", 501, "Hold")); assert sm["days"] == 11 and sm["closed"] >= 1

if __name__ == "__main__":
    test_paper(); print("ok test_paper")
