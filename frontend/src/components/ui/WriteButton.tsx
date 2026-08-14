import { useTranslation } from "react-i18next";
import { Tip } from "@/components/ui/overlays";
import { Button, type ButtonProps } from "@/components/ui/primitives";
import { useAuthStore } from "@/stores/authStore";

/**
 * Button for an action that changes data. The read-only demo role sees it disabled with
 * an explanation instead of hitting a 403 after the click.
 */
export function WriteButton(props: ButtonProps) {
  const { t } = useTranslation();
  const viewer = useAuthStore((s) => s.user?.role) === "VIEWER";
  if (!viewer) return <Button {...props} />;
  return (
    <Tip label={t("demo.readOnlyTip", "The demo account is read-only")}>
      {/* A disabled button swallows pointer events, so the tooltip hangs off a wrapper. */}
      <span tabIndex={0} className="inline-flex">
        <Button {...props} disabled className={`${props.className ?? ""} pointer-events-none opacity-50`} />
      </span>
    </Tip>
  );
}
