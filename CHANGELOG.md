# Changelog

Tutte le modifiche rilevanti sono documentate in questo file.
Formato: [Keep a Changelog](https://keepachangelog.com/it/1.0.0/) · Versioning: [SemVer](https://semver.org/lang/it/)

---

## [1.27.5] — 2026-12-19
### Fixed
- **Allocazione geografica: BTP e altri titoli di Stato italiani contano come 100% Italia** anche senza dati inseriti a mano

---

## [1.27.4] — 2026-12-19
### Fixed
- **Transazioni: i conti deposito non compaiono più** nei riquadri dei conti, nel filtro e nella scelta del conto (si gestiscono in Depositi)

---

## [1.27.3] — 2026-12-19
### Changed
- **Ricerca online di un nuovo titolo: Borsa Italiana per prima.** Per ETF e azioni quotati in Italia la prima proposta usa i prezzi di Borsa Italiana, senza ticker Yahoo (alcuni listini, es. Stoccarda, non hanno storico e il grafico restava vuoto)

---

## [1.27.2] — 2026-12-19
### Fixed
- **La registrazione automatica delle cedole non funzionava.** Il task giornaliero creava la transazione con un campo inesistente (`currency`) e l'errore finiva solo nei log

---

## [1.27.1] — 2026-12-17
### Fixed
- **Smartphone: Depositi e Previdenza non erano raggiungibili.** Il pulsante «Altro» nella barra in basso apre tutte le pagine che non hanno una scheda fissa (Depositi, Previdenza, Fiscale, Dividendi, X-Ray, Watchlist, Pianifica, AI, Avvisi, Importa, Impostazioni e, per il superadmin, Amministrazione)

---

## [1.27.0] — 2026-12-17
### Added
- **Conto deposito: data di decorrenza del tasso e storico.** Campo «Valido dal» (anche passato, per i periodi non ancora accreditati, o futuro per un cambio annunciato), elenco dei tassi con eliminazione di quelli inseriti per errore

---

## [1.26.1] — 2026-12-17
### Fixed
- **Previdenza: versato e rendimento non coincidevano col riepilogo Cometa.** La mora (interessi per versamento in ritardo) veniva contata come versamento: ora è un movimento a sé che aggiunge quote e conta nel rendimento. Il versato usa la ripartizione lorda dell'estratto conto, senza scarti di centesimi. Migration `0033` (converte le righe già importate)

---

## [1.26.0] — 2026-12-17
### Added
- **Import del dettaglio operazioni Cometa** (pagina «Previdenza»): PDF o .xls scaricato dall'area riservata, con anteprima. Inserisce solo i movimenti mancanti (stesso comparto, tipo, quote e data = già presente), senza modificare quelli esistenti; il file non viene salvato
- Ripartizione dei contributi (aderente, azienda, TFR, altro) e spese; nuovo movimento «Spese» per le quote prelevate. Migration `0032_pension_breakdown`

---

## [1.25.0] — 2026-12-17
### Added
- **Fondo pensione Cometa** (pagina «Previdenza», su un conto di tipo Previdenza): versamenti con quote e importo dell'estratto conto e fonte (aderente, azienda, TFR, volontario), prelievi e switch fra comparti; valore, versato, guadagno, XIRR, grafico valore/versato e totali per anno
- Valori quota dei comparti Reddito, Crescita, Monetario Plus, Sicurezza e TFR Silente letti da cometafondo.it (task giornaliero, pulsante «Aggiorna», inserimento manuale riservato all'amministratore)
- Il fondo pensione entra solo nel **patrimonio netto**: non in rendimento, allocazione, X-Ray o fiscale. Migration `0031_pension_fund`

---

## [1.24.0] — 2026-12-17
### Added
- **Conto deposito** (nuovo tipo di conto, pagina «Depositi»): tasso lordo con storico, interessi maturati giorno per giorno (ACT/365) e accreditati da soli, mensili o annuali, al netto della ritenuta (26%) e del bollo (0,20%, disattivabile); versamenti e prelievi
- **Somme vincolate** con scadenza e tasso proprio, interessi mensili, annuali o a scadenza, eventuale svincolo anticipato a tasso ridotto con conguaglio
- La liquidità dei conti comprende le somme vincolate; la riserva di liquidità X-Ray esclude quelle non svincolabili
- Task giornaliero `process-deposits`; migration `0030_deposit_accounts`

---

## [1.23.2] — 2026-12-04
### Fixed
- **Performance (Max e altri periodi) non coincideva con il valore del portafoglio**: durante la giornata l'ultimo punto della serie era datato oggi ma valutato alle chiusure di ieri (le chiusure si salvano alle 18:30), e la Dashboard non lo sostituiva col valore live. Ora `GET /portfolio/performance` valuta il punto di oggi ai prezzi correnti (giorni feriali) e la Dashboard lo allinea al valore live: il P&L in euro coincide con il P&L totale (non realizzato + realizzato + proventi). Corretto anche il «valore finale» del prompt AI
- **Titoli nuovi senza storico prezzi**: creando un titolo («Crea nuovo asset») non si scaricava lo storico e l'EOD serale prende solo l'ultimo mese, quindi la performance li valutava al prezzo di carico. Ora alla creazione parte in background il download dello storico (5 anni)
### Docs
- Guida: perché la Performance (Max) in % (TWRR) differisce dal rendimento semplice P&L ÷ investito; finestra del grafico «Oggi» 09:00–18:00

---

## [1.23.1] — 2026-12-04
### Changed
- Dashboard → posizioni: la colonna **Nome** viene prima di **Tipo** (aperte e chiuse; su mobile il tipo segue il simbolo)
- **Etichette dei tipi di titolo in inglese in tutta l'app**, in ogni lingua: Stock, ETF, Bond, Crypto, Commodity, REIT, Other (badge, finestra di modifica del titolo, Performance, prompt AI). Le *asset class* di allocazione/X-Ray (Azioni, Obbligazioni, Monetario…) restano tradotte

---

## [1.23.0] — 2026-12-04
### Added
- **Dashboard → posizioni: colonna Tipo** (ETF, Obbligazione, Azione, …) nelle posizioni aperte e chiuse, anche nell'elenco mobile
- **Tutte le colonne ordinabili** cliccando l'intestazione (secondo clic inverte): tipo, nome, prima/ultima attività, quantità, valore, allocazione, variazione, performance, investito, incassato, P&L. Su mobile selettore «Ordina per» con verso crescente/decrescente. A parità di valore l'ordine è alfabetico; i valori mancanti vanno in fondo. L'ordinamento scelto è ricordato nel browser
### Changed
- Ordinamento predefinito delle posizioni: **per tipo e poi alfabetico** (prima era per allocazione)

---

## [1.22.0] — 2026-12-04
### Added
- **Dati online alla creazione di un nuovo titolo**: aprendo «Crea nuovo asset…» Nextfolio cerca subito il titolo online — **Borsa Italiana** per ISIN italiani e obbligazioni (nome, mercato MOT/EuroTLX, valuta; Yahoo non conosce la maggior parte dei BTP) e **Yahoo Finance** per ISIN, ticker o nome (tipo, borsa, valuta) — e propone le quotazioni trovate, con **Milano per prima** anche quando Yahoo restituisce solo Londra o Francoforte (es. `EIMI.L` → `EIMI.MI`). Il primo risultato precompila ISIN, simbolo, nome, tipo, borsa, valuta e ticker Yahoo; si può scegliere un'altra quotazione e **modificare a mano** ogni campo. «Cerca di nuovo» ripete la ricerca. Funziona anche partendo dall'ISIN letto da un PDF
- API `GET /assets/online-lookup?q=`; `POST /assets` accetta `yahoo_ticker`; nuovo campo «Ticker Yahoo» nel pannello

---

## [1.21.0] — 2026-12-04
### Added
- **Precompilazione da PDF** nella finestra «Nuova transazione»: si carica la nota di eseguito del broker e vengono compilati tipo, data, quantità, prezzo, commissioni, conto (riconosciuto dal nome del broker) e nota con il riferimento dell'ordine. Formati: **Scalable Capital** (nota contrattuale, anche con il font a codifica incorporata) e **Trade Republic** (ordini e piani di accumulo); altri PDF danno dati parziali con avviso. Se l'ISIN non è ancora in Nextfolio il campo titolo è precompilato per crearlo. Controllo quantità × prezzo = controvalore. Il PDF è letto in memoria e **non viene salvato**. API `POST /transactions/parse-pdf`; dipendenza `pypdfium2`
- **Cambio del titolo** nella modifica e nella clonazione di una transazione: è proposto quello attuale, si può sceglierne un altro (la valuta del prezzo segue il nuovo titolo). `PUT /transactions/{id}` accetta `asset_id`
### Fixed
- `PUT /transactions/{id}` non verificava che il nuovo conto appartenesse all'utente: ora risponde 404 (anche per un titolo inesistente)
### Security
- `import/` (note di eseguito personali usate come esempio) escluso da git

---

## [1.20.2] — 2026-12-04
### Fixed
- **Impossibile cancellare una transazione** (errore 500, la transazione restava): la registrazione nel log di audit leggeva `tx.type.value`, ma il tipo arriva dal DB come stringa. Stesso difetto corretto nell'anteprima dell'import Ghostfolio. Aggiunto test di regressione sulla cancellazione via API

---

## [1.20.1] — 2026-12-02
### Changed
- **Grafico «Oggi» della Dashboard con ascisse 09:00–18:00** (era 06:00–20:00), tacche ogni ora. Anche la curva usa solo i punti in questa finestra; dopo le 18:00 l'ultimo punto (18:00) mostra il valore live

---

## [1.20.0] — 2026-12-02
### Added
- **Controllo automatico del prezzo all'inserimento di una transazione**: per acquisti e vendite il backend confronta il prezzo inserito con quello di mercato (prezzo live se la data è oggi, altrimenti la chiusura in `price_history` del giorno o dell'ultimo giorno di borsa entro 5 giorni). Se lo scostamento supera il **25%** mantiene il controvalore (quantità × prezzo), registra il prezzo di mercato, ricalcola la quantità e lo annota nelle note. Il form mostra un avviso con i valori inseriti e quelli registrati. Senza prezzo di riferimento la transazione resta invariata; dividendi, cedole, interessi e costi non sono controllati
- Prima un prezzo sbagliato produceva un guadagno o una perdita fittizi nella performance del giorno (es. 500 € di MSCI World registrati a 40,59 € invece di 130,52 € → circa +1.100 € in un giorno)
- Modulo `services/price_check.py` con test; `POST /transactions` restituisce `price_correction` quando il prezzo è stato corretto
### Changed
- Dopo il salvataggio di una transazione il form aggiorna anche Dashboard e Performance

---

## [1.19.2] — 2026-12-02
### Fixed
- **Grafico «Oggi» vuoto/sbagliato quando la cache prezzi era scaduta**: la cache durava 5 minuti ma il job gira ogni 15, quindi per 2/3 del tempo mancavano prezzo corrente e chiusura precedente (base 0, nessuna barra Yahoo). Ora la cache prezzi in orario di borsa dura 20 minuti e, se un titolo manca comunque, l'endpoint rilegge il prezzo live solo per quello

---

## [1.19.1] — 2026-12-02
### Removed
- Impostazione admin «Risoluzione del grafico Oggi» (introdotta in 1.18.0): con le barre lette alla richiesta non serve più. La risoluzione è fissa a 5 minuti; `GET/PATCH /admin/settings` tornano a gestire solo `allow_public_registration`. La chiave `intraday_interval_minutes` eventualmente presente in `app_settings` è ignorata

---

## [1.19.0] — 2026-12-02
### Changed
- **Grafico «Oggi» letto alla richiesta invece di campionato di continuo**: a ogni caricamento della Dashboard il backend legge da Yahoo le **barre a 5 minuti di oggi** dei titoli (in parallelo, cache Redis condivisa di ~4,5 min, ticker funzionante ricordato), le ancora al prezzo EUR corrente dell'app (Yahoo dà la forma della giornata, l'ultimo punto coincide col prezzo reale) e ricostruisce la curva. Dove Yahoo non ha dati intraday (es. BTP) si usano i campioni salvati e, in mancanza, il prezzo resta piatto. **Il job dei prezzi torna a ogni 15 minuti** (nessun campionamento a 5 minuti: meno chiamate a Yahoo/Borsa Italiana)
- **Finestra del grafico 06:00–20:00** (era 00:00–24:00)
- L'impostazione admin ora è la *risoluzione* del grafico (5/10/15/30 minuti, default 5): non cambia più la frequenza degli aggiornamenti prezzi
- Le crypto restano campionate dal job esistente ogni 5 minuti (solo Redis)

---

## [1.18.1] — 2026-12-02
### Changed
- **Grafico «Oggi» su tutta la giornata**: asse delle ascisse da 00:00 a 24:00 e campionamento 24 ore su 24 (crypto sempre; azioni/ETF dalle 9:00 alle 22:55 nei giorni feriali, quindi anche le borse USA; fuori orario il prezzo resta quello dell'ultima rilevazione). La curva parte dal primo campione del giorno e arriva all'ora corrente. Campioni in Redis con scadenza 36 h (chiave per giorno), sempre mai su PostgreSQL

---

## [1.18.0] — 2026-12-02
### Added
- **Intervallo di campionamento configurabile dall'admin** (Amministrazione → «Campionamento grafico Oggi»): 5, 10, 15 o 30 minuti, **default 5**. Regola sia la frequenza di aggiornamento dei prezzi azionari nelle ore di borsa sia i punti del grafico intraday «Oggi». Il beat gira ogni 5 minuti e il task (`gated`) parte solo ai multipli dell'intervallo; l'impostazione è nella tabella `app_settings` (`intraday_interval_minutes`) con copia in Redis
- `GET/PATCH /admin/settings` espongono `intraday_interval_minutes`; `GET /portfolio/intraday` restituisce `interval_minutes`
### Changed
- Cambiando l'intervallo durante la giornata i campioni già registrati non si perdono (la serie usa l'ultimo slot ≤ all'ultimo campione)

---

## [1.17.3] — 2026-12-02
### Changed
- Grafico della Dashboard: le percentuali sull'asse delle ordinate hanno ora due cifre decimali (es. `+1.25 %`) invece del solo intero

---

## [1.17.2] — 2026-12-02
### Fixed
- **Dashboard → posizioni, periodo «Max» (e periodi con acquisti/vendite)**: il P&L per titolo ora parte dalla **data di acquisto** e non dal primo prezzo disponibile. Per ogni titolo vale `valore finale − valore iniziale − acquisti + vendite + proventi` (cedole, dividendi, interessi inclusi), con % sul capitale impiegato; per un titolo comprato durante il periodo non si usano i prezzi precedenti all'acquisto. Prima «Max» mostrava solo la plusvalenza non realizzata (senza proventi né vendite parziali) e gli altri periodi applicavano il prezzo di inizio periodo alla quantità attuale anche ai titoli comprati dopo
- Modulo `services/portfolio/period_pnl.py` con test

---

## [1.17.1] — 2026-12-02
### Fixed
- **Grafici Settimana/Mese (e periodi brevi) poco leggibili**: la serie partiva dal primo giorno già chiuso (senza punto iniziale a 0 %) e non includeva la giornata corrente, quindi il mese in corso poteva avere un solo punto; l'asse X mostrava solo l'anno. Ora il grafico parte dal valore di apertura (0 %), aggiunge il giorno corrente con i prezzi live e mostra le date («2 dic») sull'asse; il P&L del periodo include anche il primo giorno

---

## [1.17.0] — 2026-12-02
### Added
- **Grafico intraday per «Oggi» nella Dashboard**: invece della retta ieri→adesso, la curva mostra il valore del portafoglio **ogni 15 minuti dalle 09:00 alle 17:30** (sessione di Borsa Italiana), con asse orario fisso e ultimo punto allineato ai prezzi live
- I campioni sono **solo in Redis** (`intraday:{data}:{asset_id}`, scadenza 20 h): nessuna riga in PostgreSQL né in `price_history`, il database non cresce. Nessun nuovo job: il campionamento avviene negli aggiornamenti prezzi già esistenti (azioni ogni 15 min, crypto ogni 5 min nello stesso slot)
- API `GET /portfolio/intraday`; modulo `services/market_data/intraday.py` con test (slot, forward-fill, base = chiusura precedente, scadenza Redis, nessuna scrittura su DB)
### Note
- La curva usa le quantità attuali e si compone dal momento in cui il worker è attivo; nei festivi o senza campioni resta la retta ieri→adesso

---

## [1.16.0] — 2026-11-20
### Added
- **Monitoraggio convenienza vendita delle obbligazioni**: interruttore nella scheda Cedole del dettaglio titolo; ogni giorno lavorativo alle 10:00 (task Celery `check_bond_monitors`) confronta, **al netto delle imposte** (12,5% titoli di Stato, 26% altre obbligazioni), *vendere ora* (prezzo + rateo) con *tenere a scadenza* (rimborso + cedole ancora da incassare) e invia **una email** quando vendere conviene; si riarma solo se il vantaggio sparisce e poi si ripresenta. Mostra vantaggio e **prezzo di pareggio**; si spegne da solo se la posizione si chiude o il titolo scade
- Migration `0029_bond_monitors`; API `GET/PUT /bonds/assets/{id}/monitor`, `GET /bonds/monitors`; azioni di audit `BOND_MONITOR_ON/OFF`
- Tool MCP di lettura `get-bond-monitors`
- Motore `services/bonds/monitor.py` (funzione pura) con test sull'esempio d'uso, prezzo di pareggio, imposte, rateo e macchina a stati dell'email

---

## [1.15.2] — 2026-11-20
### Fixed
- **Grafico vuoto nel dettaglio di un titolo comprato da poco** («Nessuno storico prezzi. Avvia un backfill dalla Dashboard»): il dettaglio mostrava lo storico solo dal giorno del primo acquisto, quindi un titolo comprato oggi aveva un solo punto anche con anni di prezzi già caricati. Ora lo storico parte dal primo acquisto o da un anno fa, se l'acquisto è più recente

---

## [1.15.1] — 2026-11-20
### Fixed
- **Storico prezzi assente per alcuni BTP/obbligazioni MOT**: Borsa Italiana censisce i grafici di alcuni titoli con un codice di mercato diverso da quello in cui sono negoziati (es. `IT0005619546` negoziato sul MOT ma con grafici su `XMIL`): con `MOTX` rispondeva 400 «InstrumentKey non valido» e il titolo restava senza prezzi né storico. Ora se il mercato previsto non restituisce dati si provano gli altri (MOTX, XMIL, ETLX), ricordando quello che funziona
- Il prezzo corrente ripiega sull'ultima chiusura dello storico anche quando il JWT del mercato previsto non è ottenibile

---

## [1.15.0] — 2026-11-20
### Added
- **Pianificazione fiscale** (scheda Fisco, `GET /planning/tax/overview`): stima imposte dell'anno, zainetto con scadenze, vendite suggerite per usare le minusvalenze in scadenza (ETF esclusi, titoli di Stato al 48,08%) o per compensare le plusvalenze dell'anno, con imposta risparmiata
- **Simulazione vendite multiple** (`POST /planning/tax/simulate-sales`): plus/minus al costo medio e imposte dell'anno prima/dopo, uso dello zainetto
- **Confronto titoli** (scheda Confronto, `POST /planning/compare`): 2–4 titoli anche non in portafoglio, serie ribasate, rendimenti, rischio, correlazione, sovrapposizione delle holding tra ETF
- **Backtest portafoglio modello** (`POST /planning/backtest`): pesi, capitale iniziale, versamenti mensili, ribilanciamento nessuno/annuale/a soglia, benchmark
- Tool MCP di lettura `compare-securities`, `simulate-sale-tax`
- `carryforward_pools()` nel motore fiscale: zainetto residuo dopo tutti gli eventi

---

## [1.14.0] — 2026-11-20
### Added
- **Versamento intelligente** (scheda Versamento): allocazione obiettivo per asset class con tolleranza e strumenti preferiti (migration `0028`, `GET/PUT /planning/targets`), barre di scostamento (`GET /planning/drift`) e avviso in dashboard, suggerimento "solo acquisti" per un importo o per la liquidità (`POST /planning/contribution`) con quote intere, ordine minimo e commissioni, apertura nel simulatore
- **Obiettivi** (scheda Obiettivi): proiezione Monte Carlo a 5.000 scenari (`POST /planning/projection`) con probabilità, percentili in euro di oggi e versamento necessario per l'80%; ipotesi per asset class modificabili; obiettivi salvati (`/planning/goals`)
- **FIRE** (`POST /planning/fire`): capitale necessario, anni stimati, probabilità che il capitale duri, prelievo sostenibile al 90%
- Tool MCP di lettura `suggest-contribution`, `project-goal`

### Changed
- Il calcolatore PAC è nella scheda Obiettivi (proiezione semplice); `/strumenti` reindirizza lì e la voce Strumenti esce dal menu
- Ribilanciamento di X-Ray raggruppato per asset class del sottostante (un ETF obbligazionario conta come obbligazioni)
- Ricerca: con un ISIN già presente in Nextfolio non si aggiungono altre quotazioni da Yahoo; cache di yfinance in `/tmp`

---

## [1.13.0] — 2026-11-19
### Added
- **Pagina Pianifica** (`/pianifica`, icona `Compass`; i18n IT/EN/FR/DE)
- **Ricerca titoli** (`GET /planning/search`): nome, ticker o ISIN con suggerimenti dopo 3 caratteri, da Nextfolio e da Yahoo Finance, filtro per tipo, navigazione da tastiera
- **Scheda titolo** (`GET /planning/security`): prezzo in EUR, grafico 3 anni, rendimento 1A e 3A/5A annuo, volatilità e max drawdown, asset class, valute, settori, paesi e principali titoli; aggiunta alla watchlist anche per titoli non ancora in Nextfolio (`POST /planning/security/import`)
- **Simulatore d'acquisto** (`POST /planning/simulate`): acquisti ipotetici con denaro nuovo o liquidità dei conti, prima/dopo di patrimonio, liquidità, asset class, valute, pesi e regole X-Ray
- **Scenari** (migration `0027`): salva, confronta fino a 4 (`/planning/scenarios/compare`), esegui come transazioni reali (`/execute`, tutto-o-niente, doppioni saltati, titoli Yahoo importati automaticamente)
- Tool MCP di lettura `search-securities`, `simulate-purchase`, `get-scenarios`
- Dati Yahoo per titoli esterni in cache Redis (`services/market_data/external.py`); prezzi in pence (`GBp`) gestiti

### Changed
- Snapshot del portafoglio spostato in `services/portfolio/snapshot.py` (condiviso da report AI e Pianifica); inserimento transazioni in blocco in `services/transaction.create_transactions_batch` (usato da MCP ed esecuzione scenari)
- La ricerca asset locale cerca anche nel ticker Yahoo e accetta un filtro per tipo

---

## [1.12.0] — 2026-11-19
### Added
- **Saldo di cassa per conto** (migration `0026`, tabella `account_balances`): storico per data, il più recente è quello corrente, un nuovo saldo nella stessa data sostituisce il precedente; date future rifiutate; conversione in EUR per conti in altra valuta
- Impostazioni → Conti: saldo corrente sotto ogni conto, "Aggiorna saldo" e storico con cancellazione
- API `GET/POST /accounts/{id}/balances`, `DELETE /accounts/{id}/balances/{balance_id}`; `GET /accounts` restituisce l'ultimo saldo
- Dashboard e riepilogo: `cash_eur` e `net_worth_eur` (investimenti + liquidità)
- Allocazione: liquidità in "Monetario", nella valuta del conto e nel peso del conto
- X-Ray: la riserva di liquidità conta il saldo di cassa
- Report e MCP: liquidità e patrimonio totale nel riepilogo, saldo e data nella tabella conti; tool `update-account-balance` (permesso di scrittura)

---

## [1.11.0] — 2026-11-19
### Added
- **Server MCP in scrittura**: permessi per token `can_write` e `can_delete` (migration `0025`), scelti alla creazione nella pagina AI e mostrati nella lista token
- Tool di scrittura: `create-asset` (idempotente per ISIN), `update-asset` (asset class, trattamento fiscale, quota titoli di Stato ETF, look-through), `create-transactions` (fino a 100, tutto-o-niente, doppioni saltati), `update-transaction`, `add-to-watchlist`, `update-watchlist-item`, `create-alert`, `update-alert`
- Tool di cancellazione (`destructiveHint`): `delete-transaction`, `remove-from-watchlist`, `delete-alert`
- Tool di lettura `search-assets` e `get-alerts`; colonna ID in `get-transactions` e `get-watchlist`
- Ogni scrittura MCP nel log di audit (`MCP_*`, `via: mcp`, id del token), con etichette nella pagina Amministrazione

### Fixed
- **Alert di prezzo**: `alert_type` letto dal DB come stringa faceva fallire lista e creazione degli alert (`.value` su `str`) e bloccava l'invio delle email
- La cache della performance ora si invalida dopo creazione, modifica, cancellazione e import CSV di transazioni (prima restava vecchia fino a 5 minuti)
- Test: login con JSON (i test autenticati di `test_api.py` venivano sempre saltati), `NullPool` nei test per evitare connessioni legate a event loop chiusi

---

## [1.10.0] — 2026-11-19
### Added
- **Pagina AI** (`/ai`, icona `Sparkles` in Sidebar; i18n IT/EN/FR/DE), ispirata alle funzioni AI/MCP di Ghostfolio
- **Prompt per chatbot**: `GET /api/v1/ai/prompt` genera un testo con riepilogo, posizioni, allocazione (tipo/valuta/conto/settore/area), performance TWRR, XIRR, metriche di rischio, X-Ray e dividendi in tabelle Markdown, più le istruzioni di analisi (modalità `analysis`) o solo i dati (modalità `portfolio`); filtri per conto e tipo asset; importi in EUR opzionali (default disattivati in Zen Mode); pulsante Copia
- **Server MCP in sola lettura** su `/api/mcp` (SDK `mcp` 2.x, Streamable HTTP stateless): tool `get-portfolio`, `get-allocation`, `get-accounts`, `get-transactions`, `get-performance`, `get-risk-metrics`, `get-xray`, `get-dividends`, `get-watchlist`, `get-tax-report`
- **Token di accesso MCP** per utente (`nfmcp_…`, salvati come SHA-256, mostrati una sola volta, revocabili, permesso opzionale "leggi importi"); `GET/POST/DELETE /api/v1/ai/mcp-tokens`; azioni audit `CREATE_MCP_TOKEN` / `REVOKE_MCP_TOKEN`
- Migration `0022_mcp_tokens`: tabella `mcp_access_tokens`
- Variabile `ENABLE_MCP` (default `true`)
- **Trattamento fiscale manuale delle obbligazioni**: campo `govt_bond_override` sugli asset (migration `0023`), selettore "Trattamento fiscale" nel modale *Modifica titolo*
- Simulatore vendita: parametro opzionale `account_id` per usare il costo medio di un conto specifico

### Fixed — performance e rischio
- **Metriche di rischio gonfiate dai flussi di cassa**: i rendimenti giornalieri ora sono neutralizzati dai flussi (acquisti a inizio giornata, vendite e proventi a fine giornata), anche per flussi in giorni senza prezzi (prima un acquisto nel weekend diventava un "rendimento" il giorno dopo); volatilità, Sharpe, Sortino, miglior/peggior giorno ricalcolati su questi rendimenti
- **Giorni di borsa**: un giorno conta solo se almeno metà del valore ha un prezzo nuovo (niente weekend/festivi piatti da una crypto o da una borsa aperta)
- **Max drawdown** sull'indice TWRR invece che sul valore (una vendita non è un drawdown); basi minime (< 1% del valore massimo o 50 €) escluse dalle metriche
- **Risk-free configurabile** (`RISK_FREE_RATE_PCT`), convertito in giornaliero composto; Sortino con target = risk-free; TWRR annualizzato e Calmar solo con almeno un anno di dati
- **Avvisi "dati sospetti"** (`warnings`) se |rendimento giornaliero| > 20%, volatilità > 60%, Sharpe > 3 o miglior/peggior giorno > 15%
- **TWRR con proventi inclusi** (cedole, dividendi, interessi; costi FEE sottratti): prima i proventi erano esclusi
- **P&L per periodo**: `GET /portfolio/performance` restituisce valore iniziale, flussi netti, proventi, P&L = fine − inizio − flussi + proventi e Investito = inizio + flussi; `history_truncated` se lo storico è più corto del periodo (3Y = n/d nel report)
- **Doppia conversione valutaria** nello storico: i prezzi di `price_history` sono già in EUR e non vengono più moltiplicati per il cambio delle transazioni
- **P&L totale** (dashboard, sommario, report) include i proventi incassati e il realizzato delle posizioni chiuse; nuovo campo `income_eur`

### Fixed — classificazione e X-Ray
- **Asset class per sottostante** (`by_asset_class`): ETF obbligazionari e monetari riconosciuti dal nome/look-through, ETF bilanciati ripartiti; override manuale `asset_class_override` (migration `0024`, campo nel modale *Modifica titolo*)
- **Concentrazione singolo titolo** solo su azioni e obbligazioni singole: ETF e fondi esclusi
- **Riserva di liquidità**: solo monetario e obbligazioni con vita residua ≤ 12 mesi (scadenza da `bond_details` o dal nome, es. "Dc30"); un BTP 2030 non è più liquidità
- **Settori**: ETF obbligazionari in "Bonds" invece di "Non classificato"
- **Geografia** separata per azionario e obbligazionario (`by_continent_equity`, `by_continent_bond`); home bias sull'azionario; nuova regola **Esposizione Italia** (BTP inclusi, `italy_exposure_pct`)
- **Esposizione valutaria look-through** (`by_currency_exposure`, ETF hedged = EUR) usata dalla regola "Copertura EUR"

### Fixed — report e fiscalità
- Report: ticker al posto dell'ISIN nel campo simbolo, broker dedotto da nome/URL del conto se vuoto, imposta patrimoniale stimata per conto (IVAFE 0,2% sui conti esteri, bollo 0,2% sugli intermediari italiani)
- Report: nuova sezione Fiscalità con plusvalenze per tipo di reddito (redditi diversi vs redditi di capitale) e scadenziario a 4 anni delle minusvalenze
- **ETF con quota di titoli di Stato** (`govt_bond_share`, migration `0024`): plus/minus del fondo con base ridotta (quota al 48,08%)

### Fixed — motore fiscale
- **Titoli di Stato riconosciuti dal nome/emittente** (BTP/BOT/CCT/CTZ, Bund, OAT, Treasury, BEI, BIRS…) invece che dall'ISIN `IT`: le obbligazioni societarie italiane tornano al 26%, i titoli di Stato white list e sovranazionali passano al 12,5%
- **Zainetto unico al 48,08%**: plus/minus su titoli di Stato entrano nello stesso zainetto dei redditi diversi ponderate a 12,5/26, invece di due zainetti separati non compensabili
- **ETF/OICR**: le plusvalenze sono redditi di capitale (26% pieno, non compensabili con lo zainetto); le minusvalenze alimentano lo zainetto
- **Costo medio ponderato anche in regime dichiarativo** (art. 68 c.6 TUIR) al posto del FIFO; il simulatore vendita usa lo stesso costo (prima usava sempre FIFO, anche per i conti amministrati)
- **Cripto-attività al 33% dal 2026** (L. 207/2024), con zainetto separato
- PDF fiscale e "Cosa dichiarare": rimossi i numeri di rigo RT non verificati, aggiunte le voci cripto e ETF (quadro RM)
- `test_tax.py`: fixture allineate al modello (campo `isin`, conto con regime fiscale); nuovi test su PMC, titoli di Stato, zainetto, ETF, cripto e simulatore

### Changed (API)
- `GET /tax/report`: rimossi i campi dello zainetto separato dei titoli di Stato (`carryforward_applied_govt`, `net_taxable_govt`, `tax_govt`, `new_carryforward_govt`, `prior_carryforward_govt`, `*_tax_govt`); aggiunti `govt_weight`, `taxable_*`, `*_funds`, `*_crypto`, `crypto_rate`; `tax_bracket` degli eventi può valere anche `fund` e `crypto`

---

## [1.9.2] — 2026-08-21
### Fixed
- **Prezzi in valuta non-EUR trattati come EUR**: Yahoo Finance quota alcuni ETF (iShares Core MSCI World, Xtrackers EM) in USD ma non veniva mai calcolato un `exchange_rate` — il prezzo USD finiva usato as-is come EUR, gonfiando valore posizioni/conti del 15-18%. Aggiunta conversione FX (cache Redis) su prezzi live e storico `price_history`, via Frankfurter API (nel frattempo migrata da `.app` a `.dev`, redirect ora seguito)
- **Performance Max ignorava posizioni chiuse e asset senza storico**: `calculate_positions()` esclude di default le posizioni a quantità zero — nel loop giorno-per-giorno questo faceva sparire, il giorno stesso di una vendita totale, sia il valore che il cash flow della posizione, generando una perdita fittizia e falsando il TWRR da quel giorno in poi. Aggiunto anche un fallback al costo di carico per asset privi di storico prezzi (es. ISIN scarsamente scambiati), prima esclusi silenziosamente
- **Close NaN sulla barra odierna non chiusa propagava NaN in Performance Max**: `get_price_history` applicava il guard anti-NaN a open/high/low/volume ma non a `close` — il NaN restituito da Yahoo per la candela del giorno corrente finiva salvato in `price_history` e si propagava in tutto `get_portfolio_performance` (value/pnl/twrr = NaN). Guard aggiunto alla fonte, più filtro difensivo nei consumer
- **Importi monetari mostrati con 3 decimali invece di 2**: `toLocaleString` con solo `minimumFractionDigits` (senza `maximumFractionDigits`) usa un massimo di 3 decimali per default, mostrando cifre spurie sui totali calcolati lato client (es. "Variazione oggi": -27,038 invece di -27,04)
- **Card "investito" per conto ignorava le vendite**: sommava solo il costo degli acquisti (BUY), senza sottrarre le vendite — una posizione venduta per intero restava comunque conteggiata nel capitale investito

---

## [1.8.0] — 2026-06-02
### Added
- **Watchlist**: pagina `/watchlist` per monitorare asset senza possederli — prezzi live, variazione giornaliera, prezzo target con indicatore di distanza, note personali; icona `Eye` in Sidebar; i18n IT/EN/FR/DE
- **Ribilanciamento portafoglio**: sezione collapsible in pagina X-Ray — slider per target % per asset class (Azioni, Obbligazioni, Crypto, Altro), campo liquidità disponibile, lista trade suggeriti (buy/sell) con importo EUR e variazione allocazione; endpoint `POST /api/v1/portfolio/rebalance`
- Migration `0017_watchlist`: tabella `watchlist(user_id, asset_id, note, target_price, added_at)` con unique constraint per user+asset
- CRUD completo: `GET/POST/PATCH/DELETE /api/v1/watchlist`

### Fixed
- **X-Ray label mismatch**: le regole `asset_class_fixed_income` (cercava `"BOND"` invece di `"Obbligazioni"`) e `asset_class_equity` (cercava `"STOCK"` invece di `"Azioni"`) non mostravano dati; `_TYPE_LABELS` ora esportato come costante pubblica e usato per il lookup corretto
- **X-Ray home bias**: cercava il continente `"Europe"` invece di `"Europa"` in `by_continent`
- **Period P&L null per periodo "max"**: aggiunto fallback a `unrealized_pnl_eur` quando non esiste un prezzo a inizio periodo (copertura anche per asset comprati durante il periodo)

---

## [1.7.0] — 2026-06-02
### Added
- **X-Ray — diagnostica portafoglio**: pagina `/xray` con 10 regole in 4 categorie ispirata a Ghostfolio X-Ray
  - *Concentrazione*: singolo titolo (max 20%), singolo conto/broker (max 80%), esposizione crypto (max 10%)
  - *Asset Class*: azioni+ETF (target 50–80%), obbligazioni inclusi BTP (target 5–30%), copertura EUR (min 30%)
  - *Fee*: rapporto commissioni / capitale negoziato (max 1.5%)
  - *Diversificazione geografica*: concentrazione per continente (max 70%), home bias Europa (max 50%)
  - *Liquidità*: riserva di emergenza (min 2%)
- Score globale 0–100% con barra di progresso colorata (verde/ambra/rosso)
- Ogni regola mostra: icona status, valore attuale, soglia, barra visiva proporzionale
- Link "X-Ray" in Sidebar con icona `ScanSearch`
- Endpoint `GET /api/v1/portfolio/xray` con motore regole in `services/portfolio/xray.py`

### Fixed
- `__APP_VERSION__` mostrava 0.0.0 in produzione: frontend ora legge da `package.json` (dentro il build context Docker); backend legge env var `APP_VERSION` passata da `docker-compose.yml`
- `release.sh` aggiorna automaticamente `APP_VERSION` nel file `.env` ad ogni bump

---

## [1.6.0] — 2026-06-02
### Added
- **Kebab menu transazioni**: icona 3 puntini verticali sostituisce matita + cestino; dropdown con Modifica, Clona ed Elimina
- **Clona transazione**: copia tipo, conto, cambio, commissioni e note — svuota quantità, prezzo e data per reinserimento rapido
- **Swipe navigation mobile**: scorrimento orizzontale tra le 5 tab del BottomNav (`useSwipeNavigation` hook, soglia 60 px)
- **Long-press su righe desktop**: `useLongPress` hook + `DesktopHoldingRow` — apre HoldingDetailModal con singolo click/long-press (sostituisce il doppio-click)
- **Flower dashboard**: container Celery monitoring su `localhost:5555` in `docker-compose.dev.yml`
- **Script `scripts/release.sh`**: automatizza bump VERSION, package.json e intestazione CHANGELOG
- **Script `scripts/backup-offsite.sh`**: sincronizzazione backup PostgreSQL verso Backblaze B2 via rclone

### Fixed
- **BottomNav landscape**: etichette nascoste e padding ridotto in orientamento orizzontale per guadagnare spazio verticale
- **Layout 375px (iPhone SE)**: greeting row usa `flex-wrap + min-w-0 + truncate`; aggiunto breakpoint `xs: 375px` in Tailwind
- **Immagini ottimizzate**: `loading="lazy" decoding="async"` su favicon account e logo About; `fetchPriority="high"` sul logo Sidebar (LCP)

### Changed
- **Vite code splitting**: `manualChunks` con 8 chunk vendor separati (react, charts, maps, i18n, forms, sentry, dates, query); avviso chunk > 500 KB
- **Migration 0016**: 4 indici B-tree su `transactions(asset_id)`, `transactions(account_id, asset_id)`, `price_alerts(is_active, asset_id)`, `price_history(asset_id, date DESC)`
- Aggiunto breakpoint `landscape` e `xs` in `tailwind.config.js`

---

## [1.5.2] — 2026-06-02
### Fixed
- Mutex per il refresh token in `api.ts`: eliminato logout inatteso a ~24h con "Ricordami" attivo (race condition su refresh paralleli)
- Refresh proattivo in `PrivateRoute`: l'access token viene rinnovato silenziosamente al reload se scade entro 60 secondi

## [1.5.1] — 2026-05-30
### Added
- URL privacy: il browser mostra sempre e solo `nextfolio.myhomecloud.it` durante tutta la navigazione (MemoryRouter → BrowserRouter con nginx `try_files`)

### Fixed
- Sessione persistente "Ricordami": il flag `rem` viene ora propagato correttamente nel refresh token e riletto a ogni rinnovo; sessione attiva fino a 30 giorni
- Percentuale variazione giornaliera visibile nella KPI card "Variazione oggi" in Dashboard

## [1.5.0] — 2026-05-28
### Added
- Registrazione pubblica con verifica OTP email: il superadmin può abilitare la registrazione autonoma degli utenti
- Pagina `/register` con form a 2 step (dati → codice OTP 6 cifre, valido 15 min)
- Toggle "Registrazione pubblica" nel pannello Admin
- Link "Non hai un account?" in pagina Login (visibile solo se registrazione abilitata)
- Task Celery `cleanup_unverified_users`: pulizia automatica giornaliera alle 03:00
- i18n: chiavi registrazione/OTP aggiunte in IT / EN / FR / DE

### Fixed
- Migration 0015: tabella `app_settings` + colonne `email_verified` su `users`

## [1.4.0] — 2026-05-27
### Added
- Internazionalizzazione completa (i18n): IT · EN · FR · DE selezionabile dalle impostazioni utente
- Selettore lingua in Impostazioni → Preferenze (pill-button istantaneo senza reload)
- Formato date e numeri adattato alla lingua selezionata (`date-fns/locale`, `toLocaleString`)

## [1.3.0] — 2026-05-20
### Added
- UX/UI Polish: TopBar consistente su tutte le pagine, paginazione Transazioni, stacked allocation bar, mini progress bar legenda
- Zen Mode: toggle privacy che maschera i valori monetari in tutta l'app (full-stack)
- Login page redesign: split layout dark/light, grafico area SVG decorativo, ticker strip
- Tema dark / light / sistema (class-based Tailwind, anti-FOUC, cambio istantaneo)

## [1.2.0] — 2026-05-15
### Added
- Messa in produzione: `nextfolio.myhomecloud.it` via Cloudflare Tunnel
- Sentry error tracking: backend FastAPI + Celery + frontend React
- UptimeRobot monitoring su `/health`
- Backup automatico PostgreSQL ogni notte alle 02:00 (rotazione 30 giorni)
- PWA icon aggiornata con cache-busting

## [1.1.0] — 2026-04-01
### Added
- Pagina Allocazioni: donut chart per piattaforma, valuta, asset class, settore, continente, holdings ETF
- Asset enrichment via Yahoo Finance: settori, paesi, holdings ETF; override manuale
- Performance backend: `asyncio.gather`, MGET bulk Redis, cache `/performance`, endpoint aggregato `/portfolio/dashboard`
- Sistema SMTP: reset password self-service, email di benvenuto, test configurazione
- Pannello Admin: gestione utenti, audit log, invio email manuali

## [1.0.0] — 2026-01-15
### Added
- Setup iniziale: React + FastAPI + PostgreSQL + Redis + Celery
- Autenticazione JWT con refresh token, TOTP 2FA opzionale, ruoli SUPERADMIN/USER
- Gestione asset e transazioni (BUY/SELL/DIVIDEND/COUPON/FEE/INTEREST) con multi-valuta e tassi BCE
- Market data: Yahoo Finance, CoinGecko, Borsa Italiana API; WebSocket prezzi live
- Portfolio engine: P&L FIFO, TWRR, IRR/XIRR, benchmark, correlazione, rischio
- Tax engine italiano: aliquote 26%/12.5%, zainetto fiscale multi-anno, simulatore vendita
- Alert prezzi con Celery Beat; import CSV (Fineco, Directa, Degiro, IBKR); export Excel/Ghostfolio
- PWA: manifest, icone, offline fallback, install prompt
- Docker Compose production-ready
