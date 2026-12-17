import { api } from "./api";

export type Compartment = "REDDITO" | "CRESCITA" | "MONETARIO_PLUS" | "SICUREZZA" | "TFR_SILENTE";
export type PensionKind = "CONTRIBUTION" | "WITHDRAWAL" | "SWITCH_IN" | "SWITCH_OUT" | "FEE" | "MORA";
export type PensionSource = "EMPLOYEE" | "EMPLOYER" | "TFR" | "VOLUNTARY" | "OTHER";

export interface PensionEntry {
  id: number;
  account_id: number;
  compartment: Compartment;
  date: string;
  kind: PensionKind;
  source: PensionSource | null;
  quotas: number;
  amount: number;
  notes: string | null;
  employee: number;
  employer: number;
  tfr: number;
  other: number;
  fees: number;
}

export interface ImportResult {
  rows: {
    competence: string;
    operation: string;
    compartment: Compartment;
    date: string;
    kind: PensionKind;
    quotas: number;
    amount: number;
    exists: boolean;
  }[];
  new: number;
  existing: number;
  skipped: number;
  overview?: PensionOverview;
}

export interface PensionOverview {
  value: number | null;
  paid: number;
  withdrawn: number;
  gain: number | null;
  xirr_pct: number | null;
  compartments: {
    compartment: Compartment;
    quotas: number;
    quote: number | null;
    quote_date: string | null;
    value: number | null;
    net_invested: number;
  }[];
  by_year: { year: number; total: number; sources: Partial<Record<PensionSource, number>> }[];
  history: { date: string; value: number; invested: number }[];
  available: { code: Compartment; name: string; quote: number | null; quote_date: string | null }[];
  entries: PensionEntry[];
  failed?: Compartment[];
}

export type PensionEntryBody =
  Omit<PensionEntry, "id" | "notes" | "employee" | "employer" | "tfr" | "other" | "fees"> & { notes?: string };

export const pensionService = {
  importFile: async (accountId: number, file: File, dryRun: boolean) => {
    const form = new FormData();
    form.append("account_id", String(accountId));
    form.append("dry_run", String(dryRun));
    form.append("file", file);
    return (await api.post<ImportResult>("/pension/import", form, {
      headers: { "Content-Type": "multipart/form-data" },
    })).data;
  },
  overview: async () => (await api.get<PensionOverview>("/pension")).data,
  addEntry: async (body: PensionEntryBody) => (await api.post<PensionOverview>("/pension/entries", body)).data,
  deleteEntry: async (id: number) => (await api.delete<PensionOverview>(`/pension/entries/${id}`)).data,
  refreshQuotes: async () => (await api.post<PensionOverview>("/pension/quotes/refresh")).data,
  setQuote: async (compartment: Compartment, month: string, value: number) =>
    (await api.post<PensionOverview>("/pension/quotes", { compartment, month, value })).data,
};
