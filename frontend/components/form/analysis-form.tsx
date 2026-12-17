"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { useQuery } from "@tanstack/react-query";
import { AlertCircle, ArrowRight, ChevronDown, Info, Loader2 } from "lucide-react";
import Image from "next/image";
import { useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { useForm } from "react-hook-form";
import { z } from "zod";

import { GhostWord } from "@/components/site/site-chrome";
import { Button } from "@/components/ui/button";
import { FieldError, FieldHint, Input, Label, Textarea } from "@/components/ui/field";
import { api, ApiError } from "@/lib/api";
import {
  bodyTypeImage,
  bodyTypeLabel,
  FIT_PREFERENCES,
  GENDER_LABEL,
  DECIMAL_MEASURES,
  GARMENT_TYPES,
  MEASURE_LABEL,
  ALL_MEASURES,
  measuresFor,
} from "@/lib/labels";
import type {
  AnalysisCreate,
  FitPreference,
  GarmentType,
  Measure,
  ProductPreview,
  PublicConfig,
} from "@/lib/types";
import { LinkHint } from "./link-hint";
import { cn } from "@/lib/utils";

import { BodyTypePicker } from "./body-type-picker";
import { PhotoConsent, PhotoField } from "./photo-field";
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

function toNum(v: string): number | null {
  return v.trim() === "" ? null : Number(v.trim().replace(",", "."));
}

// Shoes: half a centimetre is a whole size, so "24,5" is allowed.
const decimalField = (label: string, min: number, max: number) =>
  z
    .string()
    .trim()
    .refine((v) => {
      if (v === "") return true;
      const n = toNum(v);
      return /^\d{1,2}([.,]\d)?$/.test(v) && n !== null && n >= min && n <= max;
    }, `${label}: от ${min} до ${max}`);

const schema = z.object({
  source_url: z
    .string()
    .trim()
    .max(2000)
    .refine((v) => v === "" || /^https?:\/\/\S+$/i.test(v), "Ссылка должна начинаться с http"),
  garment_type: z.enum(["", "top", "bottom", "full", "shoes"]),
  height_cm: intField("Рост", 100, 230).refine((v) => v !== "", "Укажите рост"),
  weight_kg: intField("Вес", 30, 250).refine((v) => v !== "", "Укажите вес"),
  chest: intField("Грудь", 40, 200),
  waist: intField("Талия", 40, 200),
  hips: intField("Бёдра", 40, 200),
  shoulders: intField("Ширина плеч", 28, 60),
  sleeve_length: intField("Длина рукава", 30, 100),
  inseam: intField("Длина ног по шву", 50, 110),
  thigh: intField("Обхват бедра", 35, 90),
  neck: intField("Обхват шеи", 28, 55),
  foot_length: decimalField("Длина стопы", 12, 35),
  foot_width: decimalField("Ширина стопы", 5, 14),
  reference_item: z.string().max(300),
  gender: z.enum(["", "female", "male"]),
  body_type: z.enum(["", "hourglass", "trapezoid", "rectangle", "pear", "inverted_triangle", "apple"]),
  usual_size: z.string().max(50),
  fit_preference: z.enum(["", "tight", "regular", "loose", "oversize"]),
  description: z.string().max(2000),
});

type FormValues = z.infer<typeof schema>;

const EMPTY: FormValues = {
  source_url: "",
  garment_type: "",
  height_cm: "",
  weight_kg: "",
  chest: "",
  waist: "",
  hips: "",
  shoulders: "",
  sleeve_length: "",
  inseam: "",
  thigh: "",
  neck: "",
  foot_length: "",
  foot_width: "",
  reference_item: "",
  gender: "",
  body_type: "",
  usual_size: "",
  fit_preference: "regular",
  description: "",
};

const FIELD_MAP: Record<string, keyof FormValues | "screens"> = {
  "product.source_url": "source_url",
  "product.screen_ids": "screens",
  "product.garment_type": "garment_type",
  "buyer.height_cm": "height_cm",
  "buyer.weight_kg": "weight_kg",
  "buyer.chest": "chest",
  "buyer.waist": "waist",
  "buyer.hips": "hips",
  "buyer.shoulders": "shoulders",
  "buyer.sleeve_length": "sleeve_length",
  "buyer.inseam": "inseam",
  "buyer.thigh": "thigh",
  "buyer.neck": "neck",
  "buyer.foot_length": "foot_length",
  "buyer.foot_width": "foot_width",
  "buyer.reference_item": "reference_item",
  "buyer.gender": "gender",
  "buyer.body_type": "body_type",
  "buyer.usual_size": "usual_size",
  "buyer.description": "description",
};

const toInt = (v: string) => (v.trim() === "" ? null : Number(v));
const orNull = (v: string) => (v.trim() === "" ? null : v.trim());

// Product links (any shop); plain text and bare domains are not sent to /api/product-preview.
const READABLE_LINK = /^https?:\/\/[^\s/]+\.[^\s/]+\/\S+/i;

/** The link out of a shop app's "Share" text ("Платье … https://wb.ru/catalog/…"). */
function extractLink(text: string): string | null {
  const m = text.match(/https?:\/\/[^\s<>"'«»]+/i);
  return m ? m[0].replace(/[.,;:!?)\]]+$/, "") : null;
}

const MEASURE_GRID: Record<number, string> = {
  2: "md:grid-cols-2",
  4: "md:grid-cols-4",
  5: "md:grid-cols-5",
};

export function AnalysisForm() {
  const router = useRouter();
  const { data: config = DEFAULT_CONFIG } = useQuery({ queryKey: ["config"], queryFn: api.config });
  const screens = useUploads("product_screen", config.max_screens, config.max_upload_mb);
  const photo = useUploads("buyer_photo", 1, config.max_upload_mb);
  const photoItem = photo.items[0];
  const [photoConsent, setPhotoConsent] = useState(false);
  const [photoError, setPhotoError] = useState<string>();
  const productRequired = config.required_fields.includes("screens_or_size_text");
  const [screensError, setScreensError] = useState<string>();
  const [formError, setFormError] = useState<string>();
  const guide = useRef<HTMLDialogElement>(null);
  const bodyPicker = useRef<HTMLDialogElement>(null);

  const {
    register,
    handleSubmit,
    setValue,
    getValues,
    watch,
    reset,
    setError,
    clearErrors,
    setFocus,
    formState: { errors, isSubmitting },
  } = useForm<FormValues>({ resolver: zodResolver(schema), defaultValues: EMPTY, mode: "onBlur" });

  // "Дополнить данные" / "Изменить данные" (links to /#product) restore the previous text fields.
  useEffect(() => {
    if (window.location.hash !== "#product") return;
    try {
      const saved = sessionStorage.getItem(DRAFT_KEY);
      if (saved) reset({ ...EMPTY, ...(JSON.parse(saved) as Partial<FormValues>) });
    } catch {
      /* storage unavailable */
    }
  }, [reset]);

  const fitPreference = watch("fit_preference");
  const garmentType = watch("garment_type");
  const bodyType = watch("body_type");
  const gender = watch("gender");
  const sourceUrl = watch("source_url");
  const measures = measuresFor(garmentType, gender);
  // Type set from the link; a type the buyer picked by hand is never overwritten.
  const [detectedType, setDetectedType] = useState<GarmentType | null>(null);
  const [detecting, setDetecting] = useState(false);
  // What the import engine read by the link (shown under the field).
  const [linkInfo, setLinkInfo] = useState<ProductPreview | null>(null);

  // Hidden measurements must not block the submit: drop invalid ones (valid ones are kept
  // for switching back, and are not sent).
  useEffect(() => {
    for (const m of ALL_MEASURES) {
      if (measures.includes(m)) continue;
      if (!schema.shape[m].safeParse(getValues(m)).success) setValue(m, "");
      clearErrors(m);
    }
  }, [measures, clearErrors, getValues, setValue]);

  // A pasted "Share" text: keep only the link in the field.
  useEffect(() => {
    const link = extractLink(sourceUrl);
    if (link && link !== sourceUrl.trim()) setValue("source_url", link, { shouldValidate: true });
  }, [sourceUrl, setValue]);

  useEffect(() => {
    const url = sourceUrl.trim();
    setLinkInfo(null);
    if (!READABLE_LINK.test(url)) return;
    let stale = false;
    const timer = setTimeout(async () => {
      setDetecting(true);
      try {
        const preview = await api.productPreview(url);
        if (!stale) setLinkInfo(preview.status ? preview : null);
        const current = getValues("garment_type");
        if (!stale && preview.garment_type && (current === "" || current === detectedType)) {
          setValue("garment_type", preview.garment_type);
          setDetectedType(preview.garment_type);
        }
      } catch {
        /* best-effort: the buyer can pick the type by hand */
      } finally {
        if (!stale) setDetecting(false);
      }
    }, 600);
    return () => {
      stale = true;
      clearTimeout(timer);
      setDetecting(false);
    };
    // detectedType is read at fire time; re-running on its change would refetch the same link.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [sourceUrl, getValues, setValue]);

  useEffect(() => {
    if (screens.items.length) setScreensError(undefined);
  }, [screens.items.length]);

  const onSubmit = async (values: FormValues) => {
    setFormError(undefined);
    setScreensError(undefined);

    setPhotoError(undefined);
    if (screens.busy || photo.busy) {
      setFormError("Дождитесь окончания загрузки файлов");
      return;
    }
    if (photo.ids.length && !photoConsent) {
      setPhotoError("Отметьте согласие на обработку фото или уберите фото");
      return;
    }
    // The item must be identified: a link is enough, screens are optional extras.
    if (productRequired && !values.source_url.trim() && !screens.ids.length) {
      setError("source_url", { message: "Вставьте ссылку на товар или добавьте скрин" });
      setFocus("source_url");
      return;
    }
    // Only the measurements shown for the garment type are sent; hidden ones may hold old input.
    const shown = measuresFor(values.garment_type, values.gender);
    const measure = (name: Measure) =>
      shown.includes(name) ? (DECIMAL_MEASURES.has(name) ? toNum : toInt)(values[name]) : null;
    if (config.required_fields.includes("measurements") && !shown.some((m) => values[m])) {
      setError(shown[0], { message: "Укажите хотя бы одну мерку" });
      setFocus(shown[0]);
      return;
    }

    const body: AnalysisCreate = {
      product: {
        source_url: orNull(values.source_url),
        screen_ids: screens.ids,
        size_text: null,
        characteristics: {},
        details: null,
        garment_type: values.garment_type || null,
      },
      buyer: {
        height_cm: Number(values.height_cm),
        weight_kg: Number(values.weight_kg),
        chest: measure("chest"),
        waist: measure("waist"),
        hips: measure("hips"),
        shoulders: measure("shoulders"),
        sleeve_length: measure("sleeve_length"),
        inseam: measure("inseam"),
        thigh: measure("thigh"),
        neck: measure("neck"),
        foot_length: measure("foot_length"),
        foot_width: measure("foot_width"),
        reference_item: orNull(values.reference_item),
        gender: values.gender || null,
        body_type: values.body_type || null,
        usual_size: orNull(values.usual_size),
        fit_preference: (values.fit_preference || null) as FitPreference | null,
        description: orNull(values.description),
        photo_ids: photo.ids,
        consent: photo.ids.length > 0 && photoConsent,
      },
    };

    try {
      const created = await api.createAnalysis(body);
      try {
        sessionStorage.setItem(DRAFT_KEY, JSON.stringify(values));
      } catch {
        /* ignore */
      }
      router.push(`/result/${created.id}`);
    } catch (err) {
      if (err instanceof ApiError) {
        let mapped = false;
        for (const [path, msg] of Object.entries(err.fieldErrors)) {
          const field = FIELD_MAP[path];
          if (path === "buyer.photo_ids" || path === "buyer.consent") {
            setPhotoError(msg);
            mapped = true;
          } else if (field === "screens") setScreensError(msg);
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
            <span className="text-[13px] font-semibold text-primary md:text-sm">Шаг 1 из 3</span>
            <h2 className="text-[26px] font-extrabold uppercase leading-[1.1] tracking-[-0.02em] md:text-[40px]">
              Что за вещь
            </h2>
            <p className="text-sm leading-relaxed text-body-2 md:text-base">
              Вставьте ссылку на товар. Скрин размерной сетки или отзывов — по желанию: с ним
              ответ точнее.
            </p>
            {productRequired && (
              <div className="mt-2 hidden items-start gap-2.5 rounded-lg bg-ghost px-4 py-3.5 md:flex">
                <Info className="mt-0.5 size-[18px] shrink-0 text-primary" aria-hidden="true" />
                <span className="text-sm leading-normal">Достаточно ссылки или одного скрина.</span>
              </div>
            )}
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
                aria-describedby={linkInfo || detecting ? "link-hint" : undefined}
                {...register("source_url")}
              />
              <FieldError message={err("source_url")} />
              <LinkHint info={linkInfo} reading={detecting} />
            </div>

            <div>
              <span id="screens-label" className="mb-2 block text-[13px] font-semibold">
                Скрины товара{" "}
                <span className="font-normal text-muted-foreground">
                  — необязательно, до {config.max_screens}: сетка, карточка, отзывы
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
            <span className="text-[13px] font-semibold text-primary md:text-sm">Шаг 2 из 3</span>
            <h2 className="text-[26px] font-extrabold uppercase leading-[1.1] tracking-[-0.02em] md:text-[40px]">
              Ваши параметры
            </h2>
            <p className="text-sm leading-relaxed text-body-2 md:text-base">
              Рост и вес обязательны. С обхватами рекомендация точнее.
            </p>
          </div>

          <div className="flex min-w-0 flex-col gap-6 md:flex-[999_1_640px] md:gap-7 md:rounded-lg md:bg-white md:p-10">
            <div className="grid grid-cols-2 gap-2.5 md:grid-cols-4 md:gap-4">
              <div className="col-span-2 md:col-span-1">
                <PhotoField
                  item={photoItem}
                  onPick={(files) => {
                    if (photoItem) photo.remove(photoItem.key);
                    photo.add(files);
                    setPhotoError(undefined);
                  }}
                  onRemove={() => {
                    if (photoItem) photo.remove(photoItem.key);
                    setPhotoConsent(false);
                    setPhotoError(undefined);
                  }}
                  error={photoError}
                />
              </div>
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
              <div className="col-span-2 md:col-span-1">
                <span id="body-type-label" className="mb-2 block text-[13px] font-semibold">
                  Пол и тип фигуры
                </span>
                <button
                  type="button"
                  aria-labelledby="body-type-label body-type-value"
                  aria-haspopup="dialog"
                  onClick={() => bodyPicker.current?.showModal()}
                  className="flex h-12 w-full cursor-pointer items-center gap-2.5 rounded-md border border-input bg-white px-3 text-left text-[15px] transition-colors hover:border-foreground focus-visible:border-primary focus-visible:outline-2 focus-visible:outline-offset-1 focus-visible:outline-primary"
                >
                  {gender && bodyType ? (
                    // Head-to-waist crop of the chosen figure.
                    <span className="h-10 w-8 shrink-0 overflow-hidden" aria-hidden="true">
                      <Image
                        src={bodyTypeImage(bodyType, gender)}
                        alt=""
                        width={200}
                        height={380}
                        className="h-[76px] w-auto max-w-none -translate-x-[4px]"
                      />
                    </span>
                  ) : null}
                  <span
                    id="body-type-value"
                    className={cn(
                      "min-w-0 flex-1 truncate",
                      !gender && !bodyType && "text-muted-foreground",
                    )}
                  >
                    {[
                      gender && GENDER_LABEL[gender],
                      bodyType && bodyTypeLabel(bodyType, gender || null),
                    ]
                      .filter(Boolean)
                      .join(" · ") || "Выбрать"}
                  </span>
                  <ChevronDown className="size-4 shrink-0 text-muted-foreground" aria-hidden="true" />
                </button>
              </div>
              <div className="col-span-2 md:col-span-4">
                <PhotoConsent
                  hasPhoto={Boolean(photoItem && photoItem.status !== "error")}
                  consent={photoConsent}
                  onConsent={(v) => {
                    setPhotoConsent(v);
                    if (v) setPhotoError(undefined);
                  }}
                  provider={config.try_on_provider}
                  retentionDays={config.photo_retention_days}
                />
              </div>
            </div>

            <div>
              <span id="garment-label" className="mb-2 block text-[13px] font-semibold">
                Тип вещи{" "}
                <span className="font-normal text-muted-foreground">
                  — по нему спросим только нужные мерки
                </span>
              </span>
              <div
                role="group"
                aria-labelledby="garment-label"
                aria-describedby="garment-hint"
                className="grid grid-cols-2 gap-2 md:grid-cols-4"
              >
                {GARMENT_TYPES.map((g) => {
                  const on = garmentType === g.value;
                  return (
                    <button
                      key={g.value}
                      type="button"
                      aria-pressed={on}
                      onClick={() => {
                        setValue("garment_type", on ? "" : g.value);
                        setDetectedType(null);
                      }}
                      className={cn(
                        "flex cursor-pointer flex-col items-start rounded-lg border px-4 py-3 text-left transition-colors",
                        on
                          ? "border-secondary bg-secondary text-white"
                          : "border-input bg-white text-foreground hover:border-foreground",
                      )}
                    >
                      <span className="text-sm font-semibold">{g.label}</span>
                      <span className={cn("text-xs", on ? "text-white/80" : "text-muted-foreground")}>
                        {g.hint}
                      </span>
                    </button>
                  );
                })}
              </div>
              <FieldHint id="garment-hint">
                {detecting ? (
                  <span className="inline-flex items-center gap-1.5">
                    <Loader2 className="size-3.5 animate-spin" aria-hidden="true" />
                    Определяем тип по ссылке…
                  </span>
                ) : detectedType && garmentType === detectedType ? (
                  "Определили по ссылке — если не так, выберите другой."
                ) : garmentType ? (
                  "Нажмите ещё раз, чтобы снять выбор."
                ) : (
                  "По ссылке определим сами, если магазин откроет страницу. Можно не выбирать — тогда покажем все мерки."
                )}
              </FieldHint>
              <FieldError message={err("garment_type")} />
            </div>

            <fieldset>
              <legend className="mb-2 block text-[13px] font-semibold">
                Мерки, см
                {garmentType && (
                  <span className="font-normal text-muted-foreground">
                    {" "}
                    — только нужные для типа «
                    {GARMENT_TYPES.find((g) => g.value === garmentType)?.label}»
                  </span>
                )}
              </legend>
              <div className={cn("grid grid-cols-2 gap-2 md:gap-3", MEASURE_GRID[measures.length])}>
                {measures.map((name) => (
                  <div key={name}>
                    <label htmlFor={name} className="mb-1.5 block text-xs text-muted-foreground">
                      {MEASURE_LABEL[name]}
                    </label>
                    <Input
                      id={name}
                      inputMode={DECIMAL_MEASURES.has(name) ? "decimal" : "numeric"}
                      placeholder={DECIMAL_MEASURES.has(name) ? "24,5" : "—"}
                      aria-invalid={Boolean(err(name))}
                      {...register(name)}
                    />
                  </div>
                ))}
              </div>
              {garmentType === "shoes" && (
                <FieldHint>
                  Меряйте вечером, стоя, в носках, в которых будете носить обувь: от пятки до
                  самого длинного пальца. Если стопы разные — пишите большую.
                </FieldHint>
              )}
              <FieldError message={measures.map((m) => err(m)).find(Boolean)} />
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
              <Input
                id="usual_size"
                placeholder={garmentType === "shoes" ? "Например: 38, EU 39" : "Например: S/M, 44"}
                {...register("usual_size")}
              />
            </div>

            <div>
              <Label htmlFor="reference_item">
                Вещь, которая хорошо на вас сидит{" "}
                <span className="font-normal text-muted-foreground">— необязательно</span>
              </Label>
              <Input
                id="reference_item"
                maxLength={300}
                placeholder="Например: джинсы Levi's 501, W28 L32 — сидят идеально"
                aria-describedby="reference-hint"
                aria-invalid={Boolean(err("reference_item"))}
                {...register("reference_item")}
              />
              <FieldHint id="reference-hint">
                Похожая вещь: бренд и размер. Ещё точнее — её замеры, разложите на столе: ширина
                по поясу или груди, длина.
              </FieldHint>
              <FieldError message={err("reference_item")} />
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
      <BodyTypePicker
        ref={bodyPicker}
        gender={gender}
        bodyType={bodyType}
        onChange={(v) => {
          setValue("gender", v.gender, { shouldDirty: true });
          setValue("body_type", v.bodyType, { shouldDirty: true });
        }}
      />
    </form>
  );
}
