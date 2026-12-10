"""Hamro Portfolio server. Standard library only. Run on a family computer:

    python3 server.py                # this computer only  -> http://127.0.0.1:8000
    python3 server.py --lan          # whole home Wi-Fi    -> http://<this-computer-ip>:8000

Reads data/today.json (made by run_daily.py). Saves the family ledger in data/ledger.json.
Anyone on the network can LOOK. Changing anything needs the PIN. Suggestions only: it never trades."""
import hashlib, hmac, json, os, secrets, sys, time, datetime as dt
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Lock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "src"))
import ledger as L
import paper as P
import sizing as S

ROOT = os.path.dirname(os.path.abspath(__file__))
DATA = os.environ.get("HP_DATA", os.path.join(ROOT, "data"))
LEDGER, CONFIG, TODAY, RESEARCH, PAPER = (os.path.join(DATA, n) for n in ("ledger.json", "config.json", "today.json", "research.json", "paper.json"))
LOCK = Lock()
FAILS = {"n": 0, "until": 0.0}
DEFAULT_SETTINGS = {"cash": 70000, "risk": 1.0, "max_stock": 20, "reserve": 10, "stop_pct": 7.0, "cgt": 7.5}


def read_json(path, default):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return default


def write_json(path, obj):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f, indent=1, ensure_ascii=False)
    os.replace(tmp, path)          # never leave half a file behind


def load_ledger():
    d = read_json(LEDGER, {})
    d.setdefault("people", []); d.setdefault("txns", []); d.setdefault("ipos", [])
    s = dict(DEFAULT_SETTINGS); s.update(d.get("settings", {})); d["settings"] = s
    return d


def hash_pin(pin, salt):
    return hashlib.pbkdf2_hmac("sha256", pin.encode(), bytes.fromhex(salt), 120_000).hex()


def pin_is_set():
    return bool(read_json(CONFIG, {}).get("hash"))


def check_pin(pin):
    """Return None if the PIN is right, else an error message. Locks for 5 minutes after 5 misses."""
    now = time.time()
    if FAILS["until"] > now:
        return "Too many wrong PINs. Try again in a few minutes."
    cfg = read_json(CONFIG, {})
    if not cfg.get("hash"):
        return "Set a PIN first."
    ok = hmac.compare_digest(hash_pin(str(pin or ""), cfg["salt"]), cfg["hash"])
    if ok:
        FAILS["n"] = 0
        return None
    FAILS["n"] += 1
    if FAILS["n"] >= 5:
        FAILS["until"], FAILS["n"] = now + 300, 0
    return "Wrong PIN."


def paper_state(today, settings):
    """Advance the practice account by one new trading day (once per date) and save it."""
    with LOCK:
        st = read_json(PAPER, None) or P.new_state(settings["cash"])
        before = st["last_date"]
        st = P.step(st, today, settings)
        if st["last_date"] != before or not os.path.exists(PAPER):
            write_json(PAPER, st)
        return P.summary(st, today)


def band_of(today, sym):
    for p in today.get("picks", []):
        if p["symbol"] == sym:
            return p
    return None


def advice(pick, qty):
    if not pick:
        return {"word": "No score", "note": "Not enough trading to score", "action": ""}
    b = pick["band"]
    act = ""
    if b == "Sell":
        act = f"consider selling {max(1, qty // 2)} of {qty}"
    elif b == "Reduce":
        act = f"consider selling {max(1, qty // 4)} of {qty}"
    return {"word": b, "note": f'score {pick["score"]}', "action": act}


def build_state():
    led, today = load_ledger(), read_json(TODAY, {})
    prices, cgt = today.get("prices", {}), led["settings"]["cgt"] / 100
    h = L.holdings(led["txns"])
    rows, totals = [], {}
    for (person, sym), v in sorted(h.items()):
        pr = prices.get(sym)
        ltp = pr["close"] if pr else v["wacc"]
        chg = pr["change_pct"] if pr else 0.0
        prev = ltp / (1 + chg / 100) if pr else ltp
        val, pl, day = v["qty"] * ltp, v["qty"] * (ltp - v["wacc"]), v["qty"] * (ltp - prev)
        pick = band_of(today, sym)
        rows.append({"person": person, "symbol": sym, "qty": v["qty"], "wacc": round(v["wacc"], 2), "price": round(ltp, 2),
                     "priced": bool(pr), "value": round(val), "pl": round(pl), "day": round(day),
                     "advice": advice(pick, v["qty"]), "why": (pick or {}).get("why", [])})
        for key in (person, "All"):
            t = totals.setdefault(key, {"value": 0, "pl": 0, "day": 0, "tax": 0, "count": 0})
            t["value"] += val; t["pl"] += pl; t["day"] += day; t["count"] += 1
            t["tax"] += max(0, pl) * cgt
    for t in totals.values():
        for k in ("value", "pl", "day", "tax"):
            t[k] = round(t[k])
    return {"today": {k: today.get(k) for k in ("date", "model_verdict", "note", "news")},
            "picks": today.get("picks", [])[:60], "all_picks": len(today.get("picks", [])),
            "ledger": {"people": led["people"], "txns": led["txns"][-60:][::-1], "ipos": led["ipos"], "settings": led["settings"]},
            "holdings": rows, "totals": totals, "pin_set": pin_is_set(), "research": read_json(RESEARCH, {}), "paper": paper_state(today, led["settings"]) if today.get("date") else None,
            "server_time": dt.datetime.now().isoformat(timespec="seconds")}


def mutate(body, fn):
    """Check the PIN, then run fn(ledger) under a lock and save. fn returns an error string or None."""
    err = check_pin(body.get("pin"))
    if err:
        return 403, {"error": err}
    with LOCK:
        led = load_ledger()
        e = fn(led)
        if e:
            return 400, {"error": e}
        write_json(LEDGER, led)
    return 200, {"ok": True}


def route_post(path, b):
    if path == "/api/pin":
        pin = str(b.get("new") or "")
        if not (pin.isdigit() and 4 <= len(pin) <= 8):
            return 400, {"error": "Use 4 to 8 digits for the PIN."}
        if pin_is_set():
            err = check_pin(b.get("pin"))
            if err:
                return 403, {"error": err}
        salt = secrets.token_hex(16)
        write_json(CONFIG, {"salt": salt, "hash": hash_pin(pin, salt)})
        return 200, {"ok": True}

    if path == "/api/paper/reset":
        err = check_pin(b.get("pin"))
        if err:
            return 403, {"error": err}
        with LOCK:
            if os.path.exists(PAPER):
                os.remove(PAPER)
        return 200, {"ok": True}

    if path == "/api/person":
        def f(led):
            name = " ".join(str(b.get("name", "")).split())[:20]
            if not name:
                return "Enter the name of the family member."
            if name.lower() == "all":
                return 'Please pick a different name. "All" is used for the whole family.'
            if any(p.lower() == name.lower() for p in led["people"]):
                return f"{name} is already in the family list."
            led["people"].append(name)
        return mutate(b, f)

    if path == "/api/txn":
        def f(led):
            t = {k: b.get(k) for k in ("person", "type", "symbol", "qty", "price")}
            e = L.validate(t, led["people"], led["txns"])
            if e:
                return e
            t = L.clean(t); t["date"] = dt.date.today().isoformat()
            led["txns"].append(t)
        return mutate(b, f)

    if path == "/api/undo":
        def f(led):
            if not led["txns"]:
                return "Nothing to undo."
            last = led["txns"].pop()
            if L.holdings(led["txns"]) is None or any(v["qty"] < 0 for v in L.holdings(led["txns"]).values()):
                return "Cannot undo that one."
            return None
        return mutate(b, f)

    if path == "/api/ipo":
        def f(led):
            name = " ".join(str(b.get("name", "")).split())[:40]
            try:
                opens, closes = dt.date.fromisoformat(b["opens"]), dt.date.fromisoformat(b["closes"])
            except (KeyError, ValueError):
                return "Enter the open and close dates."
            if not name:
                return "Enter the company name."
            if closes < opens:
                return "The close date must be on or after the open date."
            led["ipos"].append({"name": name, "opens": opens.isoformat(), "closes": closes.isoformat()})
        return mutate(b, f)

    if path == "/api/ipo/remove":
        def f(led):
            i = int(b.get("index", -1))
            if not 0 <= i < len(led["ipos"]):
                return "No such IPO."
            led["ipos"].pop(i)
        return mutate(b, f)

    if path == "/api/settings":
        def f(led):
            s = {}
            for k, lo, hi in (("cash", 0, 1e9), ("risk", 0.1, 5), ("max_stock", 1, 100), ("reserve", 0, 90), ("stop_pct", 1, 30), ("cgt", 0, 30)):
                try:
                    v = float(b[k])
                except (KeyError, TypeError, ValueError):
                    return f"{k} must be a number."
                if not lo <= v <= hi:
                    return f"{k} must be between {lo} and {hi}."
                s[k] = v
            led["settings"].update(s)
        return mutate(b, f)
    return 404, {"error": "Not found"}


class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def send(self, code, obj=None, raw=None, ctype="application/json"):
        body = raw if raw is not None else json.dumps(obj, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype + "; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        path = self.path.split("?")[0]
        if path in ("/", "/index.html"):
            with open(os.path.join(ROOT, "app", "index.html"), "rb") as f:
                return self.send(200, raw=f.read(), ctype="text/html")
        if path == "/api/state":
            return self.send(200, build_state())
        if path == "/api/size":
            from urllib.parse import parse_qs, urlparse
            q = {k: v[0] for k, v in parse_qs(urlparse(self.path).query).items()}
            try:
                sym = q.get("symbol", "").upper()
                s = load_ledger()["settings"]
                px = read_json(TODAY, {}).get("prices", {}).get(sym)
                entry = float(q.get("entry") or (px or {}).get("close") or 0)
                stop = float(q.get("stop") or S.default_stop(entry, s["stop_pct"]))
            except ValueError:
                return self.send(400, {"error": "Prices must be numbers."})
            r = S.shares(s["cash"], s["risk"], entry, stop, s["max_stock"], s["reserve"])
            r.update({"entry": entry, "stop": stop})
            return self.send(200 if r["ok"] else 400, r)
        self.send(404, {"error": "Not found"})

    def do_POST(self):
        try:
            n = int(self.headers.get("Content-Length") or 0)
            if n > 20000:
                return self.send(413, {"error": "Too large"})
            body = json.loads(self.rfile.read(n) or b"{}")
            if not isinstance(body, dict):
                raise ValueError
        except (ValueError, json.JSONDecodeError):
            return self.send(400, {"error": "Bad request"})
        code, obj = route_post(self.path.split("?")[0], body)
        self.send(code, obj)


def main():
    host = "0.0.0.0" if "--lan" in sys.argv else "127.0.0.1"
    port = int(os.environ.get("PORT", 8000))
    print(f"Hamro Portfolio on http://{host}:{port}   (data folder: {DATA})")
    ThreadingHTTPServer((host, port), H).serve_forever()


if __name__ == "__main__":
    main()
