import { useState } from "react";
import { useTranslation } from "react-i18next";
import { useRulePreview, useRules, useRunRule, useSaveRule, type RepricingRule } from "@/api/hooks";
import { Sheet } from "@/components/ui/overlays";
import { Badge, Button, Card, CardHeader, EmptyState, Field, Input, Select, Skeleton, Table, Td, Th } from "@/components/ui/primitives";
import { formatMoney } from "@/lib/formatters";

const STRATEGIES = [
  ["BEAT_LOWEST_PCT", "Undercut the cheapest by %"],
  ["MATCH_LOWEST", "Match the cheapest"],
  ["STAY_ABOVE_FLOOR", "Margin floor plus %"],
] as const;

function RuleSheet({ rule, onClose }: { rule: RepricingRule | null; onClose: () => void }) {
  const { t } = useTranslation();
  const save = useSaveRule();
  const [form, setForm] = useState({
    name: rule?.name ?? "",
    strategy: rule?.strategy ?? "BEAT_LOWEST_PCT",
    value: rule?.value ?? "1",
    ceiling_price: rule?.ceiling_price ?? "",
    category: rule?.category ?? "",
    sku: rule?.sku ?? "",
  });
  const set = (k: keyof typeof form) => (e: { target: { value: string } }) => setForm({ ...form, [k]: e.target.value });
  return (
    <Sheet open onOpenChange={(o) => !o && onClose()} title={rule ? t("rules.edit", "Edit rule") : t("rules.add", "New rule")}>
      <form
        className="space-y-3"
        onSubmit={(e) => {
          e.preventDefault();
          save.mutate({ id: rule?.id, body: { ...form, strategy: form.strategy as RepricingRule["strategy"], ceiling_price: form.ceiling_price || null } }, { onSuccess: onClose });
        }}
      >
        <Field label={t("rules.name", "Name")}><Input value={form.name} onChange={set("name")} required /></Field>
        <Field label={t("rules.strategy", "Strategy")}>
          <Select className="w-full" value={form.strategy} onChange={set("strategy")}>
            {STRATEGIES.map(([v, label]) => <option key={v} value={v}>{t(`rules.strategy.${v}`, label)}</option>)}
          </Select>
        </Field>
        <div className="grid grid-cols-2 gap-3">
          <Field label={t("rules.value", "Percent")}><Input inputMode="decimal" value={form.value} onChange={set("value")} disabled={form.strategy === "MATCH_LOWEST"} /></Field>
          <Field label={t("rules.ceiling", "Ceiling price")}><Input inputMode="decimal" value={form.ceiling_price} onChange={set("ceiling_price")} placeholder="—" /></Field>
        </div>
        <div className="grid grid-cols-2 gap-3">
          <Field label={t("rules.category", "Only category")}><Input value={form.category} onChange={set("category")} placeholder={t("rules.all", "all")} /></Field>
          <Field label={t("rules.sku", "Only SKU")}><Input value={form.sku} onChange={set("sku")} placeholder={t("rules.all", "all")} /></Field>
        </div>
        <div className="flex justify-end gap-2 pt-2">
          <Button variant="outline" onClick={onClose}>{t("common.cancel", "Cancel")}</Button>
          <Button type="submit" disabled={save.isPending}>{t("common.save", "Save")}</Button>
        </div>
      </form>
    </Sheet>
  );
}

function Preview({ ruleId, isAdmin }: { ruleId: string; isAdmin: boolean }) {
  const { t } = useTranslation();
  const preview = useRulePreview(ruleId);
  const run = useRunRule();
  if (preview.isLoading) return <Skeleton className="m-4 h-20" />;
  const rows = preview.data ?? [];
  const moving = rows.filter((r) => r.changes);
  return (
    <div className="border-t border-line">
      <div className="flex items-center justify-between px-4 py-2 text-xs text-muted">
        <span>{t("rules.dryRun", "Dry run: {{n}} of {{total}} products would change. Nothing is saved.", { n: moving.length, total: rows.length })}</span>
        {isAdmin ? <Button size="sm" disabled={!moving.length || run.isPending} onClick={() => run.mutate(ruleId)}>{t("rules.run", "Queue {{n}} changes", { n: moving.length })}</Button> : null}
      </div>
      <Table>
        <thead><tr><Th>SKU</Th><Th className="text-right">{t("rules.now", "Now")}</Th><Th className="text-right">{t("rules.target", "Target")}</Th><Th className="text-right">{t("rules.cheapest", "Cheapest")}</Th><Th>{t("rules.note", "Note")}</Th></tr></thead>
        <tbody>
          {rows.map((r) => (
            <tr key={r.sku} className={r.changes ? "" : "opacity-60"}>
              <Td className="font-mono text-[11px]">{r.sku}</Td>
              <Td className="text-right tabular-nums">{formatMoney(r.current_price)}</Td>
              <Td className="text-right tabular-nums">{r.target_price ? <b>{formatMoney(r.target_price)}</b> : "—"}</Td>
              <Td className="text-right tabular-nums">{formatMoney(r.cheapest_competitor)}</Td>
              <Td className="text-muted">{r.note}</Td>
            </tr>
          ))}
        </tbody>
      </Table>
    </div>
  );
}

export function RulesPanel({ isAdmin }: { isAdmin: boolean }) {
  const { t } = useTranslation();
  const rules = useRules();
  const [editing, setEditing] = useState<RepricingRule | "new" | null>(null);
  const [open, setOpen] = useState<string | null>(null);

  return (
    <div className="space-y-3">
      {isAdmin ? <div className="flex justify-end"><Button onClick={() => setEditing("new")}>{t("rules.add", "New rule")}</Button></div> : null}
      {rules.data?.results.length === 0 ? <Card><EmptyState title={t("rules.empty", "No rules yet")} description={t("rules.emptyHint", "A rule describes a pricing strategy; preview shows its effect before anything is queued.")} /></Card> : null}
      {rules.data?.results.map((r) => (
        <Card key={r.id}>
          <CardHeader
            title={r.name}
            description={`${t(`rules.strategy.${r.strategy}`, r.strategy)}${r.strategy === "MATCH_LOWEST" ? "" : ` · ${r.value}%`}${r.category ? ` · ${r.category}` : ""}${r.sku ? ` · ${r.sku}` : ""}`}
            actions={
              <>
                {!r.is_active ? <Badge>{t("rules.inactive", "inactive")}</Badge> : null}
                <Button size="sm" variant="outline" onClick={() => setOpen(open === r.id ? null : r.id)}>{open === r.id ? t("rules.hide", "Hide preview") : t("rules.preview", "Preview")}</Button>
                {isAdmin ? <Button size="sm" variant="ghost" onClick={() => setEditing(r)}>{t("common.edit", "Edit")}</Button> : null}
              </>
            }
          />
          {open === r.id ? <Preview ruleId={r.id} isAdmin={isAdmin} /> : null}
        </Card>
      ))}
      {editing ? <RuleSheet rule={editing === "new" ? null : editing} onClose={() => setEditing(null)} /> : null}
    </div>
  );
}
