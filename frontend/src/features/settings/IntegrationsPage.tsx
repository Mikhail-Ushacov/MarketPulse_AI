import { useState } from "react";
import { useTranslation } from "react-i18next";
import { toast } from "sonner";
import { send } from "@/api/client";
import { toastError, useDeliveries, useWebhookAction, useWebhooks } from "@/api/hooks";
import { Dialog, Tabs, TabPanel } from "@/components/ui/overlays";
import { Badge, Button, Card, CardHeader, EmptyState, Notice, PageHeader, Table, Td, Th } from "@/components/ui/primitives";
import { formatDateTime, formatDuration } from "@/lib/formatters";

function ExportCard({ title, description, path }: { title: string; description: string; path: string }) {
  const { t } = useTranslation();
  const [busy, setBusy] = useState(false);
  const run = async () => {
    setBusy(true);
    try {
      await send("POST", path);
      toast.success(t("integrations.exported", "Export finished"));
    } catch (e) {
      toastError(e as Error);
    } finally {
      setBusy(false);
    }
  };
  return (
    <Card className="flex items-center justify-between gap-3 p-4">
      <div><div className="text-sm font-medium">{title}</div><div className="text-xs text-muted">{description}</div></div>
      <Button variant="outline" disabled={busy} onClick={run}>{t("integrations.run", "Run now")}</Button>
    </Card>
  );
}

export default function IntegrationsPage() {
  const { t } = useTranslation();
  const hooks = useWebhooks();
  const deliveries = useDeliveries();
  const action = useWebhookAction();
  const [tab, setTab] = useState("webhooks");
  const [secret, setSecret] = useState<string | null>(null);

  const rotate = (id: string) => {
    if (!window.confirm(t("integrations.confirmRotate", "Rotate the secret? The old one keeps working for 24 hours."))) return;
    action.mutate({ id, action: "rotate-secret" }, { onSuccess: (r) => r.secret_key && setSecret(r.secret_key) });
  };

  return (
    <div>
      <PageHeader title={t("integrations.title", "Integrations")} description={t("integrations.subtitle", "Outgoing webhooks, delivery history and data exports")} />
      <Tabs value={tab} onValueChange={setTab} items={[
        { value: "webhooks", label: t("integrations.webhooks", "Webhooks") },
        { value: "deliveries", label: t("integrations.deliveries", "Deliveries") },
        { value: "exports", label: t("integrations.exports", "Exports") },
      ]}>
        <TabPanel value="webhooks">
          <Card>
            {hooks.data?.results.length === 0 ? <EmptyState title={t("integrations.noHooks", "No webhook endpoints")} /> : (
              <Table>
                <thead><tr><Th>{t("integrations.name", "Name")}</Th><Th>URL</Th><Th>{t("integrations.secret", "Secret")}</Th><Th>{t("integrations.events", "Events")}</Th><Th /></tr></thead>
                <tbody>
                  {hooks.data?.results.map((h) => (
                    <tr key={h.id}>
                      <Td className="font-medium">{h.name}{h.is_active === false ? <Badge className="ml-2">{t("integrations.paused", "paused")}</Badge> : null}</Td>
                      <Td className="max-w-xs truncate font-mono text-[11px]">{h.target_url}</Td>
                      <Td className="font-mono text-[11px] text-muted">{h.secret_preview}</Td>
                      <Td className="text-muted">{(h.subscribed_events as string[] | undefined)?.length ?? 0}</Td>
                      <Td className="whitespace-nowrap text-right">
                        <Button size="sm" variant="outline" disabled={action.isPending} onClick={() => action.mutate({ id: h.id, action: "test-ping" }, { onSuccess: () => toast.success(t("integrations.pinged", "Test ping sent")) })}>{t("integrations.ping", "Test ping")}</Button>{" "}
                        <Button size="sm" variant="outline" disabled={action.isPending} onClick={() => rotate(h.id)}>{t("integrations.rotate", "Rotate secret")}</Button>
                      </Td>
                    </tr>
                  ))}
                </tbody>
              </Table>
            )}
          </Card>
        </TabPanel>
        <TabPanel value="deliveries">
          <Card>
            <Table>
              <thead><tr><Th>{t("sink.received", "When")}</Th><Th>{t("ops.provider", "Provider")}</Th><Th>{t("sink.event", "Event")}</Th><Th>{t("integrations.status", "Status")}</Th><Th className="text-right">{t("integrations.attempts", "Attempts")}</Th><Th className="text-right">{t("integrations.latency", "Latency")}</Th></tr></thead>
              <tbody>
                {deliveries.data?.results.map((d) => (
                  <tr key={d.id}>
                    <Td className="whitespace-nowrap text-muted">{formatDateTime(d.created_at)}</Td>
                    <Td>{d.provider.replace("_", " ").toLowerCase()}</Td>
                    <Td className="font-mono text-[11px]">{d.event_name}</Td>
                    <Td><Badge tone={d.status === "DELIVERED" ? "success" : "danger"} title={d.response_excerpt}>{d.status.toLowerCase()}{d.http_status ? ` · ${d.http_status}` : ""}</Badge></Td>
                    <Td className="text-right tabular-nums">{d.attempts}</Td>
                    <Td className="text-right tabular-nums">{formatDuration(d.latency_ms)}</Td>
                  </tr>
                ))}
              </tbody>
            </Table>
          </Card>
        </TabPanel>
        <TabPanel value="exports">
          <CardHeader title={t("integrations.pushTitle", "Push data out")} />
          <div className="space-y-3">
            <ExportCard title="Google Sheets" description={t("integrations.sheets", "Write the price matrix to the configured spreadsheet")} path="/api/v1/integrations/export/google-sheets/" />
            <ExportCard title="Notion" description={t("integrations.notion", "Publish the market digest as a Notion page")} path="/api/v1/integrations/export/notion-digest/" />
          </div>
        </TabPanel>
      </Tabs>
      {secret ? (
        <Dialog open onOpenChange={(o) => !o && setSecret(null)} title={t("integrations.newSecret", "New signing secret")}>
          <div className="space-y-3 p-4">
            <Notice tone="warning">{t("integrations.secretOnce", "Shown once. Update your receiver before the grace period ends.")}</Notice>
            <code className="block break-all rounded-md bg-surface-2 p-3 font-mono text-xs">{secret}</code>
            <div className="flex justify-end"><Button onClick={() => setSecret(null)}>{t("common.done", "Done")}</Button></div>
          </div>
        </Dialog>
      ) : null}
    </div>
  );
}
