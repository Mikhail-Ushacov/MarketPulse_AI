import { useQueries } from "@tanstack/react-query";
import { CartesianGrid, Legend, Line, LineChart, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { useTranslation } from "react-i18next";
import { get } from "@/api/client";
import type { ListingSummary, Snapshot } from "@/api/hooks";
import { Skeleton } from "@/components/ui/primitives";
import { formatDay, formatMoney } from "@/lib/formatters";
import { num } from "@/lib/utils";

const SERIES_COLOURS = ["#2563eb", "#d97706", "#059669", "#db2777", "#7c3aed", "#0891b2"];

interface Props {
  listings: ListingSummary[];
  ourPrice: number;
  floor: number;
  currency: string;
}

/** One line per competitor, our current price as a dashed line, margin floor as a red guide. */
export function PriceChart({ listings, ourPrice, floor, currency }: Props) {
  const { t } = useTranslation();
  const results = useQueries({
    queries: listings.map((l) => ({
      queryKey: ["snapshots", l.id],
      queryFn: () => get<Snapshot[]>(`/api/v1/catalog/listings/${l.id}/snapshots/`),
    })),
  });

  if (results.some((r) => r.isLoading)) return <Skeleton className="h-72 w-full" />;

  const names = listings.map((l, i) => `${l.competitor_name}${listings.filter((x) => x.competitor === l.competitor).length > 1 ? ` #${i + 1}` : ""}`);
  const byDay = new Map<string, Record<string, number | string>>();
  results.forEach((result, idx) => {
    const name = names[idx] ?? `#${idx}`;
    for (const snap of result.data ?? []) {
      if (snap.quarantine_state === "PENDING" || snap.quarantine_state === "REJECTED") continue;
      const day = snap.scraped_at.slice(0, 10);
      const row = byDay.get(day) ?? { day };
      // The API returns newest first, so the first value written for a day is its latest.
      if (!(name in row)) row[name] = num(snap.price) ?? 0;
      byDay.set(day, row);
    }
  });
  const data = [...byDay.values()].sort((a, b) => String(a.day).localeCompare(String(b.day)));

  if (data.length < 2) {
    return <p className="py-16 text-center text-xs text-muted">{t("chart.noHistory", "Not enough observations yet. Run a scrape to build a history.")}</p>;
  }

  return (
    <div className="h-72" role="img" aria-label={t("chart.label", "Competitor price history")}>
      <ResponsiveContainer width="100%" height="100%">
        <LineChart data={data} margin={{ top: 8, right: 12, bottom: 0, left: 0 }}>
          <CartesianGrid stroke="var(--line)" vertical={false} />
          <XAxis dataKey="day" tickFormatter={(d: string) => formatDay(d)} tick={{ fontSize: 11, fill: "var(--muted)" }} stroke="var(--line)" />
          <YAxis domain={["auto", "auto"]} width={64} tick={{ fontSize: 11, fill: "var(--muted)" }} stroke="var(--line)" tickFormatter={(v: number) => v.toLocaleString()} />
          <Tooltip
            contentStyle={{ background: "var(--surface)", border: "1px solid var(--line)", borderRadius: 6, fontSize: 12 }}
            labelFormatter={(d) => formatDay(String(d))}
            formatter={(value) => formatMoney(Number(value), currency)}
          />
          <Legend wrapperStyle={{ fontSize: 11 }} />
          {names.map((name, i) => (
            <Line key={name} dataKey={name} stroke={SERIES_COLOURS[i % SERIES_COLOURS.length]} dot={false} strokeWidth={1.75} connectNulls isAnimationActive={false} />
          ))}
          <ReferenceLine y={ourPrice} stroke="var(--fg)" strokeDasharray="5 4" label={{ value: t("chart.ours", "Our price"), position: "insideTopRight", fontSize: 11, fill: "var(--fg)" }} />
          <ReferenceLine y={floor} stroke="var(--bad)" strokeDasharray="2 3" label={{ value: t("chart.floor", "Margin floor"), position: "insideBottomRight", fontSize: 11, fill: "var(--bad)" }} />
        </LineChart>
      </ResponsiveContainer>
    </div>
  );
}
