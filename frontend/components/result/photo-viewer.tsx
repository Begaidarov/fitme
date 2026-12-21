"use client";

import { ChevronLeft, ChevronRight, X } from "lucide-react";
import { useEffect, useRef } from "react";

export type ViewerPhoto = {
  id: string;
  src: string;
  alt: string;
  title: string;
  caption?: string | null;
};

/** Full-screen viewer for try-on pictures: arrows, ← →, swipe, Esc. */
export function PhotoViewer({
  photos,
  index,
  onIndex,
  onClose,
}: {
  photos: ViewerPhoto[];
  index: number;
  onIndex: (i: number) => void;
  onClose: () => void;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  const touchX = useRef<number | null>(null);
  const photo = photos[index];
  const many = photos.length > 1;
  const go = (step: number) =>
    onIndex((index + step + photos.length) % photos.length);

  useEffect(() => {
    const d = dialog.current;
    if (!d) return;
    if (!d.open) d.showModal();
    const overflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    return () => {
      document.body.style.overflow = overflow;
      if (d.open) d.close();
    };
  }, []);

  if (!photo) return null;

  return (
    <dialog
      ref={dialog}
      aria-label={photo.title}
      onCancel={(e) => {
        e.preventDefault();
        onClose();
      }}
      onKeyDown={(e) => {
        if (!many) return;
        if (e.key === "ArrowLeft") go(-1);
        if (e.key === "ArrowRight") go(1);
      }}
      onClick={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
      onTouchStart={(e) => {
        touchX.current = e.touches[0]?.clientX ?? null;
      }}
      onTouchEnd={(e) => {
        const start = touchX.current;
        touchX.current = null;
        const end = e.changedTouches[0]?.clientX;
        if (!many || start == null || end == null) return;
        if (Math.abs(end - start) > 50) go(end < start ? 1 : -1);
      }}
      className="fixed inset-0 m-0 h-dvh max-h-none w-screen max-w-none bg-black/95 p-0 text-white backdrop:bg-black/95"
    >
      <div
        className="flex h-full flex-col"
        onClick={(e) => {
          if (e.target === e.currentTarget) onClose();
        }}
      >
        <div className="flex items-center justify-between gap-4 px-4 py-3 md:px-6">
          <span className="mono-label text-white">
            {photo.title}
            {many && (
              <span className="ml-3 text-white/60">
                {index + 1} / {photos.length}
              </span>
            )}
          </span>
          <button
            type="button"
            autoFocus
            aria-label="Закрыть"
            onClick={onClose}
            className="flex size-11 cursor-pointer items-center justify-center rounded-full text-white transition-colors duration-150 hover:bg-white/10"
          >
            <X className="size-6" strokeWidth={1.6} aria-hidden="true" />
          </button>
        </div>

        <div
          className="relative flex min-h-0 flex-1 items-center justify-center px-2 md:px-20"
          onClick={(e) => {
            if (e.target === e.currentTarget) onClose();
          }}
        >
          {/* eslint-disable-next-line @next/next/no-img-element -- private, per-user picture from the API */}
          <img
            key={photo.id}
            src={photo.src}
            alt={photo.alt}
            className="max-h-full max-w-full select-none object-contain"
          />
          {many && (
            <>
              <button
                type="button"
                aria-label="Предыдущее фото"
                onClick={() => go(-1)}
                className="absolute left-2 top-1/2 flex size-11 -translate-y-1/2 cursor-pointer items-center justify-center rounded-full bg-white/10 text-white transition-colors duration-150 hover:bg-white/20 md:left-5 md:size-12"
              >
                <ChevronLeft className="size-6" strokeWidth={1.6} aria-hidden="true" />
              </button>
              <button
                type="button"
                aria-label="Следующее фото"
                onClick={() => go(1)}
                className="absolute right-2 top-1/2 flex size-11 -translate-y-1/2 cursor-pointer items-center justify-center rounded-full bg-white/10 text-white transition-colors duration-150 hover:bg-white/20 md:right-5 md:size-12"
              >
                <ChevronRight className="size-6" strokeWidth={1.6} aria-hidden="true" />
              </button>
            </>
          )}
        </div>

        {photo.caption && (
          <p className="mx-auto max-w-[680px] px-5 py-4 text-center text-sm leading-normal text-white/80">
            {photo.caption}
          </p>
        )}
      </div>
    </dialog>
  );
}
