import logging

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.deps import get_current_user
from app.models.user import User
from app.schemas.asset import AssetCreate, AssetLookupOut, AssetOut, AssetSearch, AssetUpdate
from app.services.asset import create_asset, get_asset_by_id, search_assets, update_asset
from app.services.market_data.enricher import enrich_asset

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/assets", tags=["assets"])


@router.get("/search", response_model=list[AssetSearch])
async def search(
    q: str = Query(..., min_length=2),
    db: AsyncSession = Depends(get_db),
    _: User = Depends(get_current_user),
):
    return await search_assets(db, q)


@router.get("/online-lookup", response_model=list[AssetLookupOut])
async def online_lookup(
    q: str = Query(..., min_length=2, max_length=100),
    _: User = Depends(get_current_user),
):
    """Dati online (Borsa Italiana, Yahoo) per precompilare la creazione di un titolo."""
    from app.services.market_data.asset_lookup import lookup_online
    return await lookup_online(q)


@router.get("/{asset_id}", response_model=AssetOut)
async def get_asset(
    asset_id: int,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(get_current_user),
):
    asset = await get_asset_by_id(db, asset_id)
    if not asset:
        raise HTTPException(404, "Asset non trovato")
    return asset


@router.patch("/{asset_id}", response_model=AssetOut)
async def patch_asset(
    asset_id: int,
    body: AssetUpdate,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(get_current_user),
):
    asset = await get_asset_by_id(db, asset_id)
    if not asset:
        raise HTTPException(404, "Asset non trovato")
    return await update_asset(db, asset, body)


@router.post("", response_model=AssetOut, status_code=201)
async def create(
    body: AssetCreate,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(get_current_user),
):
    asset = await create_asset(db, body)
    # storico prezzi subito (l'EOD serale scarica solo l'ultimo mese): serve a grafici e performance
    try:
        from app.tasks.prices import backfill_asset_history
        backfill_asset_history.delay(asset.id, "5y")
    except Exception as e:  # broker non raggiungibile: lo storico arriverà col backfill manuale
        logger.warning("backfill storico non avviato per %s: %s", asset.symbol, e)
    return asset


@router.post("/{asset_id}/enrich", response_model=AssetOut)
async def enrich(
    asset_id: int,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(get_current_user),
):
    """Arricchisce un asset con dati settoriali/geografici/holdings da Yahoo Finance."""
    asset = await get_asset_by_id(db, asset_id)
    if not asset:
        raise HTTPException(404, "Asset non trovato")
    await enrich_asset(db, asset)
    return asset
