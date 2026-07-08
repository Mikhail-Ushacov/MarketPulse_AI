import { useForm } from "react-hook-form";
import { useTranslation } from "react-i18next";
import { useCompetitors, useProfiles, useSaveListing, type ListingSummary } from "@/api/hooks";
import { Sheet } from "@/components/ui/overlays";
import { Button, Field, Input, Notice, Select } from "@/components/ui/primitives";

interface Form {
  competitor: string;
  scraper_profile: string;
  url: string;
  alert_drop_pct: string;
}

export function ListingSheet({ productId, listing, onClose }: { productId: string; listing: ListingSummary | null; onClose: () => void }) {
  const { t } = useTranslation();
  const competitors = useCompetitors();
  const profiles = useProfiles();
  const save = useSaveListing();
  const { register, handleSubmit, watch } = useForm<Form>({
    defaultValues: {
      competitor: listing?.competitor ?? "",
      scraper_profile: listing?.scraper_profile ?? "",
      url: listing?.url ?? "",
      alert_drop_pct: listing?.alert_drop_pct ?? "5.00",
    },
  });
  const competitorId = watch("competitor");
  const matching = profiles.data?.results.filter((p) => !competitorId || p.competitor === competitorId) ?? [];

  return (
    <Sheet open onOpenChange={(o) => !o && onClose()} title={listing ? t("listing.edit", "Edit listing") : t("listing.add", "Track a competitor page")}>
      <form
        className="space-y-3"
        onSubmit={handleSubmit((v) => save.mutate({ id: listing?.id, body: { ...v, product: productId } }, { onSuccess: onClose }))}
      >
        {save.error ? <Notice tone="danger">{save.error.message}</Notice> : null}
        <Field label={t("listing.competitor", "Competitor")}>
          <Select className="w-full" {...register("competitor", { required: true })}>
            <option value="">—</option>
            {competitors.data?.results.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
          </Select>
        </Field>
        <Field label={t("listing.profile", "Scraper profile")}>
          <Select className="w-full" {...register("scraper_profile", { required: true })}>
            <option value="">—</option>
            {matching.map((p) => <option key={p.id} value={p.id}>{p.slug} ({p.engine})</option>)}
          </Select>
        </Field>
        <Field label="URL">
          <Input type="url" {...register("url", { required: true })} placeholder="https://" />
        </Field>
        <Field label={t("listing.alert", "Alert when the price drops by, %")}>
          <Input inputMode="decimal" {...register("alert_drop_pct")} />
        </Field>
        <div className="flex justify-end gap-2 pt-2">
          <Button variant="outline" onClick={onClose}>{t("common.cancel", "Cancel")}</Button>
          <Button type="submit" disabled={save.isPending}>{t("common.save", "Save")}</Button>
        </div>
      </form>
    </Sheet>
  );
}
