import { useMemo, useState } from "react";
import { useTranslation } from "react-i18next";
import { toast } from "sonner";
import { useProposePrice, type Product } from "@/api/hooks";
import { Badge, Button, Card, CardHeader } from "@/components/ui/primitives";
import { formatMoney } from "@/lib/formatters";
import { cheapest, round2, simulate } from "@/lib/pricing";
import { num } from "@/lib/utils";
import { WriteButton } from "@/components/ui/WriteButton";
import { useAuthStore } from "@/stores/authStore";

function Slider({ label, value, min, max, step, onChange, format }: { label: string; value: number; min: number; max: number; step: number; onChange: (v: number) => void; format: (v: number) => string }) {
  return (
    <label className="block">
      <div className="mb-1 flex justify-between text-[11px]">
        <span className="font-medium text-muted">{label}</span>
        <span className="tabular-nums">{format(value)}</span>
      </div>
      <input type="range" min={min} max={max} step={step} value={value} onChange={(e) => onChange(Number(e.target.value))} className="w-full accent-[var(--accent)]" />
    </label>
  );
}

export function Simulator({ product }: { product: Product }) {
  const { t } = useTranslation();
  const canPropose = useAuthStore((s) => s.user?.role) !== undefined;
  const propose = useProposePrice();
  const ours = num(product.our_price) ?? 0;
  const baseCost = num(product.cost_price) ?? 0;
  const baseMargin = num(product.min_margin_pct) ?? 10;
  const currency = product.currency ?? "UAH";

  const competitorPrices = useMemo(
    () => product.listings.filter((l) => l.is_active !== false && l.last_in_stock !== false).map((l) => num(l.last_price)).filter((v): v is number => v !== null),
    [product.listings],
  );
  const low = cheapest(competitorPrices.map(String));

  const [price, setPrice] = useState(ours);
  const [cost, setCost] = useState(baseCost);
  const [minMargin, setMinMargin] = useState(baseMargin);
  const [elasticity, setElasticity] = useState(-1.5);

  const sim = simulate({ ourPrice: ours, cost: baseCost, minMarginPct: baseMargin, competitorPrices }, price, cost, minMargin, elasticity);
  const lo = Math.max(1, Math.floor(Math.min(ours, low ?? ours, baseCost) * 0.7));
  const hi = Math.ceil(Math.max(ours, ...competitorPrices, baseCost) * 1.3);
  const changed = round2(price) !== round2(ours);

  return (
    <Card>
      <CardHeader title={t("sim.title", "What-if simulator")} description={t("sim.hint", "Move the sliders to see margin and market position before changing a price.")} />
      <div className="grid gap-5 p-4 lg:grid-cols-2">
        <div className="space-y-4">
          <Slider label={t("sim.price", "Our price")} value={price} min={lo} max={hi} step={Math.max(1, Math.round((hi - lo) / 400))} onChange={setPrice} format={(v) => formatMoney(v, currency)} />
          <Slider label={t("sim.cost", "Cost")} value={cost} min={Math.floor(baseCost * 0.7)} max={Math.ceil(baseCost * 1.3)} step={Math.max(1, Math.round(baseCost / 400))} onChange={setCost} format={(v) => formatMoney(v, currency)} />
          <Slider label={t("sim.minMargin", "Minimum margin")} value={minMargin} min={0} max={40} step={0.5} onChange={setMinMargin} format={(v) => `${v.toFixed(1)}%`} />
          <Slider label={t("sim.elasticity", "Price elasticity (assumption)")} value={elasticity} min={-4} max={0} step={0.1} onChange={setElasticity} format={(v) => v.toFixed(1)} />
          <p className="text-[11px] text-muted">
            {t("sim.assumption", "Elasticity is not measured from your sales. It only drives the profit estimate; margin and ranking use real numbers.")}
          </p>
        </div>

        <dl className="grid grid-cols-2 gap-x-4 gap-y-3 text-xs">
          <div><dt className="text-[11px] text-muted">{t("sim.margin", "Margin")}</dt><dd className="text-lg font-semibold tabular-nums">{sim.margin.toFixed(1)}%</dd></div>
          <div><dt className="text-[11px] text-muted">{t("sim.markup", "Markup")}</dt><dd className="text-lg font-semibold tabular-nums">{sim.markup.toFixed(1)}%</dd></div>
          <div><dt className="text-[11px] text-muted">{t("sim.unitProfit", "Profit per unit")}</dt><dd className="tabular-nums">{formatMoney(sim.unitProfit, currency)}</dd></div>
          <div><dt className="text-[11px] text-muted">{t("sim.breakEven", "Break-even price")}</dt><dd className="tabular-nums">{formatMoney(sim.breakEven, currency)}</dd></div>
          <div><dt className="text-[11px] text-muted">{t("sim.floor", "Margin floor")}</dt><dd className="tabular-nums">{formatMoney(sim.floor, currency)}</dd></div>
          <div><dt className="text-[11px] text-muted">{t("sim.gap", "Gap to cheapest")}</dt><dd className="tabular-nums">{sim.gap === null ? "—" : `${sim.gap > 0 ? "+" : ""}${sim.gap.toFixed(1)}%`}</dd></div>
          <div><dt className="text-[11px] text-muted">{t("sim.rank", "Price rank")}</dt><dd className="tabular-nums">{sim.rank} / {sim.of}</dd></div>
          <div>
            <dt className="text-[11px] text-muted">{t("sim.profit", "Estimated profit vs today")}</dt>
            <dd className="tabular-nums">{sim.profitDeltaPct === null ? "—" : `${sim.profitDeltaPct > 0 ? "+" : ""}${sim.profitDeltaPct.toFixed(0)}%`}</dd>
          </div>
          <div className="col-span-2 flex flex-wrap items-center gap-2 pt-1">
            {sim.belowFloor ? <Badge tone="danger">{t("sim.belowFloor", "Below the margin floor")}</Badge> : <Badge tone="success">{t("sim.aboveFloor", "Above the margin floor")}</Badge>}
            <span className="flex-1" />
            <Button variant="outline" size="sm" onClick={() => { setPrice(ours); setCost(baseCost); setMinMargin(baseMargin); }}>{t("sim.reset", "Reset")}</Button>
            {canPropose && changed ? (
              <WriteButton
                size="sm"
                disabled={propose.isPending}
                onClick={() =>
                  propose.mutate(
                    { product: product.id, new_price: round2(price).toFixed(2), reason: "Proposed from the what-if simulator" },
                    { onSuccess: () => toast.success(t("sim.proposed", "Sent for approval")) },
                  )
                }
              >
                {t("sim.propose", "Propose {{price}}", { price: formatMoney(price, currency) })}
              </WriteButton>
            ) : null}
          </div>
        </dl>
      </div>
    </Card>
  );
}
