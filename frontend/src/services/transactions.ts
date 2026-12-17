import { api } from "./api";

export type AssetType = "STOCK" | "ETF" | "BOND" | "CRYPTO" | "COMMODITY" | "REIT";
export type Exchange = "MIL" | "EuroTLX" | "MOT" | "XETRA" | "NYSE" | "NASDAQ" | "CRYPTO" | "OTHER";
export type TransactionType = "BUY" | "SELL" | "DIVIDEND" | "COUPON" | "FEE" | "INTEREST";
export type AccountType = "BROKERAGE" | "BANK" | "CRYPTO" | "PENSION" | "DEPOSIT" | "OTHER";
export type BrokerFormat = "fineco" | "directa" | "degiro" | "ibkr";

export interface Asset {
  id: number;
  isin: string | null;
  wkn: string | null;
  symbol: string;
  yahoo_ticker: string | null;
  name: string;
  type: AssetType;
  exchange: Exchange;
  currency: string;
  sector: string | null;
}

export interface Account {
  id: number;
  name: string;
  type: AccountType;
  broker: string | null;
  url: string | null;
  currency: string;
  is_sostituto_imposta: boolean;
  is_foreign: boolean;
  coupon_auto_register: boolean;
  transaction_count: number;
  cash_balance: number | null;
  cash_balance_date: string | null;
  cash_balance_eur: number | null;
  cash_locked: number;
}

export interface AccountBalance {
  id: number;
  account_id: number;
  date: string;
  balance: number;
}

export interface Transaction {
  id: number;
  account_id: number;
  asset_id: number;
  type: TransactionType;
  date: string;
  quantity: number;
  price: number;
  price_currency: string;
  exchange_rate: number;
  fee: number;
  fee_currency: string;
  total_eur: number;
  notes: string | null;
  asset: Asset;
  /** Solo nella risposta alla creazione: prezzo riportato a quello di mercato */
  price_correction?: PriceCorrection | null;
}

export interface AssetLookup {
  source: "yahoo" | "borsaitaliana";
  isin: string | null;
  symbol: string;
  yahoo_ticker: string | null;
  name: string;
  type: AssetType;
  exchange: Exchange;
  exchange_label: string | null;
  currency: string | null;
  price: number | null;
}

export interface PdfNote {
  broker: string | null;
  type: TransactionType | null;
  date: string | null;
  isin: string | null;
  name: string | null;
  quantity: number | null;
  price: number | null;
  currency: string | null;
  amount: number | null;
  fee: number;
  total: number | null;
  reference: string | null;
  warnings: string[];
  asset: Asset | null;
  account_id: number | null;
}

export interface PriceCorrection {
  original_quantity: number;
  original_price: number;
  quantity: number;
  price: number;
  reference_price_eur: number;
  deviation_pct: number;
}

export interface TransactionCreate {
  account_id: number;
  asset_id: number;
  type: TransactionType;
  date: string;
  quantity: number;
  price: number;
  price_currency?: string;
  exchange_rate?: number;
  fee?: number;
  fee_currency?: string;
  notes?: string;
}

export interface ExchangeRate {
  from_currency: string;
  to_currency: string;
  rate: number;
  date: string;
}

export const transactionService = {
  async list(params?: {
    account_id?: number;
    type?: TransactionType;
    date_from?: string;
    date_to?: string;
    limit?: number;
    offset?: number;
  }): Promise<Transaction[]> {
    const { data } = await api.get<Transaction[]>("/transactions", { params });
    return data;
  },

  async create(body: TransactionCreate): Promise<Transaction> {
    const { data } = await api.post<Transaction>("/transactions", body);
    return data;
  },

  /** Legge una nota di eseguito PDF (il file non viene salvato) */
  async parsePdf(file: File): Promise<PdfNote> {
    const fd = new FormData();
    fd.append("file", file);
    const { data } = await api.post<PdfNote>("/transactions/parse-pdf", fd, {
      headers: { "Content-Type": "multipart/form-data" },
    });
    return data;
  },

  async update(id: number, body: Partial<TransactionCreate>): Promise<Transaction> {
    const { data } = await api.put<Transaction>(`/transactions/${id}`, body);
    return data;
  },

  async delete(id: number): Promise<void> {
    await api.delete(`/transactions/${id}`);
  },

  async importCsv(accountId: number, broker: BrokerFormat, file: File): Promise<Transaction[]> {
    const form = new FormData();
    form.append("account_id", String(accountId));
    form.append("broker", broker);
    form.append("file", file);
    const { data } = await api.post<Transaction[]>("/transactions/import-csv", form, {
      headers: { "Content-Type": "multipart/form-data" },
    });
    return data;
  },
};

export const fxService = {
  async getRate(fromCurrency: string, date?: string): Promise<ExchangeRate> {
    const { data } = await api.get<ExchangeRate>("/fx/rate", {
      params: { from_currency: fromCurrency, to_currency: "EUR", on_date: date },
    });
    return data;
  },
};

export const accountService = {
  async list(): Promise<Account[]> {
    const { data } = await api.get<Account[]>("/accounts");
    return data;
  },

  async create(body: { name: string; type?: AccountType; broker?: string; url?: string; currency?: string }): Promise<Account> {
    const { data } = await api.post<Account>("/accounts", body);
    return data;
  },

  async update(id: number, body: { name?: string; type?: AccountType; broker?: string; url?: string; currency?: string }): Promise<Account> {
    const { data } = await api.patch<Account>(`/accounts/${id}`, body);
    return data;
  },

  async delete(id: number): Promise<void> {
    await api.delete(`/accounts/${id}`);
  },

  async balances(id: number): Promise<AccountBalance[]> {
    const { data } = await api.get<AccountBalance[]>(`/accounts/${id}/balances`);
    return data;
  },

  async setBalance(id: number, body: { balance: number; date?: string }): Promise<AccountBalance> {
    const { data } = await api.post<AccountBalance>(`/accounts/${id}/balances`, body);
    return data;
  },

  async deleteBalance(id: number, balanceId: number): Promise<void> {
    await api.delete(`/accounts/${id}/balances/${balanceId}`);
  },
};

export const assetService = {
  async search(q: string): Promise<Asset[]> {
    const { data } = await api.get<Asset[]>("/assets/search", { params: { q } });
    return data;
  },

  async update(id: number, body: { yahoo_ticker?: string | null; symbol?: string; name?: string; exchange?: Exchange; isin?: string | null; wkn?: string | null }): Promise<Asset> {
    const { data } = await api.patch<Asset>(`/assets/${id}`, body);
    return data;
  },

  /** Dati online (Borsa Italiana, Yahoo) per creare un titolo non presente */
  async lookupOnline(q: string): Promise<AssetLookup[]> {
    const { data } = await api.get<AssetLookup[]>("/assets/online-lookup", { params: { q } });
    return data;
  },

  async create(body: { isin?: string; symbol: string; name: string; type: AssetType; exchange: Exchange; currency: string; yahoo_ticker?: string }): Promise<Asset> {
    const { data } = await api.post<Asset>("/assets", body);
    return data;
  },
};
