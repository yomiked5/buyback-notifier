from __future__ import annotations

import argparse
import json
import os
from dataclasses import asdict
from datetime import datetime, time, timedelta
from pathlib import Path
from typing import Dict, List, Tuple

import pandas as pd
import pytz
import requests
from dateutil import parser as dateparser

from .scoring import SignalContext, Thresholds, should_fire_resilience, should_fire_support_failure, summarize_signal
from .slack_alert import send_slack_alert

PACIFIC = pytz.timezone("America/Los_Angeles")
STATE_PATH = Path(".buyback_notifier_state.json")


def market_session_bounds(now: datetime) -> Tuple[datetime, datetime]:
    local = now.astimezone(PACIFIC)
    start = local.replace(hour=6, minute=30, second=0, microsecond=0)
    end = local.replace(hour=13, minute=0, second=0, microsecond=0)
    return start, end


def within_scan_window(now: datetime) -> bool:
    start, end = market_session_bounds(now)
    local = now.astimezone(PACIFIC)
    if local < start + timedelta(minutes=10):
        return False
    if local > end - timedelta(minutes=20):
        return False
    return True


def load_watchlist(path: str) -> pd.DataFrame:
    df = pd.read_csv(path)
    df["buyback_watch"] = df["buyback_watch"].astype(str).str.upper().eq("TRUE")
    return df


def polygon_prev_close(api_key: str, ticker: str) -> float:
    url = f"https://api.polygon.io/v2/aggs/ticker/{ticker}/prev"
    r = requests.get(url, params={"adjusted": "true", "apiKey": api_key}, timeout=20)
    r.raise_for_status()
    data = r.json()
    results = data.get("results", [])
    if not results:
        raise ValueError(f"No prev-close data for {ticker}")
    return float(results[0]["c"])


def polygon_last_trade(api_key: str, ticker: str) -> float:
    url = f"https://api.polygon.io/v2/last/trade/{ticker}"
    r = requests.get(url, params={"apiKey": api_key}, timeout=20)
    r.raise_for_status()
    data = r.json()
    return float(data["results"]["p"])


def polygon_minute_bars(api_key: str, ticker: str, start: datetime, end: datetime) -> pd.DataFrame:
    start_str = start.astimezone(pytz.UTC).strftime("%Y-%m-%d")
    end_str = end.astimezone(pytz.UTC).strftime("%Y-%m-%d")
    url = f"https://api.polygon.io/v2/aggs/ticker/{ticker}/range/1/minute/{start_str}/{end_str}"
    r = requests.get(
        url,
        params={
            "adjusted": "true",
            "sort": "asc",
            "limit": 50000,
            "apiKey": api_key,
        },
        timeout=30,
    )
    r.raise_for_status()
    results = r.json().get("results", [])
    if not results:
        return pd.DataFrame(columns=["timestamp", "close", "volume"])
    df = pd.DataFrame(results)
    df["timestamp"] = pd.to_datetime(df["t"], unit="ms", utc=True).dt.tz_convert(PACIFIC)
    df = df.rename(columns={"c": "close", "v": "volume"})[["timestamp", "close", "volume"]]
    session_start, session_end = market_session_bounds(end)
    return df[(df["timestamp"] >= session_start) & (df["timestamp"] <= end.astimezone(PACIFIC))].copy()


def pct_return(current: float, reference: float) -> float:
    return ((current / reference) - 1.0) * 100.0


def in_blackout(now: datetime, earnings_date_str: str, blackout_days_before_earnings: int) -> bool:
    if not isinstance(earnings_date_str, str) or not earnings_date_str.strip():
        return False
    earnings_date = dateparser.parse(earnings_date_str).date()
    today = now.astimezone(PACIFIC).date()
    return timedelta(days=0) <= (earnings_date - today) <= timedelta(days=int(blackout_days_before_earnings))


def load_state() -> Dict:
    if STATE_PATH.exists():
        return json.loads(STATE_PATH.read_text())
    return {"resilience": {}, "last_alerted": {}}


def save_state(state: Dict) -> None:
    STATE_PATH.write_text(json.dumps(state, indent=2, sort_keys=True))


def cooldown_ok(state: Dict, ticker: str, signal_type: str, now: datetime, cooldown_minutes: int) -> bool:
    key = f"{signal_type}:{ticker}"
    last = state.get("last_alerted", {}).get(key)
    if not last:
        return True
    last_dt = dateparser.parse(last)
    return now.astimezone(pytz.UTC) - last_dt.astimezone(pytz.UTC) >= timedelta(minutes=cooldown_minutes)


def mark_alerted(state: Dict, ticker: str, signal_type: str, now: datetime) -> None:
    state.setdefault("last_alerted", {})[f"{signal_type}:{ticker}"] = now.astimezone(pytz.UTC).isoformat()


def analyze_ticker(
    api_key: str,
    now: datetime,
    ticker: str,
    sector_etf: str,
    buyback_watch: bool,
    earnings_date: str,
    blackout_days_before_earnings: int,
    market_proxy: str,
    state: Dict,
) -> Tuple[SignalContext, pd.DataFrame]:
    session_start, _ = market_session_bounds(now)

    stock_df = polygon_minute_bars(api_key, ticker, session_start, now)
    sector_df = polygon_minute_bars(api_key, sector_etf, session_start, now)
    market_df = polygon_minute_bars(api_key, market_proxy, session_start, now)

    if stock_df.empty or sector_df.empty or market_df.empty:
        raise ValueError(f"Missing intraday bars for {ticker}")

    stock_prev = polygon_prev_close(api_key, ticker)
    sector_prev = polygon_prev_close(api_key, sector_etf)
    market_prev = polygon_prev_close(api_key, market_proxy)

    stock_last = float(stock_df.iloc[-1]["close"])
    sector_last = float(sector_df.iloc[-1]["close"])
    market_last = float(market_df.iloc[-1]["close"])

    stock_ret = pct_return(stock_last, stock_prev)
    sector_ret = pct_return(sector_last, sector_prev)
    market_ret = pct_return(market_last, market_prev)

    rel_sector = stock_ret - sector_ret
    rel_market = stock_ret - market_ret

    stock_df = stock_df.copy()
    stock_df["pct_from_prev"] = ((stock_df["close"] / stock_prev) - 1.0) * 100.0

    resilience_mask = stock_df["pct_from_prev"] - sector_ret >= 1.00
    persistence = 0
    for value in resilience_mask.iloc[::-1].tolist():
        if value:
            persistence += 1
        else:
            break

    short_window = stock_df.tail(5)
    long_window = stock_df.tail(20)
    recent_volume = float(short_window["volume"].mean()) if not short_window.empty else 0.0
    baseline_volume = float(long_window["volume"].mean()) if not long_window.empty else 0.0
    volume_ratio = (recent_volume / baseline_volume) if baseline_volume > 0 else 1.0

    resilience_state = state.setdefault("resilience", {}).get(ticker, {})
    prior_resilience_seen = bool(resilience_state.get("active", False))
    anomaly_anchor = resilience_state.get("anomaly_price")
    drop_from_anomaly_pct = None
    if anomaly_anchor:
        drop_from_anomaly_pct = ((stock_last / anomaly_anchor) - 1.0) * 100.0

    ctx = SignalContext(
        ticker=ticker,
        stock_return_pct=stock_ret,
        sector_return_pct=sector_ret,
        market_return_pct=market_ret,
        rel_sector_pct=rel_sector,
        rel_market_pct=rel_market,
        persistence_minutes=persistence,
        volume_ratio=volume_ratio,
        buyback_watch=buyback_watch,
        in_blackout=in_blackout(now, earnings_date, blackout_days_before_earnings),
        fresh_news=False,
        prior_resilience_seen=prior_resilience_seen,
        drop_from_anomaly_pct=drop_from_anomaly_pct,
    )
    return ctx, stock_df


def run_scan(watchlist_path: str, dry_run: bool = False) -> List[Dict]:
    api_key = os.getenv("POLYGON_API_KEY")
    if not api_key:
        raise RuntimeError("POLYGON_API_KEY is not set")

    cooldown_minutes = int(os.getenv("ALERT_COOLDOWN_MINUTES", "20"))
    market_proxy = os.getenv("MARKET_PROXY", "SPY")
    thresholds = Thresholds()
    now = datetime.now(tz=PACIFIC)

    if not within_scan_window(now):
        return []

    watchlist = load_watchlist(watchlist_path)
    state = load_state()
    fired: List[Dict] = []

    for _, row in watchlist.iterrows():
        ticker = str(row["ticker"]).strip().upper()
        sector_etf = str(row["sector_etf"]).strip().upper()

        try:
            ctx, stock_df = analyze_ticker(
                api_key=api_key,
                now=now,
                ticker=ticker,
                sector_etf=sector_etf,
                buyback_watch=bool(row.get("buyback_watch", False)),
                earnings_date=str(row.get("earnings_date", "")),
                blackout_days_before_earnings=int(row.get("blackout_days_before_earnings", 21)),
                market_proxy=market_proxy,
                state=state,
            )
        except Exception as exc:
            print(f"[WARN] {ticker}: {exc}")
            continue

        summary = summarize_signal(ctx)

        if should_fire_resilience(ctx, thresholds):
            state.setdefault("resilience", {})[ticker] = {
                "active": True,
                "anomaly_price": float(stock_df.iloc[-1]["close"]),
                "at": now.astimezone(pytz.UTC).isoformat(),
            }
            if cooldown_ok(state, ticker, "resilience", now, cooldown_minutes):
                fired.append({"signal_type": "RESILIENCE", "payload": summary})
                if not dry_run:
                    send_slack_alert("RESILIENCE", summary)
                mark_alerted(state, ticker, "resilience", now)

        elif should_fire_support_failure(ctx, thresholds):
            state.setdefault("resilience", {})[ticker] = {
                "active": False,
                "anomaly_price": None,
                "at": now.astimezone(pytz.UTC).isoformat(),
            }
            if cooldown_ok(state, ticker, "support_failure", now, cooldown_minutes):
                fired.append({"signal_type": "SUPPORT_FAILURE", "payload": summary})
                if not dry_run:
                    send_slack_alert("SUPPORT_FAILURE", summary)
                mark_alerted(state, ticker, "support_failure", now)

        else:
            # keep current state, but clear stale resilience if anomaly no longer present and no failure fired
            if state.setdefault("resilience", {}).get(ticker, {}).get("active") and summary["rel_market_pct"] < 0.3:
                state["resilience"][ticker] = {
                    "active": False,
                    "anomaly_price": None,
                    "at": now.astimezone(pytz.UTC).isoformat(),
                }

    save_state(state)
    return fired


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Scan for artificial resilience / support-failure anomalies")
    parser.add_argument("--watchlist", required=True, help="Path to CSV watchlist")
    parser.add_argument("--dry-run", action="store_true", help="Run without sending Slack alerts")
    args = parser.parse_args()

    alerts = run_scan(args.watchlist, dry_run=args.dry_run)
    print(json.dumps(alerts, indent=2))
