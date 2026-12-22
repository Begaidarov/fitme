"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { useQuery } from "@tanstack/react-query";
import { ChevronDown, Loader2 } from "lucide-react";
import Image from "next/image";
import { useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { useForm } from "react-hook-form";
import { z } from "zod";

import { SECTIONS } from "@/components/site/hero";
import { ArrowUpRight, Button } from "@/components/ui/button";
import { Bracket, chipClass, Counter, StepProgress } from "@/components/ui/editorial";
import { FieldError, FieldHint, Input, Label, Textarea } from "@/components/ui/field";
import { api, ApiError } from "@/lib/api";
import {
  bodyTypeImage,
  bodyTypeLabel,
  FIT_PREFERENCES,
  DECIMAL_MEASURES,
  GENDERS,
  MEASURE_LABEL,
  clothesMeasuresFor,
  SHOE_MEASURES,
} from "@/lib/labels";
import { detectBodyType } from "@/lib/body-type";
import type {
  AnalysisCreate,
  FitPreference,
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
/** The buyer's own measurements, kept on this device only (never the photo or the link). */
const BUYER_KEY = "fitme:buyer";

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
  // The buyer picked the type in the dialog; otherwise it follows the measurements.
  body_type_manual: z.boolean(),
  usual_size: z.string().max(50),
  fit_preference: z.enum(["", "tight", "regular", "loose", "oversize"]),
  description: z.string().max(2000),
});

type FormValues = z.infer<typeof schema>;

const EMPTY: FormValues = {
  source_url: "",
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
  body_type_manual: false,
  usual_size: "",
  fit_preference: "regular",
  description: "",
};

const FIELD_MAP: Record<string, keyof FormValues | "screens"> = {
  "product.source_url": "source_url",
  "product.screen_ids": "screens",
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

/** Form fields kept between visits (see BUYER_KEY). */
const BUYER_FIELDS = [
  "height_cm", "weight_kg", "chest", "waist", "hips", "shoulders", "sleeve_length", "inseam",
  "thigh", "neck", "foot_length", "foot_width", "reference_item", "gender", "body_type",
  "body_type_manual", "usual_size", "fit_preference", "description",
] as const satisfies readonly (keyof FormValues)[];

function pickBuyer(values: FormValues): Partial<FormValues> {
  return Object.fromEntries(BUYER_FIELDS.map((k) => [k, values[k]]));
}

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

  const [remembered, setRemembered] = useState(false);

  // "Дополнить данные" / "Изменить данные" (links to /#product) restore the previous text
  // fields; otherwise the buyer's measurements from the last visit are filled in.
  useEffect(() => {
    try {
      const draft = window.location.hash === "#product" && sessionStorage.getItem(DRAFT_KEY);
      const buyer = localStorage.getItem(BUYER_KEY);
      if (draft) reset({ ...EMPTY, ...(JSON.parse(draft) as Partial<FormValues>) });
      else if (buyer) reset({ ...EMPTY, ...(JSON.parse(buyer) as Partial<FormValues>) });
      setRemembered(Boolean(buyer));
    } catch {
      /* storage unavailable or broken JSON */
    }
  }, [reset]);

  const forgetBuyer = () => {
    try {
      localStorage.removeItem(BUYER_KEY);
    } catch {
      /* ignore */
    }
    setRemembered(false);
    reset({ ...getValues(), ...Object.fromEntries(BUYER_FIELDS.map((k) => [k, EMPTY[k]])) });
  };

  const fitPreference = watch("fit_preference");
  const bodyType = watch("body_type");
  const bodyTypeManual = watch("body_type_manual");
  const gender = watch("gender");
  const sourceUrl = watch("source_url");
  const [chest, waist, hips] = watch(["chest", "waist", "hips"]);
  const clothes = clothesMeasuresFor(gender);
  const [detecting, setDetecting] = useState(false);
  // What the import engine read by the link (shown under the field).
  const [linkInfo, setLinkInfo] = useState<ProductPreview | null>(null);

  // The body type follows the girths until the buyer picks one in the dialog.
  const girth = (v: string) => (schema.shape.chest.safeParse(v).success ? toInt(v) : null);
  const autoBodyType =
    detectBodyType(gender, { chest: girth(chest), waist: girth(waist), hips: girth(hips) }) ?? "";
  useEffect(() => {
    if (!bodyTypeManual && getValues("body_type") !== autoBodyType) {
      setValue("body_type", autoBodyType);
    }
  }, [autoBodyType, bodyTypeManual, getValues, setValue]);

  // Neck is asked from men only: a hidden invalid value must not block the submit.
  useEffect(() => {
    if (gender === "male") return;
    if (!schema.shape.neck.safeParse(getValues("neck")).success) setValue("neck", "");
    clearErrors("neck");
  }, [gender, clearErrors, getValues, setValue]);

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
      } catch {
        /* best-effort: the analysis reads the link again */
      } finally {
        if (!stale) setDetecting(false);
      }
    }, 600);
    return () => {
      stale = true;
      clearTimeout(timer);
      setDetecting(false);
    };
  }, [sourceUrl]);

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
    // Neck is hidden (and not sent) for women and when the gender is not chosen.
    const shown: Measure[] = [...clothesMeasuresFor(values.gender), ...SHOE_MEASURES];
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
        garment_type: null, // the analysis reads the kind of item from the link and screens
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
        localStorage.setItem(BUYER_KEY, JSON.stringify(pickBuyer(values)));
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
    <form onSubmit={handleSubmit(onSubmit)} noValidate className="container-fit flex flex-col gap-5 pt-20 md:gap-6 md:pt-[120px]">
      {/* ---------- Step 1: product ---------- */}
      <section id="product" aria-labelledby="product-title" className="scroll-mt-4 bg-white px-5 py-8 md:px-16 md:py-14">
        <StepHead step={1} title="Что за вещь" n={3} />
        <div className="mt-8 grid gap-8 md:mt-12 md:grid-cols-[minmax(0,5fr)_minmax(0,7fr)] md:gap-16">
          <div className="flex flex-col gap-4 md:sticky md:top-8 md:self-start">
            <h2
              id="product-title"
              className="text-[32px] font-medium uppercase leading-[0.95] tracking-[-0.04em] md:text-[48px]"
            >
              Что за вещь
            </h2>
            <p className="text-base leading-[1.5] text-body-2 md:text-lg">
              Вставьте ссылку на товар. Скрин размерной сетки или отзывов — по желанию: с ним
              ответ точнее.
            </p>
            {productRequired && (
              <p className="mt-2 hidden border-l border-foreground pl-4 text-[15px] leading-normal md:block">
                Достаточно ссылки или одного скрина.
              </p>
            )}
          </div>

          <div className="flex min-w-0 flex-col gap-8">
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
              <span id="screens-label" className="mono-label mb-2.5 block">
                Скрины товара{" "}
                <span className="normal-case">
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

      {/* ---------- Step 2: buyer ---------- */}
      <section id="buyer" aria-labelledby="buyer-title" className="scroll-mt-4 bg-white px-5 py-8 md:px-16 md:py-14">
        <StepHead step={2} title="Ваши параметры" n={4} />
        <div className="mt-8 grid gap-8 md:mt-12 md:grid-cols-[minmax(0,5fr)_minmax(0,7fr)] md:gap-16">
          <div className="flex flex-col gap-4 md:sticky md:top-8 md:self-start">
            <h2
              id="buyer-title"
              className="text-[32px] font-medium uppercase leading-[0.95] tracking-[-0.04em] md:text-[48px]"
            >
              Ваши параметры
            </h2>
            <p className="text-base leading-[1.5] text-body-2 md:text-lg">
              Рост и вес обязательны. С обхватами рекомендация точнее. Заполните то, что
              знаете, — мерки подходят для одежды и обуви.
            </p>
            {remembered && (
              <p className="text-[13px] leading-normal text-muted-foreground">
                Мерки с прошлого раза — хранятся только на этом устройстве.{" "}
                <button
                  type="button"
                  onClick={forgetBuyer}
                  className="cursor-pointer text-foreground underline underline-offset-2 transition-opacity duration-150 hover:opacity-60"
                >
                  Очистить
                </button>
              </p>
            )}
          </div>

          <div className="flex min-w-0 flex-col gap-9">
            <div className="grid grid-cols-2 gap-x-3 gap-y-5 md:gap-x-4">
              <div className="col-span-2">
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
                  Рост, см <span aria-hidden="true">*</span>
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
                  Вес, кг <span aria-hidden="true">*</span>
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
              <div className="col-span-2">
                <span id="gender-label" className="mono-label mb-2.5 block">
                  Пол
                </span>
                <div role="radiogroup" aria-labelledby="gender-label" className="flex gap-2">
                  {GENDERS.map((g) => {
                    const on = gender === g.value;
                    return (
                      <button
                        key={g.value}
                        type="button"
                        role="radio"
                        aria-checked={on}
                        onClick={() => {
                          setValue("gender", on ? "" : g.value, { shouldDirty: true });
                          // A hand-picked type the other gender lacks goes back to automatic.
                          setValue("body_type_manual", false);
                        }}
                        className={chipClass(on)}
                      >
                        {g.label}
                      </button>
                    );
                  })}
                </div>
              </div>
              <div className="col-span-2">
                <span id="body-type-label" className="mono-label mb-2.5 block">
                  Тип фигуры
                </span>
                <button
                  type="button"
                  aria-labelledby="body-type-label body-type-value"
                  aria-describedby="body-type-hint"
                  aria-haspopup="dialog"
                  onClick={() => bodyPicker.current?.showModal()}
                  className="flex h-12 w-full cursor-pointer items-center gap-3 overflow-hidden rounded-full border border-input bg-field pl-5 pr-4 text-left text-base transition-colors duration-150 hover:border-foreground"
                >
                  {gender && bodyType ? (
                    // Head-to-waist crop of the figure.
                    <span className="h-10 w-8 shrink-0 overflow-hidden" aria-hidden="true">
                      <Image
                        src={bodyTypeImage(bodyType, gender)}
                        alt=""
                        width={200}
                        height={380}
                        className="h-[76px] w-auto max-w-none -translate-x-[4px] grayscale"
                      />
                    </span>
                  ) : null}
                  <span
                    id="body-type-value"
                    className={cn("min-w-0 flex-1 truncate", !bodyType && "text-muted-foreground")}
                  >
                    {bodyType ? bodyTypeLabel(bodyType, gender || null) : "Определим по меркам"}
                  </span>
                  <span className="shrink-0 text-[13px] text-muted-foreground">
                    {bodyType ? (bodyTypeManual ? "выбран вами" : "по меркам") : "выбрать"}
                  </span>
                  <ChevronDown className="size-4 shrink-0" strokeWidth={1.4} aria-hidden="true" />
                </button>
                <FieldHint id="body-type-hint">
                  {bodyTypeManual
                    ? "Выбрали сами. Чтобы снова определять по меркам — откройте и нажмите «Определить по меркам»."
                    : bodyType
                      ? "Определили по груди, талии и бёдрам. Если не похоже — выберите сами."
                      : !gender
                        ? "Укажите пол и обхваты груди, талии и бёдер — тип фигуры определим сами."
                        : gender === "female"
                          ? "Введите грудь, талию и бёдра ниже — тип фигуры определим сами."
                          : "Введите грудь и талию ниже — тип фигуры определим сами."}
                </FieldHint>
              </div>
              <div className="col-span-2">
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

            <fieldset>
              <legend className="mono-label mb-2.5 block">
                Мерки, см <span className="normal-case">— заполните, что знаете</span>
              </legend>
              <div className="grid grid-cols-2 gap-x-3 gap-y-4 md:grid-cols-4">
                {clothes.map((name) => (
                  <MeasureInput key={name} name={name} invalid={Boolean(err(name))} register={register} />
                ))}
              </div>
              <FieldError message={clothes.map((m) => err(m)).find(Boolean)} />
              <button
                type="button"
                onClick={() => guide.current?.showModal()}
                className="mt-2 inline-flex min-h-11 cursor-pointer items-center text-[15px] text-foreground transition-opacity duration-150 hover:opacity-60"
              >
                <Bracket>Как правильно снять мерки</Bracket>
              </button>
            </fieldset>

            <fieldset>
              <legend className="mono-label mb-2.5 block">
                Обувь, см <span className="normal-case">— если подбираете обувь</span>
              </legend>
              <div className="grid grid-cols-2 gap-x-3 gap-y-4 md:grid-cols-4">
                {SHOE_MEASURES.map((name) => (
                  <MeasureInput key={name} name={name} invalid={Boolean(err(name))} register={register} />
                ))}
              </div>
              <FieldHint>
                Меряйте вечером, стоя, в носках, в которых будете носить обувь: от пятки до самого
                длинного пальца. Если стопы разные — пишите большую.
              </FieldHint>
              <FieldError message={SHOE_MEASURES.map((m) => err(m)).find(Boolean)} />
            </fieldset>

            <div>
              <Label htmlFor="usual_size">Обычно ношу</Label>
              <Input
                id="usual_size"
                placeholder="Например: S/M, 44; обувь 38"
                {...register("usual_size")}
              />
            </div>

            <div>
              <Label htmlFor="reference_item">
                Вещь, которая хорошо на вас сидит{" "}
                <span className="normal-case">— необязательно</span>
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
              <span id="fit-label" className="mono-label mb-2.5 block">
                Как хотите, чтобы сидело
              </span>
              <div role="group" aria-labelledby="fit-label" className="grid grid-cols-2 gap-2 sm:flex sm:flex-wrap">
                {FIT_PREFERENCES.map((f) => {
                  const on = fitPreference === f.value;
                  return (
                    <button
                      key={f.value}
                      type="button"
                      aria-pressed={on}
                      onClick={() => setValue("fit_preference", on ? "" : f.value)}
                      className={chipClass(on)}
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

            <div className="flex flex-col gap-3 border-t border-border pt-8 md:flex-row md:flex-wrap md:items-center md:gap-6">
              <Button type="submit" size="lg" disabled={isSubmitting} className="w-full md:w-auto">
                {isSubmitting ? (
                  <Loader2 className="size-4 animate-spin" aria-hidden="true" />
                ) : null}
                Получить рекомендацию
                {!isSubmitting && <ArrowUpRight />}
              </Button>
              <span className="mono-label text-center">Ответ придёт за 10–30 секунд</span>
            </div>
            {formError && (
              <div role="alert" className="flex items-center gap-3 border border-foreground px-4 py-3 text-sm text-foreground">
                <span aria-hidden="true" className="size-2.5 shrink-0 bg-foreground" />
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
          // "Определить по меркам" (an empty type) hands the choice back to the measurements.
          setValue("body_type_manual", Boolean(v.bodyType));
          if (v.bodyType) setValue("body_type", v.bodyType, { shouldDirty: true });
        }}
      />
    </form>
  );
}

function MeasureInput({
  name,
  invalid,
  register,
}: {
  name: Measure;
  invalid: boolean;
  register: ReturnType<typeof useForm<FormValues>>["register"];
}) {
  const decimal = DECIMAL_MEASURES.has(name);
  return (
    <div>
      <label htmlFor={name} className="mb-1.5 block text-[13px] text-body-2">
        {MEASURE_LABEL[name]}
      </label>
      <Input
        id={name}
        inputMode={decimal ? "decimal" : "numeric"}
        placeholder={decimal ? "24,5" : "—"}
        aria-invalid={invalid}
        {...register(name)}
      />
    </div>
  );
}

/** "ШАГ 1/3 · ЧТО ЗА ВЕЩЬ" + the section counter + a 3-segment progress bar. */
function StepHead({ step, title, n }: { step: number; title: string; n: number }) {
  return (
    <div className="flex flex-col gap-4">
      <div className="flex items-start justify-between gap-4">
        <span className="mono-label">
          Шаг {step}/3 · {title}
        </span>
        <Counter n={n} total={SECTIONS} className="shrink-0" />
      </div>
      <StepProgress step={step} />
    </div>
  );
}
