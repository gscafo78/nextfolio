"""Fondo pensione Cometa: lettura valori quota, calcoli e API (l'API richiede PostgreSQL)."""
import datetime as dt
import uuid
from contextlib import asynccontextmanager
from types import SimpleNamespace as NS

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import delete as sa_delete

from app.core import database
from app.core.security import create_access_token, hash_password
from app.main import app
from app.models.account import Account
from app.models.pension import PensionQuote
from app.models.user import User, UserRole
from app.services.pension.cometa import parse_quotes, save_quotes
from app.services.pension.statement import StatementError, mark_existing, parse_html, parse_statement, parse_text
from app.services.pension.valuation import first_negative, summarize

D = dt.date

# Struttura reale della pagina: celle con attributi, riga di piede nascosta, seconda tabella dei rendimenti
PAGE = """
<table><tr><th class="x">  DATA</th><th>  QUOTA</th><th>ANDP</th></tr>
<tr id="r1"><td style="">10/2026</td><td style="">27,183</td><td style="">2.979.009.934</td></tr>
<tr id="r2"><td>11/2026</td><td>26,998</td><td>2.995.012.014</td></tr>
<tr style="display: none"><td>DATA</td><td>QUOTA</td><td>ANDP</td></tr></table>
<table><tr><th>DATA</th><th>RENDIMENTO ANNUO</th></tr><tr><td>12/2025</td><td>7,32</td></tr></table>
"""


def test_parse_quotes_reads_only_the_quota_table():
    assert parse_quotes(PAGE) == [(D(2026, 10, 31), 27.183), (D(2026, 11, 30), 26.998)]
    assert parse_quotes("<html><p>pagina cambiata</p></html>") == []


def entry(kind, d, quotas, amount, comp="REDDITO", source=None):
    return NS(kind=kind, date=d, quotas=quotas, amount=amount, compartment=comp, source=source)


def test_summary_with_switch_and_withdrawal():
    entries = [
        entry("CONTRIBUTION", D(2025, 1, 15), 100, 2000, source="TFR"),
        entry("CONTRIBUTION", D(2025, 2, 15), 10, 200, source="EMPLOYEE"),
        entry("SWITCH_OUT", D(2025, 6, 1), 50, 1100),
        entry("SWITCH_IN", D(2025, 6, 1), 40, 1100, comp="CRESCITA"),
        entry("WITHDRAWAL", D(2025, 12, 1), 10, 220),
    ]
    quotes = {"REDDITO": [(D(2025, 12, 31), 22.0)], "CRESCITA": [(D(2025, 12, 31), 30.0)]}
    s = summarize(entries, quotes, D(2026, 1, 10))
    assert (s["paid"], s["withdrawn"], s["value"]) == (2200, 220, 50 * 22 + 40 * 30)
    assert s["gain"] == 2300 + 220 - 2200 and s["xirr_pct"] > 0
    assert s["by_year"] == [{"year": 2025, "total": 2200, "sources": {"TFR": 2000, "EMPLOYEE": 200}}]
    assert s["history"][-1] == {"date": D(2025, 12, 31), "value": 2300, "invested": 1980}


def test_missing_quote_and_negative_quotas():
    entries = [entry("CONTRIBUTION", D(2025, 1, 15), 5, 100)]
    s = summarize(entries, {}, D(2026, 1, 1))
    assert s["value"] is None and s["gain"] is None and s["xirr_pct"] is None
    assert first_negative(entries + [entry("WITHDRAWAL", D(2025, 1, 1), 1, 20)], "REDDITO") == D(2025, 1, 1)


def test_late_interest_is_return_and_paid_follows_the_breakdown():
    contribution = NS(kind="CONTRIBUTION", date=D(2026, 1, 1), quotas=10, amount=97.01, compartment="REDDITO",
                      source=None, employee=10.0, employer=20.0, tfr=70.0, other=0.0, fees=3.0)
    mora = entry("MORA", D(2026, 2, 1), 1, 10)
    s = summarize([contribution, mora], {"REDDITO": [(D(2026, 3, 31), 10.0)]}, D(2026, 4, 1))
    assert (s["paid"], s["value"], s["gain"]) == (100, 110, 10)
    assert s["history"][-1]["invested"] == 100


@asynccontextmanager
async def _env(role=UserRole.SUPERADMIN):
    sfx = uuid.uuid4().hex[:8]
    try:
        async with database.AsyncSessionLocal() as db:
            user = User(email=f"pen_{sfx}@test.nextfolio", password_hash=hash_password("x" * 12), name="P", role=role)
            db.add(user)
            await db.flush()
            account = Account(user_id=user.id, name="Cometa", type="PENSION", currency="EUR")
            db.add(account)
            await db.execute(sa_delete(PensionQuote))
            await db.commit()
            user_id, account_id = user.id, account.id
    except OSError as e:
        pytest.skip(f"Database non disponibile: {e}")
    async with app.router.lifespan_context(app):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
            c.headers["Authorization"] = f"Bearer {create_access_token(str(user_id))}"
            try:
                yield c, account_id
            finally:
                async with database.AsyncSessionLocal() as db:
                    await db.execute(sa_delete(PensionQuote))
                    await db.execute(sa_delete(User).where(User.id == user_id))
                    await db.commit()


async def test_api_flow_and_net_worth():
    async with _env() as (c, acc):
        async with database.AsyncSessionLocal() as db:
            assert await save_quotes(db, "REDDITO", parse_quotes(PAGE), "SITE") == 2
            assert await save_quotes(db, "REDDITO", parse_quotes(PAGE), "SITE") == 0
            await db.commit()
        body = {"account_id": acc, "compartment": "REDDITO", "date": "2026-10-10", "quotas": 100, "amount": 2500,
                "source": "EMPLOYER"}
        r = await c.post("/api/v1/pension/entries", json=body)
        assert r.status_code == 201, r.text
        assert r.json()["value"] == 2699.8 and r.json()["gain"] == 199.8
        entry_id = r.json()["entries"][0]["id"]

        summary = (await c.get("/api/v1/portfolio/summary")).json()
        assert (summary["pension_eur"], summary["net_worth_eur"], summary["total_value_eur"]) == (2699.8, 2699.8, 0)
        dashboard = (await c.get("/api/v1/portfolio/dashboard")).json()["summary"]
        assert dashboard["net_worth_eur"] == 2699.8

        over = {**body, "kind": "WITHDRAWAL", "quotas": 101}
        assert (await c.post("/api/v1/pension/entries", json=over)).status_code == 400
        assert (await c.delete(f"/api/v1/accounts/{acc}")).status_code == 409
        assert (await c.patch(f"/api/v1/accounts/{acc}", json={"type": "BANK"})).status_code == 409

        r = await c.post("/api/v1/pension/quotes", json={"compartment": "REDDITO", "month": "2026-11", "value": 28})
        assert r.json()["value"] == 2800
        r = await c.delete(f"/api/v1/pension/entries/{entry_id}")
        assert r.status_code == 200 and r.json()["entries"] == []


async def test_manual_quote_is_admin_only():
    async with _env(UserRole.USER) as (c, _):
        r = await c.post("/api/v1/pension/quotes", json={"compartment": "REDDITO", "month": "2026-11", "value": 28})
        assert r.status_code == 403


# ── Import del dettaglio operazioni (dati inventati) ─────────────────────────

_HEAD = ["Tipo Operazione", "Stato Operazione", "Data Operazione", "Trimestre Comp.", "Cod. Fisc. Azienda",
         "Denominazione Azienda", "Importo Lordo Aderente", "Importo Lordo Azienda", "Tfr", "Altro", "Quota Spese",
         "Importo Netto Spese*", "Comparto", "Numero Quote", "Valore Quota", "Data Valore Quota"]
_ROWS = [
    ["Contributo", "QUOTATO", "20/07/2026", "2026 SECONDO", "000", "ACME SRL", "100,00", "150,00", "800,00", "0,00",
     "3,00", "1.047,00", "CRESCITA", "38,000", "27,553", "31/07/2026"],
    ["Prelievo spese", "QUOTATO", "01/09/2026", "2025 QUARTO", "000", "ACME SRL", "0,00", "0,00", "0,00", "0,00",
     "6,00", "-6,00", "CRESCITA", "-0,221", "27,209", "30/09/2026"],
    ["Contributo", "ATTRIBUITO", "01/10/2026", "2026 TERZO", "000", "ACME SRL", "100,00", "150,00", "800,00", "0,00",
     "3,00", "1.047,00", "", "", "", ""],
]
XLS = ("<table><tr>" + "".join(f"<th>{c}</th>" for c in _HEAD) + "</tr>"
       + "".join("<tr>" + "".join(f"<td>{c}</td>" for c in r) + "</tr>" for r in _ROWS) + "</table>").encode()
PDF_TEXT = """Operazione Anno Aderente Azienda Tfr Altro Spese Comparto N. quote Valore qt Data Val. Controvalore
Contributo 2026 2 ACME - DIFESA E 100,00 150,00 800,00 0,00 3,00 CRESCITA 38,000 27,553 31/07/2026 1.046,99 Quotato
Prelievo spese 2025 4 ACME - DIFESA E 0,00 0,00 0,00 0,00 6,00 CRESCITA -0,221 27,209 30/09/2026 -6,01 Quotato
Mora 2026 1 ACME SRL 0,00 0,00 0,00 10,00 0,00 MONETARIO PLUS 0,650 15,385 31/07/2026 10,00 Quotato
"""


def test_pdf_and_xls_give_the_same_movements():
    xls, skipped = parse_html(XLS.decode())
    pdf, _ = parse_text(PDF_TEXT)
    assert skipped == 1 and [m.kind for m in xls] == ["CONTRIBUTION", "FEE"]
    assert (xls[0].quotas, xls[0].amount, xls[0].fees, xls[0].tfr, xls[0].competence) == (38, 1047, 3, 800, "2026 T2")
    assert [(m.date, m.kind, m.quotas) for m in xls] == [(m.date, m.kind, m.quotas) for m in pdf[:2]]
    assert (pdf[2].compartment, pdf[2].kind, pdf[2].other, pdf[2].amount) == ("MONETARIO_PLUS", "MORA", 0, 10)
    with pytest.raises(StatementError):
        parse_statement(b"<html>altro</html>")


def test_mark_existing_matches_each_entry_once():
    xls, _ = parse_html(XLS.decode())
    manual = NS(compartment="CRESCITA", kind="CONTRIBUTION", quotas=38.0, date=D(2026, 7, 20))
    assert [present for _, present in mark_existing(xls + xls[:1], [manual])] == [True, False, False]


async def test_import_adds_only_missing_movements():
    async with _env() as (c, acc):
        manual = {"account_id": acc, "compartment": "CRESCITA", "date": "2026-07-20", "quotas": 38, "amount": 999}
        assert (await c.post("/api/v1/pension/entries", json=manual)).status_code == 201

        def send(dry):
            return c.post("/api/v1/pension/import", data={"account_id": str(acc), "dry_run": dry},
                          files={"file": ("d.xls", XLS, "application/vnd.ms-excel")})

        r = await send("true")
        assert r.status_code == 200, r.text
        assert (r.json()["new"], r.json()["existing"], r.json()["skipped"]) == (1, 1, 1)
        assert len((await c.get("/api/v1/pension")).json()["entries"]) == 1     # anteprima: nulla scritto

        entries = (await send("false")).json()["overview"]["entries"]
        assert sorted((e["kind"], e["amount"]) for e in entries) == [("CONTRIBUTION", 999), ("FEE", 6)]
        assert (await send("false")).json()["new"] == 0                         # ripetibile
