import {
  Activity,
  AlertTriangle,
  Bot,
  LogOut,
  Package,
  Plug,
  Terminal,
  UserCircle2,
} from "lucide-react";
import { NavLink, Outlet, useNavigate } from "react-router-dom";
import { api } from "@/api/client";
import { useHealthQuery } from "@/api/queries";
import { Badge, Button } from "@/components/ui/primitives";
import { cn } from "@/lib/utils";
import { useAuthStore } from "@/stores/authStore";

const NAV_ITEMS = [
  { to: "/overview", label: "Overview", icon: Activity },
  { to: "/products", label: "Catalog & Prices", icon: Package },
  { to: "/incidents", label: "CRM Incidents", icon: AlertTriangle },
  { to: "/scrapers", label: "Scrapers & YAML", icon: Terminal },
  { to: "/integrations", label: "Integrations", icon: Plug, adminOnly: true },
  { to: "/profile", label: "Telegram & Profile", icon: Bot },
];

export function AppShell() {
  const navigate = useNavigate();
  const { user, refreshToken, clearSession } = useAuthStore();
  const { data: health } = useHealthQuery();

  async function handleLogout() {
    if (refreshToken) {
      await api.POST("/api/v1/auth/logout/", { body: { refresh: refreshToken } }).catch(() => {});
    }
    clearSession();
    navigate("/login");
  }

  return (
    <div className="flex min-h-screen bg-zinc-50 text-zinc-900">
      <aside className="flex w-56 shrink-0 flex-col border-r border-zinc-200 bg-white">
        <div className="flex h-12 items-center justify-between border-b border-zinc-200 px-4">
          <span className="text-xs font-semibold tracking-tight text-zinc-900">
            MarketPulse AI
          </span>
          <Badge tone={health?.status === "ok" ? "success" : "warning"}>
            {health?.sqlite_journal_mode?.toUpperCase() ?? "API"}
          </Badge>
        </div>

        <nav className="flex-1 space-y-0.5 p-2">
          {NAV_ITEMS.filter((item) => !item.adminOnly || user?.role === "ADMIN").map((item) => {
            const Icon = item.icon;
            return (
              <NavLink
                key={item.to}
                to={item.to}
                className={({ isActive }) =>
                  cn(
                    "flex items-center gap-2 rounded-md px-2.5 py-1.5 text-xs font-medium transition-colors",
                    isActive
                      ? "bg-zinc-900 text-zinc-50"
                      : "text-zinc-600 hover:bg-zinc-100 hover:text-zinc-900",
                  )
                }
              >
                <Icon className="h-3.5 w-3.5" />
                {item.label}
              </NavLink>
            );
          })}
        </nav>

        <div className="border-t border-zinc-200 p-3">
          <div className="mb-2 flex items-center gap-2">
            <UserCircle2 className="h-4 w-4 text-zinc-500" />
            <div className="min-w-0 flex-1">
              <div className="truncate text-xs font-medium">{user?.username}</div>
              <div className="font-mono text-[10px] text-zinc-500">{user?.role}</div>
            </div>
          </div>
          <div className="flex items-center justify-between gap-2">
            <a
              href="/sandbox/shop/catalog/"
              target="_blank"
              rel="noreferrer"
              className="font-mono text-[11px] text-zinc-500 underline hover:text-zinc-900"
            >
              DemoShop ↗
            </a>
            <Button variant="ghost" size="sm" onClick={() => void handleLogout()}>
              <LogOut className="h-3.5 w-3.5" />
              Exit
            </Button>
          </div>
        </div>
      </aside>

      <main className="min-w-0 flex-1 overflow-x-hidden p-6">
        <Outlet />
      </main>
    </div>
  );
}