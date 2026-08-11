import { Star, X } from "lucide-react";
import { useTranslation } from "react-i18next";
import { Link } from "react-router-dom";
import { useRemoveWatch, useWatchlist } from "@/api/hooks";
import { Badge, Card, CardHeader, EmptyState, Skeleton } from "@/components/ui/primitives";
import { formatMoney } from "@/lib/formatters";

export function WatchlistCard() {
  const { t } = useTranslation();
  const watchlist = useWatchlist();
  const remove = useRemoveWatch();
  const items = watchlist.data ?? [];

  return (
    <Card>
      <CardHeader
        title={t("watchlist.title", "Watchlist")}
        description={t("watchlist.hint", "SKUs you follow, flagged when a competitor goes below your threshold")}
      />
      {watchlist.isLoading ? <Skeleton className="m-4 h-16" /> : null}
      {watchlist.data && items.length === 0 ? (
        <EmptyState
          title={t("watchlist.empty", "No SKUs on your watchlist")}
          description={t("watchlist.emptyHint", "Open a product and press Watch to follow it here.")}
        />
      ) : null}
      <ul className="divide-y divide-line text-xs">
        {items.map((item) => (
          <li key={item.id} className="flex items-center gap-3 px-4 py-2.5">
            <Star className={item.triggered ? "h-3.5 w-3.5 fill-warn text-warn" : "h-3.5 w-3.5 text-muted"} aria-hidden />
            <Link to={`/products/${item.product}`} className="min-w-0 flex-1 truncate hover:underline">
              <span className="font-mono text-[11px] text-muted">{item.sku}</span> {item.title}
            </Link>
            <span className="hidden tabular-nums text-muted sm:block">
              {item.cheapest_price !== null ? formatMoney(item.cheapest_price, item.currency) : "—"}
            </span>
            {item.gap_pct !== null ? (
              <Badge tone={item.triggered ? "warning" : "neutral"}>
                {item.gap_pct > 0 ? "-" : "+"}
                {Math.abs(item.gap_pct).toFixed(1)}%
              </Badge>
            ) : null}
            <button
              type="button"
              className="rounded p-1 text-muted hover:bg-surface-2 hover:text-fg"
              aria-label={t("watchlist.remove", "Remove from watchlist")}
              onClick={() => remove.mutate(item.id)}
            >
              <X className="h-3.5 w-3.5" />
            </button>
          </li>
        ))}
      </ul>
    </Card>
  );
}
