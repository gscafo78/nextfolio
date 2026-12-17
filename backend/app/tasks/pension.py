"""Aggiornamento giornaliero dei valori quota del Fondo Cometa (il sito li pubblica una volta al mese)."""
import asyncio

from celery.utils.log import get_task_logger

from app.core.database import celery_db_session
from app.services.pension.cometa import refresh_quotes
from app.tasks.celery_app import celery_app

logger = get_task_logger(__name__)


@celery_app.task(name="app.tasks.pension.update_pension_quotes")
def update_pension_quotes():
    async def _inner():
        async with celery_db_session() as db:
            return await refresh_quotes(db)

    loop = asyncio.new_event_loop()
    try:
        result = loop.run_until_complete(_inner())
    finally:
        loop.close()
    logger.info("Valori quota Cometa: %s", result)
    return result
