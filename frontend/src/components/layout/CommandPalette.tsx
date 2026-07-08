import { Command } from "cmdk";
import { Download, Languages, Moon, Play, Search, Sun } from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import { useTranslation } from "react-i18next";
import { useNavigate } from "react-router-dom";
import { toast } from "sonner";
import { download } from "@/api/client";
import { useIncidents, useLaunchBatch, useProducts } from "@/api/hooks";
import { NAV_GROUPS } from "@/components/layout/nav";
import { Dialog } from "@/components/ui/overlays";
import { Kbd } from "@/components/ui/primitives";
import { resolveTheme, useThemeStore } from "@/lib/theme";
import { useAuthStore } from "@/stores/authStore";

interface Props {
  open: boolean;
  onOpenChange: (open: boolean) => void;
}

const itemClass =
  "flex cursor-pointer items-center gap-2 rounded-md px-2 py-1.5 text-xs text-fg aria-selected:bg-accent-soft aria-selected:text-accent";

export function CommandPalette({ open, onOpenChange }: Props) {
  const { t, i18n } = useTranslation();
  const navigate = useNavigate();
  const role = useAuthStore((s) => s.user?.role);
  const { choice, setChoice } = useThemeStore();
  const [query, setQuery] = useState("");
  const launchBatch = useLaunchBatch();

  useEffect(() => {
    if (!open) setQuery("");
  }, [open]);

  const searching = query.trim().length >= 2;
  const products = useProducts({ search: searching ? query.trim() : undefined });
  const incidents = useIncidents({ search: searching ? query.trim() : undefined });

  const go = (to: string) => () => {
    onOpenChange(false);
    navigate(to);
  };

  const pages = useMemo(
    () =>
      NAV_GROUPS.flatMap((g) => g.items).filter((i) => !i.adminOnly || role === "ADMIN"),
    [role],
  );

  return (
    <Dialog open={open} onOpenChange={onOpenChange} title={t("palette.title", "Command palette")} className="top-[10vh] p-0">
      <Command label={t("palette.title", "Command palette")} shouldFilter>
        <div className="-m-4 mb-0 flex items-center gap-2 border-b border-line px-3">
          <Search className="h-3.5 w-3.5 text-muted" />
          <Command.Input
            value={query}
            onValueChange={setQuery}
            placeholder={t("palette.placeholder", "Search SKUs, incidents or run an action…")}
            className="h-11 w-full bg-transparent text-xs outline-none placeholder:text-muted"
          />
          <Kbd>Esc</Kbd>
        </div>
        <Command.List className="mt-5 max-h-[50vh] overflow-y-auto">
          <Command.Empty className="px-2 py-6 text-center text-xs text-muted">
            {t("palette.empty", "Nothing matches.")}
          </Command.Empty>

          <Command.Group heading={t("palette.pages", "Go to")} className="mb-2 text-[11px] text-muted [&_[cmdk-group-heading]]:px-2 [&_[cmdk-group-heading]]:py-1">
            {pages.map((item) => (
              <Command.Item key={item.to} value={`go ${item.label}`} onSelect={go(item.to)} className={itemClass}>
                <item.icon className="h-3.5 w-3.5" />
                <span className="flex-1">{t(item.labelKey, item.label)}</span>
                <span className="flex gap-1">
                  <Kbd>g</Kbd>
                  <Kbd>{item.hotkey}</Kbd>
                </span>
              </Command.Item>
            ))}
          </Command.Group>

          <Command.Group heading={t("palette.actions", "Actions")} className="mb-2 text-[11px] text-muted [&_[cmdk-group-heading]]:px-2 [&_[cmdk-group-heading]]:py-1">
            <Command.Item
              value="run batch scrape all listings"
              className={itemClass}
              onSelect={() => {
                onOpenChange(false);
                launchBatch.mutate(
                  { scope: "ALL" },
                  { onSuccess: (b) => toast.success(t("palette.batchQueued", "Batch of {{n}} scrapes queued", { n: b.total })) },
                );
              }}
            >
              <Play className="h-3.5 w-3.5" />
              {t("palette.batch", "Run batch scrape for all listings")}
            </Command.Item>
            <Command.Item
              value="export excel report xlsx"
              className={itemClass}
              onSelect={() => {
                onOpenChange(false);
                void download("/api/v1/catalog/export/xlsx/", "marketpulse-report.xlsx").catch((e: Error) => toast.error(e.message));
              }}
            >
              <Download className="h-3.5 w-3.5" />
              {t("palette.export", "Download Excel report")}
            </Command.Item>
            <Command.Item
              value="toggle theme dark light"
              className={itemClass}
              onSelect={() => {
                setChoice(resolveTheme(choice) === "dark" ? "light" : "dark");
                onOpenChange(false);
              }}
            >
              {resolveTheme(choice) === "dark" ? <Sun className="h-3.5 w-3.5" /> : <Moon className="h-3.5 w-3.5" />}
              {t("palette.theme", "Toggle theme")}
            </Command.Item>
            <Command.Item
              value="switch language українська english"
              className={itemClass}
              onSelect={() => {
                void i18n.changeLanguage(i18n.language.startsWith("uk") ? "en" : "uk");
                onOpenChange(false);
              }}
            >
              <Languages className="h-3.5 w-3.5" />
              {t("palette.language", "Switch language")}
            </Command.Item>
          </Command.Group>

          {searching && products.data?.results.length ? (
            <Command.Group heading={t("palette.products", "Products")} className="mb-2 text-[11px] text-muted [&_[cmdk-group-heading]]:px-2 [&_[cmdk-group-heading]]:py-1">
              {products.data.results.slice(0, 6).map((p) => (
                <Command.Item key={p.id} value={`product ${p.sku} ${p.title} ${query}`} onSelect={go(`/products/${p.id}`)} className={itemClass}>
                  <span className="font-mono text-[11px] text-muted">{p.sku}</span>
                  <span className="truncate">{p.title}</span>
                </Command.Item>
              ))}
            </Command.Group>
          ) : null}

          {searching && incidents.data?.results.length ? (
            <Command.Group heading={t("palette.incidents", "Incidents")} className="text-[11px] text-muted [&_[cmdk-group-heading]]:px-2 [&_[cmdk-group-heading]]:py-1">
              {incidents.data.results.slice(0, 6).map((i) => (
                <Command.Item key={i.id} value={`incident ${i.product_sku} ${i.title} ${query}`} onSelect={go(`/incidents?open=${i.id}`)} className={itemClass}>
                  <span className="font-mono text-[11px] text-muted">{i.severity}</span>
                  <span className="truncate">{i.title}</span>
                </Command.Item>
              ))}
            </Command.Group>
          ) : null}
        </Command.List>
      </Command>
    </Dialog>
  );
}
