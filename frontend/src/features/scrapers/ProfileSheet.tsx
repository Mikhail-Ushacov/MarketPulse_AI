import { lazy, Suspense, useEffect, useState } from "react";
import { useTranslation } from "react-i18next";
import { useSaveProfile, useValidateYaml, type Profile } from "@/api/hooks";
import { Sheet } from "@/components/ui/overlays";
import { Button, Notice, Skeleton } from "@/components/ui/primitives";
import { useDebounced } from "@/hooks/useDebounced";

const CodeEditor = lazy(() => import("@/components/ui/CodeEditor"));

const TEMPLATE = `slug: my-profile
competitor_slug: demoshop
engine: HTTPX_BS4
schedule_cron: "0 */6 * * *"
price_source: css
selectors:
  price: ".price"
  stock: ".stock"
anti_bot:
  rate_limit_rpm: 30
  jitter_ms: [200, 800]
`;

export function ProfileSheet({ profile, onClose }: { profile: Profile | null; onClose: () => void }) {
  const { t } = useTranslation();
  const [yamlText, setYamlText] = useState(profile?.config_yaml ?? TEMPLATE);
  const debounced = useDebounced(yamlText, 500);
  const validate = useValidateYaml();
  const save = useSaveProfile();

  const { mutate: runValidation } = validate;
  useEffect(() => {
    runValidation(debounced);
  }, [debounced, runValidation]);


  return (
    <Sheet open onOpenChange={(o) => !o && onClose()} title={profile?.slug ?? t("profiles.new", "New profile")} description={t("profiles.yamlHint", "Validated as you type; the same rules apply on save.")} className="max-w-3xl">
      <div className="space-y-3">
        <Suspense fallback={<Skeleton className="h-80 w-full" />}>
          <CodeEditor value={yamlText} onChange={setYamlText} language="yaml" height="420px" label="YAML" />
        </Suspense>
        {validate.error ? <Notice tone="danger" title={t("profiles.invalid", "Not valid yet")}>{validate.error.message}</Notice> : null}
        {validate.data?.valid ? <Notice tone="success">{t("profiles.valid", "Valid. Engine: {{engine}}", { engine: validate.data.engine })}</Notice> : null}
        {save.error ? <Notice tone="danger">{save.error.message}</Notice> : null}
        <div className="flex justify-end gap-2">
          <Button variant="outline" onClick={onClose}>{t("common.cancel", "Cancel")}</Button>
          <Button
            disabled={!validate.data?.valid || save.isPending}
            onClick={() =>
              save.mutate({ id: profile?.id, body: { config_yaml: yamlText } }, { onSuccess: onClose })
            }
          >
            {t("common.save", "Save")}
          </Button>
        </div>
      </div>
    </Sheet>
  );
}
