import { LogOut, Menu, Monitor, Moon, Search, Sun } from "lucide-react";
import { Suspense, useCallback, useMemo, useState } from "react";
import { useTranslation } from "react-i18next";
import { NavLink, Outlet, useLocation, useNavigate } from "react-router-dom";
import { api } from "@/api/client";
import { useHealthQuery } from "@/api/queries";
import { CommandPalette } from "@/components/layout/CommandPalette";
import { NAV_GROUPS } from "@/components/layout/nav";
import { RouteBoundary } from "@/components/layout/RouteBoundary";
import { Dialog, Sheet, Tip } from "@/components/ui/overlays";
import { Badge, Button, Kbd, Skeleton } from "@/components/ui/primitives";
import { useHotkeys } from "@/hooks/useHotkeys";
import { useThemeStore, type ThemeChoice } from "@/lib/theme";
import { cn } from "@/lib/utils";
import { useAuthStore } from "@/stores/authStore";

const THEME_ORDER: ThemeChoice[] = ["system", "light", "dark"];

function SidebarContent({ onNavigate }: { onNavigate?: () => void }) {
  const { t } = useTranslation();
  const role = useAuthStore((s) => s.user?.role);
  const { data: health } = useHealthQuery();

  return (
    <div className="flex h-full flex-col">
      <div className="flex h-12 shrink-0 items-center justify-between border-b border-line px-4">
        <span className="text-[13px] font-semibold tracking-tight">MarketPulse</span>
        <Tip label={health ? `DB: ${health.status}` : "API"}>
          <Badge tone={health?.status === "ok" ? "success" : "warning"}>{health?.status === "ok" ? "online" : "…"}</Badge>
        </Tip>
      </div>
      <nav aria-label="Main" className="flex-1 space-y-4 overflow-y-auto p-2">
        {NAV_GROUPS.map((group) => {
          const items = group.items.filter((i) => !i.adminOnly || role === "ADMIN");
          if (items.length === 0) return null;
          return (
            <div key={group.titleKey}>
              <div className="px-2.5 pb-1 text-[10px] font-medium uppercase tracking-wider text-muted">
                {t(group.titleKey, group.title)}
              </div>
              <div className="space-y-0.5">
                {items.map((item) => (
                  <NavLink
                    key={item.to}
                    to={item.to}
                    onClick={onNavigate}
                    className={({ isActive }) =>
                      cn(
                        "flex items-center gap-2 rounded-md px-2.5 py-1.5 text-xs font-medium transition-colors",
                        isActive ? "bg-accent-soft text-accent" : "text-muted hover:bg-surface-2 hover:text-fg",
                      )
                    }
                  >
                    <item.icon className="h-3.5 w-3.5" />
                    {t(item.labelKey, item.label)}
                  </NavLink>
                ))}
              </div>
            </div>
          );
        })}
      </nav>
      <div className="shrink-0 border-t border-line p-3 text-[11px] text-muted">
        <a href="/status" target="_blank" rel="noreferrer" className="hover:text-fg hover:underline">
          {t("nav.status", "Public status page")} ↗
        </a>
      </div>
    </div>
  );
}

export function AppShell() {
  const { t, i18n } = useTranslation();
  const navigate = useNavigate();
  const location = useLocation();
  const { user, refreshToken, clearSession } = useAuthStore();
  const { choice, setChoice } = useThemeStore();
  const [paletteOpen, setPaletteOpen] = useState(false);
  const [drawerOpen, setDrawerOpen] = useState(false);
  const [helpOpen, setHelpOpen] = useState(false);

  const bindings = useMemo(() => {
    const map: Record<string, (e: KeyboardEvent) => void> = {
      "mod+k": (e) => {
        e.preventDefault();
        setPaletteOpen((o) => !o);
      },
      "?": () => setHelpOpen(true),
    };
    for (const group of NAV_GROUPS) {
      for (const item of group.items) {
        if (item.adminOnly && user?.role !== "ADMIN") continue;
        map[`g ${item.hotkey}`] = () => navigate(item.to);
      }
    }
    return map;
  }, [navigate, user?.role]);
  useHotkeys(bindings);

  const logout = useCallback(async () => {
    if (refreshToken) {
      await api.POST("/api/v1/auth/logout/", { body: { refresh: refreshToken } }).catch(() => undefined);
    }
    clearSession();
    navigate("/login");
  }, [refreshToken, clearSession, navigate]);

  const nextTheme = THEME_ORDER[(THEME_ORDER.indexOf(choice) + 1) % THEME_ORDER.length] ?? "system";
  const ThemeIcon = choice === "dark" ? Moon : choice === "light" ? Sun : Monitor;
  const lang = i18n.language.startsWith("uk") ? "uk" : "en";

  return (
    <div className="flex min-h-screen bg-bg text-fg">
      <a href="#main" className="sr-only focus:not-sr-only focus:fixed focus:left-2 focus:top-2 focus:z-50 focus:rounded focus:bg-surface focus:p-2 focus:text-xs">
        {t("a11y.skip", "Skip to content")}
      </a>

      <aside className="sticky top-0 hidden h-screen w-56 shrink-0 border-r border-line bg-surface lg:block">
        <SidebarContent />
      </aside>

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-30 flex h-12 shrink-0 items-center gap-2 border-b border-line bg-surface/90 px-3 backdrop-blur sm:px-4">
          <Button variant="ghost" size="icon" className="lg:hidden" aria-label={t("a11y.menu", "Open menu")} onClick={() => setDrawerOpen(true)}>
            <Menu className="h-4 w-4" />
          </Button>

          <button
            type="button"
            onClick={() => setPaletteOpen(true)}
            className="flex h-8 max-w-sm flex-1 cursor-pointer items-center gap-2 rounded-md border border-line bg-bg px-2.5 text-xs text-muted hover:border-accent/50"
          >
            <Search className="h-3.5 w-3.5" />
            <span className="flex-1 truncate text-left">{t("palette.trigger", "Search or run a command")}</span>
            <span className="hidden gap-1 sm:flex">
              <Kbd>Ctrl</Kbd>
              <Kbd>K</Kbd>
            </span>
          </button>

          <div className="ml-auto flex items-center gap-1">
            <Tip label={t("topbar.language", "Language")}>
              <Button variant="ghost" size="sm" onClick={() => void i18n.changeLanguage(lang === "uk" ? "en" : "uk")} aria-label={t("topbar.language", "Language")}>
                {lang.toUpperCase()}
              </Button>
            </Tip>
            <Tip label={`${t("topbar.theme", "Theme")}: ${choice}`}>
              <Button variant="ghost" size="icon" onClick={() => setChoice(nextTheme)} aria-label={t("topbar.theme", "Theme")}>
                <ThemeIcon className="h-4 w-4" />
              </Button>
            </Tip>
            <div className="mx-1 hidden text-right sm:block">
              <div className="text-xs font-medium leading-tight">{user?.username}</div>
              <div className="text-[10px] leading-tight text-muted">{user?.role}</div>
            </div>
            <Tip label={t("topbar.logout", "Sign out")}>
              <Button variant="ghost" size="icon" onClick={() => void logout()} aria-label={t("topbar.logout", "Sign out")}>
                <LogOut className="h-4 w-4" />
              </Button>
            </Tip>
          </div>
        </header>

        <main id="main" className="min-w-0 flex-1 p-4 sm:p-6">
          {user?.role === "VIEWER" ? (
            <div className="mb-4 rounded-md border border-line bg-surface-2 px-3 py-2 text-xs text-muted">
              {t("demo.banner", "Read-only demo. You can browse everything; changes are disabled.")}
            </div>
          ) : null}
          <RouteBoundary key={location.pathname}>
            <Suspense fallback={<div className="space-y-3"><Skeleton className="h-8 w-48" /><Skeleton className="h-40 w-full" /></div>}>
              <Outlet />
            </Suspense>
          </RouteBoundary>
        </main>
      </div>

      <Sheet open={drawerOpen} onOpenChange={setDrawerOpen} title="MarketPulse" className="left-0 right-auto max-w-[16rem] border-l-0 border-r">
        <div className="-m-4 h-[calc(100vh-3.5rem)]">
          <SidebarContent onNavigate={() => setDrawerOpen(false)} />
        </div>
      </Sheet>

      <CommandPalette open={paletteOpen} onOpenChange={setPaletteOpen} />
      <ShortcutsHelp open={helpOpen} onOpenChange={setHelpOpen} />
    </div>
  );
}

function ShortcutsHelp({ open, onOpenChange }: { open: boolean; onOpenChange: (open: boolean) => void }) {
  const { t } = useTranslation();
  const rows: [string[], string][] = [
    [["Ctrl", "K"], t("help.palette", "Command palette")],
    [["?"], t("help.shortcuts", "This list")],
    ...NAV_GROUPS.flatMap((g) => g.items).map((i): [string[], string] => [["g", i.hotkey], t(i.labelKey, i.label)]),
  ];
  return (
    <Dialog open={open} onOpenChange={onOpenChange} title={t("help.title", "Keyboard shortcuts")}>
      <ul className="grid gap-1.5 sm:grid-cols-2">
        {rows.map(([keys, label]) => (
          <li key={label} className="flex items-center justify-between gap-3 text-xs">
            <span>{label}</span>
            <span className="flex gap-1">
              {keys.map((k) => (
                <Kbd key={k}>{k}</Kbd>
              ))}
            </span>
          </li>
        ))}
      </ul>
    </Dialog>
  );
}
