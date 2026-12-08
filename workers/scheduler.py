import logging
from zoneinfo import ZoneInfo

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger

from config.settings import settings
from services.sourcing_service import lock_nightly_orders_and_notify

logger = logging.getLogger("mess_scheduler")
BD_TZ = ZoneInfo(settings.TIMEZONE)

scheduler = AsyncIOScheduler(timezone=BD_TZ)


async def nightly_cutoff_job():
    cutoff_hour = settings.ORDER_CUTOFF_HOUR % 24
    time_label = "রাত ১২:০১" if cutoff_hour == 0 else f"রাত {cutoff_hour}:০১"
    logger.info(f"{time_label} — অর্ডার কাট-অফ সম্পন্ন এবং ভোরের বাজার লিস্ট তৈরি হচ্ছে...")
    try:
        summary = await lock_nightly_orders_and_notify()
        logger.info(f"ভোরের সোর্সিং সামারি প্রস্তুত: {summary}")
    except Exception as exc:
        logger.exception(f"ভোরের বাজার লিস্ট তৈরিতে ত্রুটি হয়েছে: {exc}")


def start_scheduler():
    # settings.ORDER_CUTOFF_HOUR অনুযায়ী (২৪ হলে রাত ১২:০১ মিনিটে) অটোমেটিক চলবে
    trigger_hour = settings.ORDER_CUTOFF_HOUR % 24
    scheduler.add_job(
        nightly_cutoff_job,
        CronTrigger(hour=trigger_hour, minute=1, timezone=BD_TZ),
        id="nightly_order_cutoff",
        replace_existing=True,
    )
    if not scheduler.running:
        scheduler.start()
    logger.info(
        f"অটো-শিডিউলার চালু হয়েছে ({settings.TIMEZONE}, প্রতিদিন {trigger_hour:02d}:01 মিনিটে চলবে)।"
    )


def stop_scheduler():
    if scheduler.running:
        scheduler.shutdown(wait=False)