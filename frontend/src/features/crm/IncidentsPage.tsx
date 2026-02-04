import { zodResolver } from "@hookform/resolvers/zod";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Sparkles } from "lucide-react";
import { useState } from "react";
import { useForm } from "react-hook-form";
import { useSearchParams } from "react-router-dom";
import { z } from "zod";
import { api, extractApiErrorMessage } from "@/api/client";
import {
  type IncidentStatusEnum,
  type SeverityEnum,
  useIncidentDetailQuery,
  useIncidentsQuery,
  useUsersDirectoryQuery,
} from "@/api/queries";
import { Badge, Button, Card, Input, Notice, Select, Textarea } from "@/components/ui/primitives";
import { formatDateTime, formatMoney, formatPctDelta } from "@/lib/formatters";

const noteSchema = z.object({
  body: z.string().min(1, "Comment cannot be empty").max(2000),
});

const TRANSITIONS_BY_STATUS: Record<IncidentStatusEnum, IncidentStatusEnum[]> = {
  NEW: ["INVESTIGATING", "ACTION_TAKEN", "DISMISSED"],
  INVESTIGATING: ["ACTION_TAKEN", "DISMISSED", "NEW"],
  ACTION_TAKEN: ["INVESTIGATING"],
  DISMISSED: ["INVESTIGATING"],
};

interface SentimentSummary {
  overall_tone?: string;
  key_complaints?: string[];
  key_strengths?: string[];
}

function parseStatusParam(raw: string | null): IncidentStatusEnum | undefined {
  if (
    raw === "NEW" ||
    raw === "INVESTIGATING" ||
    raw === "ACTION_TAKEN" ||
    raw === "DISMISSED"
  ) {
    return raw;
  }
  return undefined;
}

function parseSeverityParam(raw: string | null): SeverityEnum | undefined {
  if (raw === "LOW" || raw === "MEDIUM" || raw === "HIGH" || raw === "CRITICAL") {
    return raw;
  }
  return undefined;
}

function parseSentimentSummary(raw: unknown): SentimentSummary | null {
  if (!raw || typeof raw !== "object") {
    return null;
  }
  const obj = raw as Record<string, unknown>;
  const tone = typeof obj.overall_tone === "string" ? obj.overall_tone : undefined;
  const complaints = Array.isArray(obj.key_complaints)
    ? obj.key_complaints.filter((x): x is string => typeof x === "string")
    : [];
  const strengths = Array.isArray(obj.key_strengths)
    ? obj.key_strengths.filter((x): x is string => typeof x === "string")
    : [];
  return { overall_tone: tone, key_complaints: complaints, key_strengths: strengths };
}

export function IncidentsPage() {
  const qc = useQueryClient();
  const [searchParams, setSearchParams] = useSearchParams();
  const statusFilter = parseStatusParam(searchParams.get("status"));
  const severityFilter = parseSeverityParam(searchParams.get("severity"));
  const searchFilter = searchParams.get("search") ?? "";
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [aiError, setAiError] = useState<string | null>(null);

  const { data: listData, isLoading } = useIncidentsQuery({
    status: statusFilter,
    severity: severityFilter,
    search: searchFilter || undefined,
  });
  const { data: detail } = useIncidentDetailQuery(selectedId);
  const { data: users } = useUsersDirectoryQuery();

  const noteForm = useForm<z.infer<typeof noteSchema>>({
    resolver: zodResolver(noteSchema),
  });

  const transitionMutation = useMutation({
    mutationFn: async (payload: { id: string; status: IncidentStatusEnum }) => {
      const { data, error } = await api.POST("/api/v1/crm/incidents/{id}/transition/", {
        params: { path: { id: payload.id } },
        body: { status: payload.status, comment: "" },
      });
      if (error || !data) {
        throw new Error(extractApiErrorMessage(error, "Transition failed"));
      }
      return data;
    },
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ["incidents"] });
      void qc.invalidateQueries({ queryKey: ["incident-detail", selectedId] });
      void qc.invalidateQueries({ queryKey: ["incident-stats"] });
    },
  });

  const assignMutation = useMutation({
    mutationFn: async (payload: { id: string; assigned_to: number | null }) => {
      const { data, error } = await api.PATCH("/api/v1/crm/incidents/{id}/", {
        params: { path: { id: payload.id } },
        body: { assigned_to: payload.assigned_to },
      });
      if (error || !data) {
        throw new Error(extractApiErrorMessage(error, "Assignment failed"));
      }
      return data;
    },
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ["incidents"] });
      void qc.invalidateQueries({ queryKey: ["incident-detail", selectedId] });
    },
  });

  const addNoteMutation = useMutation({
    mutationFn: async (payload: { incidentId: string; body: string }) => {
      const { data, error } = await api.POST("/api/v1/crm/incidents/{id}/notes/", {
        params: { path: { id: payload.incidentId } },
        body: { body: payload.body },
      });
      if (error || !data) {
        throw new Error(extractApiErrorMessage(error, "Failed to post note"));
      }
      return data;
    },
    onSuccess: () => {
      noteForm.reset();
      void qc.invalidateQueries({ queryKey: ["incident-detail", selectedId] });
    },
  });

  const aiMutation = useMutation({
    mutationFn: async (id: string) => {
      setAiError(null);
      const { data, error } = await api.POST("/api/v1/crm/incidents/{id}/ai-analyze/", {
        params: { path: { id } },
      });
      if (error || !data) {
        throw new Error(extractApiErrorMessage(error, "Gemini call failed"));
      }
      return data;
    },
    onError: (err) => setAiError(err.message),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ["incident-detail", selectedId] });
      void qc.invalidateQueries({ queryKey: ["incidents"] });
    },
  });

  function updateParam(key: string, val: string) {
    const next = new URLSearchParams(searchParams);
    if (val) {
      next.set(key, val);
    } else {
      next.delete(key);
    }
    setSearchParams(next);
  }

  const parsedSentiment = detail?.ai_recommendation
    ? parseSentimentSummary(detail.ai_recommendation.sentiment_summary)
    : null;

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-base font-semibold tracking-tight">CRM Price & Ops Incidents</h1>
          <p className="text-xs text-zinc-500">
            Triage competitor undercuts, stock outages, and selector drift
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <Input
            className="w-48"
            placeholder="Search SKU or title..."
            value={searchFilter}
            onChange={(e) => updateParam("search", e.target.value)}
          />
          <Select
            value={statusFilter ?? ""}
            onChange={(e) => updateParam("status", e.target.value)}
          >
            <option value="">All Statuses</option>
            <option value="NEW">NEW</option>
            <option value="INVESTIGATING">INVESTIGATING</option>
            <option value="ACTION_TAKEN">ACTION_TAKEN</option>
            <option value="DISMISSED">DISMISSED</option>
          </Select>
          <Select
            value={severityFilter ?? ""}
            onChange={(e) => updateParam("severity", e.target.value)}
          >
            <option value="">All Severities</option>
            <option value="CRITICAL">CRITICAL</option>
            <option value="HIGH">HIGH</option>
            <option value="MEDIUM">MEDIUM</option>
            <option value="LOW">LOW</option>
          </Select>
        </div>
      </div>

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-12">
        <Card className={detail ? "overflow-hidden lg:col-span-7" : "overflow-hidden lg:col-span-12"}>
          <table className="w-full border-collapse text-left text-xs">
            <thead className="border-b border-zinc-200 bg-zinc-50 text-[11px] font-medium text-zinc-500">
              <tr>
                <th className="px-3 py-2">Severity / Type</th>
                <th className="px-3 py-2">Incident</th>
                <th className="px-3 py-2">Status</th>
                <th className="px-3 py-2 text-right">Delta</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-zinc-100">
              {isLoading ? (
                <tr>
                  <td colSpan={4} className="px-3 py-8 text-center text-zinc-500">
                    Loading incidents...
                  </td>
                </tr>
              ) : listData?.results.length ? (
                listData.results.map((inc) => (
                  <tr
                    key={inc.id}
                    onClick={() => {
                      setAiError(null);
                      setSelectedId(inc.id);
                    }}
                    className={`cursor-pointer hover:bg-zinc-50 ${
                      selectedId === inc.id ? "bg-zinc-100/70" : ""
                    }`}
                  >
                    <td className="px-3 py-2.5">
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
                      <div className="mt-1 font-mono text-[10px] text-zinc-500">
                        {inc.incident_type}
                      </div>
                    </td>
                    <td className="px-3 py-2.5">
                      <div className="font-medium text-zinc-900">{inc.title}</div>
                      <div className="mt-0.5 font-mono text-[11px] text-zinc-500">
                        {inc.competitor_name} · Assignee:{" "}
                        {inc.assigned_to_username || "Unassigned"}
                      </div>
                    </td>
                    <td className="px-3 py-2.5">
                      <Badge tone={inc.status === "ACTION_TAKEN" ? "success" : "neutral"}>
                        {inc.status}
                      </Badge>
                    </td>
                    <td className="px-3 py-2.5 text-right font-mono tabular-nums">
                      <div>{formatMoney(inc.competitor_price)}</div>
                      <div className="text-[11px] text-rose-600">
                        {formatPctDelta(inc.price_delta_pct)}
                      </div>
                    </td>
                  </tr>
                ))
              ) : (
                <tr>
                  <td colSpan={4} className="px-3 py-8 text-center text-zinc-500">
                    No incidents match filter.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </Card>

        {detail ? (
          <Card className="space-y-4 p-4 lg:col-span-5">
            <div className="flex items-start justify-between gap-2">
              <div>
                <div className="font-mono text-[11px] text-zinc-500">
                  {detail.product_sku} · {detail.incident_type}
                </div>
                <h2 className="text-sm font-semibold">{detail.title}</h2>
              </div>
              <Button variant="ghost" size="sm" onClick={() => setSelectedId(null)}>
                Close
              </Button>
            </div>

            <p className="text-xs text-zinc-600">{detail.summary}</p>

            {detail.screenshot_url ? (
              <div>
                <a
                  href={detail.screenshot_url}
                  target="_blank"
                  rel="noreferrer"
                  className="font-mono text-[11px] text-zinc-600 underline hover:text-zinc-900"
                >
                  Open Playwright Snapshot ↗
                </a>
              </div>
            ) : null}

            <div className="flex flex-wrap items-center gap-2 border-y border-zinc-100 py-3">
              <Select
                value={detail.assigned_to ?? ""}
                onChange={(e) =>
                  assignMutation.mutate({
                    id: detail.id,
                    assigned_to: e.target.value ? Number(e.target.value) : null,
                  })
                }
              >
                <option value="">Unassigned</option>
                {users?.map((u) => (
                  <option key={u.id} value={u.id}>
                    {u.username} ({u.role})
                  </option>
                ))}
              </Select>

              {(TRANSITIONS_BY_STATUS[detail.status] ?? []).map((nextStatus) => (
                <Button
                  key={nextStatus}
                  variant="outline"
                  size="sm"
                  disabled={transitionMutation.isPending}
                  onClick={() => transitionMutation.mutate({ id: detail.id, status: nextStatus })}
                >
                  → {nextStatus}
                </Button>
              ))}
            </div>

            <div className="space-y-2 rounded-md border border-zinc-200 bg-zinc-50/70 p-3">
              <div className="flex items-center justify-between">
                <span className="flex items-center gap-1.5 text-xs font-semibold">
                  <Sparkles className="h-3.5 w-3.5" />
                  Gemini Pricing & Sentiment Advisor
                </span>
                <Button
                  size="sm"
                  disabled={aiMutation.isPending}
                  onClick={() => aiMutation.mutate(detail.id)}
                >
                  {aiMutation.isPending ? "Analyzing..." : "Analyze with Gemini"}
                </Button>
              </div>

              {aiError ? <Notice tone="danger">{aiError}</Notice> : null}

              {detail.ai_recommendation ? (
                <div className="space-y-2 pt-1 text-xs">
                  <div className="flex flex-wrap items-center gap-2">
                    <Badge tone="neutral">{detail.ai_recommendation.recommended_action}</Badge>
                    <Badge
                      tone={detail.ai_recommendation.respects_margin_floor ? "success" : "danger"}
                    >
                      {detail.ai_recommendation.respects_margin_floor
                        ? "Margin Safe"
                        : "Below Margin Floor"}
                    </Badge>
                    <span className="font-mono text-[11px] text-zinc-500">
                      conf={(detail.ai_recommendation.confidence * 100).toFixed(0)}%
                    </span>
                  </div>
                  <div className="font-mono text-[11px] text-zinc-700">
                    Suggested: {formatMoney(detail.ai_recommendation.suggested_price)} · Min Safe:{" "}
                    {formatMoney(detail.ai_recommendation.min_safe_price)}
                  </div>
                  <p className="text-zinc-700">{detail.ai_recommendation.rationale}</p>
                  {parsedSentiment?.overall_tone ? (
                    <div className="border-t border-zinc-200 pt-2 text-[11px] text-zinc-600">
                      <span className="font-mono font-medium">
                        Tone: {parsedSentiment.overall_tone}
                      </span>
                      {parsedSentiment.key_complaints && parsedSentiment.key_complaints.length > 0 ? (
                        <div className="mt-1">
                          Complaints: {parsedSentiment.key_complaints.join("; ")}
                        </div>
                      ) : null}
                    </div>
                  ) : null}
                </div>
              ) : (
                <p className="text-[11px] text-zinc-500">
                  Requires real <code>GEMINI_API_KEY</code> in backend <code>.env</code>.
                </p>
              )}
            </div>

            <div className="space-y-2">
              <div className="text-[11px] font-medium uppercase tracking-wider text-zinc-500">
                Audit Timeline ({detail.notes.length})
              </div>
              <div className="max-h-48 space-y-2 overflow-y-auto pr-1">
                {detail.notes.map((n) => (
                  <div key={n.id} className="rounded border border-zinc-100 bg-zinc-50 p-2 text-xs">
                    <div className="mb-0.5 flex justify-between font-mono text-[10px] text-zinc-500">
                      <span>
                        {n.author_username || "SYSTEM"} · {n.note_type}
                      </span>
                      <span>{formatDateTime(n.created_at)}</span>
                    </div>
                    <div className="whitespace-pre-wrap text-zinc-800">{n.body}</div>
                  </div>
                ))}
              </div>

              <form
                onSubmit={noteForm.handleSubmit((v) =>
                  addNoteMutation.mutate({ incidentId: detail.id, body: v.body }),
                )}
                className="space-y-2 pt-1"
              >
                <Textarea
                  rows={2}
                  placeholder="Add operator note..."
                  {...noteForm.register("body")}
                />
                {noteForm.formState.errors.body ? (
                  <p className="text-[11px] text-rose-600">
                    {noteForm.formState.errors.body.message}
                  </p>
                ) : null}
                <Button
                  type="submit"
                  variant="outline"
                  size="sm"
                  disabled={addNoteMutation.isPending}
                >
                  Add Note
                </Button>
              </form>
            </div>
          </Card>
        ) : null}
      </div>
    </div>
  );
}