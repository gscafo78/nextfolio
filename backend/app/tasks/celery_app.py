import sentry_sdk
from celery import Celery
from celery.schedules import crontab
from sentry_sdk.integrations.celery import CeleryIntegration

from app.core.config import settings

if settings.SENTRY_DSN:
    sentry_sdk.init(
        dsn=settings.SENTRY_DSN,
        environment=settings.APP_ENV,
        traces_sample_rate=settings.SENTRY_TRACES_SAMPLE_RATE,
        integrations=[CeleryIntegration()],
        send_default_pii=False,
    )

celery_app = Celery(
    "nextfolio",
    broker=settings.REDIS_URL,
    backend=settings.REDIS_URL,
    include=["app.tasks.prices", "app.tasks.alerts", "app.tasks.registration", "app.tasks.coupons", "app.tasks.bond_monitor", "app.tasks.deposits", "app.tasks.pension"],
)

celery_app.conf.update(
    task_serializer="json",
    result_serializer="json",
    accept_content=["json"],
    timezone="Europe/Rome",
    enable_utc=True,
    task_track_started=True,
)

celery_app.conf.beat_schedule = {
    # Azioni/ETF: ogni 15 min lunedì-venerdì 9:00-17:45 (orario Borsa Italiana).
    # Il grafico intraday «Oggi» non dipende da questo job: le barre a 5 minuti si leggono alla richiesta.
    "update-stock-prices-realtime": {
        "task": "app.tasks.prices.update_stock_prices",
        "schedule": crontab(minute="*/15", hour="9-17", day_of_week="mon-fri"),
    },
    # Pre-apertura: warm-up cache alle 8:45 (TTL 4h se mercato ancora chiuso)
    "update-stock-prices-premarket": {
        "task": "app.tasks.prices.update_stock_prices",
        "schedule": crontab(hour=8, minute=45, day_of_week="mon-fri"),
    },
    # Post-chiusura: cache prezzi di chiusura (TTL 4h per la serata/notte)
    "update-stock-prices-postmarket": {
        "task": "app.tasks.prices.update_stock_prices",
        "schedule": crontab(hour=18, minute=5, day_of_week="mon-fri"),
    },
    # Crypto: ogni 5 minuti, sempre (mercato 24/7)
    "update-crypto-prices": {
        "task": "app.tasks.prices.update_crypto_prices",
        "schedule": crontab(minute="*/5"),
    },
    # Prezzi di chiusura EOD: ogni giorno alle 18:30
    "update-prices-eod": {
        "task": "app.tasks.prices.update_prices_eod",
        "schedule": crontab(hour=18, minute=30, day_of_week="mon-fri"),
    },
    # Pulizia storico > 5 anni: ogni domenica a mezzanotte
    "cleanup-old-prices": {
        "task": "app.tasks.prices.cleanup_old_prices",
        "schedule": crontab(hour=0, minute=0, day_of_week="sun"),
    },
    # Pulizia utenti non verificati: ogni giorno alle 03:00
    "cleanup-unverified-users": {
        "task": "app.tasks.registration.cleanup_unverified_users",
        "schedule": crontab(hour=3, minute=0),
    },
    # Alert di prezzo: ogni 5 minuti
    "check-price-alerts": {
        "task": "app.tasks.alerts.check_price_alerts",
        "schedule": crontab(minute="*/5"),
    },
    # Cedole BTP: ogni giorno alle 08:00 Europe/Rome
    "check-due-coupons": {
        "task": "app.tasks.coupons.check_due_coupons",
        "schedule": crontab(hour=8, minute=0),
    },
    # Conti deposito: interessi dei periodi chiusi e vincoli scaduti, ogni giorno alle 06:00
    "process-deposits": {
        "task": "app.tasks.deposits.process_deposits",
        "schedule": crontab(hour=6, minute=0),
    },
    # Valori quota Fondo Cometa (pubblicati mensilmente): controllo ogni giorno alle 07:30
    "update-pension-quotes": {
        "task": "app.tasks.pension.update_pension_quotes",
        "schedule": crontab(hour=7, minute=30),
    },
    # Convenienza a vendere le obbligazioni monitorate: ogni giorno lavorativo alle 10:00
    "check-bond-monitors": {
        "task": "app.tasks.bond_monitor.check_bond_monitors",
        "schedule": crontab(hour=10, minute=0, day_of_week="mon-fri"),
    },
}
