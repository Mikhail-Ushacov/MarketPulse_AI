import { ArrowLeft, Play, Plus, Star } from "lucide-react";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { Link, useParams } from "react-router-dom";
import { useAddWatch, useDeleteListing, usePriceChanges, useProduct, useRemoveWatch, useScrapeNow, useWatchlist, type ListingSummary } from "@/api/hooks";
import { WriteButton } from "@/components/ui/WriteButton";
import { ListingSheet } from "@/features/products/ListingSheet";
import { PriceChart } from "@/features/products/PriceChart";
import { Simulator } from "@/features/products/Simulator";
import { Badge, Button, Card, CardHeader, EmptyState, PageHeader, Skeleton, Stat, Table, Td, Th } from "@/components/ui/primitives";
import { ChangeStatusBadge } from "@/components/ui/status";
import { formatDateTime, formatMoney, formatRelative } from "@/lib/formatters";
import { cheapest, gapPct, marginFloor } from "@/lib/pricing";
import { num } from "@/lib/utils";
import { useAuthStore } from "@/stores/authStore";

export default function ProductDetailPage() {
  const { t } = useTranslation();
  const { id } = useParams();
  const canEdit = useAuthStore((s) => s.user?.role) === "ADMIN";
  const product = useProduct(id);
  const changes = usePriceChanges({ product: id });
  const scrape = useScrapeNow();
  const remove = useDeleteListing();
  const watchlist = useWatchlist();
  const addWatch = useAddWatch();
  const removeWatch = useRemoveWatch();
  const [editing, setEditing] = useState<ListingSummary | "new" | null>(null);

  if (product.isLoading) return <Skeleton className="h-64 w-full" />;
  const p = product.data;
  if (!p) return <EmptyState title={t("product.notFound", "Product not found")} action={<Link to="/products" className="text-xs text-accent">{t("product.back", "Back to products")}</Link>} />;

  const ours = num(p.our_price) ?? 0;
  const cost = num(p.cost_price) ?? 0;
  const floor = marginFloor(cost, num(p.min_margin_pct) ?? 10);
  const live = p.listings.filter((l) => l.is_active !== false && l.last_in_stock !== false);
  const low = cheapest(live.map((l) => l.last_price));
  const gap = gapPct(ours, low);
  const watched = watchlist.data?.find((i) => i.product === p.id);

  return (
    <div className="space-y-4">
      <Link to="/products" className="inline-flex items-center gap-1 text-xs text-muted hover:text-fg"><ArrowLeft className="h-3 w-3" />{t("product.back", "Back to products")}</Link>
      <PageHeader
        title={p.title}
        description={`${p.sku} · ${p.category}`}
        actions={
          watched ? (
            <Button variant="outline" size="sm" onClick={() => removeWatch.mutate(watched.id)}>
              <Star className="h-3.5 w-3.5 fill-warn text-warn" />{t("watchlist.unwatch", "Watching")}
            </Button>
          ) : (
            <WriteButton variant="outline" size="sm" onClick={() => addWatch.mutate({ product: p.id })}>
              <Star className="h-3.5 w-3.5" />{t("watchlist.watch", "Watch")}
            </WriteButton>
          )
        }
      />

      <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
        <Stat label={t("products.ourPrice", "Our price")} value={formatMoney(ours, p.currency)} hint={`${t("products.cost", "Cost")}: ${formatMoney(cost, p.currency)}`} />
        <Stat label={t("products.margin", "Margin")} value={`${p.margin_pct.toFixed(1)}%`} hint={`${t("sim.floor", "Margin floor")}: ${formatMoney(floor, p.currency)}`} />
        <Stat label={t("products.cheapest", "Cheapest competitor")} value={low !== null ? formatMoney(low, p.currency) : "—"} hint={`${live.length} ${t("product.inStock", "in stock")}`} />
        <Stat label={t("products.gap", "Gap")} value={gap === null ? "—" : `${gap > 0 ? "+" : ""}${gap.toFixed(1)}%`} hint={gap === null ? undefined : gap > 0 ? t("product.pricier", "We are more expensive") : t("product.cheaper", "We are cheaper")} />
      </div>

      <Card>
        <CardHeader title={t("product.history", "Competitor prices")} description={t("product.historyHint", "Last 90 observations per listing. Held-back prices are left out.")} />
        <div className="p-4">
          <PriceChart listings={p.listings} ourPrice={ours} floor={floor} currency={p.currency ?? "UAH"} />
        </div>
      </Card>

      <Simulator key={`${p.id}-${p.our_price}`} product={p} />

      <Card>
        <CardHeader
          title={t("product.listings", "Tracked pages")}
          actions={canEdit ? <Button size="sm" onClick={() => setEditing("new")}><Plus className="h-3.5 w-3.5" />{t("listing.add", "Track a competitor page")}</Button> : undefined}
        />
        {p.listings.length === 0 ? (
          <EmptyState title={t("product.noListings", "Nothing is tracked yet")} description={t("product.noListingsHint", "Add a competitor URL and a scraper profile to start collecting prices.")} />
        ) : (
          <Table>
            <thead><tr><Th>{t("listing.competitor", "Competitor")}</Th><Th className="text-right">{t("product.price", "Price")}</Th><Th>{t("product.stock", "Stock")}</Th><Th>{t("product.checked", "Checked")}</Th><Th /></tr></thead>
            <tbody>
              {p.listings.map((l) => (
                <tr key={l.id}>
                  <Td>
                    <div className="font-medium">{l.competitor_name}</div>
                    <a href={l.url} target="_blank" rel="noreferrer" className="block max-w-72 truncate text-[11px] text-muted hover:text-accent">{l.url}</a>
                  </Td>
                  <Td className="text-right tabular-nums">
                    {formatMoney(l.last_price, p.currency)}
                    {l.last_old_price ? <div className="text-[11px] text-muted line-through">{formatMoney(l.last_old_price, p.currency)}</div> : null}
                  </Td>
                  <Td>{l.last_in_stock === null ? "—" : l.last_in_stock ? <Badge tone="success">{t("product.available", "in stock")}</Badge> : <Badge tone="warning">{t("product.out", "out of stock")}</Badge>}</Td>
                  <Td className="text-muted">{formatRelative(l.last_checked_at)}</Td>
                  <Td className="text-right">
                    <span className="flex justify-end gap-1">
                      <Button size="sm" variant="ghost" disabled={scrape.isPending} onClick={() => scrape.mutate(l.id)}><Play className="h-3 w-3" />{t("product.scrape", "Scrape")}</Button>
                      {canEdit ? (
                        <>
                          <Button size="sm" variant="ghost" onClick={() => setEditing(l)}>{t("common.edit", "Edit")}</Button>
                          <Button size="sm" variant="ghost" className="text-bad" onClick={() => window.confirm(t("listing.confirmDelete", "Stop tracking this page?")) && remove.mutate(l.id)}>{t("common.delete", "Delete")}</Button>
                        </>
                      ) : null}
                    </span>
                  </Td>
                </tr>
              ))}
            </tbody>
          </Table>
        )}
      </Card>

      <Card>
        <CardHeader title={t("product.priceLog", "Price changes")} />
        {changes.data?.results.length ? (
          <ol className="divide-y divide-line text-xs">
            {changes.data.results.map((c) => (
              <li key={c.id} className="flex flex-wrap items-center gap-3 px-4 py-2.5">
                <span className="w-28 text-muted">{formatDateTime(c.created_at)}</span>
                <span className="tabular-nums">{formatMoney(c.old_price, p.currency)} → <b>{formatMoney(c.new_price, p.currency)}</b></span>
                <ChangeStatusBadge status={c.status} />
                <Badge>{c.source}</Badge>
                <span className="min-w-0 flex-1 truncate text-muted">{c.reason}</span>
              </li>
            ))}
          </ol>
        ) : (
          <EmptyState title={t("product.noChanges", "No price changes yet")} description={t("product.noChangesHint", "Use the simulator above to propose one.")} />
        )}
      </Card>

      {editing ? <ListingSheet productId={p.id} listing={editing === "new" ? null : editing} onClose={() => setEditing(null)} /> : null}
    </div>
  );
}
