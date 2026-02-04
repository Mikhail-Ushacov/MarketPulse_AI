import { zodResolver } from "@hookform/resolvers/zod";
import { useState } from "react";
import { useForm } from "react-hook-form";
import { useNavigate } from "react-router-dom";
import { z } from "zod";
import { api, extractApiErrorMessage } from "@/api/client";
import { Button, Card, Input, Notice } from "@/components/ui/primitives";
import { useAuthStore } from "@/stores/authStore";

const loginSchema = z.object({
  username: z.string().min(1, "Username is required"),
  password: z.string().min(1, "Password is required"),
});

type LoginForm = z.infer<typeof loginSchema>;

export function LoginPage() {
  const navigate = useNavigate();
  const setSession = useAuthStore((s) => s.setSession);
  const [serverError, setServerError] = useState<string | null>(null);

  const {
    register,
    handleSubmit,
    formState: { errors, isSubmitting },
  } = useForm<LoginForm>({
    resolver: zodResolver(loginSchema),
  });

  async function onSubmit(values: LoginForm) {
    setServerError(null);
    const { data, error } = await api.POST("/api/v1/auth/token/", { body: values });
    if (error || !data) {
      setServerError(extractApiErrorMessage(error, "Invalid credentials"));
      return;
    }
    setSession({ access: data.access, refresh: data.refresh, user: data.user });
    navigate("/overview");
  }

  return (
    <div className="flex min-h-screen items-center justify-center bg-zinc-50 p-4">
      <Card className="w-full max-w-sm p-6">
        <div className="mb-5">
          <h1 className="text-sm font-semibold text-zinc-900">MarketPulse AI</h1>
          <p className="mt-1 text-xs text-zinc-500">
            Competitor price monitoring, ScraperOps & price-action CRM
          </p>
        </div>

        <form onSubmit={handleSubmit(onSubmit)} className="space-y-3">
          {serverError ? <Notice tone="danger">{serverError}</Notice> : null}

          <div>
            <label className="mb-1 block text-xs font-medium text-zinc-700">Username</label>
            <Input {...register("username")} autoFocus placeholder="admin" />
            {errors.username ? (
              <p className="mt-1 text-[11px] text-rose-600">{errors.username.message}</p>
            ) : null}
          </div>

          <div>
            <label className="mb-1 block text-xs font-medium text-zinc-700">Password</label>
            <Input type="password" {...register("password")} placeholder="••••••••" />
            {errors.password ? (
              <p className="mt-1 text-[11px] text-rose-600">{errors.password.message}</p>
            ) : null}
          </div>

          <Button type="submit" className="w-full" disabled={isSubmitting}>
            {isSubmitting ? "Signing in..." : "Sign in"}
          </Button>
        </form>

        <div className="mt-4 border-t border-zinc-100 pt-3 font-mono text-[11px] text-zinc-500">
          Demo accounts (from <code>seed_demo</code>):
          <br />
          admin / admin12345 · operator / operator12345
        </div>
      </Card>
    </div>
  );
}