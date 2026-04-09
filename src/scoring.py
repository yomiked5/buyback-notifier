from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, Optional


@dataclass
class Thresholds:
    market_weakness_pct: float = -0.80
    sector_outperformance_pct: float = 1.00
    market_outperformance_pct: float = 1.25
    persistence_minutes: int = 10
    support_failure_drop_pct: float = -0.70
    volume_expansion_ratio: float = 1.50


@dataclass
class SignalContext:
    ticker: str
    stock_return_pct: float
    sector_return_pct: float
    market_return_pct: float
    rel_sector_pct: float
    rel_market_pct: float
    persistence_minutes: int
    volume_ratio: float
    buyback_watch: bool
    in_blackout: bool
    fresh_news: bool = False
    prior_resilience_seen: bool = False
    drop_from_anomaly_pct: Optional[float] = None


def compute_signal_score(ctx: SignalContext) -> float:
    score = 0.0
    score += max(0.0, -ctx.market_return_pct) * 1.25
    score += max(0.0, ctx.rel_sector_pct) * 1.5
    score += max(0.0, ctx.rel_market_pct) * 1.5
    score += min(ctx.persistence_minutes, 30) * 0.15
    score += max(0.0, ctx.volume_ratio - 1.0) * 0.75
    if ctx.buyback_watch:
        score += 1.0
    if ctx.in_blackout:
        score -= 1.0
    if ctx.fresh_news:
        score -= 2.0
    return round(score, 2)


def should_fire_resilience(ctx: SignalContext, t: Thresholds) -> bool:
    if ctx.fresh_news:
        return False
    market_is_weak = ctx.market_return_pct <= t.market_weakness_pct
    strong_vs_sector = ctx.rel_sector_pct >= t.sector_outperformance_pct
    strong_vs_market = ctx.rel_market_pct >= t.market_outperformance_pct
    persistent = ctx.persistence_minutes >= t.persistence_minutes
    return market_is_weak and strong_vs_sector and strong_vs_market and persistent


def should_fire_support_failure(ctx: SignalContext, t: Thresholds) -> bool:
    if not ctx.prior_resilience_seen:
        return False
    if ctx.drop_from_anomaly_pct is None:
        return False
    sharp_drop = ctx.drop_from_anomaly_pct <= t.support_failure_drop_pct
    volume_confirms = ctx.volume_ratio >= t.volume_expansion_ratio
    market_still_weak = ctx.market_return_pct <= t.market_weakness_pct
    return sharp_drop and volume_confirms and market_still_weak


def summarize_signal(ctx: SignalContext) -> Dict[str, float | bool | int | str | None]:
    return {
        "ticker": ctx.ticker,
        "stock_return_pct": round(ctx.stock_return_pct, 2),
        "sector_return_pct": round(ctx.sector_return_pct, 2),
        "market_return_pct": round(ctx.market_return_pct, 2),
        "rel_sector_pct": round(ctx.rel_sector_pct, 2),
        "rel_market_pct": round(ctx.rel_market_pct, 2),
        "persistence_minutes": ctx.persistence_minutes,
        "volume_ratio": round(ctx.volume_ratio, 2),
        "buyback_watch": ctx.buyback_watch,
        "in_blackout": ctx.in_blackout,
        "fresh_news": ctx.fresh_news,
        "prior_resilience_seen": ctx.prior_resilience_seen,
        "drop_from_anomaly_pct": None if ctx.drop_from_anomaly_pct is None else round(ctx.drop_from_anomaly_pct, 2),
        "signal_score": compute_signal_score(ctx),
    }
