"use client";

import { Camera, Loader2, X } from "lucide-react";
import Link from "next/link";
import { useRef } from "react";

import { FieldError } from "@/components/ui/field";
import { cn } from "@/lib/utils";

import type { UploadItem } from "./use-uploads";

/** The trigger that sits in the "Рост / Вес" row: thumbnail + status, same height as inputs. */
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
      <span id="photo-label" className="mb-2 block text-[13px] font-semibold">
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
            "flex h-12 w-full cursor-pointer items-center gap-2.5 rounded-md border border-input bg-white px-3 text-left text-[15px] transition-colors hover:border-foreground focus-visible:border-primary focus-visible:outline-2 focus-visible:outline-offset-1 focus-visible:outline-primary",
            (error || item?.status === "error") && "border-destructive",
            item && "pr-10",
          )}
        >
          {item?.previewUrl ? (
            // eslint-disable-next-line @next/next/no-img-element -- local blob preview
            <img
              src={item.previewUrl}
              alt=""
              className="h-9 w-7 shrink-0 rounded-sm object-cover"
            />
          ) : item?.status === "uploading" ? (
            <Loader2
              className="size-5 shrink-0 animate-spin text-muted-foreground"
              aria-hidden="true"
            />
          ) : (
            <Camera
              className="size-5 shrink-0 text-muted-foreground"
              aria-hidden="true"
            />
          )}
          <span
            id="photo-status"
            className={cn(
              "min-w-0 flex-1 truncate",
              !item && "text-muted-foreground",
              item?.status === "error" && "text-destructive text-sm",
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
            className="absolute right-2 top-1/2 flex size-7 -translate-y-1/2 cursor-pointer items-center justify-center rounded-full text-muted-foreground hover:bg-ghost hover:text-foreground"
          >
            <X className="size-4" aria-hidden="true" />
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
      <p className="text-xs leading-relaxed text-muted-foreground">
        Фото — по желанию: в полный рост, один человек, в облегающей одежде.{" "}
        {tryOn
          ? "По нему покажем, как вещь сядет именно на вас."
          : "По нему ИИ точнее оценит фигуру."}
      </p>
    );
  }
  return (
    <label className="flex cursor-pointer items-start gap-2.5 text-xs leading-relaxed text-body-2">
      <input
        type="checkbox"
        checked={consent}
        onChange={(e) => onConsent(e.target.checked)}
        className="mt-0.5 size-4 shrink-0 accent-secondary"
      />
      <span>
        Согласен(на) на обработку фото: по нему ИИ оценит фигуру
        {tryOn
          ? ` и нарисует, как вещь сядет на мне (фото уйдёт в сервис ${
              provider === "gemini" ? "Google Gemini" : "OpenAI"
            })`
          : ""}
        . Фото удалится через {retentionDays} дн.{" "}
        <Link href="/privacy" className="underline">
          Подробнее
        </Link>
      </span>
    </label>
  );
}
