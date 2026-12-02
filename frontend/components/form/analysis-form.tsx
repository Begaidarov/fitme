"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { useQuery } from "@tanstack/react-query";
import { AlertCircle, ArrowRight, Info, Loader2 } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { useForm } from "react-hook-form";
import { z } from "zod";

import { GhostWord } from "@/components/site/site-chrome";
import { Button } from "@/components/ui/button";
import { FieldError, FieldHint, Input, Label, Textarea } from "@/components/ui/field";
import { api, ApiError } from "@/lib/api";
import { FIT_PREFERENCES } from "@/lib/labels";
import type { AnalysisCreate, FitPreference, PublicConfig } from "@/lib/types";
import { cn } from "@/lib/utils";

import { MeasureGuide } from "./measure-guide";
import { UploadGrid } from "./upload-grid";
import { useUploads } from "./use-uploads";

const DEFAULT_CONFIG: PublicConfig = {
  max_screens: 5,
  max_photos: 2,
  required_fields: ["height", "weight", "screens_or_size_text"],
  photo_retention_days: 7,
  max_upload_mb: 10,
};

export const DRAFT_KEY = "fitme:draft";

const intField = (label: string, min: number, max: number) =>
  z
    .string()
    .trim()
    .refine((v) => v === "" || (/^\d{1,3}$/.test(v) && +v >= min && +v <= max), {
      message: `${label}: от ${min} до ${max}`,
    });

const schema = z.object({
  source_url: z
    .string()
    .trim()
    .max(2000)
    .refine((v) => v === "" || /^https?:\/\/\S+$/i.test(v), "Ссылка должна начинаться с http"),
  size_text: z.string().max(4000, "Слишком длинный текст"),
  composition: z.string().max(300),
  fit: z.string().max(300),
  length: z.string().max(300),
  details: z.string().max(2000),
  height_cm: intField("Рост", 100, 230).refine((v) => v !== "", "Укажите рост"),
  weight_kg: intField("Вес", 30, 250).refine((v) => v !== "", "Укажите вес"),
  chest: intField("Грудь", 40, 200),
  waist: intField("Талия", 40, 200),
  hips: intField("Бёдра", 40, 200),
  usual_size: z.string().max(50),
  fit_preference: z.enum(["", "tight", "regular", "loose", "oversize"]),
  description: z.string().max(2000),
  consent: z.boolean(),
});

type FormValues = z.infer<typeof schema>;

const EMPTY: FormValues = {
  source_url: "",
  size_text: "",
  composition: "",
  fit: "",
  length: "",
  details: "",
  height_cm: "",
  weight_kg: "",
  chest: "",
  waist: "",
  hips: "",
  usual_size: "",
  fit_preference: "regular",
  description: "",
  consent: false,
};

const FIELD_MAP: Record<string, keyof FormValues | "screens" | "photos"> = {
  "product.source_url": "source_url",
  "product.size_text": "size_text",
  "product.screen_ids": "screens",
  "product.details": "details",
  "buyer.height_cm": "height_cm",
  "buyer.weight_kg": "weight_kg",
  "buyer.chest": "chest",
  "buyer.waist": "waist",
  "buyer.hips": "hips",
  "buyer.usual_size": "usual_size",
  "buyer.description": "description",
  "buyer.photo_ids": "photos",
  "buyer.consent": "consent",
};

const toInt = (v: string) => (v.trim() === "" ? null : Number(v));
const orNull = (v: string) => (v.trim() === "" ? null : v.trim());

export function AnalysisForm() {
  const router = useRouter();
  const { data: config = DEFAULT_CONFIG } = useQuery({ queryKey: ["config"], queryFn: api.config });
  const screens = useUploads("product_screen", config.max_screens, config.max_upload_mb);
  const photos = useUploads("buyer_photo", config.max_photos, config.max_upload_mb);
  const [screensError, setScreensError] = useState<string>();
  const [photosError, setPhotosError] = useState<string>();
  const [formError, setFormError] = useState<string>();
  const guide = useRef<HTMLDialogElement>(null);

  const {
    register,
    handleSubmit,
    setValue,
    watch,
    reset,
    setError,
    setFocus,
    formState: { errors, isSubmitting },
  } = useForm<FormValues>({ resolver: zodResolver(schema), defaultValues: EMPTY, mode: "onBlur" });

  // "Дополнить данные" / "Изменить данные" (links to /#product) restore the previous text fields.
  useEffect(() => {
    if (window.location.hash !== "#product") return;
    try {
      const saved = sessionStorage.getItem(DRAFT_KEY);
      if (saved) reset({ ...EMPTY, ...(JSON.parse(saved) as Partial<FormValues>), consent: false });
    } catch {
      /* storage unavailable */
    }
  }, [reset]);

  const fitPreference = watch("fit_preference");
  const sizeText = watch("size_text");

  useEffect(() => {
    if (screens.items.length || sizeText.trim()) setScreensError(undefined);
  }, [screens.items.length, sizeText]);

  const onSubmit = async (values: FormValues) => {
    setFormError(undefined);
    setScreensError(undefined);
    setPhotosError(undefined);

    if (screens.busy || photos.busy) {
      setFormError("Дождитесь окончания загрузки файлов");
      return;
    }
    if (config.required_fields.includes("screens_or_size_text") && !screens.ids.length && !values.size_text.trim()) {
      setScreensError("Добавьте скрин размерной сетки или впишите размеры");
      document.getElementById("product")?.scrollIntoView({ behavior: "smooth" });
      return;
    }
    if (config.required_fields.includes("measurements") && !values.chest && !values.waist && !values.hips) {
      setError("chest", { message: "Укажите хотя бы один обхват" });
      setFocus("chest");
      return;
    }
    if (photos.ids.length && !values.consent) {
      setError("consent", { message: "Нужно согласие на обработку фото" });
      return;
    }

    const body: AnalysisCreate = {
      product: {
        source_url: orNull(values.source_url),
        screen_ids: screens.ids,
        size_text: orNull(values.size_text),
        characteristics: {
          composition: orNull(values.composition),
          fit: orNull(values.fit),
          length: orNull(values.length),
        },
        details: orNull(values.details),
      },
      buyer: {
        height_cm: Number(values.height_cm),
        weight_kg: Number(values.weight_kg),
        chest: toInt(values.chest),
        waist: toInt(values.waist),
        hips: toInt(values.hips),
        usual_size: orNull(values.usual_size),
        fit_preference: (values.fit_preference || null) as FitPreference | null,
        description: orNull(values.description),
        photo_ids: photos.ids,
        consent: values.consent,
      },
    };

    try {
      const created = await api.createAnalysis(body);
      try {
        const { consent: _consent, ...draft } = values;
        void _consent;
        sessionStorage.setItem(DRAFT_KEY, JSON.stringify(draft));
      } catch {
        /* ignore */
      }
      router.push(`/result/${created.id}`);
    } catch (err) {
      if (err instanceof ApiError) {
        let mapped = false;
        for (const [path, msg] of Object.entries(err.fieldErrors)) {
          const field = FIELD_MAP[path];
          if (field === "screens") setScreensError(msg);
          else if (field === "photos") setPhotosError(msg);
          else if (field) setError(field, { message: msg });
          mapped ||= Boolean(field);
        }
        if (!mapped) setFormError(err.message);
      } else {
        setFormError("Что-то пошло не так. Попробуйте ещё раз.");
      }
    }
  };

  const err = (name: keyof FormValues) => errors[name]?.message;

  return (
    <form onSubmit={handleSubmit(onSubmit)} noValidate>
      {/* ---------- Block 2: product ---------- */}
      <section id="product" className="relative scroll-mt-4 border-t border-border">
        <GhostWord className="right-[-10px] top-[18px] text-[96px] md:right-[-20px] md:top-10 md:text-[200px]">
          Товар
        </GhostWord>
        <div className="relative mx-auto flex max-w-[1280px] flex-col gap-6 px-5 py-10 md:flex-row md:flex-wrap md:gap-14 md:px-8 md:py-24">
          <div className="flex min-w-0 flex-col gap-2 md:flex-[1_1_300px] md:gap-4">
            <span className="text-[13px] font-semibold text-primary md:text-sm">01 / 02</span>
            <h2 className="text-[26px] font-extrabold uppercase leading-[1.1] tracking-[-0.02em] md:text-[40px]">
              Что за вещь
            </h2>
            <p className="text-sm leading-relaxed text-body-2 md:text-base">
              Лучше всего работает скрин размерной сетки из карточки товара. Отзывы про маломерку
              тоже пригодятся.
            </p>
            <div className="mt-2 hidden items-start gap-2.5 rounded-lg bg-ghost px-4 py-3.5 md:flex">
              <Info className="mt-0.5 size-[18px] shrink-0 text-primary" aria-hidden="true" />
              <span className="text-sm leading-normal">
                Нужен хотя бы один скрин или текст с размерами.
              </span>
            </div>
          </div>

          <div className="flex min-w-0 flex-col gap-6 md:flex-[999_1_640px] md:gap-7">
            <div>
              <Label htmlFor="source_url">Ссылка на товар</Label>
              <Input
                id="source_url"
                type="url"
                inputMode="url"
                placeholder="https://www.wildberries.ru/catalog/…"
                aria-invalid={Boolean(err("source_url"))}
                {...register("source_url")}
              />
              <FieldError message={err("source_url")} />
            </div>

            <div>
              <span id="screens-label" className="mb-2 block text-[13px] font-semibold">
                Скрины товара{" "}
                <span className="font-normal text-muted-foreground">
                  — до {config.max_screens}: сетка, карточка, отзывы
                </span>
              </span>
              <UploadGrid
                variant="screens"
                labelId="screens-label"
                describedBy="screens-hint"
                items={screens.items}
                max={config.max_screens}
                onAdd={screens.add}
                onRemove={screens.remove}
              />
              <FieldHint id="screens-hint">
                До {config.max_upload_mb} МБ на файл. Можно перетащить сюда.
              </FieldHint>
              <FieldError message={screensError} />
            </div>

            <div>
              <Label htmlFor="size_text">Размеры текстом</Label>
              <Textarea
                id="size_text"
                placeholder="Например: S — грудь 86, талия 68; M — грудь 90, талия 72…"
                {...register("size_text")}
              />
              <FieldError message={err("size_text")} />
            </div>

            <fieldset>
              <legend className="mb-2 block text-[13px] font-semibold">Характеристики</legend>
              <div className="grid grid-cols-2 gap-2.5 md:grid-cols-3 md:gap-3">
                <div className="col-span-2 md:col-span-1">
                  <label htmlFor="composition" className="mb-1.5 block text-xs text-muted-foreground">
                    Состав
                  </label>
                  <Input id="composition" placeholder="Хлопок 95%, эластан 5%" {...register("composition")} />
                </div>
                <div>
                  <label htmlFor="fit" className="mb-1.5 block text-xs text-muted-foreground">
                    Посадка
                  </label>
                  <Input id="fit" placeholder="Прямой крой" {...register("fit")} />
                </div>
                <div>
                  <label htmlFor="length" className="mb-1.5 block text-xs text-muted-foreground">
                    Длина
                  </label>
                  <Input id="length" placeholder="Миди, 104 см" {...register("length")} />
                </div>
              </div>
            </fieldset>

            <div>
              <Label htmlFor="details">Детали</Label>
              <Textarea
                id="details"
                className="min-h-20"
                placeholder="Модель на фото ростом 175 см в размере S, ткань не тянется…"
                {...register("details")}
              />
            </div>
          </div>
        </div>
      </section>

      {/* ---------- Block 3: buyer ---------- */}
      <section id="buyer" className="relative bg-surface">
        <GhostWord className="right-[-6px] top-3 text-[96px] text-muted md:left-[-20px] md:right-auto md:top-10 md:text-[200px]">
          Вы
        </GhostWord>
        <div className="relative mx-auto flex max-w-[1280px] flex-col gap-6 px-5 py-10 md:flex-row md:flex-wrap md:gap-14 md:px-8 md:py-24">
          <div className="flex min-w-0 flex-col gap-2 md:flex-[1_1_300px] md:gap-4 md:pt-[120px]">
            <span className="text-[13px] font-semibold text-primary md:text-sm">02 / 02</span>
            <h2 className="text-[26px] font-extrabold uppercase leading-[1.1] tracking-[-0.02em] md:text-[40px]">
              Ваши параметры
            </h2>
            <p className="text-sm leading-relaxed text-body-2 md:text-base">
              Рост и вес обязательны. С обхватами рекомендация точнее. Фото помогает оценить силуэт —
              сантиметры по нему не считаются.
            </p>
          </div>

          <div className="flex min-w-0 flex-col gap-6 md:flex-[999_1_640px] md:gap-7 md:rounded-lg md:bg-white md:p-10">
            {config.max_photos > 0 && (
              <div>
                <span id="photos-label" className="mb-2 block text-[13px] font-semibold">
                  Ваши фото{" "}
                  <span className="font-normal text-muted-foreground">
                    — необязательно, 1–{config.max_photos} в полный рост
                  </span>
                </span>
                <div className="flex flex-wrap items-center gap-3">
                  <UploadGrid
                    variant="photos"
                    labelId="photos-label"
                    items={photos.items}
                    max={config.max_photos}
                    onAdd={photos.add}
                    onRemove={photos.remove}
                  />
                  <p className="flex-[1_1_200px] text-xs leading-normal text-muted-foreground md:text-[13px]">
                    Фото видим только мы и ИИ. Удаляются автоматически через{" "}
                    {config.photo_retention_days} дн.
                  </p>
                </div>
                <FieldError message={photosError} />
              </div>
            )}

            <div className="grid grid-cols-2 gap-2.5 md:gap-4">
              <div>
                <Label htmlFor="height_cm">
                  Рост, см <span className="text-primary">*</span>
                </Label>
                <Input
                  id="height_cm"
                  inputMode="numeric"
                  autoComplete="off"
                  aria-required="true"
                  aria-invalid={Boolean(err("height_cm"))}
                  {...register("height_cm")}
                />
                <FieldError message={err("height_cm")} />
              </div>
              <div>
                <Label htmlFor="weight_kg">
                  Вес, кг <span className="text-primary">*</span>
                </Label>
                <Input
                  id="weight_kg"
                  inputMode="numeric"
                  autoComplete="off"
                  aria-required="true"
                  aria-invalid={Boolean(err("weight_kg"))}
                  {...register("weight_kg")}
                />
                <FieldError message={err("weight_kg")} />
              </div>
            </div>

            <fieldset>
              <legend className="mb-2 block text-[13px] font-semibold">Обхваты, см</legend>
              <div className="grid grid-cols-3 gap-2 md:gap-3">
                {(
                  [
                    ["chest", "Грудь"],
                    ["waist", "Талия"],
                    ["hips", "Бёдра"],
                  ] as const
                ).map(([name, label]) => (
                  <div key={name}>
                    <label htmlFor={name} className="mb-1.5 block text-xs text-muted-foreground">
                      {label}
                    </label>
                    <Input
                      id={name}
                      inputMode="numeric"
                      placeholder="—"
                      aria-invalid={Boolean(err(name))}
                      {...register(name)}
                    />
                  </div>
                ))}
              </div>
              <FieldError message={err("chest") ?? err("waist") ?? err("hips")} />
              <button
                type="button"
                onClick={() => guide.current?.showModal()}
                className="mt-2.5 cursor-pointer text-[13px] text-primary underline underline-offset-2 hover:text-primary-hover"
              >
                Как правильно снять мерки
              </button>
            </fieldset>

            <div>
              <Label htmlFor="usual_size">Обычно ношу</Label>
              <Input id="usual_size" placeholder="Например: S/M, 44" {...register("usual_size")} />
            </div>

            <div>
              <span id="fit-label" className="mb-2 block text-[13px] font-semibold">
                Как хотите, чтобы сидело
              </span>
              <div role="group" aria-labelledby="fit-label" className="grid grid-cols-2 gap-2 md:flex md:flex-wrap">
                {FIT_PREFERENCES.map((f) => {
                  const on = fitPreference === f.value;
                  return (
                    <button
                      key={f.value}
                      type="button"
                      aria-pressed={on}
                      onClick={() => setValue("fit_preference", on ? "" : f.value)}
                      className={cn(
                        "h-12 cursor-pointer rounded-full border px-5 text-sm font-semibold transition-colors md:h-11",
                        on
                          ? "border-secondary bg-secondary text-white"
                          : "border-input bg-white text-foreground hover:border-foreground",
                      )}
                    >
                      {f.label}
                    </button>
                  );
                })}
              </div>
            </div>

            <div>
              <Label htmlFor="description">Особенности и пожелания</Label>
              <Textarea
                id="description"
                placeholder="Широкие плечи, длинные руки, не люблю короткие рукава…"
                {...register("description")}
              />
            </div>

            <div>
              <label className="flex cursor-pointer items-start gap-3">
                <input
                  type="checkbox"
                  className="mt-0.5 size-5 shrink-0 accent-primary"
                  aria-invalid={Boolean(err("consent"))}
                  {...register("consent")}
                />
                <span className="text-[13px] leading-normal md:text-sm">
                  Согласен(на) на обработку фото для подбора размера по{" "}
                  <Link href="/privacy" target="_blank" className="text-primary underline">
                    политике конфиденциальности
                  </Link>
                  . Обязательно, если загружаете фото.
                </span>
              </label>
              <FieldError message={err("consent")} />
            </div>

            <div className="flex flex-col gap-3 border-border pt-2 md:flex-row md:flex-wrap md:items-center md:gap-5 md:border-t md:pt-7">
              <Button type="submit" size="lg" disabled={isSubmitting} className="w-full md:w-auto md:px-8">
                {isSubmitting ? (
                  <Loader2 className="size-[18px] animate-spin" aria-hidden="true" />
                ) : null}
                Получить рекомендацию
                {!isSubmitting && <ArrowRight className="size-[18px]" aria-hidden="true" />}
              </Button>
              <span className="text-center text-[13px] text-muted-foreground">
                Ответ придёт за 10–30 секунд
              </span>
            </div>
            {formError && (
              <div role="alert" className="flex items-center gap-2.5 rounded-md bg-fit-tight-bg px-3.5 py-3 text-sm text-fit-tight-fg">
                <AlertCircle className="size-[18px] shrink-0" aria-hidden="true" />
                {formError}
              </div>
            )}
          </div>
        </div>
      </section>
      <MeasureGuide ref={guide} />
    </form>
  );
}
