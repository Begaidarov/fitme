"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { useQuery } from "@tanstack/react-query";
import { AlertCircle, ArrowRight, Info, Loader2 } from "lucide-react";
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
  height_cm: intField("Рост", 100, 230).refine((v) => v !== "", "Укажите рост"),
  weight_kg: intField("Вес", 30, 250).refine((v) => v !== "", "Укажите вес"),
  chest: intField("Грудь", 40, 200),
  waist: intField("Талия", 40, 200),
  hips: intField("Бёдра", 40, 200),
  shoulders: intField("Ширина плеч", 28, 60),
  sleeve_length: intField("Длина рукава", 30, 100),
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
  "buyer.usual_size": "usual_size",
  "buyer.description": "description",
};

const toInt = (v: string) => (v.trim() === "" ? null : Number(v));
const orNull = (v: string) => (v.trim() === "" ? null : v.trim());

export function AnalysisForm() {
  const router = useRouter();
  const { data: config = DEFAULT_CONFIG } = useQuery({ queryKey: ["config"], queryFn: api.config });
  const screens = useUploads("product_screen", config.max_screens, config.max_upload_mb);
  const productRequired = config.required_fields.includes("screens_or_size_text");
  const [screensError, setScreensError] = useState<string>();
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
      if (saved) reset({ ...EMPTY, ...(JSON.parse(saved) as Partial<FormValues>) });
    } catch {
      /* storage unavailable */
    }
  }, [reset]);

  const fitPreference = watch("fit_preference");

  useEffect(() => {
    if (screens.items.length) setScreensError(undefined);
  }, [screens.items.length]);

  const onSubmit = async (values: FormValues) => {
    setFormError(undefined);
    setScreensError(undefined);

    if (screens.busy) {
      setFormError("Дождитесь окончания загрузки файлов");
      return;
    }
    // The item must be identified: a link is enough, screens are optional extras.
    if (productRequired && !values.source_url.trim() && !screens.ids.length) {
      setError("source_url", { message: "Вставьте ссылку на товар или добавьте скрин" });
      setFocus("source_url");
      return;
    }
    if (config.required_fields.includes("measurements") && !values.chest && !values.waist && !values.hips && !values.shoulders && !values.sleeve_length) {
      setError("chest", { message: "Укажите хотя бы один обхват" });
      setFocus("chest");
      return;
    }

    const body: AnalysisCreate = {
      product: {
        source_url: orNull(values.source_url),
        screen_ids: screens.ids,
        size_text: null,
        characteristics: {},
        details: null,
      },
      buyer: {
        height_cm: Number(values.height_cm),
        weight_kg: Number(values.weight_kg),
        chest: toInt(values.chest),
        waist: toInt(values.waist),
        hips: toInt(values.hips),
        shoulders: toInt(values.shoulders),
        sleeve_length: toInt(values.sleeve_length),
        usual_size: orNull(values.usual_size),
        fit_preference: (values.fit_preference || null) as FitPreference | null,
        description: orNull(values.description),
        photo_ids: [],
        consent: false,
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
          if (field === "screens") setScreensError(msg);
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
                {...register("source_url")}
              />
              <FieldError message={err("source_url")} />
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
              <legend className="mb-2 block text-[13px] font-semibold">Мерки, см</legend>
              <div className="grid grid-cols-2 gap-2 md:grid-cols-5 md:gap-3">
                {(
                  [
                    ["chest", "Грудь"],
                    ["waist", "Талия"],
                    ["hips", "Бёдра"],
                    ["shoulders", "Ширина плеч"],
                    ["sleeve_length", "Длина рукава"],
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
              <FieldError
                message={
                  err("chest") ?? err("waist") ?? err("hips") ?? err("shoulders") ?? err("sleeve_length")
                }
              />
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
