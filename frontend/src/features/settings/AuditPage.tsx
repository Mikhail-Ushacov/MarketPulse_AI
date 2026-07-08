import { useState } from "react";
import { useTranslation } from "react-i18next";
import { useAudit } from "@/api/hooks";
import { Button, Card, EmptyState, Input, PageHeader, Skeleton, Table, Td, Th } from "@/components/ui/primitives";
import { useDebounced } from "@/hooks/useDebounced";
import { formatDateTime } from "@/lib/formatters";

export default function AuditPage() {
  const { t } = useTranslation();
  const [action, setAction] = useState("");
  const [page, setPage] = useState(1);
  const debounced = useDebounced(action, 300);
  const audit = useAudit({ action: debounced || undefined, page });

  return (
    <div>
      <PageHeader title={t("audit.title", "Audit log")} description={t("audit.subtitle", "Who changed what. Entries are append-only.")} />
      <Input className="mb-3 max-w-xs" placeholder={t("audit.filter", "Filter by action, e.g. price_change")} value={action} onChange={(e) => { setAction(e.target.value); setPage(1); }} aria-label={t("audit.filter", "Filter by action")} />
      <Card>
        {audit.isLoading ? <Skeleton className="m-4 h-32" /> : audit.data?.results.length === 0 ? <EmptyState title={t("audit.empty", "No matching events")} /> : (
          <Table>
            <thead><tr><Th>{t("audit.when", "When")}</Th><Th>{t("audit.actor", "Actor")}</Th><Th>{t("audit.action", "Action")}</Th><Th>{t("audit.target", "Target")}</Th><Th>{t("audit.details", "Details")}</Th></tr></thead>
            <tbody>
              {audit.data?.results.map((e) => (
                <tr key={e.id}>
                  <Td className="whitespace-nowrap text-muted">{formatDateTime(e.created_at)}</Td>
                  <Td>{e.actor_label}</Td>
                  <Td className="font-mono text-[11px]">{e.action}</Td>
                  <Td className="text-muted">{e.target_type}{e.target_id ? ` · ${e.target_id.slice(0, 8)}` : ""}</Td>
                  <Td className="max-w-xs truncate font-mono text-[11px] text-muted" title={JSON.stringify(e.metadata)}>{JSON.stringify(e.metadata)}</Td>
                </tr>
              ))}
            </tbody>
          </Table>
        )}
      </Card>
      <div className="mt-3 flex justify-end gap-2">
        <Button size="sm" variant="outline" disabled={page === 1} onClick={() => setPage((p) => p - 1)}>{t("common.prev", "Previous")}</Button>
        <Button size="sm" variant="outline" disabled={!audit.data?.next} onClick={() => setPage((p) => p + 1)}>{t("common.next", "Next")}</Button>
      </div>
    </div>
  );
}
