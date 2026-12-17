/** Data locale di oggi in formato YYYY-MM-DD. */
export const todayIso = () => new Date().toLocaleDateString("en-CA");

/** "1.234,56" o "1234.56" → numero; NaN se non valido. */
export function parseAmount(value: string): number {
  const s = value.trim().replace(/\s/g, "");
  if (!s) return NaN;
  return Number(s.includes(",") ? s.replace(/\./g, "").replace(",", ".") : s);
}

export const apiError = (e: unknown, fallback: string): string => {
  const detail = (e as { response?: { data?: { detail?: unknown } } })?.response?.data?.detail;
  return typeof detail === "string" ? detail : fallback;
};
