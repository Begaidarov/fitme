"use client";

import { Loader2, X } from "lucide-react";
import Link from "next/link";
import { useRef } from "react";

import { FieldError } from "@/components/ui/field";
import { cn } from "@/lib/utils";

import { CameraIcon } from "./upload-grid";
import type { UploadItem } from "./use-uploads";

/** The trigger that sits in the "Рост / Вес" block: thumbnail + status, same height as inputs. */
export function PhotoField({
  item,
  onPick,
  onRemove,
  error,
}: {
  item: UploadItem | undefined;
  onPick: (files: FileList) => void;
  onRemove: () => void;
  error?: string;
}) {
  const input = useRef<HTMLInputElement>(null);
  const status = !item
    ? "Загрузить"
    : item.status === "uploading"
      ? `Загружаем… ${item.progress}%`
      : item.status === "error"
        ? (item.error ?? "Не удалось загрузить")
        : "Фото добавлено";
  return (
    <div>
      <span id="photo-label" className="mono-label mb-2.5 block">
        Ваше фото
      </span>
      <input
        ref={input}
        type="file"
        accept="image/jpeg,image/png,image/webp,image/heic,image/heif"
        className="sr-only"
        tabIndex={-1}
        aria-hidden="true"
        onChange={(e) => {
          if (e.target.files?.length) onPick(e.target.files);
          e.target.value = "";
        }}
      />
      <div className="relative">
        <button
          type="button"
          aria-labelledby="photo-label photo-status"
          aria-describedby={error ? "photo-error" : undefined}
          onClick={() => input.current?.click()}
          className={cn(
            "flex h-12 w-full cursor-pointer items-center gap-3 rounded-full border border-dashed border-border bg-field pl-4 pr-5 text-left text-base transition-colors duration-150 hover:border-foreground",
            (error || item?.status === "error") && "border-solid border-foreground",
            item && "pr-12",
          )}
        >
          {item?.previewUrl ? (
            // eslint-disable-next-line @next/next/no-img-element -- local blob preview
            <img src={item.previewUrl} alt="" className="size-8 shrink-0 object-cover" />
          ) : item?.status === "uploading" ? (
            <Loader2 className="size-5 shrink-0 animate-spin" aria-hidden="true" />
          ) : (
            <CameraIcon className="size-5 shrink-0" />
          )}
          <span
            id="photo-status"
            className={cn(
              "min-w-0 flex-1 truncate",
              !item && "text-muted-foreground",
              item?.status === "error" && "text-sm",
            )}
          >
            {status}
          </span>
        </button>
        {item && (
          <button
            type="button"
            aria-label="Убрать фото"
            onClick={onRemove}
            className="absolute right-0.5 top-1/2 flex size-11 -translate-y-1/2 cursor-pointer items-center justify-center transition-opacity duration-150 hover:opacity-60"
          >
            <X className="size-4" strokeWidth={1.6} aria-hidden="true" />
          </button>
        )}
      </div>
      <FieldError id="photo-error" message={error} />
    </div>
  );
}

/** Under the row: what the photo is for, and the consent once a photo is added. */
export function PhotoConsent({
  hasPhoto,
  consent,
  onConsent,
  provider,
  retentionDays,
}: {
  hasPhoto: boolean;
  consent: boolean;
  onConsent: (v: boolean) => void;
  provider: "openai" | "gemini" | null | undefined;
  retentionDays: number;
}) {
  const tryOn = Boolean(provider);
  if (!hasPhoto) {
    return (
      <p className="text-[13px] leading-normal text-muted-foreground">
        Фото — по желанию: в полный рост, один человек, в облегающей одежде.{" "}
        {tryOn
          ? "По нему покажем, как вещь сядет именно на вас."
          : "По нему ИИ точнее оценит фигуру."}
      </p>
    );
  }
  return (
    <label className="flex cursor-pointer items-start gap-3 text-[13px] leading-normal text-body-2">
      <input
        type="checkbox"
        checked={consent}
        onChange={(e) => onConsent(e.target.checked)}
        className="mt-0.5 size-4 shrink-0 accent-[#0b0b0f]"
      />
      <span>
        Согласен(на) на обработку фото: по нему ИИ оценит фигуру
        {tryOn
          ? ` и нарисует, как вещь сядет на мне (фото уйдёт в сервис ${
              provider === "gemini" ? "Google Gemini" : "OpenAI"
            })`
          : ""}
        . Фото удалится через {retentionDays} дн.{" "}
        <Link href="/privacy" className="underline underline-offset-2">
          Подробнее
        </Link>
      </span>
    </label>
  );
}
