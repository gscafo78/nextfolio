import { useEffect, useRef, useState } from "react";
import { usePeriod } from "@/context/PeriodContext";
import { useMutation, useQueries, useQuery, useQueryClient } from "@tanstack/react-query";
import { DriftNotice } from "@/components/planning/DriftNotice";
import { usePullToRefresh } from "@/hooks/usePullToRefresh";
import { useLongPress } from "@/hooks/useLongPress";
import { ArrowRight, RefreshCw, ChevronDown, ChevronUp } from "lucide-react";
import { useNavigate } from "react-router-dom";
import { TopBar } from "@/components/layout/TopBar";
import { PortfolioChart } from "@/components/portfolio/PortfolioChart";
import { useLivePrices } from "@/hooks/useLivePrices";
import { useAuth } from "@/hooks/useAuth";
import { useZenMode } from "@/context/ThemeContext";
import { useTranslation } from "react-i18next";
import { getIntlLocale } from "@/utils/format";
import { api } from "@/services/api";
import { accountService, transactionService } from "@/services/transactions";
import { portfolioService, type PositionOut } from "@/services/portfolio";
import { HoldingDetailModal } from "@/components/portfolio/HoldingDetailModal";
import { AccountFavicon } from "@/components/AccountFavicon";
import { AssetBadge, TYPE_LABELS } from "@/components/transactions/AssetBadge";
import type { AssetType } from "@/services/transactions";

type SortField = "type" | "name" | "first" | "qty" | "value" | "allocation" | "change" | "performance";
type ClosedSortField = "type" | "name" | "first" | "last" | "invested" | "income" | "pnl" | "performance";
type SortDir   = "asc" | "desc";
// Campi testuali/data: primo clic crescente; numerici: primo clic decrescente
const TEXT_FIELDS = new Set(["type", "name", "first", "last"]);
const SORT_KEY = "dashboard_holdings_sort";
const SORT_LABELS: Record<SortField, string> = {
  type: "common.type", name: "common.name", first: "dashboard.firstActivity", qty: "dashboard.qty",
  value: "dashboard.value", allocation: "dashboard.allocation", change: "dashboard.change", performance: "dashboard.performance",
};

function loadSort<F extends string>(key: string, fallback: { f: F; d: SortDir }): { f: F; d: SortDir } {
  try { return { ...fallback, ...JSON.parse(localStorage.getItem(key) ?? "{}") }; } catch { return fallback; }
}

/** Confronto con valori mancanti sempre in fondo; a parità, nome alfabetico. */
function cmp(va: string | number | null | undefined, vb: string | number | null | undefined, dir: SortDir): number {
  const na = va == null || va === "", nb = vb == null || vb === "";
  if (na || nb) return na === nb ? 0 : na ? 1 : -1;
  const r = typeof va === "number" && typeof vb === "number" ? va - vb : String(va).localeCompare(String(vb), undefined, { sensitivity: "base" });
  return dir === "asc" ? r : -r;
}
type Period    = string;
type PositionWithPeriod = PositionOut & { periodPnlEur: number | null; periodPnlPct: number | null };

interface PeriodOption { label: string; value: Period }

function buildPeriodOptions(firstYear: number | null, t: (k: string) => string): PeriodOption[] {
  const currentYear = new Date().getFullYear();
  const base: PeriodOption[] = [
    { label: t("dashboard.periods.1D"),  value: "today" },
    { label: t("dashboard.periods.WTD"), value: "wtd"   },
    { label: t("dashboard.periods.MTD"), value: "mtd"   },
    { label: t("dashboard.periods.YTD"), value: "ytd"   },
    { label: t("dashboard.periods.1Y"),  value: "1y"    },
    { label: t("dashboard.periods.MAX"), value: "max"   },
  ];
  if (firstYear) {
    for (let y = currentYear; y >= firstYear; y--)
      base.push({ label: String(y), value: String(y) });
  }
  return base;
}

// ── Period selector (dropdown) ────────────────────────────────────────────────
function PeriodSelector({
  period, options, onChange,
}: { period: Period; options: PeriodOption[]; onChange: (p: Period) => void }) {
  const [open, setOpen] = useState(false);
  const ref = useRef<HTMLDivElement>(null);
  const selected = options.find((o) => o.value === period);

  useEffect(() => {
    function h(e: MouseEvent) {
      if (ref.current && !ref.current.contains(e.target as Node)) setOpen(false);
    }
    document.addEventListener("mousedown", h);
    return () => document.removeEventListener("mousedown", h);
  }, []);

  return (
    <div ref={ref} className="relative">
      <button
        onClick={() => setOpen((v) => !v)}
        className="flex items-center gap-1.5 text-sm font-medium text-gray-700 border border-gray-200 rounded-lg px-3 py-1.5 hover:border-gray-400 bg-white transition-colors shadow-sm"
      >
        {selected?.label ?? period}
        {open ? <ChevronUp className="w-3.5 h-3.5 text-gray-400" /> : <ChevronDown className="w-3.5 h-3.5 text-gray-400" />}
      </button>
      {open && (
        <div className="absolute top-full right-0 mt-1 w-52 bg-white border border-gray-200 rounded-xl shadow-xl z-50 overflow-hidden">
          <div className="max-h-72 overflow-y-auto py-1">
            {options.map((opt) => (
              <button
                key={opt.value}
                onClick={() => { onChange(opt.value); setOpen(false); }}
                className={`w-full text-left px-4 py-2 text-sm transition-colors
                  ${period === opt.value
                    ? "bg-brand-50 text-brand-700 font-semibold"
                    : "text-gray-700 hover:bg-gray-50"}`}
              >
                {opt.label}
              </button>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}

// ── Dashboard ─────────────────────────────────────────────────────────────────
export function Dashboard() {
  const { t, i18n } = useTranslation();
  const { user } = useAuth();
  const navigate  = useNavigate();
  const zenMode   = useZenMode();
  const zen = (v: string) => zenMode ? "•••••" : v;
  const dateLocale = getIntlLocale(i18n.language);

  const { period, setPeriod } = usePeriod();
  const [showClosed, setShowClosed] = useState(false);
  // Ordinamento predefinito: per tipo, poi alfabetico (ricordato nel browser)
  const [openSort, setOpenSort] = useState(() => loadSort<SortField>(SORT_KEY, { f: "type", d: "asc" }));
  const [closedSort, setClosedSort] = useState(() => loadSort<ClosedSortField>(SORT_KEY + "_closed", { f: "type", d: "asc" }));
  const sortField = openSort.f, sortDir = openSort.d;
  useEffect(() => { localStorage.setItem(SORT_KEY, JSON.stringify(openSort)); }, [openSort]);
  useEffect(() => { localStorage.setItem(SORT_KEY + "_closed", JSON.stringify(closedSort)); }, [closedSort]);
  const [backfillDone, setBackfillDone] = useState<string | null>(null);
  const [selectedAssetId, setSelectedAssetId] = useState<number | null>(null);
  const qc = useQueryClient();

  const { pullY, refreshing } = usePullToRefresh({
    onRefresh: async () => {
      await qc.invalidateQueries({ queryKey: ["portfolio-dashboard"], exact: false });
      await qc.invalidateQueries({ queryKey: ["portfolio-performance"], exact: false });
      await qc.invalidateQueries({ queryKey: ["transactions"] });
    },
  });

  const { mutate: runBackfill, isPending: backfillPending } = useMutation({
    mutationFn: () => api.post("/portfolio/backfill-history"),
    onSuccess: () => setBackfillDone("Backfill avviato"),
    onError:   () => setBackfillDone("Errore avvio backfill"),
  });

  // ── Data queries ───────────────────────────────────────────────────────────
  const { data: transactions = [] } = useQuery({
    queryKey: ["transactions"],
    queryFn:  () => transactionService.list({ limit: 500 }),
  });
  const { data: accounts = [] } = useQuery({
    queryKey: ["accounts"],
    queryFn:  accountService.list,
  });
  const { data: dashboard, isLoading: positionsLoading } = useQuery({
    queryKey: ["portfolio-dashboard", period],
    queryFn:  () => portfolioService.getDashboard(period),
    staleTime: 5 * 60 * 1000,
  });
  const positions: PositionOut[] = dashboard?.positions ?? [];
  const { data: perfData, isLoading: perfLoading } = useQuery({
    queryKey: ["portfolio-performance", period],
    queryFn:  () => portfolioService.getPerformance(period),
    staleTime: 5 * 60 * 1000,
  });

  // Grafico "Oggi": campioni ogni 15 min (solo Redis lato server)
  const { data: intradayData, isLoading: intradayLoading } = useQuery({
    queryKey: ["portfolio-intraday"],
    queryFn:  () => portfolioService.getIntraday(),
    enabled:  period === "today",
    refetchInterval: 60 * 1000,
    staleTime: 30 * 1000,
  });

  const accountPerfQueries = useQueries({
    queries: accounts.map((acc) => ({
      queryKey: ["portfolio-performance", period, acc.id],
      queryFn:  () => portfolioService.getPerformance(period, acc.id),
      staleTime: 5 * 60 * 1000,
      enabled:  period !== "today",
    })),
  });
  const accPerfMap = Object.fromEntries(
    accounts.map((acc, i) => [acc.id, accountPerfQueries[i]?.data])
  );

  // ── Live prices (WebSocket) ────────────────────────────────────────────────
  const assetIds = positions.map((p) => p.asset_id);
  const livePrices = useLivePrices(assetIds);

  const enrichedPositions: PositionOut[] = positions.map((pos) => {
    const live = livePrices[pos.asset_id];
    if (!live || !pos.current_price || !pos.current_price_eur) return pos;
    const fx = pos.current_price > 0 ? pos.current_price_eur / pos.current_price : 1.0;
    const liveValueEur = pos.quantity * live.price * fx;
    const livePnl      = liveValueEur - pos.total_invested_eur;
    const livePnlPct   = pos.total_invested_eur > 0 ? (livePnl / pos.total_invested_eur) * 100 : 0;
    // Per "today": aggiorna period_pnl con change_pct live (aggiornato in tempo reale)
    // Per altri periodi: period_pnl viene dal backend (price_history), rimane stabile
    const livePeriodPnlEur = period === "today" && live.change_pct != null
      ? liveValueEur * (live.change_pct / 100) / (1 + live.change_pct / 100)
      : pos.period_pnl_eur;
    const livePeriodPnlPct = period === "today" && live.change_pct != null
      ? live.change_pct
      : pos.period_pnl_pct;
    return { ...pos, current_price: live.price, current_price_eur: live.price * fx,
      current_value_eur: liveValueEur, unrealized_pnl_eur: livePnl,
      unrealized_pnl_pct: livePnlPct, change_pct: live.change_pct,
      period_pnl_eur: livePeriodPnlEur, period_pnl_pct: livePeriodPnlPct };
  });

  // ── Aggregates ─────────────────────────────────────────────────────────────
  const totalValue    = enrichedPositions.reduce((s, p) => s + (p.current_value_eur ?? 0), 0);
  const totalInvested = enrichedPositions.reduce((s, p) => s + p.total_invested_eur, 0);
  const hasPrices     = enrichedPositions.some((p) => p.current_value_eur != null);

  const dailyChange = enrichedPositions.reduce((s, p) => {
    if (p.change_pct == null || !p.current_value_eur) return s;
    return s + p.current_value_eur * (p.change_pct / 100) / (1 + p.change_pct / 100);
  }, 0);

  const dailyChangePct = hasPrices && (totalValue - dailyChange) !== 0
    ? (dailyChange / (totalValue - dailyChange)) * 100
    : null;

  // Period performance — TWRR; for "oggi" fall back to daily change (TWRR needs ≥2 points)
  // La serie del backend parte dal primo giorno chiuso e non contiene oggi (prezzi EOD alle 18:30):
  // si aggiungono il punto di partenza (0 %, valore di apertura) e il giorno corrente live.
  const perfSeries = (() => {
    const base = perfData?.series ?? [];
    if (period === "today" || base.length === 0) return base;
    const out = [...base];
    const first = base[0];
    const startValue = perfData?.start_value_eur ?? 0;
    if (startValue > 0) {
      const d = new Date(`${first.date}T00:00:00`);
      d.setDate(d.getDate() - 1);
      const iso = `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
      out.unshift({ date: iso, value_eur: startValue, invested_eur: startValue, pnl_eur: 0, twrr_pct: 0 });
    }
    const last = base[base.length - 1];
    const now = new Date();
    const todayIso = `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, "0")}-${String(now.getDate()).padStart(2, "0")}`;
    if (hasPrices && last.date === todayIso && last.value_eur > 0) {
      // il backend valuta già oggi ai prezzi correnti (cache): si allinea al valore live del WebSocket
      const delta = totalValue - last.value_eur;
      out[out.length - 1] = {
        ...last, value_eur: totalValue, pnl_eur: last.pnl_eur + delta,
        twrr_pct: ((1 + last.twrr_pct / 100) * (totalValue / last.value_eur) - 1) * 100,
      };
    } else if (hasPrices && last.date < todayIso && now.getDay() >= 1 && now.getDay() <= 5) {
      out.push({
        date: todayIso, value_eur: totalValue, invested_eur: last.invested_eur,
        pnl_eur: last.pnl_eur + dailyChange,
        twrr_pct: ((1 + last.twrr_pct / 100) * (1 + (dailyChangePct ?? 0) / 100) - 1) * 100,
      });
    }
    return out;
  })();
  const pnlAtStart = perfSeries[0]?.pnl_eur ?? 0;
  const lastPerfPt = perfSeries[perfSeries.length - 1];

  const periodPnl = period === "today"
    ? (hasPrices ? dailyChange : null)
    : (lastPerfPt ? lastPerfPt.pnl_eur - pnlAtStart : null);

  const periodPnlPct = period === "today"
    ? dailyChangePct
    : (lastPerfPt ? lastPerfPt.twrr_pct : null);

  // "Oggi": curva a campioni regolari (intervallo da Admin) nella finestra 09:00–18:00 dal backend; l'ultimo punto è il valore live (dopo le 18:00 resta sulle 18:00).
  // Senza campioni (primo avvio, festivi) → retta chiusura precedente → adesso.
  const isIntraday = period === "today" && (intradayData?.points.length ?? 0) > 0;
  const chartSeries = (() => {
    if (period !== "today" || !hasPrices) return perfSeries;
    const prevValue = totalValue - dailyChange;
    if (isIntraday && intradayData) {
      const day = intradayData.date;
      const pts = intradayData.points.map((p) => ({
        date: `${day}T${p.time}:00`, value_eur: p.value_eur, invested_eur: totalInvested,
        pnl_eur: p.change_eur, twrr_pct: p.change_pct,
      }));
      const nowRome = new Intl.DateTimeFormat("en-GB", { timeZone: "Europe/Rome", hour: "2-digit", minute: "2-digit", hour12: false }).format(new Date());
      const liveTime = nowRome > "18:00" ? "18:00" : nowRome;   // asse fisso 09:00–18:00
      const live = { date: `${day}T${liveTime}:00`, value_eur: totalValue, invested_eur: totalInvested,
        pnl_eur: dailyChange, twrr_pct: dailyChangePct ?? 0 };
      if (pts.length && liveTime > pts[pts.length - 1].date.slice(11, 16)) pts.push(live);
      else if (pts.length && liveTime === pts[pts.length - 1].date.slice(11, 16)) pts[pts.length - 1] = live;
      return pts;
    }
    const todayStr  = new Date().toISOString().slice(0, 10);
    const prevStr   = new Date(Date.now() - 86400000).toISOString().slice(0, 10);
    return [
      { date: prevStr,  value_eur: prevValue, invested_eur: totalInvested, pnl_eur: prevValue - totalInvested, twrr_pct: 0 },
      { date: todayStr, value_eur: totalValue, invested_eur: totalInvested, pnl_eur: totalValue - totalInvested, twrr_pct: dailyChangePct ?? 0 },
    ];
  })();

  // ── Transactions helpers ────────────────────────────────────────────────────
  const firstBuyDate: Record<number, string> = {};
  for (const tx of transactions) {
    if (tx.type === "BUY" && (!firstBuyDate[tx.asset_id] || tx.date < firstBuyDate[tx.asset_id]))
      firstBuyDate[tx.asset_id] = tx.date;
  }

  const allBuyDates = transactions.filter((tx) => tx.type === "BUY").map((tx) => tx.date);
  const firstYear   = allBuyDates.length > 0
    ? new Date(allBuyDates.reduce((a, b) => (a < b ? a : b))).getFullYear()
    : null;

  const periodOptions = buildPeriodOptions(firstYear, t);

  const netQtyByAsset: Record<number, number> = {};
  for (const tx of transactions) {
    if (tx.type === "BUY")  netQtyByAsset[tx.asset_id] = (netQtyByAsset[tx.asset_id] ?? 0) + tx.quantity;
    if (tx.type === "SELL") netQtyByAsset[tx.asset_id] = (netQtyByAsset[tx.asset_id] ?? 0) - tx.quantity;
  }

  // Closed positions
  const assetById = new Map(transactions.map((tx) => [tx.asset_id, tx.asset]));
  const closedRows = Array.from(assetById.values())
    .filter((a) => (netQtyByAsset[a.id] ?? 0) <= 0.000001 &&
      transactions.some((tx) => tx.asset_id === a.id && tx.type === "BUY"))
    .map((asset) => {
      const buyTxs    = transactions.filter((tx) => tx.asset_id === asset.id && tx.type === "BUY");
      const sellTxs   = transactions.filter((tx) => tx.asset_id === asset.id && tx.type === "SELL");
      const totalBought = buyTxs.reduce((s, tx) => s + tx.total_eur, 0);
      const totalSold   = sellTxs.reduce((s, tx) => s + tx.quantity * tx.price * tx.exchange_rate - tx.fee, 0);
      const pnl    = totalSold - totalBought;
      const pnlPct = totalBought > 0 ? (pnl / totalBought) * 100 : 0;
      const dates  = [...buyTxs, ...sellTxs].map((tx) => tx.date).sort();
      return { asset, firstDate: dates[0] ?? null, lastDate: dates[dates.length - 1] ?? null,
        totalBought, totalSold, pnl, pnlPct };
    });

  // Per-account breakdown
  const priceEurByAsset: Record<number, number> = Object.fromEntries(
    enrichedPositions.filter((p) => p.current_price_eur != null).map((p) => [p.asset_id, p.current_price_eur!])
  );
  const accountBreakdown = accounts.map((acc) => {
    const accTxs = transactions.filter((tx) => tx.account_id === acc.id);
    const accNetQty: Record<number, number> = {};
    for (const tx of accTxs) {
      if (tx.type === "BUY")  accNetQty[tx.asset_id] = (accNetQty[tx.asset_id] ?? 0) + tx.quantity;
      if (tx.type === "SELL") accNetQty[tx.asset_id] = (accNetQty[tx.asset_id] ?? 0) - tx.quantity;
    }
    const value = Object.entries(accNetQty).reduce((s, [aid, qty]) => {
      const p = priceEurByAsset[Number(aid)];
      return p && qty > 0 ? s + qty * p : s;
    }, 0);

    let pnl: number;
    let pnlPct: number;

    if (period === "today") {
      // Daily change per account from live change_pct
      const accDailyChange = Object.entries(accNetQty).reduce((s, [aid, qty]) => {
        const pos = enrichedPositions.find((p) => p.asset_id === Number(aid));
        if (!pos || pos.change_pct == null || !pos.current_price_eur || qty <= 0) return s;
        const cv = qty * pos.current_price_eur;
        return s + cv * (pos.change_pct / 100) / (1 + pos.change_pct / 100);
      }, 0);
      pnl    = accDailyChange;
      pnlPct = (value - accDailyChange) > 0 ? (accDailyChange / (value - accDailyChange)) * 100 : 0;
    } else {
      const series  = accPerfMap[acc.id]?.series ?? [];
      const firstPt = series[0];
      const lastPt  = series[series.length - 1];
      if (firstPt && lastPt) {
        pnl    = (lastPt.pnl_eur ?? firstPt.pnl_eur ?? 0) - (firstPt.pnl_eur ?? 0);
        pnlPct = lastPt.twrr_pct ?? firstPt.twrr_pct ?? 0;
      } else {
        // Fallback while loading: net invested all-time
        const buyCost      = accTxs.filter((tx) => tx.type === "BUY").reduce((s, tx) => s + tx.total_eur, 0);
        const sellProceeds = accTxs.filter((tx) => tx.type === "SELL")
          .reduce((s, tx) => s + tx.quantity * tx.price * tx.exchange_rate - tx.fee, 0);
        const netInvested = buyCost - sellProceeds;
        pnl    = value - netInvested;
        pnlPct = netInvested > 0 ? (pnl / netInvested) * 100 : 0;
      }
    }

    const txCount = accTxs.filter((tx) => tx.type === "BUY" || tx.type === "SELL").length;
    return { acc, value, pnl, pnlPct, txCount };
  }).filter((b) => b.txCount > 0);

  // Per-position period-aware P&L: usa i valori calcolati dal backend (period_pnl_eur/pct)
  // Il backend ha già distinto: "today" → daily change, altrimenti → price_history a start_date
  const positionsWithPeriod = enrichedPositions.map((pos) => ({
    ...pos,
    periodPnlEur: pos.period_pnl_eur ?? null,
    periodPnlPct: pos.period_pnl_pct ?? null,
  }));

  // ── Sort positions ──────────────────────────────────────────────────────────
  // stessa etichetta mostrata nel badge, così l'ordine alfabetico corrisponde a ciò che si vede
  const typeLabel = (type: string) => TYPE_LABELS[type as AssetType] ?? type;
  const nextSort = <F extends string>(cur: { f: F; d: SortDir }, field: F): { f: F; d: SortDir } =>
    cur.f === field ? { f: field, d: cur.d === "asc" ? "desc" : "asc" } : { f: field, d: TEXT_FIELDS.has(field) ? "asc" : "desc" };
  function handleSort(field: SortField) { setOpenSort((c) => nextSort(c, field)); }
  function handleClosedSort(field: ClosedSortField) { setClosedSort((c) => nextSort(c, field)); }

  const openValue = (p: PositionWithPeriod, f: SortField): string | number | null => {
    switch (f) {
      case "type":        return typeLabel(p.asset_type);
      case "name":        return p.name;
      case "first":       return firstBuyDate[p.asset_id] ?? null;
      case "qty":         return p.quantity;
      case "value":
      case "allocation":  return p.current_value_eur ?? null;
      case "change":      return p.periodPnlEur ?? null;
      case "performance": return p.periodPnlPct ?? null;
    }
  };
  const sortedPositions = [...positionsWithPeriod].sort((a, b) =>
    cmp(openValue(a, sortField), openValue(b, sortField), sortDir) || cmp(a.name, b.name, "asc"));

  type ClosedRow = (typeof closedRows)[number];
  const closedValue = (r: ClosedRow, f: ClosedSortField): string | number | null => {
    switch (f) {
      case "type":        return typeLabel(r.asset.type);
      case "name":        return r.asset.name;
      case "first":       return r.firstDate;
      case "last":        return r.lastDate;
      case "invested":    return r.totalBought;
      case "income":      return r.totalSold;
      case "pnl":         return r.pnl;
      case "performance": return r.pnlPct;
    }
  };
  const sortedClosed = [...closedRows].sort((a, b) =>
    cmp(closedValue(a, closedSort.f), closedValue(b, closedSort.f), closedSort.d) || cmp(a.asset.name, b.asset.name, "asc"));


  // Period label for KPI card
  const periodLabel = periodOptions.find((o) => o.value === period)?.label ?? period;

  // ── Render ──────────────────────────────────────────────────────────────────
  return (
    <>
      <TopBar title="Dashboard" />
      <main className="flex-1 p-4 md:p-6 space-y-4 md:space-y-6" style={{ transform: pullY > 0 ? `translateY(${pullY}px)` : undefined, transition: pullY === 0 ? "transform 0.25s ease" : undefined }}>

        {/* Pull-to-refresh indicator — visible only on mobile while pulling */}
        {(pullY > 0 || refreshing) && (
          <div className="md:hidden fixed top-0 inset-x-0 flex justify-center pt-3 z-50 pointer-events-none">
            <div className={`w-9 h-9 rounded-full bg-white shadow-lg border border-gray-200 flex items-center justify-center transition-transform ${refreshing ? "animate-spin" : ""}`}
              style={{ transform: !refreshing ? `scale(${Math.min(pullY / 40, 1)})` : undefined }}>
              <RefreshCw className="w-4 h-4 text-brand-600" />
            </div>
          </div>
        )}

        {/* Greeting + period selector — flex-wrap su schermi < 375px */}
        <div className="flex items-start justify-between gap-2 flex-wrap">
          <div className="min-w-0">
            <h2 className="text-lg xs:text-xl md:text-2xl font-bold text-gray-900 truncate">
              {t("dashboard.greeting", { name: user?.name })} 👋
            </h2>
            <p className="hidden md:block text-gray-500 mt-0.5 text-sm">
              {new Date().toLocaleDateString(dateLocale, { weekday: "long", day: "numeric", month: "long" })}
            </p>
          </div>
          <PeriodSelector period={period} options={periodOptions} onChange={setPeriod} />
        </div>

        {positions.length === 0 && !positionsLoading ? (
          <div className="bg-white rounded-xl border border-gray-200 p-12 text-center text-gray-400">
            <p className="text-sm">{t("dashboard.noPositions")}</p>
          </div>
        ) : (
          <>
            {/* 5-column grid: grafico (col-span-2) | valore | performance | variazione oggi */}
            <div className="grid grid-cols-1 md:grid-cols-5 gap-4 items-stretch">

              {/* 1. Grafico — doppia larghezza */}
              <div className="md:col-span-2">
                <PortfolioChart
                  series={chartSeries}
                  isLoading={(period === "today" ? intradayLoading : perfLoading) && chartSeries.length === 0}
                  height={180}
                  intraday={isIntraday}
                />
              </div>

              {/* 2. Valore portafoglio / Investito */}
              <div className="bg-white dark:bg-slate-900 rounded-xl border border-gray-200 dark:border-slate-700 p-5 flex flex-col justify-center gap-1">
                <p className="text-xs font-medium text-gray-400 dark:text-slate-500 uppercase tracking-wide">
                  {t("dashboard.portfolioValue")}
                </p>
                <p className="text-2xl font-bold text-gray-900 dark:text-slate-100 tabular-nums">
                  {hasPrices ? zen(`€ ${totalValue.toLocaleString(getIntlLocale(i18n.language), { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`) : "—"}
                </p>
                <p className="text-xs text-gray-400 dark:text-slate-500">
                  {hasPrices ? zen(`${t("dashboard.invested")} € ${totalInvested.toLocaleString(getIntlLocale(i18n.language), { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`) : "—"}
                </p>
                {((dashboard?.summary.cash_eur ?? 0) > 0 || (dashboard?.summary.pension_eur ?? 0) > 0) && (
                  <p className="text-xs text-gray-500 dark:text-slate-400">
                    {dashboard!.summary.cash_eur > 0 && <>{zen(`${t("dashboard.cash")} € ${dashboard!.summary.cash_eur.toLocaleString(getIntlLocale(i18n.language), { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`)}{" · "}</>}
                    {dashboard!.summary.pension_eur > 0 && <>{zen(`${t("dashboard.pension")} € ${dashboard!.summary.pension_eur.toLocaleString(getIntlLocale(i18n.language), { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`)}{" · "}</>}
                    {zen(`${t("dashboard.netWorth")} € ${(totalValue + dashboard!.summary.cash_eur + dashboard!.summary.pension_eur).toLocaleString(getIntlLocale(i18n.language), { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`)}
                  </p>
                )}
              </div>

              {/* 3. Performance periodo */}
              <div className="bg-white dark:bg-slate-900 rounded-xl border border-gray-200 dark:border-slate-700 p-5 flex flex-col justify-center gap-1">
                <p className="text-xs font-medium text-gray-400 dark:text-slate-500 uppercase tracking-wide leading-tight">
                  {t("dashboard.performancePeriod", { period: periodLabel })}
                </p>
                <p className={`text-2xl font-bold tabular-nums ${
                  periodPnl == null ? "text-gray-400" : periodPnl >= 0 ? "text-green-600 dark:text-green-400" : "text-red-600 dark:text-red-400"
                }`}>
                  {periodPnl != null
                    ? zen(`€ ${periodPnl.toLocaleString(getIntlLocale(i18n.language), { minimumFractionDigits: 2, maximumFractionDigits: 2, signDisplay: "always" })}`)
                    : "—"}
                </p>
                {periodPnlPct != null && !zenMode && (
                  <p className={`text-sm font-semibold tabular-nums ${periodPnlPct >= 0 ? "text-green-600 dark:text-green-400" : "text-red-600 dark:text-red-400"}`}>
                    {periodPnlPct >= 0 ? "+" : ""}{periodPnlPct.toFixed(2)}%
                  </p>
                )}
              </div>

              {/* 4. Variazione oggi */}
              <div className="bg-white dark:bg-slate-900 rounded-xl border border-gray-200 dark:border-slate-700 p-5 flex flex-col justify-center gap-1">
                <p className="text-xs font-medium text-gray-400 dark:text-slate-500 uppercase tracking-wide">
                  {t("dashboard.dailyChange")}
                </p>
                <p className={`text-2xl font-bold tabular-nums ${
                  !hasPrices ? "text-gray-400" : dailyChange >= 0 ? "text-green-600 dark:text-green-400" : "text-red-600 dark:text-red-400"
                }`}>
                  {hasPrices ? zen(`€ ${dailyChange.toLocaleString(getIntlLocale(i18n.language), { minimumFractionDigits: 2, maximumFractionDigits: 2, signDisplay: "always" })}`) : "—"}
                </p>
                {dailyChangePct != null && !zenMode && (
                  <p className={`text-sm font-semibold tabular-nums ${dailyChangePct >= 0 ? "text-green-600 dark:text-green-400" : "text-red-600 dark:text-red-400"}`}>
                    {dailyChangePct >= 0 ? "+" : ""}{dailyChangePct.toFixed(2)}%
                  </p>
                )}
              </div>

            </div>

            <DriftNotice />

            {/* Per-account breakdown */}
            {accountBreakdown.length > 1 && (
              <div>
                <div className="flex items-center justify-between mb-3">
                  <h3 className="text-sm font-semibold text-gray-700">{t("dashboard.byAccount")}</h3>
                  <button onClick={() => navigate("/impostazioni")}
                    className="text-xs text-brand-600 hover:underline flex items-center gap-1">
                    {t("dashboard.manageAccounts")} <ArrowRight className="w-3 h-3" />
                  </button>
                </div>
                <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-3">
                  {accountBreakdown.map(({ acc, value, pnl, pnlPct }) => (
                    <button key={acc.id} onClick={() => navigate(`/transazioni?account=${acc.id}`)}
                      className="bg-white border border-gray-200 rounded-xl p-4 text-left hover:border-brand-300 hover:shadow-sm transition-all group">
                      <div className="flex items-start justify-between">
                        <div className="min-w-0">
                          <p className="text-xs text-gray-400 truncate">{acc.broker ?? "—"}</p>
                          <p className="text-sm font-semibold text-gray-900 truncate flex items-center gap-1.5">
                            <AccountFavicon url={acc.url} size={4} />
                            {acc.name}
                          </p>
                        </div>
                        <ArrowRight className="w-4 h-4 text-gray-300 group-hover:text-brand-500 flex-shrink-0 mt-0.5" />
                      </div>
                      <div className="mt-3 space-y-1">
                        <div className="flex justify-between items-baseline">
                          <span className="text-xs text-gray-400">{t("dashboard.value")}</span>
                          <span className="text-sm font-bold text-gray-900">
                            {hasPrices ? zen(`€ ${value.toLocaleString(getIntlLocale(i18n.language), { maximumFractionDigits: 0 })}`) : "—"}
                          </span>
                        </div>
                        <div className="flex justify-between items-baseline">
                          <span className="text-xs text-gray-400">{t("dashboard.pnl")}</span>
                          <span className={`text-xs font-semibold ${hasPrices ? (pnl >= 0 ? "text-green-600" : "text-red-600") : "text-gray-400"}`}>
                            {hasPrices ? (zenMode ? `${pnlPct.toFixed(1)}%` : `${pnl >= 0 ? "+" : ""}€ ${pnl.toLocaleString(getIntlLocale(i18n.language), { maximumFractionDigits: 0 })} (${pnlPct.toFixed(1)}%)`) : "—"}
                          </span>
                        </div>
                      </div>
                      {hasPrices && totalValue > 0 && (
                        <>
                          <div className="mt-3 h-1 bg-gray-100 dark:bg-slate-700 rounded-full overflow-hidden">
                            <div
                              className="h-full bg-brand-500 dark:bg-brand-400 rounded-full transition-all duration-500"
                              style={{ width: `${Math.min((value / totalValue) * 100, 100)}%` }}
                            />
                          </div>
                          <p className="text-xs text-gray-400 dark:text-slate-500 mt-1 text-right">
                            {((value / totalValue) * 100).toFixed(1)}% {t("dashboard.pctOfTotal")}
                          </p>
                        </>
                      )}
                    </button>
                  ))}
                </div>
              </div>
            )}

            {/* Holdings table */}
            <div className="bg-white rounded-xl border border-gray-200 overflow-hidden">
              <div className="px-4 md:px-5 py-3 md:py-4 border-b border-gray-100 flex items-center justify-between">
                <div className="flex items-center gap-2">
                  <h3 className="text-base font-bold text-gray-900">{t("dashboard.holdings")}</h3>
                  <span className="inline-block w-2 h-2 rounded-full bg-green-400 animate-pulse" />
                </div>
                <div className="flex items-center gap-2 md:gap-3">
                  {backfillDone && <span className="text-xs text-green-600 hidden md:inline">{backfillDone}</span>}
                  <button onClick={() => { setBackfillDone(null); runBackfill(); }} disabled={backfillPending}
                    className="flex items-center gap-1.5 text-xs text-gray-400 hover:text-brand-600 disabled:opacity-50 transition-colors"
                    title="Aggiorna storico prezzi">
                    <RefreshCw className={`w-3.5 h-3.5 ${backfillPending ? "animate-spin" : ""}`} />
                    <span className="hidden md:inline">{t("dashboard.updateHistory")}</span>
                  </button>
                  <div className="flex rounded-full border border-gray-200 overflow-hidden text-xs font-medium">
                    <button onClick={() => setShowClosed(false)}
                      className={`px-3 py-1 transition-colors ${!showClosed ? "bg-gray-900 text-white" : "text-gray-500 hover:bg-gray-50"}`}>
                      {t("dashboard.open")}
                    </button>
                    <button onClick={() => setShowClosed(true)}
                      className={`px-3 py-1 transition-colors ${showClosed ? "bg-gray-900 text-white" : "text-gray-500 hover:bg-gray-50"}`}>
                      {t("dashboard.closed")}
                    </button>
                  </div>
                </div>
              </div>

              {!showClosed && (
                <>
                  {/* Mobile: ordinamento (non ci sono intestazioni di colonna) */}
                  <div className="md:hidden flex items-center gap-2 px-4 py-2 border-b border-gray-50 text-xs text-gray-500">
                    <span>{t("dashboard.sortBy")}</span>
                    <select value={sortField} onChange={(e) => handleSort(e.target.value as SortField)}
                      className="border border-gray-200 rounded-md px-2 py-1 bg-white text-gray-700">
                      {(["name", "type", "first", "qty", "value", "allocation", "change", "performance"] as SortField[]).map((f) => (
                        <option key={f} value={f}>{t(SORT_LABELS[f])}</option>
                      ))}
                    </select>
                    <button type="button" onClick={() => setOpenSort((c) => ({ ...c, d: c.d === "asc" ? "desc" : "asc" }))}
                      className="p-1 rounded-md border border-gray-200" aria-label="asc/desc">
                      {sortDir === "asc" ? <ChevronUp className="w-3.5 h-3.5" /> : <ChevronDown className="w-3.5 h-3.5" />}
                    </button>
                  </div>
                  {/* Mobile: card list */}
                  <div className="md:hidden divide-y divide-gray-50">
                    {positionsLoading
                      ? Array.from({ length: 5 }).map((_, i) => (
                          <div key={i} className="flex items-center justify-between px-4 py-3.5 animate-pulse">
                            <div className="space-y-1.5">
                              <div className="h-3.5 w-36 bg-gray-100 rounded" />
                              <div className="h-2.5 w-16 bg-gray-100 rounded" />
                            </div>
                            <div className="space-y-1.5 items-end flex flex-col">
                              <div className="h-3.5 w-20 bg-gray-100 rounded" />
                              <div className="h-2.5 w-12 bg-gray-100 rounded" />
                            </div>
                          </div>
                        ))
                      : sortedPositions.map((pos) => {
                          const alloc = totalValue > 0 && pos.current_value_eur != null
                            ? (pos.current_value_eur / totalValue) * 100 : null;
                          return (
                            <button
                              key={pos.asset_id}
                              onClick={() => setSelectedAssetId(pos.asset_id)}
                              className="w-full flex items-center justify-between px-4 py-3.5 hover:bg-gray-50 transition-colors text-left"
                            >
                              <div className="min-w-0 flex-1 mr-4">
                                <div className="font-medium text-gray-900 truncate text-sm">{pos.name}</div>
                                <div className="text-xs text-gray-400 mt-0.5 flex items-center gap-1.5">
                                  <span>{pos.symbol}{alloc != null ? ` · ${alloc.toFixed(1)}%` : ""}</span>
                                  <AssetBadge type={pos.asset_type as AssetType} />
                                </div>
                              </div>
                              <div className="flex-shrink-0 text-right">
                                <div className="font-semibold text-gray-900 text-sm tabular-nums">
                                  {pos.current_value_eur != null
                                    ? zen(`€ ${pos.current_value_eur.toLocaleString(getIntlLocale(i18n.language), { maximumFractionDigits: 0 })}`)
                                    : <span className="text-gray-300 font-normal text-xs">{t("dashboard.na")}</span>}
                                </div>
                                <div className={`text-xs tabular-nums font-medium mt-0.5 ${
                                  pos.periodPnlPct != null
                                    ? (pos.periodPnlPct >= 0 ? "text-green-600" : "text-red-500")
                                    : "text-gray-300"
                                }`}>
                                  {pos.periodPnlPct != null
                                    ? `${pos.periodPnlPct >= 0 ? "+" : ""}${pos.periodPnlPct.toFixed(2)}%`
                                    : "—"}
                                </div>
                              </div>
                            </button>
                          );
                        })}
                  </div>

                  {/* Desktop: full table */}
                  <table className="hidden md:table w-full text-sm">
                    <thead>
                      <tr className="border-b border-gray-50 bg-gray-50/50 text-left">
                        <SortTh field="name" current={sortField} dir={sortDir} onSort={handleSort} className="pl-5">{t("common.name")}</SortTh>
                        <SortTh field="type" current={sortField} dir={sortDir} onSort={handleSort}>{t("common.type")}</SortTh>
                        <SortTh field="first" current={sortField} dir={sortDir} onSort={handleSort} className="text-right">{t("dashboard.firstActivity")}</SortTh>
                        <SortTh field="qty" current={sortField} dir={sortDir} onSort={handleSort} className="text-right">{t("dashboard.qty")}</SortTh>
                        <SortTh field="value" current={sortField} dir={sortDir} onSort={handleSort} className="text-right">{t("dashboard.value")}</SortTh>
                        <SortTh field="allocation" current={sortField} dir={sortDir} onSort={handleSort} className="text-right">{t("dashboard.allocation")}</SortTh>
                        <SortTh field="change" current={sortField} dir={sortDir} onSort={handleSort} className="text-right">{t("dashboard.change")}</SortTh>
                        <SortTh field="performance" current={sortField} dir={sortDir} onSort={handleSort} className="pr-5 text-right">{t("dashboard.performance")}</SortTh>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-gray-50">
                      {positionsLoading
                        ? Array.from({ length: 5 }).map((_, i) => <SkeletonRow key={i} cols={8} />)
                        : sortedPositions.map((pos) => {
                            const alloc = totalValue > 0 && pos.current_value_eur != null
                              ? (pos.current_value_eur / totalValue) * 100 : null;
                            const dateStr = firstBuyDate[pos.asset_id];
                            return (
                              <DesktopHoldingRow
                                key={pos.asset_id}
                                pos={pos}
                                alloc={alloc}
                                dateStr={dateStr}
                                onOpen={() => setSelectedAssetId(pos.asset_id)}
                                zenMode={zenMode}
                                locale={getIntlLocale(i18n.language)}
                                t={t}
                              />
                            );
                          })}
                    </tbody>
                  </table>
                </>
              )}

              {showClosed && (
                closedRows.length === 0 ? (
                  <div className="p-10 text-center text-sm text-gray-400">{t("dashboard.noClosed")}</div>
                ) : (
                  <div className="overflow-x-auto">
                  <table className="w-full text-sm min-w-[700px]">
                    <thead>
                      <tr className="border-b border-gray-50 bg-gray-50/50 text-left">
                        <SortTh field="name" current={closedSort.f} dir={closedSort.d} onSort={handleClosedSort} className="pl-5">{t("common.name")}</SortTh>
                        <SortTh field="type" current={closedSort.f} dir={closedSort.d} onSort={handleClosedSort}>{t("common.type")}</SortTh>
                        <SortTh field="first" current={closedSort.f} dir={closedSort.d} onSort={handleClosedSort} className="text-right">{t("dashboard.firstActivity")}</SortTh>
                        <SortTh field="last" current={closedSort.f} dir={closedSort.d} onSort={handleClosedSort} className="text-right">{t("dashboard.lastActivity")}</SortTh>
                        <SortTh field="invested" current={closedSort.f} dir={closedSort.d} onSort={handleClosedSort} className="text-right">{t("transactions.invested")}</SortTh>
                        <SortTh field="income" current={closedSort.f} dir={closedSort.d} onSort={handleClosedSort} className="text-right">{t("dashboard.income")}</SortTh>
                        <SortTh field="pnl" current={closedSort.f} dir={closedSort.d} onSort={handleClosedSort} className="text-right">{t("dashboard.pnl")}</SortTh>
                        <SortTh field="performance" current={closedSort.f} dir={closedSort.d} onSort={handleClosedSort} className="pr-5 text-right">{t("dashboard.performance")}</SortTh>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-gray-50">
                      {sortedClosed.map(({ asset, firstDate, lastDate, totalBought, totalSold, pnl, pnlPct }) => (
                        <tr key={asset.id} className="hover:bg-gray-50/70 transition-colors">
                          <td className="pl-5 pr-4 py-3.5">
                            <div className="font-medium text-gray-900 truncate max-w-[220px]">{asset.name}</div>
                            <div className="text-xs text-gray-400 mt-0.5">{asset.symbol}</div>
                          </td>
                          <td className="px-4 py-3.5 whitespace-nowrap"><AssetBadge type={asset.type} /></td>
                          <td className="px-4 py-3.5 text-right text-xs text-gray-400">
                            {firstDate ? new Date(firstDate).toLocaleDateString(getIntlLocale(i18n.language)) : "—"}
                          </td>
                          <td className="px-4 py-3.5 text-right text-xs text-gray-400">
                            {lastDate ? new Date(lastDate).toLocaleDateString(getIntlLocale(i18n.language)) : "—"}
                          </td>
                          <td className="px-4 py-3.5 text-right text-gray-700 tabular-nums">
                            € {totalBought.toLocaleString(getIntlLocale(i18n.language), { minimumFractionDigits: 2, maximumFractionDigits: 2 })}
                          </td>
                          <td className="px-4 py-3.5 text-right text-gray-700 tabular-nums">
                            € {totalSold.toLocaleString(getIntlLocale(i18n.language), { minimumFractionDigits: 2, maximumFractionDigits: 2 })}
                          </td>
                          <td className="px-4 py-3.5 text-right tabular-nums">
                            <span className={`font-medium text-sm ${pnl >= 0 ? "text-green-600" : "text-red-500"}`}>
                              {pnl >= 0 ? "+ " : "− "}€ {Math.abs(pnl).toLocaleString(getIntlLocale(i18n.language), { minimumFractionDigits: 2, maximumFractionDigits: 2 })}
                            </span>
                          </td>
                          <td className="pr-5 pl-4 py-3.5 text-right tabular-nums">
                            <span className={`font-semibold text-sm ${pnlPct >= 0 ? "text-green-600" : "text-red-500"}`}>
                              {pnlPct >= 0 ? "+" : ""}{pnlPct.toFixed(2)} %
                            </span>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                  </div>
                )
              )}
            </div>
          </>
        )}
      </main>

      {selectedAssetId != null && (
        <HoldingDetailModal
          assetId={selectedAssetId}
          onClose={() => setSelectedAssetId(null)}
        />
      )}
    </>
  );
}

// ── Sub-components ─────────────────────────────────────────────────────────────

function SortTh<F extends string>({ field, current, dir, onSort, children, className = "" }: {
  field: F; current: F; dir: SortDir;
  onSort: (f: F) => void; children: React.ReactNode; className?: string;
}) {
  const active = current === field;
  return (
    <th onClick={() => onSort(field)}
      className={`px-4 py-3 text-xs font-medium uppercase cursor-pointer select-none
        ${active ? "text-gray-700" : "text-gray-400 hover:text-gray-600"} ${className}`}>
      <span className="inline-flex items-center gap-1">
        {children}
        {active
          ? dir === "desc" ? <ChevronDown className="w-3 h-3" /> : <ChevronUp className="w-3 h-3" />
          : null}
      </span>
    </th>
  );
}

function SkeletonRow({ cols }: { cols: number }) {
  return (
    <tr className="animate-pulse">
      {Array.from({ length: cols }).map((_, i) => (
        <td key={i} className="px-4 py-4">
          <div className={`h-3.5 bg-gray-100 rounded ${i === 0 ? "w-36" : "w-16 ml-auto"}`} />
        </td>
      ))}
    </tr>
  );
}

/** Riga della tabella desktop con supporto long-press per tablet touch. */
function DesktopHoldingRow({
  pos, alloc, dateStr, onOpen, zenMode, locale, t,
}: {
  pos: PositionWithPeriod;
  alloc: number | null;
  dateStr: string | undefined;
  onOpen: () => void;
  zenMode: boolean;
  locale: string;
  t: (k: string) => string;
}) {
  const lp = useLongPress(onOpen);
  return (
    <tr
      className="hover:bg-gray-50/70 dark:hover:bg-slate-800/50 transition-colors cursor-pointer"
      onClick={() => { if (!lp.didFire()) onOpen(); }}
      onTouchStart={lp.onTouchStart}
      onTouchEnd={lp.onTouchEnd}
      onTouchMove={lp.onTouchMove}
    >
      <td className="pl-5 pr-4 py-3.5">
        <div className="font-medium text-gray-900 dark:text-slate-100 truncate max-w-[220px]">{pos.name}</div>
        <div className="text-xs text-gray-400 mt-0.5">{pos.symbol}</div>
      </td>
      <td className="px-4 py-3.5 whitespace-nowrap">
        <AssetBadge type={pos.asset_type as AssetType} />
      </td>
      <td className="px-4 py-3.5 text-right text-xs text-gray-400">
        {dateStr ? new Date(dateStr).toLocaleDateString(locale) : "—"}
      </td>
      <td className="px-4 py-3.5 text-right text-gray-600 tabular-nums">
        {pos.quantity.toLocaleString(locale, { maximumFractionDigits: 4 })}
      </td>
      <td className="px-4 py-3.5 text-right font-semibold text-gray-900 dark:text-slate-100 tabular-nums">
        {pos.current_value_eur != null
          ? (zenMode ? "•••••" : `€ ${pos.current_value_eur.toLocaleString(locale, { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`)
          : <span className="text-gray-300 font-normal">{t("dashboard.na")}</span>}
      </td>
      <td className="px-4 py-3.5 text-right">
        {alloc != null ? (
          <div className="flex items-center justify-end gap-2">
            <div className="w-20 h-1.5 bg-gray-100 dark:bg-slate-700 rounded-full overflow-hidden hidden sm:block">
              <div className="h-full bg-brand-500 rounded-full transition-all duration-500" style={{ width: `${Math.min(alloc, 100)}%` }} />
            </div>
            <span className="text-xs text-gray-600 dark:text-slate-400 tabular-nums w-10 text-right">{alloc.toFixed(2)}%</span>
          </div>
        ) : <span className="text-gray-300 text-xs">—</span>}
      </td>
      <td className="px-4 py-3.5 text-right tabular-nums">
        {pos.periodPnlEur != null ? (
          <span className={`text-sm font-medium ${pos.periodPnlEur >= 0 ? "text-green-600" : "text-red-500"}`}>
            {zenMode ? "•••••" : `${pos.periodPnlEur >= 0 ? "+ " : "− "}${Math.abs(pos.periodPnlEur).toLocaleString(locale, { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`}
          </span>
        ) : <span className="text-gray-300 text-xs">—</span>}
      </td>
      <td className="pr-5 pl-4 py-3.5 text-right tabular-nums">
        {pos.periodPnlPct != null ? (
          <span className={`text-sm font-semibold ${pos.periodPnlPct >= 0 ? "text-green-600" : "text-red-500"}`}>
            {pos.periodPnlPct >= 0 ? "+" : ""}{pos.periodPnlPct.toFixed(2)} %
          </span>
        ) : <span className="text-gray-300 text-xs">—</span>}
      </td>
    </tr>
  );
}

