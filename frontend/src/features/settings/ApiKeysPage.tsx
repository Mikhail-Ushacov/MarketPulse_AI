import { useState } from "react";
import { Check, Copy } from "lucide-react";
import { useTranslation } from "react-i18next";
import { toast } from "sonner";
import { useApiKeys, useCreateApiKey, useRevokeApiKey } from "@/api/hooks";
import { Dialog } from "@/components/ui/overlays";
import { Badge, Button, Card, EmptyState, Field, Input, Notice, PageHeader, Select, Table, Td, Th } from "@/components/ui/primitives";
import { formatDateTime, formatRelative } from "@/lib/formatters";

const SCOPES: [string, string][] = [
  ["catalog:read", "Read catalog and prices"],
  ["catalog:write", "Modify catalog"],
  ["scrapes:write", "Trigger scrapes"],
  ["incidents:read", "Read incidents"],
  ["exports:read", "Download exports"],
];

function CreateDialog({ onClose, onCreated }: { onClose: () => void; onCreated: (token: string) => void }) {
  const { t } = useTranslation();
  const create = useCreateApiKey();
  const [name, setName] = useState("");
  const [scopes, setScopes] = useState<string[]>(["catalog:read"]);
  const [rpm, setRpm] = useState(60);
  const [days, setDays] = useState("90");

  const submit = () =>
    create.mutate(
      {
        name,
        scopes,
        rate_limit_rpm: rpm,
        expires_at: days === "never" ? null : new Date(Date.now() + Number(days) * 86_400_000).toISOString(),
      },
      { onSuccess: (key) => onCreated(key.token) },
    );

  return (
    <Dialog open onOpenChange={(o) => !o && onClose()} title={t("keys.create", "New API key")}>
      <form className="space-y-3 overflow-auto p-4" onSubmit={(e) => { e.preventDefault(); submit(); }}>
        <Field label={t("keys.name", "Name")}><Input value={name} onChange={(e) => setName(e.target.value)} placeholder="ERP sync" required /></Field>
        <fieldset>
          <legend className="mb-1 text-[11px] font-medium text-muted">{t("keys.scopes", "Scopes")}</legend>
          <div className="space-y-1">
            {SCOPES.map(([value, label]) => (
              <label key={value} className="flex items-center gap-2 text-xs">
                <input type="checkbox" checked={scopes.includes(value)} onChange={(e) => setScopes((s) => (e.target.checked ? [...s, value] : s.filter((x) => x !== value)))} />
                <span className="font-mono text-[11px]">{value}</span><span className="text-muted">{label}</span>
              </label>
            ))}
          </div>
        </fieldset>
        <div className="grid grid-cols-2 gap-3">
          <Field label={t("keys.rpm", "Requests per minute")}><Input type="number" min={1} max={6000} value={rpm} onChange={(e) => setRpm(Number(e.target.value))} /></Field>
          <Field label={t("keys.expires", "Expires")}>
            <Select value={days} onChange={(e) => setDays(e.target.value)} className="w-full">
              <option value="30">30 {t("keys.days", "days")}</option><option value="90">90 {t("keys.days", "days")}</option>
              <option value="365">365 {t("keys.days", "days")}</option><option value="never">{t("keys.never", "Never")}</option>
            </Select>
          </Field>
        </div>
        <div className="flex justify-end gap-2 pt-2">
          <Button variant="outline" onClick={onClose}>{t("common.cancel", "Cancel")}</Button>
          <Button type="submit" disabled={!name || scopes.length === 0 || create.isPending}>{t("keys.createAction", "Create key")}</Button>
        </div>
      </form>
    </Dialog>
  );
}

function TokenDialog({ token, onClose }: { token: string; onClose: () => void }) {
  const { t } = useTranslation();
  const [copied, setCopied] = useState(false);
  const copy = async () => {
    await navigator.clipboard.writeText(token);
    setCopied(true);
    toast.success(t("common.copied", "Copied"));
  };
  return (
    <Dialog open onOpenChange={(o) => !o && onClose()} title={t("keys.token", "Copy your key now")}>
      <div className="space-y-3 p-4">
        <Notice tone="warning">{t("keys.tokenWarning", "This is the only time the full key is shown. Only a hash is stored, so a lost key cannot be recovered, only replaced.")}</Notice>
        <code className="block break-all rounded-md bg-surface-2 p-3 font-mono text-xs">{token}</code>
        <div className="flex justify-end gap-2">
          <Button variant="outline" onClick={copy}>{copied ? <Check className="h-3.5 w-3.5" /> : <Copy className="h-3.5 w-3.5" />}{t("common.copy", "Copy")}</Button>
          <Button onClick={onClose}>{t("common.done", "Done")}</Button>
        </div>
      </div>
    </Dialog>
  );
}

export default function ApiKeysPage() {
  const { t } = useTranslation();
  const keys = useApiKeys();
  const revoke = useRevokeApiKey();
  const [creating, setCreating] = useState(false);
  const [token, setToken] = useState<string | null>(null);

  return (
    <div>
      <PageHeader
        title={t("keys.title", "API keys")}
        description={t("keys.subtitle", "Scoped keys for other services. Send one in the X-API-Key header.")}
        actions={<Button onClick={() => setCreating(true)}>{t("keys.create", "New API key")}</Button>}
      />
      <Card>
        {keys.data?.results.length === 0 ? (
          <EmptyState title={t("keys.empty", "No keys yet")} description={t("keys.emptyHint", "Create a read-only key to try the public API with curl.")} />
        ) : (
          <Table>
            <thead><tr><Th>{t("keys.name", "Name")}</Th><Th>{t("keys.key", "Key")}</Th><Th>{t("keys.scopes", "Scopes")}</Th><Th>{t("keys.lastUsed", "Last used")}</Th><Th>{t("keys.expires", "Expires")}</Th><Th /></tr></thead>
            <tbody>
              {keys.data?.results.map((k) => (
                <tr key={k.id}>
                  <Td className="font-medium">{k.name}</Td>
                  <Td className="font-mono text-[11px]">mpk_{k.prefix}…</Td>
                  <Td><div className="flex flex-wrap gap-1">{(k.scopes as string[]).map((s) => <Badge key={s}>{s}</Badge>)}</div></Td>
                  <Td className="text-muted">{k.last_used_at ? formatRelative(k.last_used_at) : t("keys.never", "Never")}</Td>
                  <Td>{k.revoked_at ? <Badge tone="danger">{t("keys.revoked", "revoked")}</Badge> : k.expires_at ? formatDateTime(k.expires_at) : "—"}</Td>
                  <Td className="text-right">
                    {k.is_usable ? <Button size="sm" variant="outline" onClick={() => window.confirm(t("keys.confirmRevoke", "Revoke this key? Clients using it stop working immediately.")) && revoke.mutate(k.id)}>{t("keys.revoke", "Revoke")}</Button> : null}
                  </Td>
                </tr>
              ))}
            </tbody>
          </Table>
        )}
      </Card>
      {creating ? <CreateDialog onClose={() => setCreating(false)} onCreated={(tk) => { setCreating(false); setToken(tk); }} /> : null}
      {token ? <TokenDialog token={token} onClose={() => setToken(null)} /> : null}
    </div>
  );
}
