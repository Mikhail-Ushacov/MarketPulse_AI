import { useEffect, useState } from "react";
import { useTranslation } from "react-i18next";
import { send } from "@/api/client";
import { toastError, useNotificationPrefs, useSaveNotificationPrefs, type NotificationPref } from "@/api/hooks";
import { SecurityPanel } from "@/features/settings/SecurityPanel";
import { Switch } from "@/components/ui/overlays";
import { Button, Card, CardHeader, Notice, PageHeader, Select } from "@/components/ui/primitives";
import { applyTheme, useThemeStore, type ThemeChoice } from "@/lib/theme";
import { useAuthStore } from "@/stores/authStore";

const CHANNELS = ["TELEGRAM", "EMAIL"] as const;
const SEVERITIES = ["LOW", "MEDIUM", "HIGH", "CRITICAL"] as const;

function Row({ label, hint, children }: { label: string; hint?: string; children: React.ReactNode }) {
  return (
    <div className="flex items-center justify-between gap-4 border-b border-line px-4 py-3 last:border-0">
      <div><div className="text-xs font-medium">{label}</div>{hint ? <div className="text-[11px] text-muted">{hint}</div> : null}</div>
      {children}
    </div>
  );
}

export default function SettingsPage() {
  const { t, i18n } = useTranslation();
  const user = useAuthStore((s) => s.user);
  const { choice, setChoice } = useThemeStore();
  const prefs = useNotificationPrefs();
  const save = useSaveNotificationPrefs();
  const [draft, setDraft] = useState<NotificationPref[]>([]);
  const [link, setLink] = useState<{ code: string; bot_command: string } | null>(null);

  useEffect(() => {
    if (!prefs.data) return;
    setDraft(CHANNELS.map((channel) => prefs.data.find((p) => p.channel === channel) ?? { channel, min_severity: "MEDIUM", enabled: true }));
  }, [prefs.data]);

  const patch = (channel: string, body: Partial<NotificationPref>) =>
    setDraft((d) => d.map((p) => (p.channel === channel ? { ...p, ...body } : p)));

  const makeLink = async () => {
    try {
      setLink(await send<{ code: string; bot_command: string }>("POST", "/api/v1/auth/telegram-link/"));
    } catch (e) {
      toastError(e as Error);
    }
  };

  return (
    <div className="max-w-2xl space-y-4">
      <PageHeader title={t("settings.title", "Settings")} description={user ? `${user.username} · ${user.role.toLowerCase()}` : undefined} />

      <Card>
        <CardHeader title={t("settings.appearance", "Appearance")} />
        <Row label={t("settings.theme", "Theme")}>
          <Select value={choice} onChange={(e) => { setChoice(e.target.value as ThemeChoice); applyTheme(e.target.value as ThemeChoice); }}>
            <option value="system">{t("settings.system", "System")}</option><option value="light">{t("settings.light", "Light")}</option><option value="dark">{t("settings.dark", "Dark")}</option>
          </Select>
        </Row>
        <Row label={t("settings.language", "Language")}>
          <Select value={i18n.language.startsWith("uk") ? "uk" : "en"} onChange={(e) => void i18n.changeLanguage(e.target.value)}>
            <option value="en">English</option><option value="uk">Українська</option>
          </Select>
        </Row>
      </Card>

      <Card>
        <CardHeader title={t("settings.notifications", "Notifications")} description={t("settings.notificationsHint", "Which alerts reach you, per channel")} />
        {draft.map((p) => (
          <Row key={p.channel} label={p.channel === "TELEGRAM" ? "Telegram" : "Email"}>
            <div className="flex items-center gap-3">
              <Select value={p.min_severity} disabled={!p.enabled} aria-label={t("settings.minSeverity", "Minimum severity")} onChange={(e) => patch(p.channel, { min_severity: e.target.value as NotificationPref["min_severity"] })}>
                {SEVERITIES.map((s) => <option key={s} value={s}>{s.toLowerCase()}</option>)}
              </Select>
              <Switch label={p.channel} checked={p.enabled ?? true} onCheckedChange={(v) => patch(p.channel, { enabled: v })} />
            </div>
          </Row>
        ))}
        <div className="flex justify-end px-4 py-3"><Button disabled={save.isPending} onClick={() => save.mutate(draft)}>{t("common.save", "Save")}</Button></div>
      </Card>

      <SecurityPanel />

      <Card>
        <CardHeader title="Telegram" description={t("settings.telegramHint", "Link the bot to approve price changes from chat")} />
        <div className="space-y-3 p-4">
          <Button variant="outline" onClick={makeLink}>{t("settings.generate", "Generate link code")}</Button>
          {link ? <Notice>{t("settings.sendBot", "Send this to the bot:")} <code className="font-mono">{link.bot_command}</code></Notice> : null}
        </div>
      </Card>
    </div>
  );
}
