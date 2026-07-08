import { useQuery } from "@tanstack/react-query";
import { Sparkles } from "lucide-react";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { Link } from "react-router-dom";
import { toast } from "sonner";
import { get } from "@/api/client";
import { useAddNote, useAnalyzeIncident, useIncident, useProposePrice, useTransitionIncident, type IncidentStatus, type Listing } from "@/api/hooks";
import { Sheet } from "@/components/ui/overlays";
import { Badge, Button, Input, Notice, Skeleton } from "@/components/ui/primitives";
import { SeverityBadge } from "@/components/ui/status";
import { formatDateTime, formatMoney, formatPctDelta } from "@/lib/formatters";

export const NEXT_STATUSES: Record<IncidentStatus, IncidentStatus[]> = {
  NEW: ["INVESTIGATING", "ACTION_TAKEN", "DISMISSED"],
  INVESTIGATING: ["NEW", "ACTION_TAKEN", "DISMISSED"],
  ACTION_TAKEN: ["INVESTIGATING"],
  DISMISSED: ["INVESTIGATING"],
};

export function IncidentSheet({ id, onClose }: { id: string; onClose: () => void }) {
  const { t } = useTranslation();
  const incident = useIncident(id);
  const transition = useTransitionIncident();
  const addNote = useAddNote();
  const analyze = useAnalyzeIncident();
  const propose = useProposePrice();
  const [note, setNote] = useState("");
  const data = incident.data;

  const listing = useQuery({
    queryKey: ["listing", data?.listing],
    enabled: Boolean(data?.listing),
    queryFn: () => get<Listing>(`/api/v1/catalog/listings/${data?.listing}/`),
  });
  const ai = data?.ai_recommendation;

  return (
    <Sheet open onOpenChange={(o) => !o && onClose()} title={data?.title ?? t("incident.loading", "Incident")} description={data ? `${data.product_sku} · ${data.competitor_name}` : undefined}>
      {!data ? <Skeleton className="h-40 w-full" /> : (
        <div className="space-y-5 text-xs">
          <div className="flex flex-wrap items-center gap-2">
            <SeverityBadge severity={data.severity} />
            <Badge>{t(`incidentType.${data.incident_type}`, data.incident_type.replace("_", " ").toLowerCase())}</Badge>
            <Badge tone="accent">{t(`status.${data.status}`, data.status.replace("_", " ").toLowerCase())}</Badge>
            <span className="ml-auto text-muted">{formatDateTime(data.created_at)}</span>
          </div>

          <p className="text-[13px] leading-relaxed">{data.summary}</p>

          <dl className="grid grid-cols-3 gap-3 rounded-lg border border-line p-3">
            <div><dt className="text-[11px] text-muted">{t("incident.theirs", "Competitor")}</dt><dd className="font-medium tabular-nums">{formatMoney(data.competitor_price)}</dd></div>
            <div><dt className="text-[11px] text-muted">{t("incident.ours", "Ours then")}</dt><dd className="font-medium tabular-nums">{formatMoney(data.our_price_at_trigger)}</dd></div>
            <div><dt className="text-[11px] text-muted">{t("incident.delta", "Change")}</dt><dd className="font-medium tabular-nums">{formatPctDelta(data.price_delta_pct)}</dd></div>
          </dl>

          <div className="flex flex-wrap gap-1.5">
            {NEXT_STATUSES[data.status].map((s) => (
              <Button key={s} size="sm" variant="outline" disabled={transition.isPending} onClick={() => transition.mutate({ id, status: s })}>
                → {t(`status.${s}`, s.replace("_", " ").toLowerCase())}
              </Button>
            ))}
            {listing.data ? <Link to={`/products/${listing.data.product}`} className="ml-auto self-center text-accent hover:underline">{t("incident.openProduct", "Open product")} ↗</Link> : null}
          </div>

          <section aria-label="AI">
            <div className="mb-2 flex items-center justify-between">
              <h3 className="text-[13px] font-semibold">{t("incident.ai", "AI advice")}</h3>
              <Button size="sm" variant="outline" disabled={analyze.isPending} onClick={() => analyze.mutate(id)}>
                <Sparkles className="h-3 w-3" />
                {ai ? t("incident.reanalyze", "Analyze again") : t("incident.analyze", "Analyze with Gemini")}
              </Button>
            </div>
            {analyze.error ? <Notice tone="warning">{analyze.error.message}</Notice> : null}
            {ai ? (
              <div className="space-y-2 rounded-lg border border-line p-3">
                <div className="flex items-center gap-2">
                  <Badge tone="accent">{ai.recommended_action.replace("_", " ").toLowerCase()}</Badge>
                  <span className="text-muted">{t("incident.confidence", "confidence")} {(ai.confidence * 100).toFixed(0)}%</span>
                  {!ai.respects_margin_floor ? <Badge tone="danger">{t("incident.belowFloor", "below the margin floor")}</Badge> : null}
                </div>
                <p className="leading-relaxed text-muted">{ai.rationale}</p>
                {ai.suggested_price && listing.data ? (
                  <Button
                    size="sm"
                    disabled={propose.isPending}
                    onClick={() =>
                      propose.mutate(
                        { product: listing.data.product, new_price: ai.suggested_price ?? "", incident: id, source: "AI", reason: `AI advice for incident ${data.product_sku}` },
                        { onSuccess: () => toast.success(t("incident.proposed", "Sent to the repricing queue")) },
                      )
                    }
                  >
                    {t("incident.propose", "Propose {{price}}", { price: formatMoney(ai.suggested_price) })}
                  </Button>
                ) : null}
              </div>
            ) : <p className="text-muted">{t("incident.noAi", "No analysis yet.")}</p>}
          </section>

          <section aria-label="Notes">
            <h3 className="mb-2 text-[13px] font-semibold">{t("incident.notes", "Timeline")}</h3>
            <ol className="space-y-2">
              {data.notes.map((n) => (
                <li key={n.id} className="rounded-md bg-surface-2 px-3 py-2">
                  <div className="mb-0.5 flex justify-between text-[11px] text-muted"><span>{n.author_username || t("incident.system", "system")} · {n.note_type.replace("_", " ").toLowerCase()}</span><span>{formatDateTime(n.created_at)}</span></div>
                  {n.body}
                </li>
              ))}
            </ol>
            <form
              className="mt-2 flex gap-2"
              onSubmit={(e) => {
                e.preventDefault();
                if (note.trim()) addNote.mutate({ id, body: note.trim() }, { onSuccess: () => setNote("") });
              }}
            >
              <Input value={note} onChange={(e) => setNote(e.target.value)} placeholder={t("incident.addNote", "Add a note")} aria-label={t("incident.addNote", "Add a note")} />
              <Button type="submit" disabled={addNote.isPending || !note.trim()}>{t("common.add", "Add")}</Button>
            </form>
          </section>
        </div>
      )}
    </Sheet>
  );
}
