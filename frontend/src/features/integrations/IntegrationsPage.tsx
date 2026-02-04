import { zodResolver } from "@hookform/resolvers/zod";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { useForm } from "react-hook-form";
import { z } from "zod";
import { api, extractApiErrorMessage } from "@/api/client";
import { useDeliveryLogsQuery, useHealthQuery, useWebhooksQuery } from "@/api/queries";
import { Badge, Button, Card, Input, Notice } from "@/components/ui/primitives";
import { formatDateTime } from "@/lib/formatters";
import { useAuthStore } from "@/stores/authStore";

const webhookSchema = z.object({
  name: z.string().min(2),
  target_url: z.string().url(),
});

export function IntegrationsPage() {
  const qc = useQueryClient();
  const user = useAuthStore((s) => s.user);
  const isAdmin = user?.role === "ADMIN";
  const [actionBanner, setActionBanner] = useState<{
    tone: "success" | "danger";
    msg: string;
  } | null>(null);

  const { data: health } = useHealthQuery();
  const { data: webhooks } = useWebhooksQuery(isAdmin);
  const { data: logs } = useDeliveryLogsQuery(isAdmin);

  const form = useForm<z.infer<typeof webhookSchema>>({
    resolver: zodResolver(webhookSchema),
  });

  const createWebhookMutation = useMutation({
    mutationFn: async (values: z.infer<typeof webhookSchema>) => {
      const { data, error } = await api.POST("/api/v1/integrations/webhooks/", {
        body: {
          name: values.name,
          target_url: values.target_url,
          subscribed_events: ["price.dropped", "stock.out", "scraper.broken"],
          is_active: true,
        },
      });
      if (error || !data) throw new Error(extractApiErrorMessage(error, "Webhook create failed"));
      return data;
    },
    onSuccess: () => {
      form.reset();
      void qc.invalidateQueries({ queryKey: ["webhooks"] });
    },
  });

  const pingMutation = useMutation({
    mutationFn: async (id: string) => {
      const { data, error } = await api.POST("/api/v1/integrations/webhooks/{id}/test-ping/", {
        params: { path: { id } },
      });
      if (error || !data) throw new Error(extractApiErrorMessage(error, "Ping failed"));
      return data;
    },
    onSuccess: (res) => {
      setActionBanner({
        tone: res.status === "DELIVERED" ? "success" : "danger",
        msg: `Webhook ping ${res.status} (HTTP ${res.http_status ?? "network-err"})`,
      });
      void qc.invalidateQueries({ queryKey: ["delivery-logs"] });
    },
  });

  const sheetsMutation = useMutation({
    mutationFn: async () => {
      const { data, error } = await api.POST("/api/v1/integrations/export/google-sheets/");
      if (error || !data) throw new Error(extractApiErrorMessage(error, "Sheets export failed"));
      return data;
    },
    onSuccess: (res) => {
      setActionBanner({
        tone: "success",
        msg: `Exported ${res.rows_exported} rows to ${res.spreadsheet_url}`,
      });
      void qc.invalidateQueries({ queryKey: ["delivery-logs"] });
    },
    onError: (err) => setActionBanner({ tone: "danger", msg: err.message }),
  });

  const notionMutation = useMutation({
    mutationFn: async () => {
      const { data, error } = await api.POST("/api/v1/integrations/export/notion-digest/");
      if (error || !data) throw new Error(extractApiErrorMessage(error, "Notion export failed"));
      return data;
    },
    onSuccess: (res) => {
      setActionBanner({
        tone: "success",
        msg: `Created Notion digest (${res.incidents_included} incidents): ${res.page_url}`,
      });
      void qc.invalidateQueries({ queryKey: ["delivery-logs"] });
    },
    onError: (err) => setActionBanner({ tone: "danger", msg: err.message }),
  });

  if (!isAdmin) {
    return <Notice tone="warning">ADMIN role is required to manage external integrations.</Notice>;
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h1 className="text-base font-semibold tracking-tight">
            External Integrations & Audit Log
          </h1>
          <p className="text-xs text-zinc-500">
            Real API exports (no dry-run simulation) and HMAC-SHA256 webhooks
          </p>
        </div>

        <div className="flex gap-2">
          <Button
            variant="outline"
            size="sm"
            disabled={sheetsMutation.isPending}
            onClick={() => sheetsMutation.mutate()}
          >
            Export Google Sheets
          </Button>
          <Button
            variant="outline"
            size="sm"
            disabled={notionMutation.isPending}
            onClick={() => notionMutation.mutate()}
          >
            Publish Notion Digest
          </Button>
        </div>
      </div>

      {actionBanner ? <Notice tone={actionBanner.tone}>{actionBanner.msg}</Notice> : null}

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-12">
        <Card className="space-y-3 p-4 lg:col-span-5">
          <h2 className="text-xs font-semibold uppercase tracking-wider text-zinc-500">
            HMAC Webhook Endpoints
          </h2>

          <form
            onSubmit={form.handleSubmit((v) => createWebhookMutation.mutate(v))}
            className="space-y-2 border-b border-zinc-100 pb-3"
          >
            <Input placeholder="Endpoint name (e.g. ERP)" {...form.register("name")} />
            <Input placeholder="https://example.com/webhook" {...form.register("target_url")} />
            <Button type="submit" size="sm" disabled={createWebhookMutation.isPending}>
              Add Webhook
            </Button>
          </form>

          <div className="space-y-2">
            {webhooks?.results.map((ep) => (
              <div
                key={ep.id}
                className="flex items-center justify-between rounded border border-zinc-200 p-2.5 text-xs"
              >
                <div className="min-w-0 pr-2">
                  <div className="font-medium">{ep.name}</div>
                  <div className="truncate font-mono text-[11px] text-zinc-500">
                    {ep.target_url}
                  </div>
                  <div className="font-mono text-[10px] text-zinc-400">
                    secret: {ep.secret_preview}
                  </div>
                </div>
                <Button
                  variant="outline"
                  size="sm"
                  disabled={pingMutation.isPending}
                  onClick={() => pingMutation.mutate(ep.id)}
                >
                  Ping
                </Button>
              </div>
            ))}
          </div>
        </Card>

        <Card className="overflow-hidden lg:col-span-7">
          <div className="flex items-center justify-between border-b border-zinc-200 px-4 py-2.5">
            <span className="text-xs font-semibold">Outbound Delivery Log</span>
            <span className="font-mono text-[11px] text-zinc-500">
              Configured:{" "}
              {health
                ? Object.values(health.integrations).filter((i) => i.configured).length
                : 0}
              /5
            </span>
          </div>
          <table className="w-full border-collapse text-left text-xs">
            <thead className="border-b border-zinc-200 bg-zinc-50 text-[11px] text-zinc-500">
              <tr>
                <th className="px-3 py-2">Provider / Event</th>
                <th className="px-3 py-2">Status</th>
                <th className="px-3 py-2">Latency</th>
                <th className="px-3 py-2">Created</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-zinc-100">
              {logs?.results.map((log) => (
                <tr key={log.id}>
                  <td className="px-3 py-2 font-mono">
                    <div>
                      {log.provider} · {log.event_name}
                    </div>
                    <div className="max-w-xs truncate text-[10px] text-zinc-500">{log.target}</div>
                  </td>
                  <td className="px-3 py-2">
                    <Badge tone={log.status === "DELIVERED" ? "success" : "danger"}>
                      {log.status} {log.http_status ?? ""}
                    </Badge>
                  </td>
                  <td className="px-3 py-2 font-mono tabular-nums">
                    {log.latency_ms !== null ? `${log.latency_ms} ms` : "—"}
                  </td>
                  <td className="px-3 py-2 font-mono text-[11px] text-zinc-500">
                    {formatDateTime(log.created_at)}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </Card>
      </div>
    </div>
  );
}