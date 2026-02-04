import {
  createColumnHelper,
  flexRender,
  getCoreRowModel,
  useReactTable,
} from "@tanstack/react-table";
import { RefreshCw, X } from "lucide-react";
import { useMemo, useState } from "react";
import { useSearchParams } from "react-router-dom";
import {
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import {
  type Product,
  useListingSnapshotsQuery,
  useProductsQuery,
  useScrapeListingMutation,
} from "@/api/queries";
import { Badge, Button, Card, Input, Notice } from "@/components/ui/primitives";
import { formatDateTime, formatMoney, formatPctDelta } from "@/lib/formatters";

const columnHelper = createColumnHelper<Product>();

export function ProductsPage() {
  const [searchParams, setSearchParams] = useSearchParams();
  const search = searchParams.get("search") ?? "";
  const category = searchParams.get("category") ?? "";
  const [selectedListingId, setSelectedListingId] = useState<string | null>(null);

  const { data, isLoading, error } = useProductsQuery({
    search: search || undefined,
    category: category || undefined,
  });
  const scrapeMutation = useScrapeListingMutation();
  const { data: snapshots } = useListingSnapshotsQuery(selectedListingId);

  const selectedProduct = useMemo(() => {
    if (!selectedListingId || !data?.results) return null;
    return data.results.find((p) => p.listings.some((l) => l.id === selectedListingId)) ?? null;
  }, [data, selectedListingId]);

  const chartData = useMemo(() => {
    if (!snapshots || !selectedProduct) return [];
    const ourPrice = Number.parseFloat(selectedProduct.our_price);
    return [...snapshots].reverse().map((s) => ({
      date: s.scraped_at.slice(5, 10),
      competitorPrice: Number.parseFloat(s.price),
      ourPrice,
    }));
  }, [snapshots, selectedProduct]);

  const latestScreenshot = snapshots?.find((s) => Boolean(s.screenshot_url))?.screenshot_url;

  const columns = useMemo(
    () => [
      columnHelper.accessor("sku", {
        header: "SKU",
        cell: (info) => <span className="font-mono text-xs font-medium">{info.getValue()}</span>,
      }),
      columnHelper.accessor("title", {
        header: "Product",
        cell: (info) => (
          <div>
            <div className="font-medium text-zinc-900">{info.getValue()}</div>
            <div className="text-[11px] text-zinc-500">{info.row.original.category}</div>
          </div>
        ),
      }),
      columnHelper.accessor("our_price", {
        header: "Our Price",
        cell: (info) => (
          <div className="font-mono tabular-nums">
            <div>{formatMoney(info.getValue(), info.row.original.currency)}</div>
            <div className="text-[11px] text-zinc-500">
              Margin {info.row.original.margin_pct.toFixed(1)}%
            </div>
          </div>
        ),
      }),
      columnHelper.display({
        id: "competitor",
        header: "Competitor Offer",
        cell: (info) => {
          const listing = info.row.original.listings[0];
          if (!listing) return <span className="text-zinc-400">No listing</span>;
          const diff = listing.price_diff_pct;
          return (
            <div className="font-mono tabular-nums">
              <div className="flex items-center gap-1.5">
                <span>{formatMoney(listing.last_price, info.row.original.currency)}</span>
                {diff !== null ? (
                  <Badge tone={diff < 0 ? "danger" : "success"}>{formatPctDelta(diff)}</Badge>
                ) : null}
              </div>
              <div className="text-[11px] text-zinc-500">
                {listing.competitor_name} · {listing.scraper_engine} ·{" "}
                {listing.last_in_stock ? "In Stock" : "Out of Stock"}
              </div>
            </div>
          );
        },
      }),
      columnHelper.display({
        id: "actions",
        header: "",
        cell: (info) => {
          const listing = info.row.original.listings[0];
          if (!listing) return null;
          return (
            <div className="flex justify-end gap-1.5">
              <Button
                variant="outline"
                size="sm"
                onClick={() => setSelectedListingId(listing.id)}
              >
                History
              </Button>
              <Button
                variant="outline"
                size="sm"
                disabled={scrapeMutation.isPending}
                onClick={() => scrapeMutation.mutate(listing.id)}
              >
                <RefreshCw className="h-3 w-3" />
                Scrape
              </Button>
            </div>
          );
        },
      }),
    ],
    [scrapeMutation],
  );

  const table = useReactTable({
    data: data?.results ?? [],
    columns,
    getCoreRowModel: getCoreRowModel(),
  });

  function updateFilter(key: string, value: string) {
    const next = new URLSearchParams(searchParams);
    if (value) next.set(key, value);
    else next.delete(key);
    setSearchParams(next);
  }

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-base font-semibold tracking-tight">Catalog & Competitor Matrix</h1>
          <p className="text-xs text-zinc-500">
            Internal SKUs mapped to competitor SSR/SPA listings
          </p>
        </div>

        <div className="flex items-center gap-2">
          <Input
            className="w-56"
            placeholder="Search SKU or title..."
            value={search}
            onChange={(e) => updateFilter("search", e.target.value)}
          />
          <Input
            className="w-36"
            placeholder="Category..."
            value={category}
            onChange={(e) => updateFilter("category", e.target.value)}
          />
        </div>
      </div>

      {error ? <Notice tone="danger">{error.message}</Notice> : null}
      {scrapeMutation.isSuccess ? (
        <Notice tone="success">
          Enqueued scrape run{" "}
          <span className="font-mono">{scrapeMutation.data.run_id}</span>. Huey worker will record
          the new snapshot shortly.
        </Notice>
      ) : null}

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
        <Card className={selectedListingId ? "overflow-hidden lg:col-span-2" : "overflow-hidden lg:col-span-3"}>
          <div className="overflow-x-auto">
            <table className="w-full border-collapse text-left text-xs">
              <thead className="border-b border-zinc-200 bg-zinc-50 text-[11px] font-medium text-zinc-500">
                {table.getHeaderGroups().map((hg) => (
                  <tr key={hg.id}>
                    {hg.headers.map((header) => (
                      <th key={header.id} className="px-3 py-2">
                        {flexRender(header.column.columnDef.header, header.getContext())}
                      </th>
                    ))}
                  </tr>
                ))}
              </thead>
              <tbody className="divide-y divide-zinc-100">
                {isLoading ? (
                  <tr>
                    <td colSpan={5} className="px-3 py-8 text-center text-zinc-500">
                      Loading catalog...
                    </td>
                  </tr>
                ) : table.getRowModel().rows.length ? (
                  table.getRowModel().rows.map((row) => (
                    <tr key={row.id} className="hover:bg-zinc-50/70">
                      {row.getVisibleCells().map((cell) => (
                        <td key={cell.id} className="px-3 py-2.5 align-middle">
                          {flexRender(cell.column.columnDef.cell, cell.getContext())}
                        </td>
                      ))}
                    </tr>
                  ))
                ) : (
                  <tr>
                    <td colSpan={5} className="px-3 py-8 text-center text-zinc-500">
                      No products match current filter.
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        </Card>

        {selectedListingId && selectedProduct ? (
          <Card className="p-4">
            <div className="mb-3 flex items-start justify-between gap-2">
              <div>
                <div className="font-mono text-[11px] text-zinc-500">{selectedProduct.sku}</div>
                <h2 className="text-xs font-semibold">{selectedProduct.title}</h2>
              </div>
              <Button variant="ghost" size="sm" onClick={() => setSelectedListingId(null)}>
                <X className="h-3.5 w-3.5" />
              </Button>
            </div>

            <div className="h-52 w-full">
              <ResponsiveContainer width="100%" height="100%">
                <LineChart data={chartData}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#e4e4e7" />
                  <XAxis dataKey="date" tick={{ fontSize: 10 }} />
                  <YAxis tick={{ fontSize: 10 }} domain={["auto", "auto"]} />
                  <Tooltip />
                  <Line
                    type="monotone"
                    dataKey="competitorPrice"
                    name="Competitor"
                    stroke="#18181b"
                    strokeWidth={2}
                    dot={false}
                  />
                  <Line
                    type="monotone"
                    dataKey="ourPrice"
                    name="Our Price"
                    stroke="#059669"
                    strokeDasharray="4 4"
                    dot={false}
                  />
                </LineChart>
              </ResponsiveContainer>
            </div>

            {latestScreenshot ? (
              <div className="mt-4">
                <div className="mb-1 text-[11px] font-medium text-zinc-500">
                  Latest Playwright Visual Proof
                </div>
                <a href={latestScreenshot} target="_blank" rel="noreferrer">
                  <img
                    src={latestScreenshot}
                    alt="Playwright proof"
                    className="w-full rounded border border-zinc-200 object-cover"
                  />
                </a>
              </div>
            ) : null}

            <div className="mt-4 space-y-1.5 border-t border-zinc-100 pt-3">
              <div className="text-[11px] font-medium text-zinc-500">Latest Snapshots</div>
              {snapshots?.slice(0, 5).map((snap) => (
                <div
                  key={snap.id}
                  className="flex items-center justify-between font-mono text-[11px] text-zinc-600"
                >
                  <span>{formatDateTime(snap.scraped_at)}</span>
                  <span>{formatMoney(snap.price, selectedProduct.currency)}</span>
                </div>
              ))}
            </div>
          </Card>
        ) : null}
      </div>
    </div>
  );
}