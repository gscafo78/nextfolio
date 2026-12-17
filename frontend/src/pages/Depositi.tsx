import { useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { useTranslation } from "react-i18next";
import { Lock, Trash2 } from "lucide-react";
import { TopBar } from "@/components/layout/TopBar";
import { Button } from "@/components/ui/Button";
import { Input } from "@/components/ui/Input";
import { useZenMode } from "@/context/ThemeContext";
import { depositService, type Deposit, type Frequency, type Payout } from "@/services/deposits";
import { apiError, parseAmount, todayIso } from "@/utils/forms";

const SELECT = "px-3 py-2 border border-gray-300 dark:border-slate-600 dark:bg-slate-800 rounded-lg text-sm";
const CARD = "bg-white dark:bg-slate-900 rounded-xl border border-gray-200 dark:border-slate-700 p-4 md:p-5 space-y-4";

function useFormat(currency: string) {
  const { i18n } = useTranslation();
  const zen = useZenMode();
  return {
    money: (v: number) => (zen ? "•••••" : v.toLocaleString(i18n.language, { style: "currency", currency })),
    pct: (v: number) => `${(v * 100).toLocaleString(i18n.language, { maximumFractionDigits: 3 })}%`,
    day: (d: string) => new Date(d).toLocaleDateString(i18n.language),
  };
}

/** Mutazione che aggiorna la scheda e tutto ciò che mostra la liquidità. */
function useDepositAction(onDone?: () => void) {
  const { t } = useTranslation();
  const qc = useQueryClient();
  const [error, setError] = useState<string | null>(null);
  const mutation = useMutation({
    mutationFn: (run: () => Promise<Deposit>) => run(),
    onSuccess: () => {
      for (const key of ["deposits", "accounts", "account-balances", "portfolio-dashboard", "portfolio-summary", "xray", "allocation"]) {
        qc.invalidateQueries({ queryKey: [key] });
      }
      setError(null);
      onDone?.();
    },
    onError: (e) => setError(apiError(e, t("deposits.error"))),
  });
  return { run: mutation.mutate, pending: mutation.isPending, error };
}

function SettingsForm({ deposit, onDone }: { deposit: Deposit; onDone: () => void }) {
  const { t } = useTranslation();
  const cfg = deposit.settings;
  const [rate, setRate] = useState(deposit.current_rate != null ? String(+(deposit.current_rate * 100).toFixed(4)) : "");
  const [frequency, setFrequency] = useState<Frequency>(cfg?.frequency ?? "ANNUAL");
  const [tax, setTax] = useState(String(+((cfg?.tax_rate ?? 0.26) * 100).toFixed(2)));
  const [duty, setDuty] = useState(cfg?.stamp_duty ?? true);
  const [start, setStart] = useState(cfg?.accrual_start ?? todayIso());
  const [rateFrom, setRateFrom] = useState(todayIso());
  const { pct, day } = useFormat(deposit.currency);
  const { run, pending, error } = useDepositAction(onDone);
  const history = useDepositAction();
  useEffect(() => {
    if (deposit.current_rate != null) setRate(String(+(deposit.current_rate * 100).toFixed(4)));
  }, [deposit.current_rate]);
  const rateValue = parseAmount(rate) / 100;
  const valid = rateValue >= 0 && rateValue <= 1 && parseAmount(tax) >= 0 && parseAmount(tax) <= 100 && !!start;

  return (
    <div className="space-y-3">
    <form
      className="grid grid-cols-2 md:grid-cols-4 gap-3 items-end"
      onSubmit={(e) => {
        e.preventDefault();
        if (valid) {
          run(() => depositService.saveSettings(deposit.account_id, {
            frequency, tax_rate: parseAmount(tax) / 100, stamp_duty: duty, accrual_start: start, annual_rate: rateValue,
            // alla prima configurazione il tasso decorre dall'inizio del calcolo
            rate_from: cfg ? rateFrom || undefined : undefined,
          }));
        }
      }}
    >
      <Input label={t("deposits.grossRate")} inputMode="decimal" value={rate} onChange={(e) => setRate(e.target.value)} />
      {cfg && <Input label={t("deposits.validFrom")} type="date" value={rateFrom} onChange={(e) => setRateFrom(e.target.value)} />}
      <label className="flex flex-col gap-1 text-sm font-medium text-gray-700 dark:text-slate-300">
        {t("deposits.frequency")}
        <select className={SELECT} value={frequency} onChange={(e) => setFrequency(e.target.value as Frequency)}>
          <option value="MONTHLY">{t("deposits.payout.MONTHLY")}</option>
          <option value="ANNUAL">{t("deposits.payout.ANNUAL")}</option>
        </select>
      </label>
      <Input label={t("deposits.taxRate")} inputMode="decimal" value={tax} onChange={(e) => setTax(e.target.value)} />
      <Input label={t("deposits.accrualStart")} type="date" value={start} onChange={(e) => setStart(e.target.value)} />
      <label className="col-span-2 flex items-center gap-2 text-sm text-gray-700 dark:text-slate-300">
        <input type="checkbox" checked={duty} onChange={(e) => setDuty(e.target.checked)} />
        {t("deposits.stampDuty")}
      </label>
      <div className="col-span-2 flex justify-end">
        <Button type="submit" disabled={!valid} loading={pending}>{t("common.save")}</Button>
      </div>
      <p className="col-span-full text-xs text-gray-400">{t("deposits.settingsHint")}</p>
      {error && <p className="col-span-full text-xs text-red-600">{error}</p>}
    </form>
      {deposit.rates.length > 0 && (
        <div className="text-sm">
          <p className="text-xs text-gray-400 mb-1">{t("deposits.rateHistory")}</p>
          {deposit.rates.map((r) => (
            <div key={r.valid_from} className="flex items-center gap-4 py-1">
              <span className="w-28 text-gray-500">{day(r.valid_from)}</span>
              <span className="w-16 text-right font-medium tabular-nums">{pct(r.annual_rate)}</span>
              {r.valid_from > todayIso() && <span className="text-xs text-amber-600">{t("deposits.scheduled")}</span>}
              {deposit.rates.length > 1 && (
                <button
                  type="button"
                  className="text-gray-300 hover:text-red-500"
                  title={t("common.delete")}
                  disabled={history.pending}
                  onClick={() => {
                    if (confirm(t("deposits.deleteRateConfirm"))) {
                      history.run(() => depositService.deleteRate(deposit.account_id, r.valid_from));
                    }
                  }}
                >
                  <Trash2 className="w-3.5 h-3.5" />
                </button>
              )}
            </div>
          ))}
          {history.error && <p className="text-xs text-red-600">{history.error}</p>}
        </div>
      )}
    </div>
  );
}

function MovementForm({ deposit, onDone }: { deposit: Deposit; onDone: () => void }) {
  const { t } = useTranslation();
  const [amount, setAmount] = useState("");
  const [date, setDate] = useState(todayIso());
  const { run, pending, error } = useDepositAction(onDone);
  const value = parseAmount(amount);
  const send = (sign: 1 | -1) => run(() => depositService.move(deposit.account_id, sign * value, date));

  return (
    <div className="flex flex-wrap items-end gap-3">
      <Input label={t("deposits.amount")} inputMode="decimal" value={amount} onChange={(e) => setAmount(e.target.value)} />
      <Input label={t("common.date")} type="date" max={todayIso()} value={date} onChange={(e) => setDate(e.target.value)} />
      <Button disabled={!(value > 0)} loading={pending} onClick={() => send(1)}>{t("deposits.pay")}</Button>
      <Button variant="secondary" disabled={!(value > 0) || pending} onClick={() => send(-1)}>{t("deposits.withdraw")}</Button>
      {error && <p className="w-full text-xs text-red-600">{error}</p>}
    </div>
  );
}

function LockForm({ deposit, onDone }: { deposit: Deposit; onDone: () => void }) {
  const { t } = useTranslation();
  const [amount, setAmount] = useState("");
  const [start, setStart] = useState(todayIso());
  const [end, setEnd] = useState("");
  const [rate, setRate] = useState("");
  const [payout, setPayout] = useState<Payout>("AT_MATURITY");
  const [redeemable, setRedeemable] = useState(false);
  const [early, setEarly] = useState("0");
  const { run, pending, error } = useDepositAction(onDone);
  const valid = parseAmount(amount) > 0 && parseAmount(rate) >= 0 && !!end && end > start
    && (!redeemable || parseAmount(early) >= 0);

  return (
    <form
      className="grid grid-cols-2 md:grid-cols-4 gap-3 items-end"
      onSubmit={(e) => {
        e.preventDefault();
        if (valid) {
          run(() => depositService.createLock(deposit.account_id, {
            amount: parseAmount(amount), start_date: start, end_date: end, annual_rate: parseAmount(rate) / 100,
            payout, redeemable, early_rate: redeemable ? parseAmount(early) / 100 : 0,
          }));
        }
      }}
    >
      <Input label={t("deposits.amount")} inputMode="decimal" value={amount} onChange={(e) => setAmount(e.target.value)} />
      <Input label={t("deposits.startDate")} type="date" max={todayIso()} value={start} onChange={(e) => setStart(e.target.value)} />
      <Input label={t("deposits.endDate")} type="date" min={start} value={end} onChange={(e) => setEnd(e.target.value)} />
      <Input label={t("deposits.grossRate")} inputMode="decimal" value={rate} onChange={(e) => setRate(e.target.value)} />
      <label className="flex flex-col gap-1 text-sm font-medium text-gray-700 dark:text-slate-300">
        {t("deposits.frequency")}
        <select className={SELECT} value={payout} onChange={(e) => setPayout(e.target.value as Payout)}>
          {(["AT_MATURITY", "MONTHLY", "ANNUAL"] as const).map((p) => (
            <option key={p} value={p}>{t(`deposits.payout.${p}`)}</option>
          ))}
        </select>
      </label>
      <label className="flex items-center gap-2 text-sm text-gray-700 dark:text-slate-300 pb-2">
        <input type="checkbox" checked={redeemable} onChange={(e) => setRedeemable(e.target.checked)} />
        {t("deposits.redeemable")}
      </label>
      {redeemable ? (
        <Input label={t("deposits.earlyRate")} inputMode="decimal" value={early} onChange={(e) => setEarly(e.target.value)} />
      ) : <span />}
      <div className="flex justify-end">
        <Button type="submit" disabled={!valid} loading={pending}>{t("deposits.lockFunds")}</Button>
      </div>
      {error && <p className="col-span-full text-xs text-red-600">{error}</p>}
    </form>
  );
}

function DepositCard({ deposit }: { deposit: Deposit }) {
  const { t } = useTranslation();
  const { money, pct, day } = useFormat(deposit.currency);
  const [panel, setPanel] = useState<"settings" | "movement" | "lock" | null>(null);
  const [showInterests, setShowInterests] = useState(false);
  const { run, pending, error } = useDepositAction();
  const close = () => setPanel(null);
  const open = deposit.settings ? panel : "settings";

  const redeem = (lockId: number) => {
    if (confirm(t("deposits.redeemConfirm"))) run(() => depositService.redeemLock(deposit.account_id, lockId, todayIso()));
  };
  const remove = (lockId: number) => {
    if (confirm(t("deposits.deleteConfirm"))) run(() => depositService.deleteLock(deposit.account_id, lockId));
  };

  const stats = [
    [t("deposits.total"), money(deposit.total_balance)],
    [t("deposits.free"), money(deposit.free_balance)],
    [t("deposits.locked"), money(deposit.locked_balance)],
    [t("deposits.accrued"), money(deposit.accrued_net)],
  ];

  return (
    <section className={CARD}>
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h2 className="text-base font-semibold text-gray-900 dark:text-slate-100">{deposit.name}</h2>
        {deposit.settings && deposit.current_rate != null && (
          <p className="text-sm text-gray-400">
            {pct(deposit.current_rate)} {t("deposits.gross")} · {t(`deposits.payout.${deposit.settings.frequency}`)}
          </p>
        )}
      </div>

      <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
        {stats.map(([label, value]) => (
          <div key={label}>
            <p className="text-xs text-gray-400">{label}</p>
            <p className="text-lg font-semibold tabular-nums text-gray-900 dark:text-slate-100">{value}</p>
          </div>
        ))}
      </div>

      {deposit.settings && (
        <div className="flex flex-wrap gap-2">
          {(["movement", "lock", "settings"] as const).map((p) => (
            <Button key={p} size="sm" variant={panel === p ? "primary" : "secondary"} onClick={() => setPanel(panel === p ? null : p)}>
              {t(`deposits.actions.${p}`)}
            </Button>
          ))}
        </div>
      )}
      {!deposit.settings && <p className="text-sm text-amber-700">{t("deposits.configureFirst")}</p>}
      {open === "settings" && <SettingsForm deposit={deposit} onDone={close} />}
      {open === "movement" && <MovementForm deposit={deposit} onDone={close} />}
      {open === "lock" && <LockForm deposit={deposit} onDone={close} />}
      {error && <p className="text-xs text-red-600">{error}</p>}

      {deposit.locks.length > 0 && (
        <div className="divide-y divide-gray-100 dark:divide-slate-800">
          {deposit.locks.map((lk) => (
            <div key={lk.id} className="py-2 flex flex-wrap items-center gap-x-4 gap-y-1 text-sm">
              <Lock className="w-4 h-4 text-gray-400" />
              <span className="font-semibold tabular-nums">{money(lk.amount)}</span>
              <span className="text-gray-500">{day(lk.start_date)} → {day(lk.end_date)}</span>
              <span className="text-gray-500">{pct(lk.annual_rate)} · {t(`deposits.payout.${lk.payout}`)}</span>
              <span className="text-gray-400 text-xs">
                {t("deposits.paid")} {money(lk.paid_net)}
                {lk.status === "ACTIVE" && ` · ${t("deposits.accrued")} ${money(lk.accrued_net)}`}
              </span>
              <span className="ml-auto flex items-center gap-2">
                {lk.status !== "ACTIVE" && (
                  <span className="text-xs text-gray-400">
                    {t(`deposits.status.${lk.status}`)} {lk.closed_date && day(lk.closed_date)}
                  </span>
                )}
                {lk.status === "ACTIVE" && lk.redeemable && (
                  <Button size="sm" variant="secondary" disabled={pending} onClick={() => redeem(lk.id)}>
                    {t("deposits.redeem", { rate: pct(lk.early_rate) })}
                  </Button>
                )}
                {lk.deletable && (
                  <button className="text-gray-300 hover:text-red-500" title={t("common.delete")} onClick={() => remove(lk.id)}>
                    <Trash2 className="w-4 h-4" />
                  </button>
                )}
              </span>
            </div>
          ))}
        </div>
      )}

      {deposit.interests.length > 0 && (
        <div>
          <button className="text-sm text-brand-600 hover:underline" onClick={() => setShowInterests((v) => !v)}>
            {t("deposits.history", { count: deposit.interests.length })}
          </button>
          {showInterests && (
            <div className="overflow-x-auto mt-2">
              <table className="w-full text-xs tabular-nums">
                <thead className="text-gray-400">
                  <tr>
                    <th className="text-left font-medium py-1">{t("deposits.period")}</th>
                    <th className="text-right font-medium">{t("deposits.gross")}</th>
                    <th className="text-right font-medium">{t("deposits.tax")}</th>
                    <th className="text-right font-medium">{t("deposits.duty")}</th>
                    <th className="text-right font-medium">{t("deposits.net")}</th>
                  </tr>
                </thead>
                <tbody>
                  {deposit.interests.map((i) => (
                    <tr key={i.id} className="border-t border-gray-100 dark:border-slate-800">
                      <td className="py-1">{day(i.period_start)} – {day(i.period_end)}{i.lock_id ? " 🔒" : ""}</td>
                      <td className="text-right">{money(i.gross)}</td>
                      <td className="text-right">{money(i.tax)}</td>
                      <td className="text-right">{money(i.stamp_duty)}</td>
                      <td className="text-right font-semibold">{money(i.net)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      )}
    </section>
  );
}

export function Depositi() {
  const { t } = useTranslation();
  const { data = [], isLoading, isError } = useQuery({ queryKey: ["deposits"], queryFn: depositService.list });

  return (
    <>
      <TopBar title={t("deposits.title")} />
      <main className="flex-1 p-4 md:p-6 max-w-4xl space-y-4">
        {isLoading && <p className="text-sm text-gray-400">{t("common.loading")}</p>}
        {isError && <p className="text-sm text-red-600">{t("deposits.error")}</p>}
        {!isLoading && !isError && data.length === 0 && (
          <div className={CARD}>
            <p className="text-sm text-gray-500">{t("deposits.empty")}</p>
            <Link to="/impostazioni" className="text-sm text-brand-600 hover:underline">{t("deposits.createAccount")}</Link>
          </div>
        )}
        {data.map((d) => <DepositCard key={d.account_id} deposit={d} />)}
      </main>
    </>
  );
}
