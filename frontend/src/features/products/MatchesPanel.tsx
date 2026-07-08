import { useTranslation } from "react-i18next";
import { useDecideMatch, type MatchSuggestion } from "@/api/hooks";
import { Badge, Button, Card, CardHeader } from "@/components/ui/primitives";
import { formatMoney } from "@/lib/formatters";

/** Products discovery found on a competitor site that look like ours but share no SKU. */
export function MatchesPanel({ items, canDecide }: { items: MatchSuggestion[]; canDecide: boolean }) {
  const { t } = useTranslation();
  const decide = useDecideMatch();
  return (
    <Card className="mb-4">
      <CardHeader
        title={t("matches.title", "Possible matches")}
        description={t("matches.hint", "Found while crawling a competitor catalog. Confirm to start tracking the page.")}
      />
      <ul className="divide-y divide-line text-xs">
        {items.slice(0, 5).map((m) => (
          <li key={m.id} className="flex flex-wrap items-center gap-3 px-4 py-2.5">
            <div className="min-w-0 flex-1">
              <div className="truncate font-medium">{m.scraped_title}</div>
              <div className="truncate text-muted">
                {m.competitor_name} → <span className="font-mono">{m.sku}</span> {m.product_title} · {formatMoney(m.price)}
              </div>
            </div>
            <Badge tone={m.confidence >= 85 ? "success" : "warning"}>{Math.round(m.confidence)}%</Badge>
            {canDecide ? (
              <div className="flex gap-1">
                <Button size="sm" variant="outline" disabled={decide.isPending} onClick={() => decide.mutate({ id: m.id, confirm: false })}>{t("matches.no", "Not a match")}</Button>
                <Button size="sm" disabled={decide.isPending} onClick={() => decide.mutate({ id: m.id, confirm: true })}>{t("matches.yes", "Track it")}</Button>
              </div>
            ) : null}
          </li>
        ))}
      </ul>
    </Card>
  );
}
