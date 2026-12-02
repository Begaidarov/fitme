"use client";

import { AlertCircle, Plus, UserRound, X } from "lucide-react";
import { useRef, useState, type DragEvent } from "react";

import { cn } from "@/lib/utils";

import type { UploadItem } from "./use-uploads";

type Props = {
  items: UploadItem[];
  max: number;
  onAdd: (files: FileList | File[]) => void;
  onRemove: (key: string) => void;
  variant: "screens" | "photos";
  labelId: string;
  describedBy?: string;
};

const ACCEPT = "image/jpeg,image/png,image/webp,image/heic,image/heif,.heic,.heif";

export function UploadGrid({ items, max, onAdd, onRemove, variant, labelId, describedBy }: Props) {
  const input = useRef<HTMLInputElement>(null);
  const [drag, setDrag] = useState(false);
  const canAdd = items.length < max;
  const isPhotos = variant === "photos";

  const onDrop = (e: DragEvent) => {
    e.preventDefault();
    setDrag(false);
    if (e.dataTransfer.files.length) onAdd(e.dataTransfer.files);
  };

  const tile = isPhotos
    ? "h-[122px] w-[92px] md:h-40 md:w-[120px]"
    : "aspect-[3/4] w-[92px] md:w-auto";

  return (
    <div
      role="group"
      aria-labelledby={labelId}
      aria-describedby={describedBy}
      onDragOver={(e) => {
        e.preventDefault();
        setDrag(true);
      }}
      onDragLeave={() => setDrag(false)}
      onDrop={onDrop}
      className={cn(
        "flex gap-2.5 overflow-x-auto rounded-md pb-1 md:gap-3",
        !isPhotos && "md:grid md:grid-cols-5 md:overflow-visible",
        drag && "outline-2 outline-offset-4 outline-dashed outline-primary",
      )}
    >
      {items.map((it, i) => (
        <div
          key={it.key}
          className={cn("relative shrink-0 overflow-hidden rounded-md bg-muted", tile)}
        >
          {it.previewUrl ? (
            // eslint-disable-next-line @next/next/no-img-element
            <img src={it.previewUrl} alt={`${isPhotos ? "Фото" : "Скрин"} ${i + 1}`} className="h-full w-full object-cover" />
          ) : (
            <div className="flex h-full items-center justify-center p-2 text-center text-[11px] text-muted-foreground">
              {it.name}
            </div>
          )}
          {it.status === "uploading" && (
            <div className="absolute inset-x-2 bottom-2 h-1.5 overflow-hidden rounded-full bg-white/80">
              <div className="h-full bg-primary transition-[width]" style={{ width: `${it.progress}%` }} />
            </div>
          )}
          {it.status === "error" && (
            <div className="absolute inset-0 flex flex-col items-center justify-center gap-1 bg-fit-tight-bg/95 p-2 text-center text-[11px] font-semibold text-fit-tight-fg">
              <AlertCircle className="size-4" aria-hidden="true" />
              {it.error}
            </div>
          )}
          <button
            type="button"
            onClick={() => onRemove(it.key)}
            aria-label={`Удалить ${isPhotos ? "фото" : "скрин"} ${i + 1}`}
            className="absolute right-1 top-1 flex size-7 cursor-pointer items-center justify-center rounded-full bg-secondary text-white hover:bg-black"
          >
            <X className="size-3" strokeWidth={2.5} aria-hidden="true" />
          </button>
        </div>
      ))}

      {canAdd && (
        <button
          type="button"
          onClick={() => input.current?.click()}
          className={cn(
            "flex shrink-0 cursor-pointer flex-col items-center justify-center gap-1.5 rounded-md border-[1.5px] border-dashed border-[#BDBDB6] bg-white text-foreground hover:border-primary hover:text-primary",
            tile,
          )}
        >
          {isPhotos ? (
            <UserRound className="size-6" strokeWidth={1.8} aria-hidden="true" />
          ) : (
            <Plus className="size-[22px]" aria-hidden="true" />
          )}
          <span className="text-xs font-semibold">
            {isPhotos ? `Фото ${items.length + 1}` : "Добавить"}
          </span>
          {!isPhotos && <span className="hidden text-[11px] text-muted-foreground md:inline">jpg, png, heic</span>}
        </button>
      )}

      {!isPhotos &&
        Array.from({ length: Math.max(0, max - items.length - 1) }).map((_, i) => (
          <div
            key={`empty-${i}`}
            aria-hidden="true"
            className="hidden aspect-[3/4] rounded-md border border-dashed border-[#E0E0DA] md:block"
          />
        ))}

      <input
        ref={input}
        type="file"
        accept={ACCEPT}
        multiple={max - items.length > 1}
        className="sr-only"
        tabIndex={-1}
        aria-hidden="true"
        onChange={(e) => {
          if (e.target.files?.length) onAdd(e.target.files);
          e.target.value = "";
        }}
      />
    </div>
  );
}
