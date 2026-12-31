# Hamro Portfolio

Personal NEPSE helper for one family. Suggestions only. It never trades and never
stores or asks for TMS, MeroShare or broker logins. This repo is **public** and holds code and public market results only. Your family ledger files (data/ledger.json, data/config.json, data/paper.json) are git-ignored and must never be committed. Not financial advice.

## At a glance
| | |
|---|---|
| **What it does** | Scores NEPSE stocks each trading day and tracks one family's portfolio |
| **Built with** | Python, pandas, NumPy, GitHub Actions |
| **Test result** | **No reliable edge** on the 2023-onward holdout period. Treat the scores as information, not signals. |

```mermaid
flowchart LR
    A[Public price history] --> B[Daily GitHub Actions job] --> C[data/today.json] --> D[Local family app]
```

Price history comes from [Aabishkar2/nepse-data](https://github.com/Aabishkar2/nepse-data).

## What is here
- `src/data.py` loads the free price history and builds a bonus/right-adjusted price series from the exchange's own daily % change.
- `src/features.py` the five price/volume factors and the 1-10 rules score.
- `src/backtest.py`, `run_backtest.py` walk-forward test with costs (0.8% round trip) and 7.5% tax.
- `tests/test_synthetic.py` proves the test finds nothing in shuffled data and finds a planted edge.
- `run_daily.py` daily scores, stops if data is stale. `src/news.py` optional Gemini news rating (untested live).
- `.github/workflows/daily.yml` runs it Sun-Thu ~15:30 Nepal time.

## Setup (once)
1. Put these files in a repo named nepse-advisor.
2. Optional: add secret `GEMINI_API_KEY` (Settings > Secrets and variables > Actions). Never paste keys in chat or code.
3. Actions tab > daily > Run workflow.

## Run the app (on a family computer)
1. `python3 server.py` then open http://127.0.0.1:8000 (use `--lan` so phones on the home Wi-Fi can open it at the computer's address).
2. First visit: create a PIN. Everyone can look; adding people, shares, IPOs or settings needs the PIN.
3. Prices and scores come from `data/today.json`. Get a fresh one with `git pull` (the daily job commits it) or run `python3 run_daily.py <price-data-folder>`.
4. Your family ledger is saved in `data/ledger.json` on that computer only. It is not committed to GitHub. Copy it somewhere safe now and then.
5. Tests: `python3 -I tests/test_app.py` and `python3 -I tests/test_synthetic.py <price-data-folder>`.

## Practice account
The Practice tab trades pretend money using the app's own suggestions (fixed rules, fees and tax included) and compares the result with the market. It moves forward one trading day each time new prices arrive, so refresh prices every trading day. Saved in `data/paper.json` on that computer. Judge it over 3+ months.

## What it does not do
Broker-flow and dividend-announcement factors, live prices and the Gemini news step are not finished. Nothing here applies for IPOs or trades.

## Honest limits
- Tested on 371 listed companies, 2016-2026. Delisted companies are missing (survivorship bias flatters results).
- Order demand, news, sector and events cannot be backtested from history, so the tested model only uses price/volume.
- The "market" baseline pays the same costs every 10 days, so it is not buy-and-hold.
- Latest verdict: see `data/verdict.txt`.
