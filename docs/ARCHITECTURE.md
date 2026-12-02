# Architecture

## System Overview

Nextfolio is a self-hosted, multi-service application composed of six Docker containers that communicate over isolated Docker networks.

```
                        ┌─────────────────────────────────┐
                        │           Client Browser         │
                        └────────────┬──────┬─────────────┘
                                     │      │ WebSocket
                          HTTP/HTTPS │      │ /ws/prices
                                     ▼      ▼
                        ┌─────────────────────────────────┐
                        │    Frontend (React + Nginx)      │
                        │         :80 / :443               │
                        └──────────────┬──────────────────┘
                                       │ REST API proxy
                                       ▼
                        ┌─────────────────────────────────┐
                        │      Backend (FastAPI)           │
                        │            :8000                 │
                        └──┬───────────────────┬──────────┘
                           │                   │
              ┌────────────▼──┐         ┌──────▼───────────┐
              │  PostgreSQL   │         │      Redis         │
              │     :5432     │         │      :6379         │
              └───────────────┘         └──────┬────────────┘
                                               │ broker / cache
                                    ┌──────────┴──────────┐
                                    │                     │
                           ┌────────▼──────┐   ┌──────────▼──────┐
                           │  Celery Worker │   │  Celery Beat    │
                           │  (task exec)  │   │  (scheduler)    │
                           └───────────────┘   └─────────────────┘
```

---

## Services

### Frontend — React + Vite + TypeScript

- Served by **Nginx** in production; Vite dev server in development
- Communicates with the backend exclusively via REST API and WebSocket
- State management: **Zustand**
- Server state & caching: **TanStack Query**
- Routing: **React Router v6** (BrowserRouter)
- Charts: **Recharts**
- Forms: **React Hook Form** + **Zod**
- Internationalisation: **i18next** (Italian, English, French, German)
- UI library: **Tailwind CSS** with custom `brand` palette

**Key pages:**

| Page | Route | Description |
|---|---|---|
| Dashboard | `/` | Portfolio summary, allocation, P&L chart, ticker |
| Performance | `/performance` | Time-series P&L, IRR, benchmark, risk metrics |
| Transazioni | `/transazioni` | Full transaction history with pagination |
| Allocazioni | `/allocazioni` | Asset-class, geography, sector donut charts |
| Dividendi | `/dividendi` | Dividend income calendar and history |
| Fiscale | `/fiscale` | Italian tax report (RT, RW, RL, IVAFE, PDF export) |
| X-Ray | `/xray` | Portfolio diagnostic with 10 rules + rebalancing |
| Watchlist | `/watchlist` | Monitored assets |
| Alert | `/alert` | Price threshold alerts |
| Strumenti | `/strumenti` | PAC calculator, correlation, import/export |
| Impostazioni | `/impostazioni` | Accounts, preferences, 2FA |
| Admin | `/admin` | User management (Superadmin only) |

### Backend — FastAPI + Python

Async API server built with FastAPI, using SQLAlchemy async ORM over asyncpg.

```
backend/app/
├── api/
│   ├── v1/endpoints/
│   │   ├── auth.py          # JWT auth, 2FA, password reset
│   │   ├── portfolio.py     # positions, performance, allocation, X-Ray, rebalancing
│   │   ├── transactions.py  # CRUD transactions
│   │   ├── assets.py        # asset search, price lookup, backfill
│   │   ├── accounts.py      # CRUD accounts (fiscal regime flags)
│   │   ├── tax.py           # tax report, IVAFE, fiscal PDF export
│   │   ├── dividends.py     # dividend income aggregation
│   │   ├── watchlist.py     # watchlist CRUD
│   │   ├── alerts.py        # price alert CRUD
│   │   ├── export.py        # Excel, PDF portfolio, Ghostfolio export
│   │   ├── import_.py       # CSV import (Fineco, Degiro, Directa, IBKR)
│   │   ├── fx.py            # ECB FX rates
│   │   ├── admin.py         # user management (Superadmin)
│   │   └── settings.py      # user preferences
│   └── ws.py                # WebSocket price broadcaster
├── core/
│   ├── config.py            # Pydantic settings (reads env vars)
│   ├── database.py          # Async engine + session factory
│   ├── deps.py              # FastAPI dependency injection
│   └── security.py          # JWT, bcrypt, TOTP
├── models/                  # SQLAlchemy ORM models
├── schemas/                 # Pydantic request/response schemas
├── services/
│   ├── market_data/
│   │   ├── yahoo.py         # Yahoo Finance price fetcher
│   │   ├── coingecko.py     # CoinGecko crypto prices
│   │   ├── borsa_italiana.py # Borsa Italiana (BTP, MOT)
│   │   └── updater.py       # Redis cache management
│   ├── portfolio/
│   │   ├── positions.py     # FIFO P&L engine (PositionCalc, Lot)
│   │   ├── performance.py   # Flow-neutral TWRR, trading-day series, per-period stats
│   │   ├── risk.py          # Risk metrics + plausibility warnings
│   │   ├── classification.py # Asset class by underlying, look-through currency, bond maturity, ticker
│   │   ├── allocation.py    # Allocation + ETF look-through (asset class, currency, geography by class)
│   │   ├── xray.py          # Portfolio health rules (11 rules, 5 categories)
│   │   └── rebalancing.py   # Trade suggestions for target allocation
│   └── tax/
│       ├── calculator.py    # Italian tax engine:
│       │                    #   - PMC/WAC in both regimes (pool per account+asset if administered,
│       │                    #     per asset across declaratory accounts)
│       │                    #   - categories: standard / government_bond (48.08%) / fund / crypto
│       │                    #   - TaxEvent: gain/loss + is_sostituto_imposta + calculation_method
│       │                    #   - AnnualTaxReport: carryforward pools + regime breakdown
│       └── ivafe.py         # IVAFE calculator:
│                            #   - 0.2% on Dec-31 market value of foreign accounts
│                            #   - Queries price_history for year-end price
├── services/bonds/monitor.py # Sell-now vs hold-to-maturity (net of tax), break-even, email state machine
├── tasks/bond_monitor.py    # Daily (10:00, Mon–Fri) check of bond monitors → one email when selling pays more
├── services/cash.py         # Account cash balances (history by date, latest = current, EUR conversion)
├── services/planning/       # Plan page: simulate.py (what-if purchases), metrics.py (price metrics),
│                            #   contribution.py (buy-only contribution, drift), projection.py (Monte Carlo, FIRE),
│                            #   tax_planning.py (expiring losses, harvesting, sale simulation), compare.py (compare, overlap, backtest)
├── services/market_data/external.py  # Yahoo search/quote/history/profile for securities not in the DB (Redis cache)
├── services/portfolio/snapshot.py    # Shared portfolio snapshot (positions, prices, cash, allocation)
├── services/ai/context.py   # Portfolio context as Markdown (chatbot prompt + MCP tools)
├── mcp/                     # MCP server (Streamable HTTP on /api/mcp, bearer tokens)
│   ├── server.py            #   auth middleware, read tools, permission checks (read / write / delete)
│   ├── write_tools.py       #   write and delete tools (transactions, assets, watchlist, alerts)
│   └── tokens.py            #   token generation (SHA-256 at rest) and resolution
└── tasks/
    ├── celery_app.py        # Celery instance configuration
    ├── prices.py            # Scheduled price fetch tasks (EOD + intraday)
    └── alerts.py            # Price alert check task (every 5 min)
```

**Security hardening:**
- Rate limiting via **slowapi**
- Trusted host middleware (blocks Host header injection)
- `no-new-privileges` Docker security option on all containers
- Passwords hashed with **bcrypt**
- JWT signed with HS256; access tokens short-lived (30 min)
- Refresh tokens stored as bcrypt hashes in the database (raw token never persisted)
- Optional Sentry integration for error tracking

### PostgreSQL 15

Primary data store. Schema managed via **Alembic** migrations (currently at revision `0019`).

**Core tables:**

| Table | Description |
|---|---|
| `users` | Accounts, roles (`SUPERADMIN`/`USER`), TOTP secrets, email verification |
| `user_settings` | Per-user preferences: theme, display_currency, zen_mode, language |
| `accounts` | Named investment accounts; fields: `is_sostituto_imposta`, `is_foreign`, `url` |
| `assets` | Asset registry: ISIN, ticker, type, currency, sector, country enrichment |
| `transactions` | All BUY/SELL/DIVIDEND/COUPON/INTEREST/FEE records |
| `price_history` | OHLCV daily prices per asset |
| `prices` | Latest price cache (also backed by Redis) |
| `watchlist` | User-monitored assets with optional note and target_price |
| `price_alerts` | Price/change-% threshold alerts with cooldown |
| `audit_logs` | Admin action trail |
| `app_settings` | Global app config (public registration toggle, etc.) |

### Redis 7

Dual role:
1. **Price cache** — TTL-based cache for market prices (avoids hammering external APIs)
2. **Celery broker + result backend** — Task queue for async price fetching and alert checking

Cache keys:
- `price:{asset_id}` → `{ price, currency, exchange_rate, change_pct, updated_at }` (TTL: 5 min equities, 1 min crypto)
- `settings:intraday_interval` → copy of the admin setting `intraday_interval_minutes` (DB `app_settings` is the source of truth)
- `intraday:{YYYY-MM-DD}:{asset_id}` → hash `slot HH:MM → price EUR`, fallback/crypto samples per configured interval (06:00–20:00 Europe/Rome, TTL 36 h); plus `intraday:bars:{day}:{asset_id}:{interval}` (Yahoo 5-min bars read on request, TTL ~4.5 min), `intraday:ticker:{asset_id}` / `intraday:noticker:{asset_id}` (resolved Yahoo ticker / no-intraday marker). Never persisted to PostgreSQL
- `portfolio_performance:{user_id}` → cached performance response (TTL: 10 min)
- `xray:{user_id}` → cached X-Ray response (TTL: 10 min)

### Celery Worker + Beat

- **Worker** executes price-fetch tasks asynchronously
- **Beat** scheduler triggers:
  - Every 15 min (Mon–Fri 09:00–17:30 Rome time): equities, ETFs, BTP
  - Every 5 min: crypto
  - Every 5 min: price alert check
  - Daily at 03:00: unverified user cleanup

After each price fetch, updated prices are broadcast to all connected WebSocket clients via the FastAPI WebSocket broadcaster.

---

## Data Flow — Price Update

```
Celery Beat (cron)
      │
      ▼
Celery Worker
      │  fetch prices from Yahoo / CoinGecko / Borsa Italiana
      │
      ▼
Redis (price cache, TTL)  ──────►  PostgreSQL (price_history, prices)
      │
      ▼
FastAPI WebSocket broadcaster
      │  publishes { asset_id, price, change_pct, exchange_rate }
      ▼
All connected browser clients (real-time update)
```

---

## Data Flow — P&L Calculation

P&L is computed on the fly from the raw transaction ledger — no pre-aggregated state is stored.

```
GET /portfolio/positions
      │
      ▼
Load all transactions for user (ordered by date + id, with account + asset selectinload)
      │
      ▼
FIFO engine (services/portfolio/positions.py)
  ├── BUY  → append Lot(quantity, cost_per_unit_eur)
  └── SELL → consume oldest lots, accumulate realized_pnl_eur
      │
      ▼
Enrich with current prices from Redis (MGET bulk)
      │
      ▼
Return PositionOut[] (quantity, PMC, invested_eur, unrealized_pnl, ...)
```

---

## Data Flow — Performance & Risk

```
GET /portfolio/performance?period=1y   (cached in Redis: perf:v2:{user}:{period}:{account})
      │
      ▼
Load price_history (already in EUR) from period start − 30 days
      │
      ▼
compute_performance()  (pure function, services/portfolio/performance.py)
  ├── Opening value: positions held the day before the period, last close
  ├── Valuation dates: days where ≥ 50% of the value has a fresh close
  ├── Flows since the previous valuation date (also on days without prices):
  │     r_t = (V_t + Sells_t + Income_t) / (V_{t-1} + Buys_t) − 1
  ├── TWRR = Π(1 + r_t)  (income included, identical with or without deposits)
  └── Period stats: start/end value, net flows, income, P&L, invested
      │
      ▼
compute_risk_metrics()  (services/portfolio/risk.py)
  ├── Uses only reliable returns (base ≥ 1% of peak and ≥ €50)
  ├── Volatility × √252, Sharpe/Sortino with compounded daily risk-free
  ├── Max drawdown on the TWRR index
  └── warnings[] for implausible values
```

---

## Data Flow — Tax Engine

```
GET /tax/report?year=2024
      │
      ▼
Load all transactions (with account selectinload for is_sostituto_imposta, is_foreign)
      │
      ▼
compute_tax_events(transactions)  →  list[TaxEvent]
  ├── For each BUY/SELL:
  │     is_sostituto_imposta=True  → PMC pool ("A", account_id, asset_id)
  │     is_sostituto_imposta=False → PMC pool ("D", asset_id)
  ├── For each DIVIDEND/COUPON/INTEREST:
  │     tag with is_sostituto_imposta; no lot tracking needed
  └── Each TaxEvent carries: category, calculation_method ("PMC"), is_sostituto_imposta
      │
      ▼
build_annual_reports(events)  →  list[AnnualTaxReport]
  ├── Per-year: gains/losses per category; government bonds weighted at 48.08%
  ├── ETF/fund gains: capital income, taxed apart (no compensation)
  ├── Carryforward pools: pool_standard (redditi diversi), pool_crypto  (4-year window)
  ├── Income: dividends_eur, coupons_govt_eur, coupons_standard_eur, interests_eur
  ├── income_tax_eur: estimated withholding per income type
  └── Regime breakdown: administered_* and declaratory_* fields (no separate carryforward)
      │
      ▼
compute_ivafe(db, transactions, year)  →  IVAFEReport
  ├── Filter transactions on is_foreign=True accounts, date ≤ Dec 31
  ├── Compute net quantity per asset
  ├── Query price_history for last close ≤ Dec 31
  └── IVAFE = qty × price_eur × 0.002
      │
      ▼
AnnualTaxReportOut (JSON or PDF)
```

---

## Authentication Flow

```
POST /auth/login
  └── verify email + bcrypt password
  └── if 2FA enabled → issue short-lived 2FA session token
        └── POST /auth/verify-2fa → issue access + refresh tokens
  └── if 2FA disabled → issue access + refresh tokens directly

POST /auth/refresh
  └── validate refresh token hash in DB
  └── issue new access token (sliding window)
  └── if remember_me flag on token: 30-day TTL; otherwise 7-day TTL
```

Access tokens are Bearer tokens in the `Authorization` header. Refresh tokens are stored as **bcrypt hashes** — the raw token is never persisted.

---

## Docker Networks

| Network | Members | Purpose |
|---|---|---|
| `data` | postgres, redis, backend, celery, celery-beat | Internal data plane — not exposed |
| `backend` | frontend, backend | Frontend ↔ backend communication |

In production, only the frontend container exposes ports (80/443). The backend is reachable only through the frontend's Nginx reverse proxy.

---

## Alembic Migrations

Migrations are in `backend/alembic/versions/`. Apply with:

```bash
docker exec nextfolio_backend alembic upgrade head
```

| Revision | Description |
|---|---|
| 0001 | Initial users table |
| 0002 | Assets and transactions |
| 0003 | Prices and accounts |
| 0004 | User settings, audit logs |
| 0005 | Price alerts |
| 0006–0015 | Enrichment, 2FA, app_settings, email verification, indexes |
| 0016 | Performance indexes |
| 0017 | Watchlist table |
| 0018 | `is_sostituto_imposta` on accounts |
| 0019 | `is_foreign` on accounts (IVAFE) |
