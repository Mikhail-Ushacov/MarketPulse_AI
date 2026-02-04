/**
 * Deterministic tabular formatters for prices, percentage deltas, and UTC timestamps.
 */

export function formatMoney(value: string | number | null | undefined, currency = "UAH"): string {
  if (value === null || value === undefined || value === "") {
    return "—";
  }
  const numeric = typeof value === "string" ? Number.parseFloat(value) : value;
  if (!Number.isFinite(numeric)) {
    return "—";
  }
  const formatted = new Intl.NumberFormat("uk-UA", {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  }).format(numeric);
  return `${formatted} ${currency}`;
}

export function formatPctDelta(value: number | string | null | undefined): string {
  if (value === null || value === undefined || value === "") {
    return "—";
  }
  const numeric = typeof value === "string" ? Number.parseFloat(value) : value;
  if (!Number.isFinite(numeric)) {
    return "—";
  }
  const sign = numeric > 0 ? "+" : "";
  return `${sign}${numeric.toFixed(2)}%`;
}

export function formatDateTime(iso: string | null | undefined): string {
  if (!iso) {
    return "—";
  }
  const dt = new Date(iso);
  if (Number.isNaN(dt.getTime())) {
    return "—";
  }
  return dt.toISOString().replace("T", " ").slice(0, 16) + " UTC";
}