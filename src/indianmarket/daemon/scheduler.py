"""APScheduler wiring for the daemon.

Jobs:
    prices_tick          every 5 min during NSE hours
    paper_trader.tick    every 60 s during NSE hours
    paper_trader.eod     daily 15:25 IST
    signals_swing        daily 15:25 IST
    signals_dividend     daily 16:00 IST (always — guidance only)
    signals_fire         monthly last-NSE-day-ish (we fire daily at 16:30 and
                         the job itself decides whether it's the last trading
                         day; simpler than computing cron expressions for
                         exchange holidays)
    monthly_sip          09:30 IST on weekdays; job decides if today is the
                         last trading day before depositing
    health_beat          every 30 s, always
"""

from __future__ import annotations

import logging

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger
from apscheduler.triggers.interval import IntervalTrigger

from ..config import load_config
from .health import heartbeat
from .jobs.monthly_sip import deposit_monthly_sip
from .jobs.paper_trader import eod_scan as paper_eod
from .jobs.paper_trader import tick as paper_tick
from .jobs.prices import refresh_prices_tick
from .jobs.signals_dividend import scan_dividend
from .jobs.signals_fire import regenerate_fire_allocation
from .jobs.signals_swing import scan_swing_setups


log = logging.getLogger("indianmarket.scheduler")


def build_scheduler() -> AsyncIOScheduler:
    cfg = load_config()
    nse_tz = cfg["nse"]["timezone"]

    scheduler = AsyncIOScheduler(timezone=nse_tz)

    scheduler.add_job(
        refresh_prices_tick,
        IntervalTrigger(minutes=cfg["daemon"]["prices_tick_minutes"]),
        id="prices_tick", max_instances=1, coalesce=True,
    )
    scheduler.add_job(
        paper_tick,
        IntervalTrigger(seconds=cfg["daemon"]["paper_tick_seconds"]),
        id="paper_tick", max_instances=1, coalesce=True,
    )
    scheduler.add_job(
        paper_eod,
        CronTrigger(hour=15, minute=25, day_of_week="mon-fri", timezone=nse_tz),
        id="paper_eod", max_instances=1, coalesce=True,
    )
    scheduler.add_job(
        scan_swing_setups,
        CronTrigger(hour=15, minute=25, day_of_week="mon-fri", timezone=nse_tz),
        id="signals_swing", max_instances=1, coalesce=True,
    )
    scheduler.add_job(
        scan_dividend,
        CronTrigger(hour=16, minute=0, day_of_week="mon-fri", timezone=nse_tz),
        id="signals_dividend", max_instances=1, coalesce=True,
    )
    scheduler.add_job(
        regenerate_fire_allocation,
        CronTrigger(hour=16, minute=30, day_of_week="mon-fri", timezone=nse_tz),
        id="signals_fire", max_instances=1, coalesce=True,
    )
    scheduler.add_job(
        deposit_monthly_sip,
        CronTrigger(
            hour=cfg["sip"]["deposit_hour_ist"],
            minute=cfg["sip"]["deposit_minute_ist"],
            day_of_week="mon-fri", timezone=nse_tz,
        ),
        id="monthly_sip", max_instances=1, coalesce=True,
    )
    scheduler.add_job(
        heartbeat,
        IntervalTrigger(seconds=cfg["daemon"]["health_beat_seconds"]),
        id="health_beat", max_instances=1, coalesce=True,
    )

    return scheduler


def list_jobs(scheduler: AsyncIOScheduler) -> list[dict]:
    """Introspect job list. `next_run_time` only exists post-start, so we
    accept its absence and report None instead of raising."""
    out = []
    for job in scheduler.get_jobs():
        next_run = getattr(job, "next_run_time", None)
        out.append({
            "id": job.id,
            "next_run": str(next_run) if next_run else None,
            "trigger": str(job.trigger),
        })
    return out
