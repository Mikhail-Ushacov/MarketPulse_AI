import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { api, extractApiErrorMessage } from "@/api/client";
import { Badge, Button, Card, Notice } from "@/components/ui/primitives";
import { formatDateTime } from "@/lib/formatters";
import { useAuthStore } from "@/stores/authStore";

export function ProfilePage() {
  const qc = useQueryClient();
  const user = useAuthStore((s) => s.user);
  const [linkResult, setLinkResult] = useState<{
    code: string;
    bot_command: string;
    expires_at: string;
  } | null>(null);

  const linkMutation = useMutation({
    mutationFn: async () => {
      const { data, error } = await api.POST("/api/v1/auth/telegram-link/");
      if (error || !data) throw new Error(extractApiErrorMessage(error, "Failed to issue code"));
      return data;
    },
    onSuccess: (data) => {
      setLinkResult(data);
      void qc.invalidateQueries({ queryKey: ["health"] });
    },
  });

  return (
    <div className="max-w-xl space-y-4">
      <div>
        <h1 className="text-base font-semibold tracking-tight">Operator Profile & Telegram</h1>
        <p className="text-xs text-zinc-500">
          Link your Telegram chat to receive real-time alerts and run <code>/check &lt;SKU&gt;</code>
        </p>
      </div>

      <Card className="space-y-3 p-4 text-xs">
        <div className="flex items-center justify-between">
          <span className="text-zinc-500">Username</span>
          <span className="font-mono font-medium">{user?.username}</span>
        </div>
        <div className="flex items-center justify-between">
          <span className="text-zinc-500">Role</span>
          <Badge>{user?.role}</Badge>
        </div>
        <div className="flex items-center justify-between">
          <span className="text-zinc-500">Telegram Status</span>
          <Badge tone={user?.telegram_linked ? "success" : "warning"}>
            {user?.telegram_linked ? `Linked (@${user.telegram_username || "chat"})` : "Not Linked"}
          </Badge>
        </div>
      </Card>

      <Card className="space-y-3 p-4">
        <div className="flex items-center justify-between">
          <div>
            <div className="text-xs font-semibold">One-Time Telegram Link Code</div>
            <div className="text-[11px] text-zinc-500">Valid for 10 minutes</div>
          </div>
          <Button size="sm" disabled={linkMutation.isPending} onClick={() => linkMutation.mutate()}>
            Generate Code
          </Button>
        </div>

        {linkResult ? (
          <Notice tone="success" title="Send this command to your MarketPulse Telegram bot:">
            <div className="mt-1 flex items-center justify-between font-mono text-sm font-semibold">
              <span>{linkResult.bot_command}</span>
              <span className="text-[11px] font-normal">
                Expires {formatDateTime(linkResult.expires_at)}
              </span>
            </div>
          </Notice>
        ) : null}
      </Card>
    </div>
  );
}