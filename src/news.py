"""Rate news with Gemini. Output is a bounded reading in [-1, 1] per stock, saved to the journal.
NOT backtestable (an LLM has read old news), so its weight stays small.
Untested against the live API: run once by hand and check the output before trusting it."""
import json, urllib.request

MODEL = "gemini-2.5-flash"   # check Google's current model names before use
FEEDS = []                   # add RSS/announcement URLs you are allowed to read

PROMPT = ("You rate Nepal stock news. For each item return JSON list of "
          '{"symbol":str,"reading":number between -1 and 1,"confidence":number 0..1,"why":str under 20 words}. '
          "Only use the text given. If unsure, reading 0 and low confidence.\n\nNEWS:\n")

def rate_news(api_key, items=None):
    items = items or []
    if not items:
        return {"items": [], "note": "no news items configured yet"}
    body = json.dumps({"contents": [{"parts": [{"text": PROMPT + "\n".join(items)}]}],
                       "generationConfig": {"responseMimeType": "application/json"}}).encode()
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{MODEL}:generateContent"
    req = urllib.request.Request(url, body, {"Content-Type": "application/json", "x-goog-api-key": api_key})
    data = json.load(urllib.request.urlopen(req, timeout=60))
    txt = data["candidates"][0]["content"]["parts"][0]["text"]
    rows = json.loads(txt)
    for r in rows:   # clamp, never trust the model's range
        r["reading"] = max(-1.0, min(1.0, float(r.get("reading", 0))))
    return {"items": rows}
