import { useState } from "react";
import { useTranslation } from "react-i18next";
import { useSinkAction, useSinkEvents, type SinkEvent } from "@/api/hooks";
import { Sheet, Tabs } from "@/components/ui/overlays";
import { Badge, Button, Card, EmptyState, PageHeader, Skeleton, Table, Td, Th } from "@/components/ui/primitives";
import { formatDateTime } from "@/lib/formatters";

const PY_SNIPPET = `import hashlib, hmac, time

def verify(secret: str, headers: dict, body: bytes, tolerance: int = 300) -> bool:
    timestamp = headers["X-MarketPulse-Timestamp"]
    if abs(time.time() - int(timestamp)) > tolerance:
        return False  # replayed or stale
    expected = "sha256=" + hmac.new(
        secret.encode(), f"{timestamp}.".encode() + body, hashlib.sha256
    ).hexdigest()
    # The header holds several comma-separated signatures while a secret is being rotated.
    sent = headers["X-MarketPulse-Signature"].split(",")
    return any(hmac.compare_digest(expected, s.strip()) for s in sent)
`;

const NODE_SNIPPET = `import { createHmac, timingSafeEqual } from "node:crypto";

export function verify(secret, headers, body, tolerance = 300) {
  const timestamp = headers["x-marketpulse-timestamp"];
  if (Math.abs(Date.now() / 1000 - Number(timestamp)) > tolerance) return false;
  const expected = "sha256=" + createHmac("sha256", secret)
    .update(\`\${timestamp}.\`).update(body).digest("hex");
  return headers["x-marketpulse-signature"].split(",").some((s) => {
    const a = Buffer.from(expected), b = Buffer.from(s.trim());
    return a.length === b.length && timingSafeEqual(a, b);
  });
}
`;

function pretty(body: string): string {
  try {
    return JSON.stringify(JSON.parse(body), null, 2);
  } catch {
    return body;
  }
}

function EventSheet({ event, onClose }: { event: SinkEvent; onClose: () => void }) {
  const { t } = useTranslation();
  const action = useSinkAction();
  const headers = Object.entries((event.headers ?? {}) as Record<string, string>);
  return (
    <Sheet open onOpenChange={(o) => !o && onClose()} title={event.event_name} description={formatDateTime(event.created_at)} className="max-w-2xl">
      <div className="space-y-4 text-xs">
        <div className="flex flex-wrap items-center gap-2">
          <Badge tone={event.signature_valid ? "success" : "danger"}>{event.signature_valid ? t("sink.valid", "signature valid") : t("sink.invalid", "signature rejected")}</Badge>
          <Badge>HTTP {event.response_status}</Badge>
          {event.signature_error ? <span className="text-bad">{event.signature_error}</span> : null}
          <Button size="sm" variant="outline" className="ml-auto" disabled={action.isPending} onClick={() => action.mutate({ kind: "replay", id: event.id })}>{t("sink.replay", "Replay")}</Button>
        </div>
        <section><h3 className="mb-1 font-semibold">{t("sink.headers", "Headers")}</h3>
          <dl className="divide-y divide-line rounded-md border border-line">
            {headers.map(([k, v]) => <div key={k} className="grid grid-cols-[12rem_1fr] gap-2 px-2 py-1"><dt className="font-mono text-[11px] text-muted">{k}</dt><dd className="break-all font-mono text-[11px]">{v}</dd></div>)}
          </dl>
        </section>
        <section><h3 className="mb-1 font-semibold">{t("sink.body", "Body")}</h3><pre className="max-h-72 overflow-auto rounded-md bg-surface-2 p-3 font-mono text-[11px]">{pretty(event.body)}</pre></section>
      </div>
    </Sheet>
  );
}

export default function SinkPage() {
  const { t } = useTranslation();
  const events = useSinkEvents();
  const action = useSinkAction();
  const [open, setOpen] = useState<SinkEvent | null>(null);
  const [lang, setLang] = useState("python");

  return (
    <div className="space-y-4">
      <PageHeader
        title={t("sink.title", "Webhook sink")}
        description={t("sink.subtitle", "A built-in receiver that checks every delivery's signature and timestamp, so webhooks can be tested offline")}
        actions={<Button variant="outline" disabled={action.isPending} onClick={() => window.confirm(t("sink.confirmClear", "Delete all captured deliveries?")) && action.mutate({ kind: "clear" })}>{t("sink.clear", "Clear")}</Button>}
      />
      <Card>
        {events.isLoading ? <Skeleton className="m-4 h-24" /> : events.data?.results.length === 0 ? (
          <EmptyState title={t("sink.empty", "Nothing received yet")} description={t("sink.emptyHint", "Send a test ping from Integrations, or trigger an incident, and it appears here.")} />
        ) : (
          <Table>
            <thead><tr><Th>{t("sink.received", "Received")}</Th><Th>{t("sink.event", "Event")}</Th><Th>{t("sink.endpoint", "Endpoint")}</Th><Th>{t("sink.signature", "Signature")}</Th><Th>{t("sink.response", "Response")}</Th></tr></thead>
            <tbody>
              {events.data?.results.map((e) => (
                <tr key={e.id} className="cursor-pointer hover:bg-surface-2/60" onClick={() => setOpen(e)}>
                  <Td className="text-muted">{formatDateTime(e.created_at)}</Td>
                  <Td className="font-mono text-[11px]">{e.event_name}</Td>
                  <Td>{e.endpoint_name || "—"}</Td>
                  <Td><Badge tone={e.signature_valid ? "success" : "danger"}>{e.signature_valid ? "valid" : "rejected"}</Badge></Td>
                  <Td className="tabular-nums">{e.response_status}</Td>
                </tr>
              ))}
            </tbody>
          </Table>
        )}
      </Card>

      <Card>
        <div className="border-b border-line px-4 pt-3">
          <Tabs value={lang} onValueChange={setLang} items={[{ value: "python", label: "Python" }, { value: "node", label: "Node.js" }]} />
        </div>
        <div className="p-4">
          <p className="mb-2 text-xs text-muted">{t("sink.verifyHint", "How a receiver verifies a delivery:")}</p>
          <pre className="overflow-auto rounded-md bg-surface-2 p-3 font-mono text-[11px] leading-relaxed">{lang === "python" ? PY_SNIPPET : NODE_SNIPPET}</pre>
        </div>
      </Card>
      {open ? <EventSheet event={open} onClose={() => setOpen(null)} /> : null}
    </div>
  );
}
