import { zodResolver } from "@hookform/resolvers/zod";
import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { useForm } from "react-hook-form";
import { useTranslation } from "react-i18next";
import { Navigate, useNavigate } from "react-router-dom";
import { z } from "zod";
import { api, extractApiErrorMessage, send } from "@/api/client";
import type { components } from "@/api/schema";
import { Button, Card, Field, Input, Notice } from "@/components/ui/primitives";
import { useAuthStore } from "@/stores/authStore";

const schema = z.object({
  username: z.string().min(1),
  password: z.string().min(1),
  otp: z.string().optional(),
});
type LoginForm = z.infer<typeof schema>;
type Tokens = { access: string; refresh: string; user: components["schemas"]["UserProfile"] };

export function LoginPage() {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const { accessToken, setSession } = useAuthStore();
  const [serverError, setServerError] = useState<string | null>(null);
  const [needsOtp, setNeedsOtp] = useState(false);
  const {
    register,
    handleSubmit,
    formState: { errors, isSubmitting },
  } = useForm<LoginForm>({ resolver: zodResolver(schema) });

  const demo = useQuery({
    queryKey: ["demo-enabled"],
    queryFn: async () => {
      const res = await fetch("/api/v1/auth/demo/");
      return res.ok ? ((await res.json()) as { enabled: boolean }).enabled : false;
    },
    staleTime: Infinity,
  });

  if (accessToken) return <Navigate to="/overview" replace />;

  async function onSubmit(values: LoginForm) {
    setServerError(null);
    const body = { ...values, otp: values.otp || undefined };
    const { data, error } = await api.POST("/api/v1/auth/token/", { body });
    if (error || !data) {
      const code = (error as { code?: string } | undefined)?.code;
      if (code === "OTP_REQUIRED") {
        setNeedsOtp(true);
        return;
      }
      if (code === "OTP_INVALID") {
        setServerError(t("login.otpInvalid", "That code is not valid"));
        return;
      }
      setServerError(extractApiErrorMessage(error, t("login.invalid", "Invalid username or password")));
      return;
    }
    setSession({ access: data.access, refresh: data.refresh, user: data.user });
    navigate("/overview");
  }

  async function startDemo() {
    setServerError(null);
    try {
      const data = await send<Tokens>("POST", "/api/v1/auth/demo/");
      setSession(data);
      navigate("/overview");
    } catch (error) {
      setServerError((error as Error).message);
    }
  }

  return (
    <div className="flex min-h-screen items-center justify-center bg-bg p-4">
      <Card className="w-full max-w-sm p-6">
        <h1 className="text-base font-semibold tracking-tight">MarketPulse</h1>
        <p className="mt-1 text-xs text-muted">
          {t("login.subtitle", "Competitor price monitoring and a pricing console for your catalog")}
        </p>

        <form onSubmit={handleSubmit(onSubmit)} className="mt-5 space-y-3" noValidate>
          {serverError ? <Notice tone="danger">{serverError}</Notice> : null}
          <Field label={t("login.username", "Username")}>
            <Input {...register("username")} autoFocus autoComplete="username" aria-invalid={Boolean(errors.username)} />
          </Field>
          <Field label={t("login.password", "Password")}>
            <Input type="password" {...register("password")} autoComplete="current-password" aria-invalid={Boolean(errors.password)} />
          </Field>
          {needsOtp ? (
            <Field label={t("login.otp", "Authenticator or recovery code")}>
              <Input {...register("otp")} autoFocus inputMode="numeric" autoComplete="one-time-code" />
            </Field>
          ) : null}
          <Button type="submit" className="w-full" disabled={isSubmitting}>
            {isSubmitting ? t("login.submitting", "Signing in…") : t("login.submit", "Sign in")}
          </Button>
        </form>

        {demo.data ? (
          <div className="mt-4 border-t border-line pt-4">
            <Button variant="outline" className="w-full" onClick={() => void startDemo()}>
              {t("login.demo", "Explore the demo (read-only)")}
            </Button>
          </div>
        ) : null}
      </Card>
    </div>
  );
}
