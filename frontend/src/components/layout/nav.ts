import {
  Activity,
  AlertTriangle,
  BarChart3,
  FlaskConical,
  KeyRound,
  Package,
  Plug,
  ScrollText,
  Settings,
  SlidersHorizontal,
  Tags,
  Terminal,
  Webhook,
  type LucideIcon,
} from "lucide-react";

export interface NavItem {
  to: string;
  labelKey: string;
  label: string;
  icon: LucideIcon;
  /** Second key of the `g <key>` shortcut. */
  hotkey: string;
  adminOnly?: boolean;
}

export interface NavGroup {
  titleKey: string;
  title: string;
  items: NavItem[];
}

export const NAV_GROUPS: NavGroup[] = [
  {
    titleKey: "nav.group.monitor",
    title: "Monitor",
    items: [
      { to: "/overview", labelKey: "nav.overview", label: "Overview", icon: Activity, hotkey: "o" },
      { to: "/products", labelKey: "nav.products", label: "Products", icon: Package, hotkey: "p" },
      { to: "/repricing", labelKey: "nav.repricing", label: "Repricing", icon: Tags, hotkey: "r" },
      { to: "/incidents", labelKey: "nav.incidents", label: "Incidents", icon: AlertTriangle, hotkey: "i" },
    ],
  },
  {
    titleKey: "nav.group.operations",
    title: "Operations",
    items: [
      { to: "/scrapers", labelKey: "nav.scrapers", label: "Scrapers", icon: Terminal, hotkey: "s" },
      { to: "/playground", labelKey: "nav.playground", label: "Selector playground", icon: FlaskConical, hotkey: "l" },
      { to: "/ops", labelKey: "nav.ops", label: "Metrics", icon: BarChart3, hotkey: "m" },
      { to: "/chaos", labelKey: "nav.chaos", label: "Chaos control", icon: SlidersHorizontal, hotkey: "c", adminOnly: true },
      { to: "/sink", labelKey: "nav.sink", label: "Webhook sink", icon: Webhook, hotkey: "w", adminOnly: true },
    ],
  },
  {
    titleKey: "nav.group.admin",
    title: "Admin",
    items: [
      { to: "/integrations", labelKey: "nav.integrations", label: "Integrations", icon: Plug, hotkey: "n", adminOnly: true },
      { to: "/api-keys", labelKey: "nav.apiKeys", label: "API keys", icon: KeyRound, hotkey: "k", adminOnly: true },
      { to: "/audit", labelKey: "nav.audit", label: "Audit log", icon: ScrollText, hotkey: "a", adminOnly: true },
      { to: "/settings", labelKey: "nav.settings", label: "Settings", icon: Settings, hotkey: "e" },
    ],
  },
];
