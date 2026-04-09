# Pipedream deployment instructions

## Fastest path

1. Create a Massive / Polygon API key.
2. Create a Slack app and generate an incoming webhook URL.
3. Create a new Pipedream workflow.
4. Choose a **Scheduler** trigger and run it every 1 minute.
5. Add a **Node.js code step**.
6. Paste in `workflow.js`.
7. Add the following props / environment values:
   - `polygonApiKey`
   - `slackWebhookUrl`
8. Deploy.

Official docs:
- Pipedream triggers: https://pipedream.com/docs/workflows/building-workflows/triggers
- Slack incoming webhooks: https://api.slack.com/messaging/webhooks
- Massive / Polygon docs: https://polygon.io/docs/stocks

## What this version does

The Pipedream version is deliberately simple:
- checks a small watchlist
- compares stock vs sector vs market
- emits a resilience alert

It does **not** include persistent state for support-failure tracking.

## Better version

Use the Python scanner for the serious setup because it:
- stores state
- tracks prior resilience
- supports support-failure alerts
- can be run from Pipedream, GitHub Actions, Railway, Render, or a VPS

## Recommended production deployment

### Option A: Pipedream + hosted Python API
- host the Python scanner somewhere small
- let Pipedream call it every minute
- scanner returns alert payloads
- Pipedream relays them to Slack

### Option B: GitHub Actions
This is acceptable for periodic scans but weaker for minute-by-minute intraday scans.

### Option C: small VPS / Railway / Render cron job
This is the most flexible if you want persistent state and later dashboarding.
