from __future__ import annotations

import json
import os
from typing import Dict

import requests


def format_alert(signal_type: str, payload: Dict) -> Dict:
    ticker = payload["ticker"]
    text = (
        f"{signal_type}: {ticker} | stock {payload['stock_return_pct']}% | "
        f"sector {payload['sector_return_pct']}% | market {payload['market_return_pct']}% | "
        f"rel_sector {payload['rel_sector_pct']}% | rel_market {payload['rel_market_pct']}% | "
        f"persist {payload['persistence_minutes']}m | vol {payload['volume_ratio']}x"
    )

    blocks = [
        {"type": "header", "text": {"type": "plain_text", "text": f"{signal_type}: {ticker}"}},
        {
            "type": "section",
            "fields": [
                {"type": "mrkdwn", "text": f"*Stock*\n{payload['stock_return_pct']}%"},
                {"type": "mrkdwn", "text": f"*Sector*\n{payload['sector_return_pct']}%"},
                {"type": "mrkdwn", "text": f"*Market*\n{payload['market_return_pct']}%"},
                {"type": "mrkdwn", "text": f"*Rel vs Sector*\n{payload['rel_sector_pct']}%"},
                {"type": "mrkdwn", "text": f"*Rel vs Market*\n{payload['rel_market_pct']}%"},
                {"type": "mrkdwn", "text": f"*Volume Ratio*\n{payload['volume_ratio']}x"},
            ],
        },
        {
            "type": "section",
            "fields": [
                {"type": "mrkdwn", "text": f"*Persistence*\n{payload['persistence_minutes']} min"},
                {"type": "mrkdwn", "text": f"*Buyback Watch*\n{payload['buyback_watch']}"},
                {"type": "mrkdwn", "text": f"*Blackout*\n{payload['in_blackout']}"},
                {"type": "mrkdwn", "text": f"*Fresh News*\n{payload['fresh_news']}"},
                {"type": "mrkdwn", "text": f"*Prior Resilience*\n{payload['prior_resilience_seen']}"},
                {"type": "mrkdwn", "text": f"*Signal Score*\n{payload['signal_score']}"},
            ],
        },
    ]

    if payload.get("drop_from_anomaly_pct") is not None:
        blocks.append(
            {
                "type": "section",
                "text": {
                    "type": "mrkdwn",
                    "text": f"*Drop from anomaly state:* {payload['drop_from_anomaly_pct']}%",
                },
            }
        )

    return {"text": text, "blocks": blocks}


def send_slack_alert(signal_type: str, payload: Dict, webhook_url: str | None = None) -> None:
    url = webhook_url or os.getenv("SLACK_WEBHOOK_URL")
    if not url:
        raise RuntimeError("SLACK_WEBHOOK_URL is not set")
    body = format_alert(signal_type, payload)
    response = requests.post(url, data=json.dumps(body), headers={"Content-Type": "application/json"}, timeout=15)
    response.raise_for_status()
