from datetime import date

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.deps import get_current_user
from app.models.transaction import TransactionType
from app.models.user import User
from app.schemas.transaction import PdfNoteOut, PriceCorrectionOut, TransactionCreate, TransactionOut, TransactionUpdate
from app.services.account import get_account, get_accounts
from app.services.asset import get_or_create_asset
from app.services.audit import DELETE_TRANSACTION, log_action
from app.services.csv_import import BrokerFormat, parse_csv
from app.services.market_data.updater import invalidate_perf_cache
from app.services.price_check import check_and_correct
from app.services.transaction import (
    create_transaction,
    delete_transaction,
    get_transaction,
    get_transactions,
    update_transaction,
)
from app.schemas.asset import AssetCreate
from app.models.asset import Asset, AssetType, Exchange

router = APIRouter(prefix="/transactions", tags=["transactions"])


@router.get("", response_model=list[TransactionOut])
async def list_transactions(
    account_id: int | None = Query(None),
    asset_id: int | None = Query(None),
    type: TransactionType | None = Query(None),
    date_from: date | None = Query(None),
    date_to: date | None = Query(None),
    limit: int = Query(100, le=500),
    offset: int = Query(0),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return await get_transactions(db, current_user.id, account_id, asset_id, type, date_from, date_to, limit, offset)


@router.post("", response_model=TransactionOut, status_code=201)
async def create(
    body: TransactionCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    account = await get_account(db, body.account_id, current_user.id)
    if not account:
        raise HTTPException(404, "Conto non trovato")
    body, correction = await check_and_correct(db, body)
    tx = await create_transaction(db, body)
    await invalidate_perf_cache(current_user.id)
    out = TransactionOut.model_validate(tx)
    if correction is not None:
        out.price_correction = PriceCorrectionOut(**correction.as_dict())
    return out


@router.put("/{tx_id}", response_model=TransactionOut)
async def update(
    tx_id: int,
    body: TransactionUpdate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    tx = await get_transaction(db, tx_id, current_user.id)
    if not tx:
        raise HTTPException(404, "Transazione non trovata")
    if body.account_id is not None and not await get_account(db, body.account_id, current_user.id):
        raise HTTPException(404, "Conto non trovato")
    if body.asset_id is not None and body.asset_id != tx.asset_id:
        if await db.get(Asset, body.asset_id) is None:
            raise HTTPException(404, "Titolo non trovato")
    tx = await update_transaction(db, tx, body)
    await invalidate_perf_cache(current_user.id)
    return tx


@router.delete("/{tx_id}", status_code=204)
async def delete(
    tx_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    tx = await get_transaction(db, tx_id, current_user.id)
    if not tx:
        raise HTTPException(404, "Transazione non trovata")
    await log_action(
        db,
        user_id=current_user.id,
        action=DELETE_TRANSACTION,
        entity_type="transaction",
        entity_id=tx_id,
        detail={
            "asset": tx.asset.symbol if tx.asset else None,
            "type": getattr(tx.type, "value", tx.type),
            "date": tx.date.isoformat(),
            "quantity": tx.quantity,
        },
    )
    await delete_transaction(db, tx)
    await invalidate_perf_cache(current_user.id)


@router.post("/parse-pdf", response_model=PdfNoteOut)
async def parse_pdf_note(
    file: UploadFile = File(...),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Legge una nota di eseguito in PDF e restituisce i campi per precompilare una transazione.
    Il file viene letto in memoria e non viene salvato."""
    from sqlalchemy import select
    from app.services.importer.pdf_note import MAX_PDF_BYTES, PdfNoteError, parse_pdf
    data = await file.read(MAX_PDF_BYTES + 1)
    try:
        note = parse_pdf(data)
    except PdfNoteError as e:
        raise HTTPException(422, str(e))
    out = PdfNoteOut(**note.as_dict())
    if note.isin:
        out.asset = (await db.execute(select(Asset).where(Asset.isin == note.isin).order_by(Asset.id))).scalars().first()
    if note.broker:
        key = note.broker.lower().split()[0]                 # "scalable" / "trade"
        for acc in await get_accounts(db, current_user.id):
            hay = f"{acc.name} {acc.broker or ''}".lower()
            if key in hay or note.broker.lower() in hay:
                out.account_id = acc.id
                break
    return out


@router.post("/import-csv", response_model=list[TransactionOut], status_code=201)
async def import_csv(
    account_id: int = Form(...),
    broker: BrokerFormat = Form(...),
    file: UploadFile = File(...),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    account = await get_account(db, account_id, current_user.id)
    if not account:
        raise HTTPException(404, "Conto non trovato")

    content = (await file.read()).decode("utf-8-sig")  # gestisce BOM di Excel
    try:
        rows = parse_csv(content, broker)
    except Exception as e:
        raise HTTPException(400, f"Errore parsing CSV: {e}")

    created = []
    for row in rows:
        asset_data = AssetCreate(
            isin=row.get("isin"),
            symbol=row.get("symbol") or row.get("isin") or "UNKNOWN",
            name=row.get("symbol") or row.get("isin") or "Sconosciuto",
            type=AssetType.STOCK,
            exchange=Exchange.OTHER,
            currency=row.get("currency", "EUR"),
        )
        asset = await get_or_create_asset(db, asset_data)

        price_currency = row.get("currency", "EUR")
        tx_data = TransactionCreate(
            account_id=account_id,
            asset_id=asset.id,
            type=row["type"],
            date=row["date"],
            quantity=row["quantity"],
            price=row["price"],
            price_currency=price_currency,
            exchange_rate=1.0,  # i CSV italiani riportano già i prezzi in EUR
            fee=row.get("fee", 0.0),
            notes=row.get("notes"),
        )
        tx = await create_transaction(db, tx_data)
        created.append(tx)

    await invalidate_perf_cache(current_user.id)
    return created
