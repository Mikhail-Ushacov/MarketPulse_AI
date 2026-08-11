import { useTranslation } from "react-i18next";
import { Link } from "react-router-dom";
import { useIncidents, useIncidentStats, useMarketIndex, useMetrics, usePriceChanges, useQuarantine } from "@/api/hooks";
import { WatchlistCard } from "@/features/overview/WatchlistCard";
import { Sparkline } from "@/components/ui/Sparkline";
import { Badge, Card, CardHeader, EmptyState, PageHeader, Skeleton, Stat } from "@/components/ui/primitives";
import { CircuitBadge, SeverityBadge } from "@/components/ui/status";
import { formatMoney, formatNumber, formatRelative } from "@/lib/formatters";
import { cn } from "@/lib/utils";

function cellTone(runs: number, ok: number): string {
  if (runs === 0) return "bg-surface-2";
  const ratio = ok / runs;
  if (ratio === 1) return "bg-ok/70";
  if (ratio >= 0.5) return "bg-warn/70";
  return "bg-bad/70";
}

export default function OverviewPage() {
  const { t } = useTranslation();
  const stats = useIncidentStats();
  const metrics = useMetrics();
  const pending = usePriceChanges({ status: "PENDING_APPROVAL" });
  const index = useMarketIndex();
  const quarantine = useQuarantine();
  const urgent = useIncidents({ status: "NEW", ordering: "-created_at" });

  const success = metrics.data?.scrapes["24h"]?.overall.success_rate;
  const openCircuits = metrics.data?.circuits.filter((c) => c.state !== "CLOSED") ?? [];

  return (
    <div>
      <PageHeader
        title={t("overview.title", "Overview")}
        description={t("overview.subtitle", "What changed in the market and what needs a decision")}
      />

      <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
        <Stat
          label={t("overview.openIncidents", "Open incidents")}
          value={stats.data ? formatNumber(stats.data.total_open) : <Skeleton className="h-7 w-10" />}
          hint={`${t("severity.CRITICAL", "critical")}: ${stats.data?.by_severity.CRITICAL ?? 0} · ${t("severity.HIGH", "high")}: ${stats.data?.by_severity.HIGH ?? 0}`}
        >
          <Sparkline values={metrics.data?.trends.incidents ?? []} tone="bad" label={t("overview.incidentTrend", "Incidents per day, 14 days")} />
        </Stat>
        <Stat
          label={t("overview.pending", "Awaiting price approval")}
          value={pending.data ? formatNumber(pending.data.count) : <Skeleton className="h-7 w-10" />}
          hint={<Link className="text-accent hover:underline" to="/repricing">{t("overview.review", "Review queue")}</Link>}
        />
        <Stat
          label={t("overview.marketIndex", "Market price index")}
          value={index.data?.overall != null ? index.data.overall.toFixed(1) : "—"}
          hint={t("overview.marketIndexHint", "100 = our prices equal the market median")}
        />
        <Stat
          label={t("overview.success", "Scrape success, 24 h")}
          value={success != null ? `${(success * 100).toFixed(1)}%` : "—"}
          hint={`${formatNumber(metrics.data?.scrapes["24h"]?.overall.runs)} ${t("overview.runs", "runs")}`}
        >
          <Sparkline values={metrics.data?.trends.runs ?? []} tone="ok" label={t("overview.runTrend", "Runs per day, 14 days")} />
        </Stat>
      </div>

      <div className="mt-4 grid gap-4 xl:grid-cols-3">
        <Card className="xl:col-span-2">
          <CardHeader
            title={t("overview.health", "Scraper health, last 24 hours")}
            description={t("overview.healthHint", "One cell per hour; red means most runs in that hour failed")}
          />
          <div className="space-y-1.5 p-4">
            {metrics.isLoading ? <Skeleton className="h-24 w-full" /> : null}
            {metrics.data?.heatmap.length === 0 ? (
              <EmptyState title={t("overview.noProfiles", "No scraper profiles yet")} description={t("overview.noProfilesHint", "Add one under Scrapers.")} />
            ) : null}
            {metrics.data?.heatmap.map((row) => (
              <div key={row.profile} className="flex items-center gap-3">
                <div className="w-36 shrink-0 truncate font-mono text-[11px] text-muted" title={row.profile}>
                  {row.profile}
                </div>
                <div className="grid flex-1 grid-cols-[repeat(24,minmax(0,1fr))] gap-0.5" role="img" aria-label={`${row.profile} health`}>
                  {row.cells.map((cell, i) => (
                    <div
                      key={i}
                      title={`${23 - i}h ago: ${cell.ok}/${cell.runs}`}
                      className={cn("h-5 rounded-[2px]", cellTone(cell.runs, cell.ok))}
                    />
                  ))}
                </div>
              </div>
            ))}
          </div>
        </Card>

        <Card>
          <CardHeader title={t("overview.attention", "Needs attention")} />
          <ul className="divide-y divide-line text-xs">
            {quarantine.data && quarantine.data.count > 0 ? (
              <li className="flex items-center justify-between px-4 py-2.5">
                <span>{t("overview.quarantine", "Prices held for review")}</span>
                <Badge tone="warning">{quarantine.data.count}</Badge>
              </li>
            ) : null}
            {openCircuits.map((c) => (
              <li key={c.profile} className="flex items-center justify-between gap-2 px-4 py-2.5">
                <span className="truncate font-mono text-[11px]">{c.profile}</span>
                <CircuitBadge state={c.state} />
              </li>
            ))}
            {metrics.data && metrics.data.queue.pending > 0 ? (
              <li className="flex items-center justify-between px-4 py-2.5">
                <span>{t("overview.queue", "Tasks in the queue")}</span>
                <Badge>{metrics.data.queue.pending}</Badge>
              </li>
            ) : null}
            {!quarantine.data?.count && openCircuits.length === 0 && !metrics.data?.queue.pending ? (
              <li className="px-4 py-6 text-center text-muted">{t("overview.allClear", "Nothing is waiting on you.")}</li>
            ) : null}
          </ul>
        </Card>
      </div>

      <div className="mt-4"><WatchlistCard /></div>

      <Card className="mt-4">
        <CardHeader
          title={t("overview.newIncidents", "New incidents")}
          actions={<Link className="text-xs text-accent hover:underline" to="/incidents">{t("overview.all", "All incidents")}</Link>}
        />
        {urgent.data?.results.length === 0 ? (
          <EmptyState title={t("overview.noIncidents", "No new incidents")} description={t("overview.noIncidentsHint", "Run a batch scrape or switch on a Chaos preset to see the pipeline react.")} />
        ) : (
          <ul className="divide-y divide-line">
            {urgent.data?.results.slice(0, 6).map((incident) => (
              <li key={incident.id}>
                <Link to={`/incidents?open=${incident.id}`} className="flex items-center gap-3 px-4 py-2.5 text-xs hover:bg-surface-2">
                  <SeverityBadge severity={incident.severity} />
                  <span className="w-28 shrink-0 truncate font-mono text-[11px] text-muted">{incident.product_sku}</span>
                  <span className="min-w-0 flex-1 truncate">{incident.title}</span>
                  <span className="hidden tabular-nums text-muted sm:block">{formatMoney(incident.competitor_price)}</span>
                  <span className="shrink-0 text-muted">{formatRelative(incident.created_at)}</span>
                </Link>
              </li>
            ))}
          </ul>
        )}
      </Card>
    </div>
  );
}
