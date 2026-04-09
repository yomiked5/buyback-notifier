# Buyback / Artificial Support Notifier

This package gives you the fastest credible MVP for detecting **suspected issuer-support / artificial resilience** and the more actionable **support failure** pattern you described.

## What this detects

This does **not** claim to identify confirmed live stock buybacks. Public disclosure does not generally provide a real-time all-market feed of issuer repurchases. Instead, this system detects the **tradable footprint**:

1. **Resilience alert**  
   A stock stays abnormally strong while the market and its sector are weak.
2. **Support failure alert**  
   A stock that had abnormal resilience suddenly breaks lower and starts “catching down”.

## Architecture

### Easiest hosted stack
- **Massive / Polygon** for market data
- **Pipedream** for the scheduled workflow or webhook ingestion
- **Slack** for notifications
- **Google Sheets or CSV** for your watchlist / metadata

Official docs:
- Massive / Polygon stocks REST and WebSocket APIs: https://polygon.io/docs/stocks and https://polygon.io/docs/websocket/stocks/overview
- Pipedream Scheduler / HTTP triggers: https://pipedream.com/docs/workflows/building-workflows/triggers
- Slack incoming webhooks: https://api.slack.com/messaging/webhooks

## Files included

- `src/anomaly_scanner.py` — main scanner
- `src/scoring.py` — signal math and alert logic
- `src/slack_alert.py` — Slack formatter / sender
- `config/watchlist.csv` — example watchlist and metadata
- `requirements.txt` — Python dependencies
- `pipedream/workflow.js` — a Pipedream-ready code step version
- `pipedream/setup_instructions.md` — fastest deployment path

## Core signal logic

### Resilience alert
The scanner checks for:
- SPY or QQQ down materially intraday
- stock outperforming market and sector by threshold
- divergence persisting for a minimum duration
- optional filters for likely buyback-active names and earnings blackout windows

### Support failure alert
The scanner then checks for:
- a previously resilient stock losing support sharply
- relative strength collapsing
- short-term volume expansion

## Recommended first deployment

Start with **50–150 liquid names** with active or likely active buyback programs and liquid options.

Good first buckets:
- large cap tech
- cash-rich mature companies
- names you already trade
- names with tight options spreads

## Quick start

### 1) Set environment variables

```bash
export POLYGON_API_KEY="YOUR_KEY"
export SLACK_WEBHOOK_URL="YOUR_WEBHOOK"
```

Optional:

```bash
export USE_POLYGON_PREV_CLOSE=true
export ALERT_COOLDOWN_MINUTES=20
export MARKET_PROXY=SPY
```

### 2) Install dependencies

```bash
pip install -r requirements.txt
```

### 3) Run manually

```bash
python -m src.anomaly_scanner --watchlist config/watchlist.csv
```

### 4) Deploy

Best path:
- put this code in a GitHub repo
- deploy scheduled execution via **Pipedream** every 1 minute
- send alerts to Slack via incoming webhook

## Suggested production thresholds

These are the defaults built into the scanner. Tweak after observing real data.

- Ignore first **10 minutes after open**
- Ignore final **20 minutes before close**
- Market weakness threshold: **-0.80%**
- Sector-relative outperformance: **+1.00%**
- Market-relative outperformance: **+1.25%**
- Persistence requirement: **10 minutes**
- Support failure drop: **-0.70%** from anomaly state over recent bars
- Volume expansion: **1.5x** short-term baseline

## Important caveats

- This is a **probabilistic anomaly detector**, not proof of real-time buybacks.
- Relative-strength anomalies can also be caused by:
  - sector rotation
  - dealer hedging
  - short covering
  - ETF / index flows
  - stock-specific buyers
- Use a fresh-news filter before acting.
- Backtest before scaling capital.

## Next upgrades

Once this MVP is working, add:
- news suppression layer
- earnings calendar ingestion
- options-flow / dealer-flow overlays
- dashboard with anomaly history
- multi-channel alerts (SMS / Discord / email)

