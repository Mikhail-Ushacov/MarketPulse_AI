import { Download } from "lucide-react";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { toast } from "sonner";
import { download } from "@/api/client";
import { useCommitImport, useUploadImport, type ImportJob } from "@/api/hooks";
import { Dialog } from "@/components/ui/overlays";
import { Badge, Button, Notice, Table, Td, Th } from "@/components/ui/primitives";

interface RowError {
  row: number;
  field: string;
  message: string;
}

export function ImportDialog({ onClose }: { onClose: () => void }) {
  const { t } = useTranslation();
  const upload = useUploadImport();
  const commit = useCommitImport();
  const [job, setJob] = useState<ImportJob | null>(null);
  const errors = (job?.errors ?? []) as RowError[];
  const done = job?.status === "COMMITTED";

  return (
    <Dialog open onOpenChange={(open) => !open && onClose()} title={t("import.title", "Import products")} description={t("import.hint", "CSV (UTF-8 or Windows-1251) or XLSX. Nothing is saved until you confirm.")} className="max-w-2xl">
      <div className="space-y-4">
        {!job ? (
          <>
            <label className="flex cursor-pointer flex-col items-center gap-2 rounded-lg border border-dashed border-line px-4 py-8 text-center text-xs text-muted hover:border-accent">
              <span className="font-medium text-fg">{t("import.drop", "Choose a .csv or .xlsx file")}</span>
              <span>sku, title, category, our_price, cost_price {t("import.optional", "(optional: currency, min_margin_pct)")}</span>
              <input
                type="file"
                accept=".csv,.xlsx"
                className="sr-only"
                onChange={(e) => {
                  const file = e.target.files?.[0];
                  if (file) upload.mutate(file, { onSuccess: setJob });
                }}
              />
            </label>
            {upload.isPending ? <p className="text-xs text-muted">{t("import.checking", "Checking rows…")}</p> : null}
            {upload.error ? <Notice tone="danger">{upload.error.message}</Notice> : null}
            <Button variant="ghost" size="sm" onClick={() => void download("/api/v1/catalog/imports/template/", "products-template.csv").catch((e: Error) => toast.error(e.message))}>
              <Download className="h-3.5 w-3.5" />
              {t("import.template", "Download template")}
            </Button>
          </>
        ) : (
          <>
            <div className="flex flex-wrap items-center gap-2 text-xs">
              <span className="font-medium">{job.filename}</span>
              <Badge>{job.total_rows} {t("import.rows", "rows")}</Badge>
              <Badge tone="success">{job.to_create} {t("import.new", "new")}</Badge>
              <Badge tone="accent">{job.to_update} {t("import.update", "updated")}</Badge>
              {errors.length ? <Badge tone="danger">{errors.length} {t("import.errors", "errors")}</Badge> : null}
            </div>

            {done ? (
              <Notice tone="success">
                {t("import.done", "Imported: {{c}} created, {{u}} updated.", { c: job.created_count, u: job.updated_count })}
              </Notice>
            ) : null}

            {errors.length ? (
              <div className="max-h-56 overflow-y-auto rounded-md border border-line">
                <Table>
                  <thead>
                    <tr><Th>{t("import.row", "Row")}</Th><Th>{t("import.field", "Field")}</Th><Th>{t("import.problem", "Problem")}</Th></tr>
                  </thead>
                  <tbody>
                    {errors.slice(0, 50).map((e, i) => (
                      <tr key={i}><Td className="tabular-nums">{e.row}</Td><Td className="font-mono text-[11px]">{e.field}</Td><Td>{e.message}</Td></tr>
                    ))}
                  </tbody>
                </Table>
              </div>
            ) : null}

            <div className="flex justify-end gap-2">
              <Button variant="outline" onClick={onClose}>{done ? t("common.close", "Close") : t("common.cancel", "Cancel")}</Button>
              {!done ? (
                <Button
                  disabled={commit.isPending || job.to_create + job.to_update === 0}
                  onClick={() => commit.mutate(job.id, { onSuccess: setJob })}
                >
                  {t("import.commit", "Import {{n}} valid rows", { n: job.to_create + job.to_update })}
                </Button>
              ) : null}
            </div>
          </>
        )}
      </div>
    </Dialog>
  );
}
