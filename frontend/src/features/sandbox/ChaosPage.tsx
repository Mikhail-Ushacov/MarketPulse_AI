import { useState } from "react";
import { useTranslation } from "react-i18next";
import { useChaos, useChaosAction, useChaosPresets, useUpdateChaos, type ChaosConfig } from "@/api/hooks";
import { Switch } from "@/components/ui/overlays";
import { Button, Card, CardHeader, Notice, PageHeader, Skeleton } from "@/components/ui/primitives";

const TARGET_LABEL: Record<string, string> = { DEMOSHOP: "DemoShop", TECHBAZAAR: "TechBazaar", WEBHOOK_SINK: "Webhook sink" };

function Slider({ label, hint, value, max, unit, onCommit }: { label: string; hint?: string; value: number; max: number; unit: string; onCommit: (v: number) => void }) {
  const [draft, setDraft] = useState<number | null>(null);
  const shown = draft ?? value;
  return (
    <label className="block">
      <div className="mb-1 flex justify-between text-[11px]"><span className="font-medium text-muted">{label}</span><span className="tabular-nums">{shown}{unit}</span></div>
      <input
        type="range" min={0} max={max} step={max > 100 ? 50 : 1} value={shown}
        onChange={(e) => setDraft(Number(e.target.value))}
        onPointerUp={() => { if (draft !== null && draft !== value) onCommit(draft); setDraft(null); }}
        onKeyUp={() => { if (draft !== null && draft !== value) onCommit(draft); setDraft(null); }}
        className="w-full accent-[var(--accent)]"
      />
      {hint ? <span className="text-[11px] text-muted">{hint}</span> : null}
    </label>
  );
}

function TargetCard({ config }: { config: ChaosConfig }) {
  const { t } = useTranslation();
  const update = useUpdateChaos();
  const action = useChaosAction();
  const patch = (body: Partial<ChaosConfig>) => update.mutate({ target: config.target, body });
  const isSink = config.target === "WEBHOOK_SINK";
  const calm = !config.latency_ms && !config.error_rate_5xx && !config.max_rpm && !config.captcha_rate && !config.broken_selectors;

  return (
    <Card>
      <CardHeader
        title={TARGET_LABEL[config.target] ?? config.target}
        description={calm ? t("chaos.calm", "Behaving normally") : t("chaos.faulty", "Faults are active")}
        actions={<Button size="sm" variant="outline" disabled={calm || action.isPending} onClick={() => action.mutate({ kind: "reset", target: config.target })}>{t("chaos.reset", "Reset")}</Button>}
      />
      <div className="space-y-4 p-4">
        <Slider label={t("chaos.latency", "Added latency")} value={config.latency_ms ?? 0} max={5000} unit=" ms" onCommit={(v) => patch({ latency_ms: v })} />
        <Slider label={t("chaos.errors", "Server errors (5xx)")} value={config.error_rate_5xx ?? 0} max={100} unit="%" onCommit={(v) => patch({ error_rate_5xx: v })} hint={isSink ? t("chaos.sinkHint", "Failed deliveries show the webhook retry behaviour.") : undefined} />
        {!isSink ? (
          <>
            <Slider label={t("chaos.rpm", "Rate limit (429 above)")} value={config.max_rpm ?? 0} max={300} unit=" rpm" onCommit={(v) => patch({ max_rpm: v })} hint={t("chaos.rpmHint", "0 turns the limit off.")} />
            <Slider label={t("chaos.captcha", "Captcha wall")} value={config.captcha_rate ?? 0} max={100} unit="%" onCommit={(v) => patch({ captcha_rate: v })} />
            <div className="flex items-center justify-between text-xs">
              <span><span className="font-medium">{t("chaos.broken", "Redesigned layout")}</span><span className="block text-[11px] text-muted">{t("chaos.brokenHint", "Class names change, so selectors stop matching.")}</span></span>
              <Switch label={t("chaos.broken", "Redesigned layout")} checked={config.broken_selectors ?? false} onCheckedChange={(v) => patch({ broken_selectors: v })} />
            </div>
          </>
        ) : null}
      </div>
    </Card>
  );
}

export default function ChaosPage() {
  const { t } = useTranslation();
  const chaos = useChaos();
  const presets = useChaosPresets();
  const action = useChaosAction();
  return (
    <div>
      <PageHeader title={t("chaos.title", "Chaos control")} description={t("chaos.subtitle", "Make the demo storefronts misbehave and watch the pipeline cope")} />
      <Notice tone="warning" className="mb-4">{t("chaos.warning", "Faults apply to the built-in sandbox only. Real competitor sites are never touched.")}</Notice>
      <div className="mb-4 flex flex-wrap items-center gap-2">
        <span className="text-xs text-muted">{t("chaos.presets", "Presets")}</span>
        {presets.data?.map((p) => <Button key={p.key} size="sm" variant="outline" disabled={action.isPending} onClick={() => action.mutate({ kind: "preset", preset: p.key })}>{p.name}</Button>)}
      </div>
      {chaos.isLoading ? <Skeleton className="h-64 w-full" /> : (
        <div className="grid gap-4 lg:grid-cols-3">{chaos.data?.map((c) => <TargetCard key={c.target} config={c} />)}</div>
      )}
    </div>
  );
}
