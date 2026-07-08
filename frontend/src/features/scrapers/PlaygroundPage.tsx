import { lazy, Suspense, useEffect, useMemo, useState } from "react";
import { useTranslation } from "react-i18next";
import { usePlayground } from "@/api/hooks";
import { Badge, Button, Card, CardHeader, Field, Input, Notice, PageHeader, Select, Skeleton } from "@/components/ui/primitives";
import { Tabs } from "@/components/ui/overlays";
import { useDebounced } from "@/hooks/useDebounced";

const CodeEditor = lazy(() => import("@/components/ui/CodeEditor"));

const DEFAULT_SELECTORS = [
  { name: "price", selector: ".price-box .product-price" },
  { name: "stock", selector: ".price-box .stock-status" },
];

export default function PlaygroundPage() {
  const { t } = useTranslation();
  const [source, setSource] = useState("url");
  const [url, setUrl] = useState(`${window.location.origin}/sandbox/shop/ssr/product/keychron-k2-pro/`);
  const [html, setHtml] = useState("<div class=\"price-box\"><span class=\"product-price\">4 490,00 ₴</span></div>");
  const [engine, setEngine] = useState("HTTPX_BS4");
  const [rows, setRows] = useState(DEFAULT_SELECTORS);
  const run = usePlayground();
  const { mutate } = run;

  const selectors = useMemo(() => Object.fromEntries(rows.filter((r) => r.name && r.selector).map((r) => [r.name, r.selector])), [rows]);
  const payload = useDebounced({ source, url, html, engine, selectors }, 600);

  // Re-run as the selectors change; URL fetches only on demand to avoid hammering a target.
  useEffect(() => {
    if (payload.source === "html" && Object.keys(payload.selectors).length) {
      mutate({ html: payload.html, selectors: payload.selectors });
    }
  }, [payload, mutate]);

  const result = run.data;

  return (
    <div>
      <PageHeader title={t("playground.title", "Selector playground")} description={t("playground.subtitle", "Try CSS selectors against a live page or pasted HTML before saving them into a profile")} />
      <div className="grid gap-4 xl:grid-cols-2">
        <Card>
          <CardHeader title={t("playground.input", "Input")} />
          <div className="space-y-3 p-4">
            <Tabs value={source} onValueChange={setSource} items={[{ value: "url", label: "URL" }, { value: "html", label: "HTML" }]} />
            {source === "url" ? (
              <div className="space-y-3">
                <Field label="URL"><Input value={url} onChange={(e) => setUrl(e.target.value)} /></Field>
                <div className="flex items-end gap-2">
                  <Field label={t("profiles.engine", "Engine")}>
                    <Select value={engine} onChange={(e) => setEngine(e.target.value)}>
                      <option value="HTTPX_BS4">HTTPX + BS4</option>
                      <option value="PLAYWRIGHT">Playwright</option>
                    </Select>
                  </Field>
                  <Button disabled={run.isPending || !Object.keys(selectors).length} onClick={() => mutate({ url, engine, selectors })}>{t("playground.fetch", "Fetch and test")}</Button>
                </div>
              </div>
            ) : (
              <Suspense fallback={<Skeleton className="h-60 w-full" />}>
                <CodeEditor value={html} onChange={setHtml} language="html" height="260px" label="HTML" />
              </Suspense>
            )}

            <div className="space-y-2">
              <div className="text-[11px] font-medium text-muted">{t("playground.selectors", "Selectors")}</div>
              {rows.map((row, i) => (
                <div key={i} className="flex gap-2">
                  <Input className="w-28" value={row.name} aria-label="name" onChange={(e) => setRows(rows.map((r, j) => (j === i ? { ...r, name: e.target.value } : r)))} />
                  <Input className="font-mono" value={row.selector} aria-label="selector" onChange={(e) => setRows(rows.map((r, j) => (j === i ? { ...r, selector: e.target.value } : r)))} />
                  <Button variant="ghost" size="icon" aria-label="remove" onClick={() => setRows(rows.filter((_, j) => j !== i))}>×</Button>
                </div>
              ))}
              <Button variant="outline" size="sm" onClick={() => setRows([...rows, { name: "", selector: "" }])}>{t("playground.add", "Add selector")}</Button>
            </div>
          </div>
        </Card>

        <Card>
          <CardHeader
            title={t("playground.result", "Result")}
            actions={result ? <><Badge>{result.origin}</Badge>{result.http_status ? <Badge>HTTP {result.http_status}</Badge> : null}<Badge>{Object.values(result.timings_ms).reduce((a, b) => a + b, 0)} ms</Badge></> : undefined}
          />
          <div className="space-y-3 p-4 text-xs">
            {run.error ? <Notice tone="danger">{run.error.message}</Notice> : null}
            {!result && !run.error ? <p className="text-muted">{t("playground.idle", "Results appear here.")}</p> : null}
            {result?.results.map((r) => (
              <div key={r.name} className="rounded-md border border-line p-3">
                <div className="mb-1 flex items-center gap-2">
                  <span className="font-medium">{r.name}</span>
                  <Badge tone={r.error ? "danger" : r.count > 0 ? "success" : "warning"}>{r.error ? "error" : `${r.count} ${t("playground.matches", "matches")}`}</Badge>
                  {r.parsed_price ? <Badge tone="accent">{t("playground.parsed", "parsed")} {r.parsed_price}</Badge> : null}
                </div>
                {r.error ? <p className="text-bad">{r.error}</p> : null}
                {r.values?.slice(0, 3).map((v, i) => <div key={i} className="truncate font-mono text-[11px] text-muted">“{v}”</div>)}
                {r.markup?.[0] ? <pre className="mt-1.5 max-h-24 overflow-auto rounded bg-surface-2 p-2 font-mono text-[10px]">{r.markup[0]}</pre> : null}
              </div>
            ))}
            {result?.offer ? <pre className="max-h-48 overflow-auto rounded bg-surface-2 p-2 font-mono text-[11px]">{JSON.stringify(result.offer, null, 2)}</pre> : null}
            {result?.offer_error ? <Notice tone="warning">{result.offer_error}</Notice> : null}
          </div>
        </Card>
      </div>
    </div>
  );
}
