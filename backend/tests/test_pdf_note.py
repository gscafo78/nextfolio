"""Lettura delle note di eseguito PDF (testi anonimizzati; i PDF reali in import/files se presenti)."""
from pathlib import Path

import pytest

from app.services.importer.pdf_note import PdfNoteError, extract_text, parse_note, parse_pdf

SCALABLE = """Scalable Capital Bank GmbH • Seitzstraße 8e • 80538 Monaco di Baviera • Germania
Nota contrattuale
Piano di accumulo / Reinvestimento automatico
Tipo LIMIT
Esecuzione 16.04.2026 12:17:32
Sede di negoziazione EIX
ID ordine SCALXXXX
Tipo Titolo Quantità Prezzo Importo
Acquisto iShares Core MSCI World (Acc)
IE00B4L5Y983
1.300108 unità 115.375 EUR 150.00 EUR
Addebito 150.00 EUR
L'importo sarà regolato tramite il conto Scalable DE00000000000000000000 (valore: 20.04.2026)
"""

TRADE_REPUBLIC = """TRADE REPUBLIC BANK GMBH, BRANCH ITALY
DATA 02.12.2026
ESECUZIONE 876b-f5b3
PIANO DI ACCUMULO ac92-2d57
Esecuzione del piano d'accumulo il 02.12.2026 su Lang und Schwarz Exchange.
POSIZIONE QUANTITÀ PREZZO MEDIO IMPORTO
Core MSCI EM IMI USD (Acc)
ISIN: IE00BKM4GZ66
1.234,883548 Pz. 45,272 EUR 55.904,49 EUR
Commissione esterna -1,00 EUR
TOTALE 55.905,49 EUR
IT00X0000000000000000000000 2026-12-04 -55.905,49 EUR
Se non viene mostrata l'IVA, si tratta di un servizio esente da imposte sulle vendite.
"""


def test_scalable_contract_note():
    n = parse_note(SCALABLE)
    assert (n.broker, n.type, n.date, n.isin) == ("Scalable Capital", "BUY", "2026-04-16", "IE00B4L5Y983")
    assert (n.quantity, n.price, n.currency, n.amount, n.total) == (1.300108, 115.375, "EUR", 150.0, 150.0)
    assert n.name == "iShares Core MSCI World (Acc)" and n.reference == "Scalable ordine SCALXXXX"
    assert n.warnings == []


def test_trade_republic_savings_plan_with_thousands_and_fee():
    n = parse_note(TRADE_REPUBLIC)
    assert (n.broker, n.type, n.date, n.isin) == ("Trade Republic", "BUY", "2026-12-02", "IE00BKM4GZ66")
    assert n.quantity == pytest.approx(1234.883548) and n.price == 45.272 and n.amount == pytest.approx(55904.49)
    assert n.fee == 1.0 and n.total == pytest.approx(55905.49)
    assert n.name == "Core MSCI EM IMI USD (Acc)"
    assert n.warnings == []                                   # «vendite» nel piè di pagina non è una vendita


def test_trade_republic_sell_order():
    text = TRADE_REPUBLIC.replace("Esecuzione del piano d'accumulo", "Esecuzione dell'ordine di vendita").replace("PIANO DI ACCUMULO ac92-2d57\n", "")
    assert parse_note(text).type == "SELL"


def test_unknown_broker_gives_partial_data_and_warnings():
    n = parse_note("Banca X\nAcquisto titolo IE00B4L5Y983 del 03.05.2026")
    assert n.isin == "IE00B4L5Y983" and n.date == "2026-05-03" and n.type == "BUY"
    assert any("non riconosciuto" in w for w in n.warnings) and any("quantità" in w for w in n.warnings)


def test_iban_is_not_taken_as_isin():
    assert parse_note("Scalable Capital\nconto DE88120700700751316264").isin is None


def test_mismatch_warning():
    n = parse_note(SCALABLE.replace("150.00 EUR\nAddebito", "250.00 EUR\nAddebito"))
    assert any("non corrisponde" in w for w in n.warnings)


def test_rejects_non_pdf_and_too_big():
    with pytest.raises(PdfNoteError):
        extract_text(b"not a pdf")
    with pytest.raises(PdfNoteError):
        extract_text(b"%PDF" + b"0" * (5 * 1024 * 1024 + 1))


SAMPLES = Path(__file__).resolve().parents[2] / "import" / "files"


@pytest.mark.skipif(not SAMPLES.exists(), reason="PDF di esempio non presenti")
@pytest.mark.parametrize("name,isin,qty,price", [
    ("2026-04-16-Contract-note-IE00B4L5Y983.pdf", "IE00B4L5Y983", 1.300108, 115.375),
    ("pb1796234857350194580479747461.pdf", "IE00BKM4GZ66", 0.883548, 45.272),
    ("pb1796239129773198453347951342.pdf", "IE00BD4TXV59", 12.319215, 40.587),
])
def test_real_sample_pdfs(name, isin, qty, price):
    f = SAMPLES / name
    if not f.exists():
        pytest.skip("file assente")
    n = parse_pdf(f.read_bytes())
    assert (n.isin, n.quantity, n.price, n.type) == (isin, qty, price, "BUY") and n.warnings == []
