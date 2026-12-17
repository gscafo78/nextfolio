"""Lettura del «dettaglio operazioni» di Cometa: PDF oppure .xls (in realtà una tabella HTML).

Il file è letto in memoria e non viene salvato; si estraggono solo i movimenti in quote.
"""
from __future__ import annotations

import html
import re
from dataclasses import dataclass, replace
from datetime import date

MAX_FILE_BYTES = 2 * 1024 * 1024

_COMPARTMENTS = {
    "REDDITO": "REDDITO", "CRESCITA": "CRESCITA", "MONETARIO PLUS": "MONETARIO_PLUS",
    "SICUREZZA": "SICUREZZA", "SICUREZZA 2020": "SICUREZZA", "TFR SILENTE": "TFR_SILENTE",
}
_NUM = r"-?[\d.]+,\d+"
# Operazione Anno Trim. Azienda Aderente Azienda Tfr Altro Spese Comparto Quote Valore Data Controvalore Stato
_PDF_ROW = re.compile(
    rf"^(?P<op>\D+?)\s+(?P<year>\d{{4}})\s+(?P<quarter>[1-4])\s+.*?\s+"
    rf"(?P<employee>{_NUM})\s+(?P<employer>{_NUM})\s+(?P<tfr>{_NUM})\s+(?P<other>{_NUM})\s+(?P<fees>{_NUM})\s+"
    rf"(?P<compartment>{'|'.join(sorted(_COMPARTMENTS, key=len, reverse=True))})\s+"
    rf"(?P<quotas>{_NUM})\s+(?P<quote>{_NUM})\s+(?P<date>\d{{2}}/\d{{2}}/\d{{4}})\s+(?P<amount>{_NUM})\s+(?P<status>\w+)\s*$",
    re.I,
)
_QUARTERS = {"PRIMO": "1", "SECONDO": "2", "TERZO": "3", "QUARTO": "4"}


class StatementError(ValueError):
    """File non riconosciuto (messaggio per l'utente)."""


@dataclass(frozen=True)
class Movement:
    operation: str
    competence: str               # "2026 T3"
    compartment: str
    date: date                    # data del valore quota
    kind: str
    quotas: float                 # positive: il segno è dato da kind
    amount: float                 # EUR netti di spese, positivo
    employee: float = 0.0
    employer: float = 0.0
    tfr: float = 0.0
    other: float = 0.0
    fees: float = 0.0


def _num(value: str) -> float:
    return float(value.replace(".", "").replace(",", ".") or 0)


def _kind(operation: str, quotas: float) -> str | None:
    op = operation.lower()
    if "switch" in op or "comparto" in op:
        return "SWITCH_IN" if quotas > 0 else "SWITCH_OUT"
    if quotas > 0:
        # la mora (interessi per versamento in ritardo) per Cometa è rendimento, non contributo
        return "MORA" if re.match(r"mora\b", op) else "CONTRIBUTION"
    if "spese" in op:
        return "FEE"
    if any(word in op for word in ("anticip", "riscatto", "liquidaz", "rendita", "rita")):
        return "WITHDRAWAL"
    return None


def _movement(row: dict) -> Movement | None:
    """Da una riga grezza; None se non ha acquistato/venduto quote o il tipo è sconosciuto."""
    compartment = _COMPARTMENTS.get(row["compartment"].upper().strip())
    if row["status"].upper() != "QUOTATO" or compartment is None:
        return None
    try:
        quotas = _num(row["quotas"])
        day, month, year = map(int, row["date"].split("/"))
        kind = _kind(row["op"], quotas) if quotas else None
        if kind is None:
            return None
        money = {k: abs(_num(row[k])) for k in ("employee", "employer", "tfr", "other", "fees")}
        amount = abs(_num(row["amount"]))
        when = date(year, month, day)
    except ValueError:
        return None
    if kind != "CONTRIBUTION":            # per spese e uscite contano solo quote e importo
        money = dict.fromkeys(money, 0.0)
    return Movement(row["op"].strip(), f"{row['year']} T{row['quarter']}", compartment, when, kind,
                    abs(quotas), amount, **money)


def parse_text(text: str) -> tuple[list[Movement], int]:
    """Righe del PDF → (movimenti, righe riconosciute ma non importabili)."""
    found, skipped = [], 0
    for line in text.splitlines():
        if m := _PDF_ROW.match(line.strip()):
            movement = _movement(m.groupdict())
            if movement:
                found.append(movement)
            else:
                skipped += 1
    return found, skipped


_HTML_COLUMNS = {
    "tipo operazione": "op", "stato operazione": "status", "trimestre comp.": "competence",
    "importo lordo aderente": "employee", "importo lordo azienda": "employer", "tfr": "tfr", "altro": "other",
    "quota spese": "fees", "importo netto spese*": "amount", "comparto": "compartment", "numero quote": "quotas",
    "data valore quota": "date",
}


def parse_html(page: str) -> tuple[list[Movement], int]:
    rows = [
        [re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", c))).strip()
         for c in re.findall(r"<t[hd]\b[^>]*>(.*?)</t[hd]>", r, re.S | re.I)]
        for r in re.findall(r"<tr\b[^>]*>(.*?)</tr>", page, re.S | re.I)
    ]
    header = next((r for r in rows if r and r[0].lower() == "tipo operazione"), None)
    names = [_HTML_COLUMNS.get(c.lower()) for c in header or []]
    if header is None or set(_HTML_COLUMNS.values()) - set(names):
        raise StatementError("Il file non contiene la tabella delle operazioni di Cometa")
    found, skipped = [], 0
    for cells in rows[rows.index(header) + 1:]:
        if len(cells) != len(names):
            continue
        row = {name: cell for name, cell in zip(names, cells) if name}
        year, _, quarter = row.pop("competence").partition(" ")
        row["year"], row["quarter"] = year, _QUARTERS.get(quarter.upper(), quarter)
        movement = _movement(row)
        if movement:
            found.append(movement)
        else:
            skipped += 1
    return found, skipped


def parse_statement(data: bytes) -> tuple[list[Movement], int]:
    if len(data) > MAX_FILE_BYTES:
        raise StatementError("File troppo grande (massimo 2 MB)")
    if data.startswith(b"%PDF"):
        import pypdfium2 as pdfium
        try:
            doc = pdfium.PdfDocument(data)
            text = "\n".join(page.get_textpage().get_text_range() for page in doc)
        except pdfium.PdfiumError:
            raise StatementError("PDF non leggibile")
        movements, skipped = parse_text(text)
    else:
        movements, skipped = parse_html(data.decode("utf-8", errors="replace"))
    if not movements:
        raise StatementError("Nessun movimento in quote trovato nel file")
    return movements, skipped


_MATCH_DAYS = 45      # un movimento inserito a mano può avere la data operazione invece della data quota


def mark_existing(movements: list[Movement], entries: list) -> list[tuple[Movement, bool]]:
    """(movimento, già presente). Si confrontano comparto, tipo, quote (3 decimali) e data;
    ogni movimento esistente copre una sola riga del file. Nulla viene modificato."""
    free = list(entries)
    out = []
    for mv in sorted(movements, key=lambda m: m.date):
        same = [e for e in free
                if e.compartment == mv.compartment and e.kind == mv.kind
                and abs(e.quotas - mv.quotas) < 0.0005 and abs((e.date - mv.date).days) <= _MATCH_DAYS]
        if same:
            free.remove(min(same, key=lambda e: abs((e.date - mv.date).days)))
        out.append((mv, bool(same)))
    return out
