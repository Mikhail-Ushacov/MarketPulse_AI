import { Download, Plus, Search, Upload } from "lucide-react";
import { useEffect, useState } from "react";
import { useTranslation } from "react-i18next";
import { Link } from "react-router-dom";
import { toast } from "sonner";
import { download } from "@/api/client";
import { useDeleteProduct, useMatches, useProducts, type Product } from "@/api/hooks";
import { ImportDialog } from "@/features/products/ImportDialog";
import { MatchesPanel } from "@/features/products/MatchesPanel";
import { ProductSheet } from "@/features/products/ProductSheet";
import { useDebounced } from "@/hooks/useDebounced";
import { useUrlState } from "@/hooks/useUrlState";
import { Badge, Button, Card, EmptyState, Input, PageHeader, Skeleton, Table, Td, Th } from "@/components/ui/primitives";
import { formatMoney } from "@/lib/formatters";
import { cheapest, gapPct } from "@/lib/pricing";
import { num } from "@/lib/utils";
import { WriteButton } from "@/components/ui/WriteButton";
import { useAuthStore } from "@/stores/authStore";

export default function ProductsPage() {
  const { t } = useTranslation();
  const role = useAuthStore((s) => s.user?.role);
  const canEdit = role === "ADMIN";
  const [search, setSearch] = useUrlState("q");
  const [category, setCategory] = useUrlState("category");
  const [page, setPage] = useUrlState("page", "1");
  const [draft, setDraft] = useState(search);
  const debounced = useDebounced(draft);
  const [editing, setEditing] = useState<Product | "new" | null>(null);
  const [importing, setImporting] = useState(false);

  // The URL only follows the debounced value, so typing does not refetch on every key.
  useEffect(() => {
    if (debounced !== search) setSearch(debounced);
  }, [debounced, search, setSearch]);

  const products = useProducts({ search: search || undefined, category: category || undefined, page: Number(page) });
  const matches = useMatches();
  const remove = useDeleteProduct();
  const categories = [...new Set(products.data?.results.map((p) => p.category) ?? [])].sort();
  const pages = products.data ? Math.max(1, Math.ceil(products.data.count / 20)) : 1;

  return (
    <div>
      <PageHeader
        title={t("products.title", "Products")}
        description={t("products.subtitle", "Your catalog against what competitors charge")}
        actions={
          <>
            <Button variant="outline" onClick={() => void download("/api/v1/catalog/export/xlsx/", "marketpulse-report.xlsx").catch((e: Error) => toast.error(e.message))}>
              <Download className="h-3.5 w-3.5" />
              {t("products.export", "Excel report")}
            </Button>
            {canEdit || role === "VIEWER" ? (
              <>
                <WriteButton variant="outline" onClick={() => setImporting(true)}>
                  <Upload className="h-3.5 w-3.5" />
                  {t("products.import", "Import")}
                </WriteButton>
                <WriteButton onClick={() => setEditing("new")}>
                  <Plus className="h-3.5 w-3.5" />
                  {t("products.add", "Add product")}
                </WriteButton>
              </>
            ) : null}
          </>
        }
      />

      {matches.data && matches.data.count > 0 ? <MatchesPanel items={matches.data.results} canDecide={canEdit} /> : null}

      <Card>
        <div className="flex flex-wrap items-center gap-2 border-b border-line p-3">
          <div className="relative min-w-48 flex-1 sm:max-w-xs">
            <Search className="pointer-events-none absolute left-2.5 top-2.5 h-3.5 w-3.5 text-muted" />
            <Input
              className="pl-8"
              value={draft}
              onChange={(e) => setDraft(e.target.value)}
              placeholder={t("products.search", "SKU or title")}
              aria-label={t("products.search", "SKU or title")}
            />
          </div>
          <select
            value={category}
            onChange={(e) => setCategory(e.target.value)}
            aria-label={t("products.category", "Category")}
            className="h-8 rounded-md border border-line bg-surface px-2 text-xs"
          >
            <option value="">{t("products.allCategories", "All categories")}</option>
            {categories.map((c) => (
              <option key={c}>{c}</option>
            ))}
          </select>
        </div>

        {products.isLoading ? (
          <div className="space-y-2 p-4">
            {Array.from({ length: 6 }, (_, i) => (
              <Skeleton key={i} className="h-8 w-full" />
            ))}
          </div>
        ) : products.data?.results.length === 0 ? (
          <EmptyState
            title={t("products.empty", "No products match")}
            description={search ? t("products.emptySearch", "Try a shorter query or clear the category filter.") : t("products.emptyCatalog", "Add a product or import a spreadsheet to start tracking prices.")}
            action={canEdit && !search ? <Button onClick={() => setImporting(true)}>{t("products.import", "Import")}</Button> : undefined}
          />
        ) : (
          <Table>
            <thead>
              <tr>
                <Th>SKU</Th>
                <Th>{t("products.name", "Product")}</Th>
                <Th className="text-right">{t("products.ourPrice", "Our price")}</Th>
                <Th className="text-right">{t("products.cheapest", "Cheapest competitor")}</Th>
                <Th className="text-right">{t("products.gap", "Gap")}</Th>
                <Th className="text-right">{t("products.margin", "Margin")}</Th>
                <Th />
              </tr>
            </thead>
            <tbody>
              {products.data?.results.map((p) => {
                const low = cheapest(p.listings.filter((l) => l.is_active !== false && l.last_in_stock !== false).map((l) => l.last_price));
                const gap = gapPct(num(p.our_price) ?? 0, low);
                return (
                  <tr key={p.id} className="hover:bg-surface-2/60">
                    <Td className="font-mono text-[11px] text-muted">{p.sku}</Td>
                    <Td>
                      <Link to={`/products/${p.id}`} className="font-medium hover:text-accent hover:underline">
                        {p.title}
                      </Link>
                      <div className="text-[11px] text-muted">{p.category} · {p.listings.length} {t("products.listings", "listings")}</div>
                    </Td>
                    <Td className="text-right tabular-nums">{formatMoney(p.our_price, p.currency)}</Td>
                    <Td className="text-right tabular-nums">{low !== null ? formatMoney(low, p.currency) : "—"}</Td>
                    <Td className="text-right tabular-nums">
                      {gap === null ? "—" : <Badge tone={gap > 2 ? "danger" : gap < -2 ? "success" : "neutral"}>{gap > 0 ? "+" : ""}{gap.toFixed(1)}%</Badge>}
                    </Td>
                    <Td className="text-right tabular-nums">{p.margin_pct.toFixed(1)}%</Td>
                    <Td className="text-right">
                      {canEdit ? (
                        <span className="flex justify-end gap-1">
                          <Button size="sm" variant="ghost" onClick={() => setEditing(p)}>{t("common.edit", "Edit")}</Button>
                          <Button
                            size="sm"
                            variant="ghost"
                            className="text-bad"
                            onClick={() => {
                              if (window.confirm(t("products.confirmDelete", "Delete {{sku}} and its listings?", { sku: p.sku }))) remove.mutate(p.id);
                            }}
                          >
                            {t("common.delete", "Delete")}
                          </Button>
                        </span>
                      ) : null}
                    </Td>
                  </tr>
                );
              })}
            </tbody>
          </Table>
        )}

        {pages > 1 ? (
          <div className="flex items-center justify-between border-t border-line px-4 py-2 text-xs text-muted">
            <span>{products.data?.count} {t("products.total", "products")}</span>
            <div className="flex items-center gap-2">
              <Button size="sm" variant="outline" disabled={Number(page) <= 1} onClick={() => setPage(String(Number(page) - 1))}>←</Button>
              <span className="tabular-nums">{page} / {pages}</span>
              <Button size="sm" variant="outline" disabled={Number(page) >= pages} onClick={() => setPage(String(Number(page) + 1))}>→</Button>
            </div>
          </div>
        ) : null}
      </Card>

      {editing ? <ProductSheet product={editing === "new" ? null : editing} onClose={() => setEditing(null)} /> : null}
      {importing ? <ImportDialog onClose={() => setImporting(false)} /> : null}
    </div>
  );
}
