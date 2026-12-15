"use client";

import { useQuery } from "@tanstack/react-query";
import { ImagePlus, Loader2, X } from "lucide-react";
import Link from "next/link";
import { useEffect, useId, useRef, useState } from "react";

import { Button } from "@/components/ui/button";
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
}: {
  id: string;
  size: string;
  onRemove: () => void;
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
        className="absolute right-2 top-2 z-10 flex size-8 cursor-pointer items-center justify-center rounded-full bg-white/90 text-foreground shadow"
      >
        <X className="size-4" aria-hidden="true" />
      </button>
      <div className="flex aspect-[3/4] items-center justify-center overflow-hidden rounded-xl bg-ghost">
        {data?.status === "done" && data.image_url ? (
          // eslint-disable-next-line @next/next/no-img-element -- private, per-user picture from the API
          <img
            src={api.url(data.image_url)}
            alt={`Вы в размере ${size} — изображение ИИ`}
            className="size-full object-contain"
          />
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
        <span className="text-sm font-bold">Размер {size}</span>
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
      className="flex flex-col gap-5 rounded-[14px] border border-border p-5 md:gap-6 md:p-9"
    >
      <div className="flex flex-col gap-1.5">
        <h2
          id="try-on-title"
          className="text-xl font-extrabold uppercase tracking-tight md:text-[28px]"
        >
          Примерить на себе
        </h2>
        <p className="max-w-[680px] text-sm leading-relaxed text-body-2 md:text-[15px]">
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
              className="mb-2 block text-[13px] font-semibold"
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
                      "min-w-12 cursor-pointer rounded-md border px-3 py-2 text-sm font-bold [overflow-wrap:anywhere] transition-colors",
                      on
                        ? "border-secondary bg-secondary text-white"
                        : "border-input bg-white hover:border-foreground",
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
            <span className="mb-2 block text-[13px] font-semibold">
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
              className="flex w-full cursor-pointer items-center gap-3 rounded-lg border border-dashed border-input bg-white p-3 text-left hover:border-foreground"
            >
              {photo ? (
                // eslint-disable-next-line @next/next/no-img-element -- local blob preview
                <img
                  src={photo.preview}
                  alt=""
                  className="h-20 w-15 shrink-0 rounded object-cover"
                />
              ) : (
                <span className="flex h-20 w-15 shrink-0 items-center justify-center rounded bg-ghost">
                  <ImagePlus
                    className="size-6 text-muted-foreground"
                    aria-hidden="true"
                  />
                </span>
              )}
              <span className="flex flex-col gap-0.5 text-sm">
                <span className="font-semibold">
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
                className="mt-0.5 size-4 shrink-0 accent-secondary"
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
            <div className="flex h-full min-h-40 items-center justify-center rounded-xl bg-ghost px-6 text-center text-sm text-muted-foreground">
              Здесь появится примерка. Можно сравнить несколько размеров.
            </div>
          )}
        </div>
      </div>
    </section>
  );
}
