import datetime
from dataclasses import asdict

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.deps import get_current_user, require_superadmin
from app.models.account import AccountType
from app.models.pension import PensionEntry
from app.models.user import User
from app.schemas.pension import PensionEntryIn, PensionQuoteIn
from app.services.account import get_account
from app.services.audit import DELETE_PENSION_ENTRY, log_action
from app.services.pension.cometa import COMPARTMENTS, month_end, refresh_quotes, save_quotes
from app.services.pension.statement import (
    MAX_FILE_BYTES, StatementError, mark_existing, parse_statement,
)
from app.services.pension.store import quote_series, user_entries
from app.services.pension.valuation import first_negative, summarize

router = APIRouter(prefix="/pension", tags=["pension"])


async def _overview(db: AsyncSession, user: User) -> dict:
    entries = await user_entries(db, user.id)
    quotes = await quote_series(db, set(COMPARTMENTS))
    return {
        **summarize(entries, quotes, datetime.date.today()),
        "available": [
            {"code": code, "name": name,
             "quote": quotes[code][-1][1] if code in quotes else None,
             "quote_date": quotes[code][-1][0] if code in quotes else None}
            for code, (name, _) in COMPARTMENTS.items()
        ],
        "entries": [
            {"id": e.id, "account_id": e.account_id, "compartment": e.compartment, "date": e.date, "kind": e.kind,
             "source": e.source, "quotas": e.quotas, "amount": e.amount, "notes": e.notes,
             "employee": e.employee, "employer": e.employer, "tfr": e.tfr, "other": e.other, "fees": e.fees}
            for e in reversed(entries)
        ],
    }


@router.get("")
async def overview(db: AsyncSession = Depends(get_db), current_user: User = Depends(get_current_user)):
    return await _overview(db, current_user)


@router.post("/entries", status_code=201)
async def add_entry(
    body: PensionEntryIn, db: AsyncSession = Depends(get_db), current_user: User = Depends(get_current_user),
):
    account = await get_account(db, body.account_id, current_user.id)
    if not account or account.type != AccountType.PENSION:
        raise HTTPException(404, "Conto di previdenza non trovato")
    if body.date > datetime.date.today():
        raise HTTPException(400, "La data non può essere futura")
    data = body.model_dump()
    data["source"] = (body.source or "VOLUNTARY") if body.kind == "CONTRIBUTION" else None
    entry = PensionEntry(**data)
    mine = [e for e in await user_entries(db, current_user.id) if e.account_id == account.id]
    if bad := first_negative(mine + [entry], body.compartment):
        raise HTTPException(400, f"Le quote del comparto diventerebbero negative il {bad:%d/%m/%Y}")
    db.add(entry)
    await db.commit()
    return await _overview(db, current_user)


@router.post("/import")
async def import_statement(
    account_id: int = Form(...),
    dry_run: bool = Form(True),
    file: UploadFile = File(...),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Dettaglio operazioni Cometa (PDF o .xls). Inserisce solo i movimenti mancanti, senza toccare
    quelli esistenti; con ``dry_run`` mostra l'anteprima. Il file non viene salvato."""
    account = await get_account(db, account_id, current_user.id)
    if not account or account.type != AccountType.PENSION:
        raise HTTPException(404, "Conto di previdenza non trovato")
    try:
        movements, skipped = parse_statement(await file.read(MAX_FILE_BYTES + 1))
    except StatementError as e:
        raise HTTPException(422, str(e))
    # il confronto è su tutti i conti di previdenza: lo stesso estratto non va caricato due volte
    existing = await user_entries(db, current_user.id)
    marked = mark_existing(movements, existing)
    new = [PensionEntry(account_id=account.id, notes=f"Import Cometa: {m.operation} {m.competence}",
                        source=None,
                        **{k: v for k, v in asdict(m).items() if k not in ("operation", "competence")})
           for m, present in marked if not present]
    mine = [e for e in existing if e.account_id == account.id]
    for code in {e.compartment for e in new}:
        if bad := first_negative(mine + new, code):
            raise HTTPException(400, f"Le quote del comparto {code} diventerebbero negative il {bad:%d/%m/%Y}")
    result = {
        "rows": [{**asdict(m), "exists": present} for m, present in marked],
        "new": len(new), "existing": len(marked) - len(new), "skipped": skipped,
    }
    if not dry_run and new:
        db.add_all(new)
        await db.commit()
        result["overview"] = await _overview(db, current_user)
    return result


@router.delete("/entries/{entry_id}")
async def delete_entry(
    entry_id: int, db: AsyncSession = Depends(get_db), current_user: User = Depends(get_current_user),
):
    mine = await user_entries(db, current_user.id)
    entry = next((e for e in mine if e.id == entry_id), None)
    if entry is None:
        raise HTTPException(404, "Movimento non trovato")
    rest = [e for e in mine if e.id != entry_id and e.account_id == entry.account_id]
    if bad := first_negative(rest, entry.compartment):
        raise HTTPException(400, f"Senza questo movimento le quote sarebbero negative il {bad:%d/%m/%Y}")
    await log_action(db, user_id=current_user.id, action=DELETE_PENSION_ENTRY, entity_type="pension_entry",
                     entity_id=entry_id, detail={"compartment": entry.compartment, "date": entry.date.isoformat(),
                                                 "quotas": entry.quotas, "amount": entry.amount})
    await db.delete(entry)
    await db.commit()
    return await _overview(db, current_user)


@router.post("/quotes/refresh")
async def refresh(db: AsyncSession = Depends(get_db), current_user: User = Depends(get_current_user)):
    result = await refresh_quotes(db)
    return {**await _overview(db, current_user), "failed": [c for c, n in result.items() if n is None]}


# I valori quota sono comuni a tutti gli utenti: l'inserimento manuale è riservato all'amministratore
@router.post("/quotes")
async def set_quote(
    body: PensionQuoteIn, db: AsyncSession = Depends(get_db), current_user: User = Depends(require_superadmin),
):
    year, month = map(int, body.month.split("-"))
    if (year, month) > (datetime.date.today().year, datetime.date.today().month):
        raise HTTPException(400, "Il mese non può essere futuro")
    await save_quotes(db, body.compartment, [(month_end(year, month), body.value)], "MANUAL")
    await db.commit()
    return await _overview(db, current_user)
