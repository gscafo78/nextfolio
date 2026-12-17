import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { useTranslation } from "react-i18next";
import { RefreshCw, Trash2 } from "lucide-react";
import { Area, AreaChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { TopBar } from "@/components/layout/TopBar";
import { Button } from "@/components/ui/Button";
import { Input } from "@/components/ui/Input";
import { useZenMode } from "@/context/ThemeContext";
import { useAuth } from "@/hooks/useAuth";
import {
  pensionService, type Compartment, type ImportResult, type PensionKind, type PensionOverview, type PensionSource,
} from "@/services/pension";
import { accountService, type Account } from "@/services/transactions";
import { apiError, parseAmount, todayIso } from "@/utils/forms";

const SELECT = "px-3 py-2 border border-gray-300 dark:border-slate-600 dark:bg-slate-800 rounded-lg text-sm";
const LABEL = "flex flex-col gap-1 text-sm font-medium text-gray-700 dark:text-slate-300";
const CARD = "bg-white dark:bg-slate-900 rounded-xl border border-gray-200 dark:border-slate-700 p-4 md:p-5";
const KINDS: PensionKind[] = ["CONTRIBUTION", "WITHDRAWAL", "SWITCH_IN", "SWITCH_OUT", "FEE", "MORA"];
const SOURCES: PensionSource[] = ["EMPLOYEE", "EMPLOYER", "TFR", "VOLUNTARY"];
const ALL_SOURCES: PensionSource[] = [...SOURCES, "OTHER"];

function useFormat() {
  const { i18n } = useTranslation();
  const zen = useZenMode();
  return {
    money: (v: number | null) =>
      v == null ? "—" : zen ? "•••••" : v.toLocaleString(i18n.language, { style: "currency", currency: "EUR" }),
    num: (v: number, digits = 3) => (zen ? "•••••" : v.toLocaleString(i18n.language, { maximumFractionDigits: digits })),
    quote: (v: number | null) => (v == null ? "—" : v.toLocaleString(i18n.language, { minimumFractionDigits: 3 })),
    day: (d: string) => new Date(d).toLocaleDateString(i18n.language),
    month: (d: string) => new Date(d).toLocaleDateString(i18n.language, { month: "short", year: "2-digit" }),
  };
}

function useSave(onDone?: (data: PensionOverview) => void) {
  const { t } = useTranslation();
  const qc = useQueryClient();
  const [error, setError] = useState<string | null>(null);
  const mutation = useMutation({
    mutationFn: (run: () => Promise<PensionOverview>) => run(),
    onSuccess: (data) => {
      qc.setQueryData(["pension"], data);
      for (const key of ["portfolio-dashboard", "portfolio-summary"]) qc.invalidateQueries({ queryKey: [key] });
      setError(null);
      onDone?.(data);
    },
    onError: (e) => setError(apiError(e, t("pension.error"))),
  });
  return { run: mutation.mutate, pending: mutation.isPending, error };
}

function EntryForm({ data, accounts }: { data: PensionOverview; accounts: Account[] }) {
  const { t } = useTranslation();
  const [accountId, setAccountId] = useState(accounts[0].id);
  const [compartment, setCompartment] = useState<Compartment>(data.entries[0]?.compartment ?? "REDDITO");
  const [kind, setKind] = useState<PensionKind>("CONTRIBUTION");
  const [source, setSource] = useState<PensionSource>("EMPLOYEE");
  const [date, setDate] = useState(todayIso());
  const [quotas, setQuotas] = useState("");
  const [amount, setAmount] = useState("");
  const { run, pending, error } = useSave(() => { setQuotas(""); setAmount(""); });
  const valid = parseAmount(quotas) > 0 && parseAmount(amount) > 0 && !!date;

  return (
    <form
      className="grid grid-cols-2 md:grid-cols-4 gap-3 items-end"
      onSubmit={(e) => {
        e.preventDefault();
        if (valid) {
          run(() => pensionService.addEntry({
            account_id: accountId, compartment, kind, date,
            source: kind === "CONTRIBUTION" ? source : null,
            quotas: parseAmount(quotas), amount: parseAmount(amount),
          }));
        }
      }}
    >
      {accounts.length > 1 && (
        <label className={LABEL}>
          {t("common.account")}
          <select className={SELECT} value={accountId} onChange={(e) => setAccountId(Number(e.target.value))}>
            {accounts.map((a) => <option key={a.id} value={a.id}>{a.name}</option>)}
          </select>
        </label>
      )}
      <label className={LABEL}>
        {t("pension.compartment")}
        <select className={SELECT} value={compartment} onChange={(e) => setCompartment(e.target.value as Compartment)}>
          {data.available.map((c) => <option key={c.code} value={c.code}>{c.name}</option>)}
        </select>
      </label>
      <label className={LABEL}>
        {t("common.type")}
        <select className={SELECT} value={kind} onChange={(e) => setKind(e.target.value as PensionKind)}>
          {KINDS.map((k) => <option key={k} value={k}>{t(`pension.kinds.${k}`)}</option>)}
        </select>
      </label>
      {kind === "CONTRIBUTION" && (
        <label className={LABEL}>
          {t("pension.source")}
          <select className={SELECT} value={source} onChange={(e) => setSource(e.target.value as PensionSource)}>
            {SOURCES.map((s) => <option key={s} value={s}>{t(`pension.sources.${s}`)}</option>)}
          </select>
        </label>
      )}
      <Input label={t("common.date")} type="date" max={todayIso()} value={date} onChange={(e) => setDate(e.target.value)} />
      <Input label={t("pension.quotas")} inputMode="decimal" value={quotas} onChange={(e) => setQuotas(e.target.value)} />
      <Input label={t("pension.amount")} inputMode="decimal" value={amount} onChange={(e) => setAmount(e.target.value)} />
      <div className="flex justify-end">
        <Button type="submit" disabled={!valid} loading={pending}>{t("pension.add")}</Button>
      </div>
      <p className="col-span-full text-xs text-gray-400">{t("pension.formHint")}</p>
      {error && <p className="col-span-full text-xs text-red-600">{error}</p>}
    </form>
  );
}

function ImportForm({ accounts, name }: { accounts: Account[]; name: (c: Compartment) => string }) {
  const { t } = useTranslation();
  const qc = useQueryClient();
  const { money, num, day } = useFormat();
  const [accountId, setAccountId] = useState(accounts[0].id);
  const [file, setFile] = useState<File | null>(null);
  const [preview, setPreview] = useState<ImportResult | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const send = useMutation({
    mutationFn: ({ target, dryRun }: { target: File; dryRun: boolean }) => pensionService.importFile(accountId, target, dryRun),
    onSuccess: (result, { dryRun }) => {
      setError(null);
      if (dryRun) {
        setPreview(result);
        return;
      }
      if (result.overview) qc.setQueryData(["pension"], result.overview);
      for (const key of ["portfolio-dashboard", "portfolio-summary"]) qc.invalidateQueries({ queryKey: [key] });
      setPreview(null);
      setFile(null);
      setMessage(t("pension.import.done", { count: result.new }));
    },
    onError: (e) => { setPreview(null); setError(apiError(e, t("pension.error"))); },
  });

  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center gap-3">
        {accounts.length > 1 && (
          <select className={SELECT} value={accountId} onChange={(e) => { setAccountId(Number(e.target.value)); setPreview(null); setFile(null); }}>
            {accounts.map((a) => <option key={a.id} value={a.id}>{a.name}</option>)}
          </select>
        )}
        <label className="text-sm text-brand-600 hover:underline cursor-pointer">
          {t("pension.import.choose")}
          <input
            type="file"
            accept=".pdf,.xls,.html"
            className="hidden"
            onChange={(e) => {
              const chosen = e.target.files?.[0];
              e.target.value = "";                 // consente di riscegliere lo stesso file
              if (!chosen) return;
              setFile(chosen);
              setPreview(null);
              setMessage(null);
              send.mutate({ target: chosen, dryRun: true });
            }}
          />
        </label>
        <span className="text-xs text-gray-400">{file?.name ?? t("pension.import.hint")}</span>
      </div>
      {preview && file && (
        <>
          <p className="text-sm text-gray-600 dark:text-slate-300">
            {t("pension.import.summary", { added: preview.new, existing: preview.existing, skipped: preview.skipped })}
          </p>
          <div className="divide-y divide-gray-100 dark:divide-slate-800 text-sm">
            {preview.rows.map((r, i) => (
              <div key={i} className={`py-1.5 flex flex-wrap items-center gap-x-4 ${r.exists ? "text-gray-400" : ""}`}>
                <span className="w-24">{day(r.date)}</span>
                <span>{t(`pension.kinds.${r.kind}`)} {r.competence}</span>
                <span className="text-gray-400">{name(r.compartment)}</span>
                <span className="ml-auto tabular-nums">{num(r.quotas)}</span>
                <span className="w-28 text-right tabular-nums">{money(r.amount)}</span>
                <span className="w-24 text-right text-xs">{t(r.exists ? "pension.import.present" : "pension.import.missing")}</span>
              </div>
            ))}
          </div>
          <Button disabled={preview.new === 0} loading={send.isPending} onClick={() => send.mutate({ target: file, dryRun: false })}>
            {t("pension.import.confirm", { count: preview.new })}
          </Button>
        </>
      )}
      {message && <p className="text-sm text-green-600">{message}</p>}
      {error && <p className="text-xs text-red-600">{error}</p>}
    </div>
  );
}

function QuoteForm({ data }: { data: PensionOverview }) {
  const { t } = useTranslation();
  const [compartment, setCompartment] = useState<Compartment>("REDDITO");
  const [month, setMonth] = useState(todayIso().slice(0, 7));
  const [value, setValue] = useState("");
  const { run, pending, error } = useSave(() => setValue(""));
  const valid = parseAmount(value) > 0 && !!month;

  return (
    <form
      className="flex flex-wrap items-end gap-3 mt-3"
      onSubmit={(e) => {
        e.preventDefault();
        if (valid) run(() => pensionService.setQuote(compartment, month, parseAmount(value)));
      }}
    >
      <select className={SELECT} value={compartment} onChange={(e) => setCompartment(e.target.value as Compartment)}>
        {data.available.map((c) => <option key={c.code} value={c.code}>{c.name}</option>)}
      </select>
      <Input label={t("pension.month")} type="month" value={month} onChange={(e) => setMonth(e.target.value)} />
      <Input label={t("pension.quote")} inputMode="decimal" value={value} onChange={(e) => setValue(e.target.value)} />
      <Button type="submit" variant="secondary" disabled={!valid} loading={pending}>{t("common.save")}</Button>
      {error && <p className="w-full text-xs text-red-600">{error}</p>}
    </form>
  );
}

export function Previdenza() {
  const { t } = useTranslation();
  const { isSuperAdmin } = useAuth();
  const zen = useZenMode();
  const { money, num, quote, day, month } = useFormat();
  const [showManual, setShowManual] = useState(false);
  const [failed, setFailed] = useState<Compartment[]>([]);
  const overview = useQuery({ queryKey: ["pension"], queryFn: pensionService.overview });
  const { data: allAccounts = [] } = useQuery({ queryKey: ["accounts"], queryFn: accountService.list });
  const accounts = allAccounts.filter((a) => a.type === "PENSION");
  const refresh = useSave((d) => setFailed(d.failed ?? []));
  const remove = useSave();
  const data = overview.data;
  const name = (code: Compartment) => data?.available.find((c) => c.code === code)?.name ?? code;

  return (
    <>
      <TopBar title={t("pension.title")} />
      <main className="flex-1 p-4 md:p-6 max-w-4xl space-y-4">
        {overview.isLoading && <p className="text-sm text-gray-400">{t("common.loading")}</p>}
        {overview.isError && <p className="text-sm text-red-600">{t("pension.error")}</p>}
        {data && (
          <>
            <section className={`${CARD} grid grid-cols-2 md:grid-cols-4 gap-3`}>
              {[
                [t("pension.value"), money(data.value)],
                [t("pension.paid"), money(data.paid)],
                [t("pension.gain"), money(data.gain)],
                [t("pension.xirr"), data.xirr_pct == null ? "—" : `${data.xirr_pct.toFixed(2)}%`],
              ].map(([label, value]) => (
                <div key={label}>
                  <p className="text-xs text-gray-400">{label}</p>
                  <p className="text-lg font-semibold tabular-nums text-gray-900 dark:text-slate-100">{value}</p>
                </div>
              ))}
              <p className="col-span-full text-xs text-gray-400">{t("pension.separate")}</p>
            </section>

            {data.compartments.length > 0 && (
              <section className={`${CARD} divide-y divide-gray-100 dark:divide-slate-800`}>
                {data.compartments.map((c) => (
                  <div key={c.compartment} className="py-2 flex flex-wrap items-center gap-x-4 text-sm">
                    <span className="font-semibold">{name(c.compartment)}</span>
                    <span className="text-gray-500">{num(c.quotas)} {t("pension.quotas").toLowerCase()}</span>
                    <span className="text-gray-400 text-xs">
                      {t("pension.quote")} {quote(c.quote)} {c.quote_date && t("pension.asOf", { date: day(c.quote_date) })}
                    </span>
                    <span className="ml-auto font-semibold tabular-nums">{money(c.value)}</span>
                  </div>
                ))}
              </section>
            )}

            {data.history.length > 1 && !zen && (
              <section className={CARD}>
                <ResponsiveContainer width="100%" height={220}>
                  <AreaChart data={data.history}>
                    <XAxis dataKey="date" tickFormatter={month} tick={{ fontSize: 10, fill: "#94a3b8" }} tickLine={false} axisLine={false} />
                    <YAxis width={56} tick={{ fontSize: 10, fill: "#94a3b8" }} tickLine={false} axisLine={false} />
                    <Tooltip labelFormatter={(d) => month(String(d))} formatter={(v) => money(Number(v))} />
                    <Area dataKey="invested" name={t("pension.paid")} stroke="#94a3b8" fill="#94a3b8" fillOpacity={0.1} />
                    <Area dataKey="value" name={t("pension.value")} stroke="#16a34a" fill="#16a34a" fillOpacity={0.12} />
                  </AreaChart>
                </ResponsiveContainer>
              </section>
            )}

            <section className={CARD}>
              <h2 className="text-base font-semibold mb-3 text-gray-900 dark:text-slate-100">{t("pension.newEntry")}</h2>
              {accounts.length > 0 ? (
                <EntryForm data={data} accounts={accounts} />
              ) : (
                <Link to="/impostazioni" className="text-sm text-brand-600 hover:underline">{t("pension.createAccount")}</Link>
              )}
            </section>

            {accounts.length > 0 && (
              <section className={CARD}>
                <h2 className="text-base font-semibold mb-3 text-gray-900 dark:text-slate-100">{t("pension.import.title")}</h2>
                <ImportForm accounts={accounts} name={name} />
              </section>
            )}

            {data.by_year.length > 0 && (
              <section className={`${CARD} text-sm space-y-1`}>
                <h2 className="text-base font-semibold mb-2 text-gray-900 dark:text-slate-100">{t("pension.byYear")}</h2>
                {data.by_year.map((y) => (
                  <div key={y.year} className="flex flex-wrap gap-x-4">
                    <span className="font-semibold">{y.year}</span>
                    <span className="tabular-nums">{money(y.total)}</span>
                    <span className="text-xs text-gray-400">
                      {ALL_SOURCES.filter((s) => y.sources[s]).map((s) => `${t(`pension.sources.${s}`)} ${money(y.sources[s]!)}`).join(" · ")}
                    </span>
                  </div>
                ))}
              </section>
            )}

            {data.entries.length > 0 && (
              <section className={`${CARD} divide-y divide-gray-100 dark:divide-slate-800`}>
                {data.entries.map((e) => (
                  <div key={e.id} className="py-2 flex flex-wrap items-center gap-x-4 text-sm">
                    <span className="w-24">{day(e.date)}</span>
                    <span>{t(`pension.kinds.${e.kind}`)}{e.source && ` · ${t(`pension.sources.${e.source}`)}`}</span>
                    <span className="text-gray-400">{name(e.compartment)}</span>
                    <span className="ml-auto tabular-nums text-gray-500">{num(e.quotas)}</span>
                    <span className="w-28 text-right tabular-nums font-medium">{money(e.amount)}</span>
                    <button
                      className="text-gray-300 hover:text-red-500"
                      title={t("common.delete")}
                      disabled={remove.pending}
                      onClick={() => { if (confirm(t("pension.deleteConfirm"))) remove.run(() => pensionService.deleteEntry(e.id)); }}
                    >
                      <Trash2 className="w-4 h-4" />
                    </button>
                  </div>
                ))}
                {remove.error && <p className="text-xs text-red-600 pt-2">{remove.error}</p>}
              </section>
            )}

            <section className={CARD}>
              <div className="flex flex-wrap items-center gap-3">
                <Button variant="secondary" size="sm" loading={refresh.pending} onClick={() => refresh.run(pensionService.refreshQuotes)}>
                  <RefreshCw className="w-3.5 h-3.5 mr-1.5" /> {t("pension.refresh")}
                </Button>
                {isSuperAdmin && (
                  <button className="text-sm text-gray-400 hover:underline" onClick={() => setShowManual((v) => !v)}>
                    {t("pension.manualQuote")}
                  </button>
                )}
                <span className="text-xs text-gray-400">{t("pension.quoteSource")}</span>
              </div>
              {failed.length > 0 && (
                <p className="text-xs text-red-600 mt-2">{t("pension.refreshFailed", { list: failed.map(name).join(", ") })}</p>
              )}
              {refresh.error && <p className="text-xs text-red-600 mt-2">{refresh.error}</p>}
              {showManual && <QuoteForm data={data} />}
            </section>
          </>
        )}
      </main>
    </>
  );
}
