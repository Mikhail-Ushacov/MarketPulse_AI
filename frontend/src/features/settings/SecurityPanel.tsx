import { useState } from "react";
import { useTranslation } from "react-i18next";
import { send } from "@/api/client";
import { toastError, useInvalidate, useRevokeSession, useSessions, useTwoFactor, type TwoFactorSetup } from "@/api/hooks";
import { Button, Card, CardHeader, Field, Input, Notice } from "@/components/ui/primitives";
import { formatDateTime } from "@/lib/formatters";

export function SecurityPanel() {
  const { t } = useTranslation();
  const status = useTwoFactor();
  const sessions = useSessions();
  const revoke = useRevokeSession();
  const invalidate = useInvalidate();
  const [setup, setSetup] = useState<TwoFactorSetup | null>(null);
  const [code, setCode] = useState("");
  const [recovery, setRecovery] = useState<string[] | null>(null);

  const run = async (action: () => Promise<void>) => {
    try {
      await action();
      setCode("");
      invalidate("two-factor");
    } catch (e) {
      toastError(e as Error);
    }
  };

  const start = () => run(async () => setSetup(await send<TwoFactorSetup>("POST", "/api/v1/auth/2fa/")));
  const confirm = () =>
    run(async () => {
      const res = await send<{ recovery_codes: string[] }>("PUT", "/api/v1/auth/2fa/", { code });
      setRecovery(res.recovery_codes);
      setSetup(null);
    });
  const disable = () => run(async () => { await send<void>("DELETE", "/api/v1/auth/2fa/", { code }); setRecovery(null); });

  return (
    <>
      <Card>
        <CardHeader
          title={t("security.title", "Two-factor authentication")}
          description={t("security.hint", "Sign-in asks for a code from an authenticator app")}
        />
        <div className="space-y-3 p-4 text-xs">
          {recovery ? (
            <Notice tone="warning">
              <p className="mb-2">{t("security.recoveryOnce", "Store these recovery codes now. They are shown once and each works a single time.")}</p>
              <ul className="grid grid-cols-2 gap-1 font-mono text-[11px]">{recovery.map((c) => <li key={c}>{c}</li>)}</ul>
            </Notice>
          ) : null}

          {status.data?.enabled ? (
            <>
              <p className="text-muted">{t("security.enabled", "Enabled.")} {t("security.codesLeft", "Recovery codes left:")} {status.data.recovery_codes_left}</p>
              <div className="flex items-end gap-2">
                <Field label={t("security.code", "Code")}>
                  <Input value={code} onChange={(e) => setCode(e.target.value)} inputMode="numeric" autoComplete="one-time-code" />
                </Field>
                <Button variant="outline" disabled={!code} onClick={disable}>{t("security.disable", "Turn off")}</Button>
              </div>
            </>
          ) : setup ? (
            <div className="space-y-3">
              <p className="text-muted">{t("security.scan", "Scan the QR code with an authenticator app, then enter the 6-digit code.")}</p>
              <div className="w-40 rounded bg-white p-2" role="img" aria-label="QR code" dangerouslySetInnerHTML={{ __html: setup.qr_svg }} />
              <p className="text-muted">{t("security.manual", "Or enter this key by hand:")} <code className="font-mono">{setup.secret}</code></p>
              <div className="flex items-end gap-2">
                <Field label={t("security.code", "Code")}>
                  <Input value={code} onChange={(e) => setCode(e.target.value)} inputMode="numeric" autoComplete="one-time-code" />
                </Field>
                <Button disabled={code.length < 6} onClick={confirm}>{t("security.confirm", "Confirm")}</Button>
              </div>
            </div>
          ) : (
            <Button variant="outline" onClick={start}>{t("security.enable", "Set up authenticator")}</Button>
          )}
        </div>
      </Card>

      <Card>
        <CardHeader
          title={t("security.sessions", "Active sessions")}
          description={t("security.sessionsHint", "Each sign-in holds one refresh token. Revoking it signs that device out.")}
        />
        <ul className="divide-y divide-line text-xs">
          {sessions.data?.map((s) => (
            <li key={s.id} className="flex items-center justify-between gap-3 px-4 py-2.5">
              <span>{t("security.signedIn", "Signed in")} {formatDateTime(s.created_at)}</span>
              <span className="text-muted">{t("security.expires", "expires")} {formatDateTime(s.expires_at)}</span>
              <Button size="sm" variant="outline" disabled={revoke.isPending} onClick={() => revoke.mutate(s.id)}>
                {t("security.revoke", "Revoke")}
              </Button>
            </li>
          ))}
        </ul>
      </Card>
    </>
  );
}
