import { zodResolver } from "@hookform/resolvers/zod";
import { useForm } from "react-hook-form";
import { useTranslation } from "react-i18next";
import { z } from "zod";
import { ApiError } from "@/api/client";
import { useSaveProduct, type Product } from "@/api/hooks";
import { Sheet } from "@/components/ui/overlays";
import { Button, Field, Input, Notice } from "@/components/ui/primitives";

const money = z.string().regex(/^\d+([.,]\d{1,2})?$/, "Use a number like 1299.50");

const schema = z.object({
  sku: z.string().min(1).max(64),
  title: z.string().min(1).max(220),
  category: z.string().min(1).max(80),
  our_price: money,
  cost_price: money,
  min_margin_pct: z.string().regex(/^\d{1,3}([.,]\d{1,2})?$/),
});
type Form = z.infer<typeof schema>;

export function ProductSheet({ product, onClose }: { product: Product | null; onClose: () => void }) {
  const { t } = useTranslation();
  const save = useSaveProduct();
  const {
    register,
    handleSubmit,
    setError,
    formState: { errors },
  } = useForm<Form>({
    resolver: zodResolver(schema),
    defaultValues: {
      sku: product?.sku ?? "",
      title: product?.title ?? "",
      category: product?.category ?? "",
      our_price: product?.our_price ?? "",
      cost_price: product?.cost_price ?? "",
      min_margin_pct: product?.min_margin_pct ?? "10.00",
    },
  });

  const onSubmit = handleSubmit((values) => {
    const body = {
      ...values,
      our_price: values.our_price.replace(",", "."),
      cost_price: values.cost_price.replace(",", "."),
      min_margin_pct: values.min_margin_pct.replace(",", "."),
    };
    save.mutate(
      { id: product?.id, body },
      {
        onSuccess: onClose,
        onError: (error) => {
          // Surface server-side field errors (for example a duplicate SKU) next to the field.
          if (error instanceof ApiError) {
            for (const fe of error.fieldErrors) {
              if (fe.field in values) setError(fe.field as keyof Form, { message: fe.message });
            }
          }
        },
      },
    );
  });

  const err = (name: keyof Form) => errors[name]?.message;

  return (
    <Sheet
      open
      onOpenChange={(open) => !open && onClose()}
      title={product ? t("products.editTitle", "Edit {{sku}}", { sku: product.sku }) : t("products.addTitle", "Add product")}
    >
      <form onSubmit={onSubmit} className="space-y-3" noValidate>
        {save.error && !(save.error instanceof ApiError && save.error.fieldErrors.length) ? (
          <Notice tone="danger">{save.error.message}</Notice>
        ) : null}
        <div className="grid grid-cols-2 gap-3">
          <Field label="SKU" hint={err("sku")}>
            <Input {...register("sku")} disabled={Boolean(product)} />
          </Field>
          <Field label={t("products.category", "Category")} hint={err("category")}>
            <Input {...register("category")} />
          </Field>
        </div>
        <Field label={t("products.name", "Product")} hint={err("title")}>
          <Input {...register("title")} />
        </Field>
        <div className="grid grid-cols-3 gap-3">
          <Field label={t("products.ourPrice", "Our price")} hint={err("our_price")}>
            <Input inputMode="decimal" {...register("our_price")} />
          </Field>
          <Field label={t("products.cost", "Cost")} hint={err("cost_price")}>
            <Input inputMode="decimal" {...register("cost_price")} />
          </Field>
          <Field label={t("products.minMargin", "Min. margin, %")} hint={err("min_margin_pct")}>
            <Input inputMode="decimal" {...register("min_margin_pct")} />
          </Field>
        </div>
        <div className="flex justify-end gap-2 pt-2">
          <Button variant="outline" onClick={onClose}>{t("common.cancel", "Cancel")}</Button>
          <Button type="submit" disabled={save.isPending}>{t("common.save", "Save")}</Button>
        </div>
      </form>
    </Sheet>
  );
}
