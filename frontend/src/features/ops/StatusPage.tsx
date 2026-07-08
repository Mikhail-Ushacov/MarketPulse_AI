import { useTranslation } from "react-i18next";
import { usePublicStatus } from "@/api/hooks";
import { Badge, Card, Skeleton } from "@/components/ui/primitives";
import { cn } from "@/lib/utils";

const OVERALL = {
  operational: { tone: "success", text: "All systems operational" },
  degraded: { tone: "warning", text: "Some sources are degraded" },
  major_outage: { tone: "danger", text: "Major outage" },
} as const;

/** Public page: no login, no internal identifiers. Uptime comes from real scrape runs. */
export default function StatusPage() {
  const { t } = useTranslation();
  const status = usePublicStatus();
  const data = status.data;
  const overall = data ? OVERALL[data.overall] : null;

  return (
    <div className="mx-auto max-w-3xl px-4 py-10">
      <h1 className="text-lg font-semibold tracking-tight">MarketPulse {t("status.title", "status")}</h1>
      {status.isLoading ? <Skeleton className="mt-6 h-40 w-full" /> : null}
      {status.error ? <p className="mt-6 text-sm text-bad">{t("status.unavailable", "Status is temporarily unavailable.")}</p> : null}
      {overall ? (
        <Card className="mt-6 flex items-center gap-3 p-4">
          <Badge tone={overall.tone}>{data?.overall.replace("_", " ")}</Badge>
          <span className="text-sm font-medium">{t(`status.overall.${data?.overall}`, overall.text)}</span>
        </Card>
      ) : null}
      <div className="mt-4 space-y-3">
        {data?.profiles.map((p) => (
          <Card key={p.slug} className="p-4">
            <div className="flex items-center justify-between gap-3">
              <div>
                <div className="text-sm font-medium">{p.competitor}</div>
                <div className="text-[11px] text-muted">{p.engine.replace("_", " + ").toLowerCase()}</div>
              </div>
              <div className="text-right">
                <div className="text-sm font-semibold tabular-nums">{p.uptime_pct === null ? "—" : `${p.uptime_pct}%`}</div>
                <div className="text-[11px] text-muted">{t("status.uptime", "{{n}}-day uptime", { n: data.window_days })}</div>
              </div>
            </div>
            <div className="mt-3 flex gap-px" role="img" aria-label={`${p.competitor} ${data.window_days} days`}>
              {p.days.map((d) => (
                <div
                  key={d.date}
                  title={`${d.date}: ${d.up}/${d.total}`}
                  className={cn("h-7 flex-1 rounded-[2px]", d.total === 0 ? "bg-surface-2" : d.up === d.total ? "bg-ok/70" : d.up / d.total >= 0.5 ? "bg-warn/70" : "bg-bad/70")}
                />
              ))}
            </div>
          </Card>
        ))}
      </div>
    </div>
  );
}
