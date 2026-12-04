"""
Lettura di una nota di eseguito / rendiconto in PDF per precompilare una transazione.

Il PDF non viene salvato: si estrae il testo (pypdfium2, gestisce anche i font con CMap
incorporata usati da Scalable Capital), si riconosce il broker e si leggono i campi.

Formati riconosciuti (esempi in ``import/files``):
- **Scalable Capital** — «Nota contrattuale» (acquisto/vendita, anche piano di accumulo):
  numeri con il punto decimale («1.300108 unità 115.375 EUR 150.00 EUR»).
- **Trade Republic** — esecuzione di ordine o di piano di accumulo: numeri con la virgola
  decimale («0,883548 Pz. 45,272 EUR 40,00 EUR»).
- **Generico** — ISIN, data e, se riconoscibili, quantità/prezzo: campi parziali con avviso.
"""
from __future__ import annotations

import datetime as dt
import re
from dataclasses import asdict, dataclass, field

ISIN_RE = re.compile(r"\b([A-Z]{2}[A-Z0-9]{9}\d)\b")
MAX_PDF_BYTES = 5 * 1024 * 1024


class PdfNoteError(ValueError):
    pass


@dataclass
class ParsedNote:
    broker: str | None = None
    type: str | None = None              # BUY / SELL
    date: str | None = None              # ISO
    isin: str | None = None
    name: str | None = None
    quantity: float | None = None
    price: float | None = None
    currency: str | None = None
    amount: float | None = None          # controvalore (quantità × prezzo)
    fee: float = 0.0
    total: float | None = None           # addebito/accredito finale
    reference: str | None = None         # ID ordine/esecuzione per le note
    warnings: list[str] = field(default_factory=list)

    def as_dict(self) -> dict:
        return asdict(self)


# ── Estrazione testo ─────────────────────────────────────────────────────────


def extract_text(data: bytes) -> str:
    if not data.startswith(b"%PDF"):
        raise PdfNoteError("Il file non è un PDF")
    if len(data) > MAX_PDF_BYTES:
        raise PdfNoteError("PDF troppo grande (massimo 5 MB)")
    import pypdfium2 as pdfium
    try:
        doc = pdfium.PdfDocument(data)
    except Exception as e:
        raise PdfNoteError(f"PDF non leggibile: {e}") from e
    try:
        pages = [doc[i].get_textpage().get_text_range() for i in range(min(len(doc), 10))]
    finally:
        doc.close()
    text = "\n".join(pages).replace("\r\n", "\n").replace("\r", "\n").replace("\xa0", " ")
    if not text.strip():
        raise PdfNoteError("Il PDF non contiene testo (forse è una scansione)")
    return text


# ── Numeri e date ────────────────────────────────────────────────────────────


def _num(s: str, decimal: str) -> float:
    s = s.strip().replace(" ", "")
    if decimal == ",":
        s = s.replace(".", "").replace(",", ".")
    else:
        s = s.replace(",", "")
    return float(s)


def _date(s: str) -> str:
    d, m, y = re.split(r"[./-]", s)
    return dt.date(int(y), int(m), int(d)).isoformat()


_DATE_RE = r"(\d{2}[./]\d{2}[./]\d{4})"


# ── Broker ───────────────────────────────────────────────────────────────────


def _parse_scalable(text: str, n: ParsedNote) -> None:
    n.broker = "Scalable Capital"
    m = re.search(r"^(Acquisto|Vendita)\s+(.+)$", text, re.M)
    if m:
        n.type = "BUY" if m.group(1) == "Acquisto" else "SELL"
        n.name = m.group(2).strip()
    m = re.search(r"Esecuzione\s+" + _DATE_RE, text) or re.search(r"^Data\s+" + _DATE_RE, text, re.M)
    if m:
        n.date = _date(m.group(1))
    m = re.search(r"([\d.,]+)\s+unità\s+([\d.,]+)\s+([A-Z]{3})\s+([\d.,]+)\s+([A-Z]{3})", text)
    if m:
        n.quantity, n.price = _num(m.group(1), "."), _num(m.group(2), ".")
        n.currency, n.amount = m.group(3), _num(m.group(4), ".")
    m = re.search(r"^(Addebito|Accredito)\s+([\d.,]+)\s+([A-Z]{3})", text, re.M)
    if m:
        n.total = _num(m.group(2), ".")
    fees = re.findall(r"^(?:Commissione|Commissioni|Costi|Spese|Tassa)[^\n\d]*([\d.,]+)\s+EUR", text, re.M | re.I)
    n.fee = round(sum(_num(f, ".") for f in fees), 2)
    m = re.search(r"ID ordine\s+(\S+)", text)
    if m:
        n.reference = f"Scalable ordine {m.group(1)}"


def _parse_trade_republic(text: str, n: ParsedNote) -> None:
    n.broker = "Trade Republic"
    low = text.lower()
    if re.search(r"\bvendita\b|\bsell\b", low) and "piano d'accumulo" not in low:
        n.type = "SELL"
    else:
        n.type = "BUY"                                   # acquisto, piano di accumulo, risparmio
    m = re.search(r"il\s+" + _DATE_RE, text) or re.search(r"DATA\s+" + _DATE_RE, text)
    if m:
        n.date = _date(m.group(1))
    m = re.search(r"POSIZIONE[^\n]*\n(.+)\n", text)
    if m and "ISIN" not in m.group(1):
        n.name = m.group(1).strip()
    m = re.search(r"([\d.,]+)\s+Pz\.\s+([\d.,]+)\s+([A-Z]{3})\s+([\d.,]+)\s+([A-Z]{3})", text)
    if m:
        n.quantity, n.price = _num(m.group(1), ","), _num(m.group(2), ",")
        n.currency, n.amount = m.group(3), _num(m.group(4), ",")
    m = re.search(r"^TOTALE\s+(-?[\d.,]+)\s+([A-Z]{3})", text, re.M)
    if m:
        n.total = abs(_num(m.group(1), ","))
    fees = re.findall(r"^(?:Commissione|Costi|Spese)[^\n\d-]*(-?[\d.,]+)\s+EUR", text, re.M | re.I)
    n.fee = round(sum(abs(_num(f, ",")) for f in fees), 2)
    refs = [f"{k} {v}" for k, v in re.findall(r"^(ESECUZIONE|PIANO DI ACCUMULO|ORDINE)\s+(\S+)", text, re.M)]
    if refs:
        n.reference = "Trade Republic " + ", ".join(r.lower() for r in refs)


def _parse_generic(text: str, n: ParsedNote) -> None:
    low = text.lower()
    if "vendita" in low or "sell" in low:
        n.type = "SELL"
    elif "acquisto" in low or "buy" in low or "kauf" in low:
        n.type = "BUY"
    m = re.search(_DATE_RE, text)
    if m:
        n.date = _date(m.group(1))
    n.warnings.append("Formato del broker non riconosciuto: controlla tutti i campi")


def parse_note(text: str) -> ParsedNote:
    n = ParsedNote()
    head = text[:3000].lower()
    if "scalable capital" in head:
        _parse_scalable(text, n)
    elif "trade republic" in head:
        _parse_trade_republic(text, n)
    else:
        _parse_generic(text, n)

    isins = ISIN_RE.findall(text)                      # \b esclude gli IBAN (più lunghi di 12 caratteri)
    if isins:
        n.isin = isins[0]

    if n.quantity and n.price and n.amount:
        if abs(n.quantity * n.price - n.amount) > max(0.02, n.amount * 0.01):
            n.warnings.append("Quantità × prezzo non corrisponde al controvalore: verifica i numeri")
    for f, label in (("isin", "ISIN"), ("date", "data"), ("quantity", "quantità"), ("price", "prezzo"), ("type", "tipo")):
        if getattr(n, f) in (None, ""):
            n.warnings.append(f"Campo non trovato nel PDF: {label}")
    return n


def parse_pdf(data: bytes) -> ParsedNote:
    return parse_note(extract_text(data))
