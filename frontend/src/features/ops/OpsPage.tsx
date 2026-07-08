import { useState } from "react";
import { useTranslation } from "react-i18next";
import { Bar, BarChart, CartesianGrid, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { useMetrics, type LatencyBucket } from "@/api/hooks";
import { Tabs } from "@/components/ui/overlays";
import { Badge, Card, CardHeader, EmptyState, PageHeader, Skeleton, Stat, Table, Td, Th } from "@/components/ui/primitives";
import { CircuitBadge } from "@/components/ui/status";
import { formatDuration, formatRelative } from "@/lib/formatters";

const pct = (v: number | null) => (v === null ? "—" : `${(v * 100).toFixed(1)}%`);

export default function OpsPage() {
  const { t } = useTranslation();
  const metrics = useMetrics();
  const [window, setWindow] = useState("24h");
  const data = metrics.data;
  const bucket = data?.scrapes[window];

  const rows: [string, LatencyBucket][] = Object.entries(bucket?.by_profile ?? {});
  const chart = rows.map(([name, b]) => ({ name, p50: b.p50_ms ?? 0, p95: b.p95_ms ?? 0, p99: b.p99_ms ?? 0 }));

  if (metrics.isLoading) return <Skeleton className="h-64 w-full" />;

  return (
    <div className="space-y-4">
      <PageHeader title={t("ops.title", "Metrics")} description={t("ops.subtitle", "Latency percentiles, queue depth and delivery health. Refreshes every 5 seconds.")} />

      <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
        <Stat label={t("ops.queue", "Queued tasks")} value={data?.queue.pending ?? "—"} hint={`${data?.queue.scheduled ?? 0} ${t("ops.scheduled", "scheduled")}`} />
        <Stat label={t("ops.success", "Success rate")} value={pct(bucket?.overall.success_rate ?? null)} hint={`${bucket?.overall.runs ?? 0} ${t("overview.runs", "runs")}`} />
        <Stat label="p95" value={formatDuration(bucket?.overall.p95_ms)} hint={`p50 ${formatDuration(bucket?.overall.p50_ms)} · p99 ${formatDuration(bucket?.overall.p99_ms)}`} />
        <Stat label={t("ops.held", "Held prices")} value={data?.quarantine_pending ?? 0} hint={t("ops.heldHint", "waiting for review")} />
      </div>

      <Card>
        <CardHeader title={t("ops.latency", "Scrape latency by profile")} actions={<Tabs value={window} onValueChange={setWindow} items={["1h", "24h", "7d"].map((w) => ({ value: w, label: w }))} />} />
        <div className="p-4">
          {chart.length === 0 ? <EmptyState title={t("ops.noRuns", "No runs in this window")} /> : (
            <div className="h-64" role="img" aria-label={t("ops.latency", "Scrape latency by profile")}>
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={chart} margin={{ left: 0, right: 8, top: 8 }}>
                  <CartesianGrid stroke="var(--line)" vertical={false} />
                  <XAxis dataKey="name" tick={{ fontSize: 11, fill: "var(--muted)" }} stroke="var(--line)" />
                  <YAxis tick={{ fontSize: 11, fill: "var(--muted)" }} stroke="var(--line)" unit=" ms" width={64} />
                  <Tooltip contentStyle={{ background: "var(--surface)", border: "1px solid var(--line)", borderRadius: 6, fontSize: 12 }} />
                  <Legend wrapperStyle={{ fontSize: 11 }} />
                  <Bar dataKey="p50" fill="#2563eb" radius={[2, 2, 0, 0]} />
                  <Bar dataKey="p95" fill="#d97706" radius={[2, 2, 0, 0]} />
                  <Bar dataKey="p99" fill="#dc2626" radius={[2, 2, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          )}
        </div>
      </Card>

      <div className="grid gap-4 xl:grid-cols-2">
        <Card>
          <CardHeader title={t("ops.circuits", "Circuit breakers")} />
          <Table>
            <thead><tr><Th>{t("profiles.profile", "Profile")}</Th><Th>{t("profiles.circuit", "State")}</Th><Th className="text-right">{t("profiles.failures", "Failures")}</Th><Th>{t("ops.opened", "Opened")}</Th></tr></thead>
            <tbody>
              {data?.circuits.map((c) => (
                <tr key={c.profile}><Td className="font-mono text-[11px]">{c.profile}</Td><Td><CircuitBadge state={c.state} /></Td><Td className="text-right tabular-nums">{c.consecutive_failures}</Td><Td className="text-muted">{c.opened_at ? formatRelative(c.opened_at) : "—"}</Td></tr>
              ))}
            </tbody>
          </Table>
        </Card>

        <Card>
          <CardHeader title={t("ops.deliveries", "Outbound deliveries, 24 h")} />
          {Object.keys(data?.deliveries ?? {}).length === 0 ? <EmptyState title={t("ops.noDeliveries", "Nothing was sent")} /> : (
            <Table>
              <thead><tr><Th>{t("ops.provider", "Provider")}</Th><Th className="text-right">{t("ops.sent", "Sent")}</Th><Th className="text-right">{t("ops.failed", "Failed")}</Th><Th className="text-right">p95</Th></tr></thead>
              <tbody>
                {Object.entries(data?.deliveries ?? {}).map(([provider, d]) => (
                  <tr key={provider}><Td>{provider.replace("_", " ").toLowerCase()}</Td><Td className="text-right tabular-nums">{d.total}</Td><Td className="text-right tabular-nums">{d.failed ? <Badge tone="danger">{d.failed}</Badge> : 0}</Td><Td className="text-right tabular-nums">{formatDuration(d.p95_ms)}</Td></tr>
                ))}
              </tbody>
            </Table>
          )}
        </Card>
      </div>
    </div>
  );
}
