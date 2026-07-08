import { useTranslation } from "react-i18next";
import { useIncidents, useTransitionIncident } from "@/api/hooks";
import { Board } from "@/features/incidents/Board";
import { IncidentSheet } from "@/features/incidents/IncidentSheet";
import { useUrlState } from "@/hooks/useUrlState";
import { Button, Card, EmptyState, PageHeader, Select, Skeleton, Table, Td, Th } from "@/components/ui/primitives";
import { SeverityBadge } from "@/components/ui/status";
import { formatMoney, formatPctDelta, formatRelative } from "@/lib/formatters";

export default function IncidentsPage() {
  const { t } = useTranslation();
  const [view, setView] = useUrlState("view", "board");
  const [severity, setSeverity] = useUrlState("severity");
  const [open, setOpen] = useUrlState("open");
  const incidents = useIncidents({ severity: severity || undefined, ordering: "-created_at", page_size: 100 });
  const transition = useTransitionIncident();
  const items = incidents.data?.results ?? [];

  return (
    <div>
      <PageHeader
        title={t("incidents.title", "Incidents")}
        description={t("incidents.subtitle", "Drag a card to change its status, or open it for notes and AI advice")}
        actions={
          <>
            <Select value={severity} onChange={(e) => setSeverity(e.target.value)} aria-label={t("incidents.severity", "Severity")}>
              <option value="">{t("incidents.allSeverities", "All severities")}</option>
              {["CRITICAL", "HIGH", "MEDIUM", "LOW"].map((s) => <option key={s} value={s}>{t(`severity.${s}`, s.toLowerCase())}</option>)}
            </Select>
            <div className="flex rounded-md border border-line p-0.5">
              {["board", "table"].map((v) => (
                <Button key={v} size="sm" variant={view === v ? "default" : "ghost"} onClick={() => setView(v)}>{t(`incidents.view.${v}`, v)}</Button>
              ))}
            </div>
          </>
        }
      />

      {incidents.isLoading ? <Skeleton className="h-64 w-full" /> : items.length === 0 ? (
        <Card><EmptyState title={t("incidents.empty", "No incidents")} description={t("incidents.emptyHint", "They appear when a competitor changes price or stock, or a selector breaks.")} /></Card>
      ) : view === "board" ? (
        <Board incidents={items} onMove={(id, status) => transition.mutate({ id, status })} onOpen={setOpen} />
      ) : (
        <Card>
          <Table>
            <thead><tr><Th>{t("incidents.severity", "Severity")}</Th><Th>SKU</Th><Th>{t("incidents.what", "What happened")}</Th><Th className="text-right">{t("incident.theirs", "Competitor")}</Th><Th className="text-right">{t("incident.delta", "Change")}</Th><Th>{t("incidents.status", "Status")}</Th><Th>{t("incidents.age", "Age")}</Th></tr></thead>
            <tbody>
              {items.map((i) => (
                <tr key={i.id} className="cursor-pointer hover:bg-surface-2/60" onClick={() => setOpen(i.id)}>
                  <Td><SeverityBadge severity={i.severity} /></Td>
                  <Td className="font-mono text-[11px] text-muted">{i.product_sku}</Td>
                  <Td className="max-w-80 truncate">{i.title}</Td>
                  <Td className="text-right tabular-nums">{formatMoney(i.competitor_price)}</Td>
                  <Td className="text-right tabular-nums">{formatPctDelta(i.price_delta_pct)}</Td>
                  <Td>{t(`status.${i.status}`, i.status.replace("_", " ").toLowerCase())}</Td>
                  <Td className="text-muted">{formatRelative(i.created_at)}</Td>
                </tr>
              ))}
            </tbody>
          </Table>
        </Card>
      )}
      {open ? <IncidentSheet id={open} onClose={() => setOpen("")} /> : null}
    </div>
  );
}
