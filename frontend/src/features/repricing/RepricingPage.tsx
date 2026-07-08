import { useState } from "react";
import { useTranslation } from "react-i18next";
import { Link } from "react-router-dom";
import { useDecidePrice, usePriceChanges, useQuarantine, useRules, useReviewSnapshot, type PriceChange } from "@/api/hooks";
import { RulesPanel } from "@/features/repricing/RulesPanel";
import { Dialog } from "@/components/ui/overlays";
import { Tabs } from "@/components/ui/overlays";
import { Badge, Button, Card, EmptyState, Field, Input, Notice, PageHeader, Table, Td, Th } from "@/components/ui/primitives";
import { ChangeStatusBadge } from "@/components/ui/status";
import { formatDateTime, formatMoney, formatPctDelta } from "@/lib/formatters";
import { num } from "@/lib/utils";
import { useAuthStore } from "@/stores/authStore";

function delta(change: PriceChange): number | null {
  const o = num(change.old_price);
  const n = num(change.new_price);
  return o && n ? ((n - o) / o) * 100 : null;
}

function OverrideDialog({ change, onClose }: { change: PriceChange; onClose: () => void }) {
  const { t } = useTranslation();
  const decide = useDecidePrice();
  const [reason, setReason] = useState("");
  return (
    <Dialog open onOpenChange={(o) => !o && onClose()} title={t("repricing.overrideTitle", "Price is below the margin floor")} description={`${change.sku}: ${formatMoney(change.new_price)}`}>
      <div className="space-y-3">
        <Notice tone="warning">{t("repricing.overrideHint", "Approving anyway is recorded in the audit log with your reason.")}</Notice>
        <Field label={t("repricing.reason", "Reason")}>
          <Input value={reason} onChange={(e) => setReason(e.target.value)} autoFocus />
        </Field>
        <div className="flex justify-end gap-2">
          <Button variant="outline" onClick={onClose}>{t("common.cancel", "Cancel")}</Button>
          <Button variant="destructive" disabled={!reason.trim() || decide.isPending} onClick={() => decide.mutate({ id: change.id, action: "approve", override: true, reason }, { onSuccess: onClose })}>
            {t("repricing.approveAnyway", "Approve anyway")}
          </Button>
        </div>
      </div>
    </Dialog>
  );
}

function QueueTab({ isAdmin }: { isAdmin: boolean }) {
  const { t } = useTranslation();
  const pending = usePriceChanges({ status: "PENDING_APPROVAL" });
  const decide = useDecidePrice();
  const [override, setOverride] = useState<PriceChange | null>(null);

  if (!pending.data?.results.length) {
    return <Card><EmptyState title={t("repricing.emptyQueue", "Nothing waiting for approval")} description={t("repricing.emptyQueueHint", "Proposals from the simulator, rules, AI advice and the Telegram bot land here.")} /></Card>;
  }
  return (
    <Card>
      <Table>
        <thead><tr><Th>{t("repricing.product", "Product")}</Th><Th className="text-right">{t("repricing.change", "Change")}</Th><Th>{t("repricing.source", "Source")}</Th><Th>{t("repricing.requested", "Requested")}</Th><Th /></tr></thead>
        <tbody>
          {pending.data.results.map((c) => {
            const d = delta(c);
            return (
              <tr key={c.id}>
                <Td>
                  <Link to={`/products/${c.product}`} className="font-medium hover:text-accent hover:underline">{c.product_title}</Link>
                  <div className="font-mono text-[11px] text-muted">{c.sku}</div>
                </Td>
                <Td className="text-right tabular-nums">
                  {formatMoney(c.old_price)} → <b>{formatMoney(c.new_price)}</b>
                  <div className={d !== null && d < 0 ? "text-[11px] text-bad" : "text-[11px] text-ok"}>{formatPctDelta(d)}</div>
                </Td>
                <Td><Badge>{c.source}</Badge>{c.reason ? <div className="mt-0.5 max-w-56 truncate text-[11px] text-muted" title={c.reason}>{c.reason}</div> : null}</Td>
                <Td className="text-muted">{c.requested_by_username || "—"}<div className="text-[11px]">{formatDateTime(c.created_at)}</div></Td>
                <Td className="text-right">
                  {isAdmin ? (
                    <span className="flex justify-end gap-1">
                      <Button size="sm" variant="outline" disabled={decide.isPending} onClick={() => decide.mutate({ id: c.id, action: "reject" })}>{t("repricing.reject", "Reject")}</Button>
                      <Button
                        size="sm"
                        disabled={decide.isPending}
                        onClick={() =>
                          decide.mutate({ id: c.id, action: "approve" }, { onError: (e) => (e as { code?: string }).code === "BELOW_MARGIN_FLOOR" && setOverride(c) })
                        }
                      >
                        {t("repricing.approve", "Approve")}
                      </Button>
                    </span>
                  ) : <span className="text-[11px] text-muted">{t("repricing.adminOnly", "Admin approves")}</span>}
                </Td>
              </tr>
            );
          })}
        </tbody>
      </Table>
      {override ? <OverrideDialog change={override} onClose={() => setOverride(null)} /> : null}
    </Card>
  );
}

function HistoryTab({ isAdmin }: { isAdmin: boolean }) {
  const { t } = useTranslation();
  const [page, setPage] = useState(1);
  const history = usePriceChanges({ page });
  const decide = useDecidePrice();
  const total = history.data ? Math.max(1, Math.ceil(history.data.count / 20)) : 1;
  return (
    <Card>
      {history.data?.results.length === 0 ? <EmptyState title={t("repricing.noHistory", "No price changes yet")} /> : (
        <Table>
          <thead><tr><Th>{t("repricing.when", "When")}</Th><Th>{t("repricing.product", "Product")}</Th><Th className="text-right">{t("repricing.change", "Change")}</Th><Th>{t("repricing.status", "Status")}</Th><Th>{t("repricing.decidedBy", "Decided by")}</Th><Th /></tr></thead>
          <tbody>
            {history.data?.results.map((c) => (
              <tr key={c.id}>
                <Td className="text-muted">{formatDateTime(c.created_at)}</Td>
                <Td><span className="font-mono text-[11px] text-muted">{c.sku}</span> {c.product_title}</Td>
                <Td className="text-right tabular-nums">{formatMoney(c.old_price)} → {formatMoney(c.new_price)}{c.margin_override ? <Badge tone="warning" className="ml-1">override</Badge> : null}</Td>
                <Td><ChangeStatusBadge status={c.status} /></Td>
                <Td className="text-muted">{c.decided_by_username || "—"}</Td>
                <Td className="text-right">
                  {isAdmin && c.status === "APPLIED" ? (
                    <Button size="sm" variant="ghost" disabled={decide.isPending} onClick={() => window.confirm(t("repricing.confirmRollback", "Restore the previous price?")) && decide.mutate({ id: c.id, action: "rollback" })}>
                      {t("repricing.rollback", "Roll back")}
                    </Button>
                  ) : null}
                </Td>
              </tr>
            ))}
          </tbody>
        </Table>
      )}
      {total > 1 ? (
        <div className="flex items-center justify-end gap-2 border-t border-line px-4 py-2 text-xs text-muted">
          <Button size="sm" variant="outline" disabled={page <= 1} onClick={() => setPage(page - 1)}>←</Button>
          <span className="tabular-nums">{page} / {total}</span>
          <Button size="sm" variant="outline" disabled={page >= total} onClick={() => setPage(page + 1)}>→</Button>
        </div>
      ) : null}
    </Card>
  );
}

function QuarantineTab({ isAdmin }: { isAdmin: boolean }) {
  const { t } = useTranslation();
  const held = useQuarantine();
  const review = useReviewSnapshot();
  if (!held.data?.results.length) {
    return <Card><EmptyState title={t("quarantine.empty", "No prices are held back")} description={t("quarantine.emptyHint", "A price far outside a listing's history is held here instead of raising an incident.")} /></Card>;
  }
  return (
    <Card>
      <Table>
        <thead><tr><Th>{t("repricing.product", "Product")}</Th><Th className="text-right">{t("product.price", "Price")}</Th><Th>{t("quarantine.reason", "Why it was held")}</Th><Th /></tr></thead>
        <tbody>
          {held.data.results.map((s) => (
            <tr key={s.id}>
              <Td><span className="font-mono text-[11px] text-muted">{s.product_sku}</span><div className="text-[11px] text-muted">{s.competitor_name}</div></Td>
              <Td className="text-right tabular-nums">{formatMoney(s.price)}</Td>
              <Td className="max-w-64 text-muted">{s.quarantine_reason}</Td>
              <Td className="text-right">
                {isAdmin ? (
                  <span className="flex justify-end gap-1">
                    <Button size="sm" variant="outline" disabled={review.isPending} onClick={() => review.mutate({ id: s.id, accept: false })}>{t("quarantine.reject", "Parsing error")}</Button>
                    <Button size="sm" disabled={review.isPending} onClick={() => review.mutate({ id: s.id, accept: true })}>{t("quarantine.accept", "Real price")}</Button>
                  </span>
                ) : null}
              </Td>
            </tr>
          ))}
        </tbody>
      </Table>
    </Card>
  );
}

export default function RepricingPage() {
  const { t } = useTranslation();
  const isAdmin = useAuthStore((s) => s.user?.role) === "ADMIN";
  const [tab, setTab] = useState("queue");
  const pending = usePriceChanges({ status: "PENDING_APPROVAL" });
  const rules = useRules();
  const held = useQuarantine();

  return (
    <div>
      <PageHeader title={t("repricing.title", "Repricing")} description={t("repricing.subtitle", "Every change to our prices goes through here, with who asked and who approved")} />
      <Tabs
        value={tab}
        onValueChange={setTab}
        items={[
          { value: "queue", label: t("repricing.queue", "Approval queue"), count: pending.data?.count },
          { value: "history", label: t("repricing.history", "History") },
          { value: "rules", label: t("repricing.rules", "Rules"), count: rules.data?.count },
          { value: "quarantine", label: t("repricing.quarantine", "Held prices"), count: held.data?.count },
        ]}
      />
      {tab === "queue" ? <QueueTab isAdmin={isAdmin} /> : null}
      {tab === "history" ? <HistoryTab isAdmin={isAdmin} /> : null}
      {tab === "rules" ? <RulesPanel isAdmin={isAdmin} /> : null}
      {tab === "quarantine" ? <QuarantineTab isAdmin={isAdmin} /> : null}
    </div>
  );
}
