import { api } from "./api";

export type Frequency = "MONTHLY" | "ANNUAL";
export type Payout = Frequency | "AT_MATURITY";

export interface DepositLock {
  id: number;
  amount: number;
  start_date: string;
  end_date: string;
  annual_rate: number;
  payout: Payout;
  redeemable: boolean;
  early_rate: number;
  status: "ACTIVE" | "MATURED" | "REDEEMED";
  closed_date: string | null;
  accrued_net: number;
  paid_net: number;
  deletable: boolean;
}

export interface DepositInterest {
  id: number;
  lock_id: number | null;
  period_start: string;
  period_end: string;
  gross: number;
  tax: number;
  stamp_duty: number;
  net: number;
  credited_on: string;
}

export interface Deposit {
  account_id: number;
  name: string;
  currency: string;
  free_balance: number;
  locked_balance: number;
  total_balance: number;
  settings: { frequency: Frequency; tax_rate: number; stamp_duty: boolean; accrual_start: string } | null;
  current_rate: number | null;
  rates: { valid_from: string; annual_rate: number }[];
  accrued_gross: number;
  accrued_net: number;
  locks: DepositLock[];
  interests: DepositInterest[];
}

export interface DepositSettingsBody {
  frequency: Frequency;
  tax_rate: number;
  stamp_duty: boolean;
  accrual_start?: string;
  annual_rate?: number;
  rate_from?: string;
}

export interface LockBody {
  amount: number;
  start_date: string;
  end_date: string;
  annual_rate: number;
  payout: Payout;
  redeemable: boolean;
  early_rate: number;
}

export const depositService = {
  list: async () => (await api.get<Deposit[]>("/deposits")).data,
  saveSettings: async (id: number, body: DepositSettingsBody) =>
    (await api.put<Deposit>(`/deposits/${id}/settings`, body)).data,
  deleteRate: async (id: number, validFrom: string) =>
    (await api.delete<Deposit>(`/deposits/${id}/rates/${validFrom}`)).data,
  move: async (id: number, amount: number, date: string) =>
    (await api.post<Deposit>(`/deposits/${id}/movements`, { amount, date })).data,
  createLock: async (id: number, body: LockBody) => (await api.post<Deposit>(`/deposits/${id}/locks`, body)).data,
  redeemLock: async (id: number, lockId: number, date: string) =>
    (await api.post<Deposit>(`/deposits/${id}/locks/${lockId}/redeem`, { date })).data,
  deleteLock: async (id: number, lockId: number) => (await api.delete<Deposit>(`/deposits/${id}/locks/${lockId}`)).data,
};
