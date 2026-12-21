"use client";

import { useQueries, useQuery } from "@tanstack/react-query";
import { ImagePlus, Loader2, Maximize2, X } from "lucide-react";
import Link from "next/link";
import { useEffect, useId, useRef, useState } from "react";

import { Button } from "@/components/ui/button";
import { PhotoViewer, type ViewerPhoto } from "@/components/result/photo-viewer";
import { FieldError, FieldHint } from "@/components/ui/field";
import { api, ApiError } from "@/lib/api";
import type { AnalysisPublic, TryOnSize } from "@/lib/types";
import { cn } from "@/lib/utils";

type Photo = { preview: string; id?: string; progress: number; error?: string };

/** One generated picture; polls until the worker is done. */
function TryOnResult({
  id,
  size,
  onRemove,
  onOpen,
}: {
  id: string;
  size: string;
  onRemove: () => void;
  onOpen: () => void;
}) {
  const { data, error } = useQuery({
    queryKey: ["try-on", id],
    queryFn: () => api.getTryOn(id),
    refetchInterval: (q) => {
      const s = q.state.data?.status;
      return s === "done" || s === "failed" ? false : 2500;
    },
  });
  const failed = data?.status === "failed" || Boolean(error);
  return (
    <figure className="relative flex flex-col gap-2.5">
      <button
        type="button"
        aria-label={`Убрать примерку размера ${size}`}
        onClick={onRemove}
        className="absolute right-0 top-0 z-10 flex size-11 cursor-pointer items-start justify-end p-1.5"
      >
        <span className="flex size-6 items-center justify-center bg-foreground text-white">
          <X className="size-3.5" strokeWidth={1.6} aria-hidden="true" />
        </span>
      </button>
      <div className="flex aspect-[3/4] items-center justify-center overflow-hidden bg-muted">
        {data?.status === "done" && data.image_url ? (
          <button
            type="button"
            onClick={onOpen}
            aria-label={`Открыть примерку размера ${size} на весь экран`}
            className="group relative size-full cursor-zoom-in"
          >
            {/* eslint-disable-next-line @next/next/no-img-element -- private, per-user picture from the API */}
            <img
              src={api.url(data.image_url)}
              alt={`Вы в размере ${size} — изображение ИИ`}
              className="size-full object-contain"
            />
            <span className="absolute bottom-2 right-2 flex size-8 items-center justify-center bg-foreground/80 text-white opacity-100 transition-opacity duration-150 md:opacity-0 md:group-hover:opacity-100 md:group-focus-visible:opacity-100">
              <Maximize2 className="size-4" strokeWidth={1.6} aria-hidden="true" />
            </span>
          </button>
        ) : failed ? (
          <p role="alert" className="px-6 text-center text-sm text-destructive">
            {data?.error ??
              (error as Error | null)?.message ??
              "Не получилось. Попробуйте ещё раз."}
          </p>
        ) : (
          <span className="flex flex-col items-center gap-2 text-sm text-muted-foreground">
            <Loader2 className="size-6 animate-spin" aria-hidden="true" />
            Примеряем размер {size}… около минуты
          </span>
        )}
      </div>
      <figcaption className="flex flex-col gap-1">
        <span className="mono-label text-foreground">Размер {size}</span>
        {data?.fit_summary && (
          <span className="text-[13px] leading-normal text-body-2">
            {data.fit_summary}
          </span>
        )}
      </figcaption>
    </figure>
  );
}

export function TryOnSection({ analysis }: { analysis: AnalysisPublic }) {
  const { data: config } = useQuery({
    queryKey: ["config"],
    queryFn: api.config,
  });
  const sizes: TryOnSize[] = analysis.try_on_sizes ?? [];
  const [size, setSize] = useState(sizes[0]?.size ?? "");
  const [photo, setPhoto] = useState<Photo | null>(null);
  const [consent, setConsent] = useState(false);
  const [busy, setBusy] = useState(false);
  const [formError, setFormError] = useState<string>();
  const [results, setResults] = useState<{ id: string; size: string }[]>(() =>
    (analysis.try_ons ?? []).map((t) => ({ id: t.id, size: t.size })),
  );
  const [viewing, setViewing] = useState<string | null>(null);
  // Same keys as TryOnResult: shares its cache and polling, no extra requests.
  const tryOnQueries = useQueries({
    queries: results.map((r) => ({
      queryKey: ["try-on", r.id],
      queryFn: () => api.getTryOn(r.id),
    })),
  });
  const viewerPhotos: ViewerPhoto[] = results.flatMap((r, i) => {
    const t = tryOnQueries[i]?.data;
    return t?.status === "done" && t.image_url
      ? [
          {
            id: r.id,
            src: api.url(t.image_url),
            alt: `Вы в размере ${r.size} — изображение ИИ`,
            title: `Размер ${r.size}`,
            caption: t.fit_summary,
          },
        ]
      : [];
  });
  const viewIndex = viewerPhotos.findIndex((p) => p.id === viewing);
  const fileInput = useRef<HTMLInputElement>(null);
  const consentId = useId();
  // The photo from the form (consented there); a new upload here replaces it.
  const formPhoto = (analysis.buyer.photos_count ?? 0) > 0;
  const enabled = Boolean(config?.try_on_enabled) && sizes.length > 0;
  const autoStarted = useRef(false);
  const firstSize = sizes[0]?.size;

  const addResult = (id: string, s: string) =>
    setResults((r) =>
      r.some((x) => x.id === id) ? r : [{ id, size: s }, ...r],
    );

  // With a photo in the form, the recommended size is tried on right away. The server
  // returns the same try-on when the page is opened again, so this never pays twice.
  useEffect(() => {
    if (
      autoStarted.current ||
      !enabled ||
      !formPhoto ||
      !firstSize ||
      (analysis.try_ons ?? []).length
    )
      return;
    autoStarted.current = true;
    const first = firstSize;
    api
      .createTryOn(analysis.id, { size: first, consent: true })
      .then((created) => addResult(created.id, first))
      .catch((e: unknown) =>
        setFormError(
          e instanceof ApiError ? e.message : "Не получилось начать примерку.",
        ),
      );
  }, [enabled, formPhoto, analysis.id, analysis.try_ons, firstSize]);

  const preview = photo?.preview;
  useEffect(
    () => () => {
      if (preview) URL.revokeObjectURL(preview);
    },
    [preview],
  );

  if (!config || !enabled) return null;
  const chosen = sizes.find((s) => s.size === size) ?? sizes[0];
  const maxMb = config.max_upload_mb;

  async function pick(file: File | undefined) {
    if (!file) return;
    if (file.size > maxMb * 1024 * 1024) {
      setFormError(`Файл больше ${maxMb} МБ`);
      return;
    }
    setFormError(undefined);
    const next: Photo = { preview: URL.createObjectURL(file), progress: 0 };
    setPhoto(next);
    try {
      const out = await api.upload(file, "buyer_photo", (progress) =>
        setPhoto((p) =>
          p && p.preview === next.preview ? { ...p, progress } : p,
        ),
      );
      setPhoto((p) =>
        p && p.preview === next.preview
          ? { ...p, id: out.id, progress: 100 }
          : p,
      );
    } catch (e) {
      const message =
        e instanceof ApiError ? e.message : "Не удалось загрузить фото";
      setPhoto((p) =>
        p && p.preview === next.preview ? { ...p, error: message } : p,
      );
    }
  }

  async function start() {
    if (!chosen) return;
    if (photo ? !photo.id || !consent : !formPhoto) return;
    setBusy(true);
    setFormError(undefined);
    try {
      const created = await api.createTryOn(
        analysis.id,
        photo?.id
          ? { size: chosen.size, photo_id: photo.id, consent }
          : { size: chosen.size, consent: true },
      );
      addResult(created.id, chosen.size);
    } catch (e) {
      setFormError(
        e instanceof ApiError
          ? e.message
          : "Не получилось. Попробуйте ещё раз.",
      );
    } finally {
      setBusy(false);
    }
  }

  const ready = !busy && (photo ? Boolean(photo.id) && consent : formPhoto);

  return (
    <section
      aria-labelledby="try-on-title"
      className="flex flex-col gap-6 bg-white px-5 py-7 md:gap-8 md:px-16 md:py-12"
    >
      <div className="flex flex-col gap-3 border-b border-border pb-5">
        <h2
          id="try-on-title"
          className="text-[26px] font-medium uppercase leading-[0.95] tracking-[-0.04em] md:text-[40px]"
        >
          Примерить на себе
        </h2>
        <p className="max-w-[680px] text-base leading-[1.5] text-body-2">
          Загрузите своё фото — покажем, как вещь сядет именно на вас в
          выбранном размере. Если она будет велика, мала или коротка, это будет
          видно на картинке.
        </p>
      </div>

      <div className="flex flex-col gap-6 md:flex-row">
        <div className="flex flex-col gap-5 md:w-[340px] md:shrink-0">
          <div>
            <span
              id="try-size-label"
              className="mono-label mb-2.5 block"
            >
              Размер
            </span>
            <div
              role="radiogroup"
              aria-labelledby="try-size-label"
              className="flex flex-wrap gap-2"
            >
              {sizes.map((s) => {
                const on = s.size === chosen?.size;
                return (
                  <button
                    key={s.size}
                    type="button"
                    role="radio"
                    aria-checked={on}
                    onClick={() => setSize(s.size)}
                    className={cn(
                      "min-h-11 min-w-12 cursor-pointer rounded-full border px-4 text-sm [overflow-wrap:anywhere] transition-colors duration-150",
                      on
                        ? "border-foreground bg-foreground text-white"
                        : "border-border bg-white hover:border-foreground",
                    )}
                  >
                    {s.size}
                  </button>
                );
              })}
            </div>
            {chosen && (
              <FieldHint className="text-[13px]">{chosen.summary}</FieldHint>
            )}
          </div>

          <div>
            <span className="mono-label mb-2.5 block">
              Ваше фото
            </span>
            <input
              ref={fileInput}
              type="file"
              accept="image/jpeg,image/png,image/webp,image/heic,image/heif"
              className="sr-only"
              tabIndex={-1}
              aria-hidden="true"
              onChange={(e) => {
                void pick(e.target.files?.[0]);
                e.target.value = "";
              }}
            />
            <button
              type="button"
              onClick={() => fileInput.current?.click()}
              className="flex w-full cursor-pointer items-center gap-4 border border-dashed border-border bg-field p-3 text-left transition-colors duration-150 hover:border-foreground"
            >
              {photo ? (
                // eslint-disable-next-line @next/next/no-img-element -- local blob preview
                <img
                  src={photo.preview}
                  alt=""
                  className="h-20 w-15 shrink-0 object-cover"
                />
              ) : (
                <span className="flex h-20 w-15 shrink-0 items-center justify-center bg-muted">
                  <ImagePlus
                    className="size-6"
                    strokeWidth={1.4}
                    aria-hidden="true"
                  />
                </span>
              )}
              <span className="flex flex-col gap-0.5 text-sm">
                <span className="font-medium">
                  {photo
                    ? photo.error
                      ? "Выбрать другое фото"
                      : photo.id
                        ? "Фото загружено — заменить"
                        : `Загружаем… ${photo.progress}%`
                    : formPhoto
                      ? "Фото из анкеты — заменить"
                      : "Выбрать фото"}
                </span>
                <span className="text-xs text-muted-foreground">
                  В полный рост, один человек, облегающая одежда, хороший свет
                </span>
              </span>
            </button>
            <FieldError message={photo?.error} />
          </div>

          {photo && (
            <label
              htmlFor={consentId}
              className="flex cursor-pointer items-start gap-2.5 text-xs leading-relaxed text-body-2"
            >
              <input
                id={consentId}
                type="checkbox"
                checked={consent}
                onChange={(e) => setConsent(e.target.checked)}
                className="mt-0.5 size-4 shrink-0 accent-[#0b0b0f]"
              />
              <span>
                Согласен(на) на обработку фото: оно будет отправлено в сервис
                генерации изображений{" "}
                {config.try_on_provider === "gemini"
                  ? "Google Gemini"
                  : "OpenAI"}{" "}
                и удалено у нас через {config.photo_retention_days} дн. вместе с
                результатом.{" "}
                <Link href="/privacy" className="underline">
                  Подробнее
                </Link>
              </span>
            </label>
          )}

          <Button size="lg" disabled={!ready} onClick={() => void start()}>
            {busy ? (
              <Loader2 className="size-4 animate-spin" aria-hidden="true" />
            ) : null}
            Примерить размер {chosen?.size}
          </Button>
          <FieldError message={formError} />
        </div>

        <div className="min-w-0 flex-1">
          {results.length > 0 ? (
            <div className="flex flex-col gap-3">
              <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
                {results.map((r) => (
                  <TryOnResult
                    key={r.id}
                    id={r.id}
                    size={r.size}
                    onRemove={() =>
                      setResults((all) => all.filter((x) => x.id !== r.id))
                    }
                    onOpen={() => setViewing(r.id)}
                  />
                ))}
              </div>
              <p className="text-xs leading-relaxed text-muted-foreground">
                Картинку рисует ИИ по нашему расчёту посадки — это наглядный
                ориентир, а не фотография. Примерьте два размера, чтобы
                сравнить.
              </p>
            </div>
          ) : (
            <div className="flex h-full min-h-40 items-center justify-center border border-dashed border-border bg-field px-6 text-center text-sm text-muted-foreground">
              Здесь появится примерка. Можно сравнить несколько размеров.
            </div>
          )}
        </div>
      </div>
      {viewIndex >= 0 && (
        <PhotoViewer
          photos={viewerPhotos}
          index={viewIndex}
          onIndex={(i) => setViewing(viewerPhotos[i]?.id ?? null)}
          onClose={() => setViewing(null)}
        />
      )}
    </section>
  );
}
