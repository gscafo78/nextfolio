"""Accredito giornaliero degli interessi dei conti deposito e rientro dei vincoli scaduti."""
import asyncio

from celery.utils.log import get_task_logger

from app.core.database import celery_db_session
from app.services.deposit import process_all
from app.tasks.celery_app import celery_app

logger = get_task_logger(__name__)


@celery_app.task(name="app.tasks.deposits.process_deposits")
def process_deposits():
    async def _inner():
        async with celery_db_session() as db:
            return await process_all(db)

    loop = asyncio.new_event_loop()
    try:
        done = loop.run_until_complete(_inner())
    finally:
        loop.close()
    if done:
        logger.info("Conti deposito: %s accrediti/rientri", done)
    return done
