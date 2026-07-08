import { useState } from "react";
import { useTranslation } from "react-i18next";
import { useBatch, useCompetitors, useLaunchBatch } from "@/api/hooks";
import { Dialog } from "@/components/ui/overlays";
import { Button, Field, Input, Notice, Select } from "@/components/ui/primitives";

export function BatchDialog({ onClose }: { onClose: () => void }) {
  const { t } = useTranslation();
  const competitors = useCompetitors();
  const launch = useLaunchBatch();
  const [scope, setScope] = useState("ALL");
  const [competitor, setCompetitor] = useState("");
  const [category, setCategory] = useState("");
  const [batchId, setBatchId] = useState<string | null>(null);
  const batch = useBatch(batchId);
  const data = batch.data ?? launch.data;

  return (
    <Dialog open onOpenChange={(o) => !o && onClose()} title={t("batch.title", "Batch scrape")} description={t("batch.hint", "Requests are spread across competitors so no single site is hit in a burst.")}>
      {!batchId ? (
        <form
          className="space-y-3"
          onSubmit={(e) => {
            e.preventDefault();
            launch.mutate(
              { scope, ...(scope === "COMPETITOR" ? { competitor } : {}), ...(scope === "CATEGORY" ? { category } : {}) },
              { onSuccess: (b) => setBatchId(b.id) },
            );
          }}
        >
          <Field label={t("batch.scope", "What to scrape")}>
            <Select className="w-full" value={scope} onChange={(e) => setScope(e.target.value)}>
              <option value="ALL">{t("batch.all", "All active listings")}</option>
              <option value="COMPETITOR">{t("batch.competitor", "One competitor")}</option>
              <option value="CATEGORY">{t("batch.category", "One product category")}</option>
            </Select>
          </Field>
          {scope === "COMPETITOR" ? (
            <Field label={t("listing.competitor", "Competitor")}>
              <Select className="w-full" value={competitor} onChange={(e) => setCompetitor(e.target.value)} required>
                <option value="">—</option>
                {competitors.data?.results.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
              </Select>
            </Field>
          ) : null}
          {scope === "CATEGORY" ? <Field label={t("products.category", "Category")}><Input value={category} onChange={(e) => setCategory(e.target.value)} required /></Field> : null}
          {launch.error ? <Notice tone="danger">{launch.error.message}</Notice> : null}
          <div className="flex justify-end gap-2">
            <Button variant="outline" onClick={onClose}>{t("common.cancel", "Cancel")}</Button>
            <Button type="submit" disabled={launch.isPending}>{t("batch.start", "Start")}</Button>
          </div>
        </form>
      ) : (
        <div className="space-y-3 text-xs">
          <div className="h-2 overflow-hidden rounded bg-surface-2" role="progressbar" aria-valuenow={data?.progress_pct ?? 0} aria-valuemin={0} aria-valuemax={100}>
            <div className="h-full bg-accent transition-all" style={{ width: `${data?.progress_pct ?? 0}%` }} />
          </div>
          <div className="flex justify-between text-muted">
            <span>{data?.finished ? t("batch.finished", "Finished") : t("batch.running", "Running…")}</span>
            <span className="tabular-nums">{Math.round(data?.progress_pct ?? 0)}% · {data?.total ?? 0}</span>
          </div>
          <ul className="flex flex-wrap gap-x-4 gap-y-1">
            {Object.entries(data?.counts ?? {}).map(([status, n]) => <li key={status}><span className="text-muted">{status.replace("_", " ").toLowerCase()}</span> <b className="tabular-nums">{n}</b></li>)}
          </ul>
          <div className="flex justify-end"><Button onClick={onClose}>{t("common.close", "Close")}</Button></div>
        </div>
      )}
    </Dialog>
  );
}
