import { Link } from "react-router-dom";
import {
  useHealthQuery,
  useIncidentsQuery,
  useIncidentStatsQuery,
  useProductsQuery,
  useScrapeRunsQuery,
} from "@/api/queries";
import { Badge, Card } from "@/components/ui/primitives";
import { formatDateTime, formatMoney, formatPctDelta } from "@/lib/formatters";

export function OverviewPage() {
  const { data: stats } = useIncidentStatsQuery();
  const { data: products } = useProductsQuery({ page: 1 });
  const { data: openIncidents } = useIncidentsQuery({ status: "NEW", page: 1 });
  const { data: runs } = useScrapeRunsQuery({ page: 1 });
  const { data: health } = useHealthQuery();

  const brokenRunsCount =
    runs?.results.filter((r) => r.status === "SELECTOR_BROKEN" || r.status === "FAILED").length ?? 0;

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-base font-semibold tracking-tight">Operations Overview</h1>
          <p className="text-xs text-zinc-500">
            Live database metrics across catalog pricing, CRM queue, and scraper health
          </p>
        </div>
      </div>

      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <Card className="p-4">
          <div className="text-[11px] font-medium text-zinc-500">Open CRM Incidents</div>
          <div className="mt-1 font-mono text-2xl font-semibold tabular-nums">
            {stats?.total_open ?? "—"}
          </div>
          <div className="mt-1 font-mono text-[11px] text-zinc-500">
            CRITICAL: {stats?.by_severity.CRITICAL ?? 0} · HIGH: {stats?.by_severity.HIGH ?? 0}
          </div>
        </Card>

        <Card className="p-4">
          <div className="text-[11px] font-medium text-zinc-500">Tracked Internal SKUs</div>
          <div className="mt-1 font-mono text-2xl font-semibold tabular-nums">
            {products?.count ?? "—"}
          </div>
          <div className="mt-1 text-[11px] text-zinc-500">Mapped to DemoShop listings</div>
        </Card>

        <Card className="p-4">
          <div className="text-[11px] font-medium text-zinc-500">Recent Scrape Runs</div>
          <div className="mt-1 font-mono text-2xl font-semibold tabular-nums">
            {runs?.count ?? "—"}
          </div>
          <div className="mt-1 font-mono text-[11px] text-zinc-500">
            Faults in latest page: {brokenRunsCount}
          </div>
        </Card>

        <Card className="p-4">
          <div className="text-[11px] font-medium text-zinc-500">Database Engine</div>
          <div className="mt-1 font-mono text-2xl font-semibold uppercase">
            {health?.database_vendor ?? "—"}
          </div>
          <div className="mt-1 font-mono text-[11px] text-zinc-500">
            journal_mode={health?.sqlite_journal_mode ?? "—"}
          </div>
        </Card>
      </div>

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
        <Card className="p-4 lg:col-span-2">
          <div className="mb-3 flex items-center justify-between">
            <h2 className="text-xs font-semibold uppercase tracking-wider text-zinc-500">
              Newest Unassigned Incidents
            </h2>
            <Link to="/incidents" className="text-xs font-medium text-zinc-700 underline">
              Open CRM Queue →
            </Link>
          </div>
          <div className="divide-y divide-zinc-100">
            {openIncidents?.results.length ? (
              openIncidents.results.slice(0, 6).map((inc) => (
                <div key={inc.id} className="flex items-center justify-between py-2.5 text-xs">
                  <div className="min-w-0 pr-4">
                    <div className="flex items-center gap-2">
                      <Badge
                        tone={
                          inc.severity === "CRITICAL"
                            ? "danger"
                            : inc.severity === "HIGH"
                              ? "warning"
                              : "neutral"
                        }
                      >
                        {inc.severity}
                      </Badge>
                      <span className="truncate font-medium text-zinc-900">{inc.title}</span>
                    </div>
                    <div className="mt-0.5 font-mono text-[11px] text-zinc-500">
                      {inc.competitor_name} · {formatDateTime(inc.created_at)}
                    </div>
                  </div>
                  <div className="text-right font-mono tabular-nums">
                    <div>{formatMoney(inc.competitor_price)}</div>
                    <div className="text-[11px] text-rose-600">
                      {formatPctDelta(inc.price_delta_pct)}
                    </div>
                  </div>
                </div>
              ))
            ) : (
              <p className="py-6 text-center text-xs text-zinc-500">
                No NEW incidents in queue.
              </p>
            )}
          </div>
        </Card>

        <Card className="p-4">
          <h2 className="mb-3 text-xs font-semibold uppercase tracking-wider text-zinc-500">
            External API Readiness
          </h2>
          <div className="space-y-2">
            {health
              ? Object.entries(health.integrations).map(([name, info]) => (
                  <div
                    key={name}
                    className="flex items-center justify-between rounded border border-zinc-100 px-2.5 py-2 text-xs"
                  >
                    <div>
                      <div className="font-mono font-medium">{name}</div>
                      {!info.configured ? (
                        <div className="font-mono text-[10px] text-zinc-500">
                          Missing: {info.missing_env_vars.join(", ")}
                        </div>
                      ) : null}
                    </div>
                    <Badge tone={info.configured ? "success" : "warning"}>
                      {info.configured ? "READY" : "UNSET"}
                    </Badge>
                  </div>
                ))
              : null}
          </div>
        </Card>
      </div>
    </div>
  );
}