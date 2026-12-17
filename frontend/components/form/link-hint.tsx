import { CircleAlert, CircleCheck, Loader2 } from "lucide-react";

import { FieldHint } from "@/components/ui/field";
import type { ProductPreview } from "@/lib/types";

const MAX_TITLE = 80;
const MAX_SIZES = 8;

function clip(text: string, max: number) {
  return text.length > max ? `${text.slice(0, max - 1)}…` : text;
}

/** What was read from the product link: found sizes / size table, or why screenshots are needed. */
export function LinkHint({ info, reading }: { info: ProductPreview | null; reading: boolean }) {
  if (reading) {
    return (
      <FieldHint id="link-hint" className="inline-flex items-center gap-1.5">
        <Loader2 className="size-3.5 animate-spin" aria-hidden="true" />
        Читаем карточку товара…
      </FieldHint>
    );
  }
  if (!info?.status) return null;

  if (info.status !== "ok" && info.status !== "partial") {
    return (
      <FieldHint id="link-hint" className="flex gap-1.5 text-foreground" role="status">
        <CircleAlert className="mt-px size-3.5 shrink-0" strokeWidth={1.6} aria-hidden="true" />
        <span>{info.message}</span>
      </FieldHint>
    );
  }

  const sizes = info.sizes ?? [];
  const found: string[] = [];
  if (sizes.length) {
    const shown = sizes.slice(0, MAX_SIZES).join(", ");
    found.push(`размеры ${shown}${sizes.length > MAX_SIZES ? " и другие" : ""}`);
  }
  if (info.size_table) found.push("таблицу размеров");
  return (
    <FieldHint id="link-hint" className="flex gap-1.5" role="status">
      <CircleCheck className="mt-px size-3.5 shrink-0 text-foreground" strokeWidth={1.6} aria-hidden="true" />
      <span>
        Нашли карточку{info.title ? ` «${clip(info.title, MAX_TITLE)}»` : ""}.
        {found.length ? ` Учтём ${found.join(" и ")}.` : ""}
        {info.size_table
          ? ""
          : " Таблицы размеров на странице нет — добавьте её скрин ниже, так подбор будет точнее."}
      </span>
    </FieldHint>
  );
}
