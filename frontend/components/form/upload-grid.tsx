"use client";

import { UserRound, X } from "lucide-react";
import { useRef, useState, type DragEvent } from "react";

import { Bracket } from "@/components/ui/editorial";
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

export function CameraIcon({ className }: { className?: string }) {
  return (
    <svg
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.4"
      aria-hidden="true"
      className={cn("size-6", className)}
    >
      <path d="M3 8h4l1.6-2.4h6.8L17 8h4v11H3z" strokeLinejoin="round" />
      <circle cx="12" cy="13.2" r="3.6" />
    </svg>
  );
}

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
      className="flex flex-col gap-3"
    >
      {items.length > 0 && (
        <ul className="grid grid-cols-3 gap-2.5 sm:grid-cols-5">
          {items.map((it, i) => (
            <li key={it.key} className="relative aspect-square overflow-hidden bg-muted">
              {it.previewUrl ? (
                // eslint-disable-next-line @next/next/no-img-element
                <img
                  src={it.previewUrl}
                  alt={`${isPhotos ? "Фото" : "Скрин"} ${i + 1}`}
                  className="h-full w-full object-cover"
                />
              ) : (
                <div className="flex h-full items-center justify-center p-2 text-center text-[11px] text-muted-foreground">
                  {it.name}
                </div>
              )}
              {it.status === "uploading" && (
                <div className="absolute inset-x-2 bottom-2 h-0.5 bg-white/80">
                  <div className="h-full bg-foreground transition-[width]" style={{ width: `${it.progress}%` }} />
                </div>
              )}
              {it.status === "error" && (
                <div className="absolute inset-0 flex items-center justify-center bg-white/95 p-2 text-center text-[11px] font-medium text-foreground">
                  {it.error}
                </div>
              )}
              <button
                type="button"
                onClick={() => onRemove(it.key)}
                aria-label={`Удалить ${isPhotos ? "фото" : "скрин"} ${i + 1}`}
                className="absolute right-0 top-0 flex size-11 cursor-pointer items-start justify-end p-1.5"
              >
                <span className="flex size-6 items-center justify-center bg-foreground text-white">
                  <X className="size-3.5" strokeWidth={1.6} aria-hidden="true" />
                </span>
              </button>
            </li>
          ))}
        </ul>
      )}

      {canAdd && (
        <button
          type="button"
          onClick={() => input.current?.click()}
          className={cn(
            "flex min-h-[148px] w-full cursor-pointer flex-col items-center justify-center gap-2.5 border border-dashed border-border bg-field px-4 py-6 text-center text-foreground transition-colors duration-150 hover:border-foreground",
            drag && "border-foreground bg-white",
          )}
        >
          {isPhotos ? (
            <UserRound className="size-6" strokeWidth={1.4} aria-hidden="true" />
          ) : (
            <CameraIcon />
          )}
          <span className="text-[15px]">
            Перетащите фото или <Bracket className="underline-offset-4">выберите файл</Bracket>
          </span>
          <span className="mono-label">JPG · PNG · HEIC</span>
        </button>
      )}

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
