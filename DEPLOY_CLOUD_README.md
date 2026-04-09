# Buyback Notifier: Cloud Deployment

You cannot deploy this package directly from ChatGPT to your cloud accounts, but this folder is now prepared for one-click-ish deployment on Railway or Render.

## Fastest path: Railway
1. Create a GitHub repo.
2. Upload the contents of this `buyback_notifier` folder.
3. In Railway, choose **New Project** -> **Deploy from GitHub repo**.
4. Select the repo.
5. In Railway project variables, add:
   - `POLYGON_API_KEY`
   - `SLACK_WEBHOOK_URL`
6. Railway will use `railway.json` and start the worker.

## Alternative: Render
1. Create a GitHub repo and push this folder.
2. In Render, choose **New** -> **Background Worker**.
3. Point it to the repo.
4. Render should pick up `render.yaml`.
5. Add the same two environment variables.

## What this package includes
- `Procfile` for platforms that expect one
- `railway.json` for Railway
- `render.yaml` for Render
- `.env.example` showing the required secrets

## Important limitation
This is still an MVP. It runs as a long-lived worker process and depends on the code in `src/anomaly_scanner.py`. If you want better uptime and richer scheduling/state later, the next version should add persistent storage and a managed scheduler.
