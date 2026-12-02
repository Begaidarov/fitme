"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Info, Loader2 } from "lucide-react";
import { useEffect, useState, type ChangeEvent, type ReactNode } from "react";

import { Button } from "@/components/ui/button";
import { FieldError, Input, Select } from "@/components/ui/field";
import { api, ApiError } from "@/lib/api";
import type { CheckSettings } from "@/lib/types";
import { formatDateTime } from "@/lib/utils";

type Form = Omit<CheckSettings, "updated_by" | "updated_at">;

const MODELS = ["claude-sonnet-5-5", "claude-opus-5-5", "claude-haiku-5-5"];

const REQUIRED = [
  ["height", "Рост"],
  ["weight", "Вес"],
  ["screens_or_size_text", "Скрин или текст размеров"],
  ["measurements", "Хотя бы один обхват"],
] as const;

function Row({
  label,
  hint,
  htmlFor,
  children,
}: {
  label: string;
  hint?: string;
  htmlFor?: string;
  children: ReactNode;
}) {
  return (
    <div className="flex flex-wrap items-center gap-x-8 gap-y-3 border-b border-border py-5 last:border-b-0">
      <div className="min-w-0 flex-[1_1_260px]">
        {htmlFor ? (
          <label htmlFor={htmlFor} className="mb-1 block text-sm font-semibold">
            {label}
          </label>
        ) : (
          <span className="mb-1 block text-sm font-semibold">{label}</span>
        )}
        {hint && <span className="block text-[13px] leading-snug text-muted-foreground">{hint}</span>}
      </div>
      <div className="min-w-0 flex-[0_1_320px]">{children}</div>
    </div>
  );
}

const pick = (s: CheckSettings): Form => ({
  model: s.model,
  temperature: s.temperature,
  max_tokens: s.max_tokens,
  required_fields: s.required_fields,
  max_photos: s.max_photos,
  max_screens: s.max_screens,
  rate_limit_per_hour: s.rate_limit_per_hour,
  photo_retention_days: s.photo_retention_days,
  cache_ttl_seconds: s.cache_ttl_seconds,
});

export default function SettingsPage() {
  const qc = useQueryClient();
  const query = useQuery({ queryKey: ["admin", "settings"], queryFn: api.admin.settings });
  const [form, setForm] = useState<Form | null>(null);
  const [error, setError] = useState<string>();
  const [saved, setSaved] = useState(false);

  useEffect(() => {
    if (query.data && !form) setForm(pick(query.data));
  }, [query.data, form]);

  const save = useMutation({
    mutationFn: (f: Form) => api.admin.saveSettings(f),
    onSuccess: (data) => {
      qc.setQueryData(["admin", "settings"], data);
      setForm(pick(data));
      setError(undefined);
      setSaved(true);
      setTimeout(() => setSaved(false), 2500);
    },
    onError: (e) => setError(e instanceof ApiError ? e.message : "Не удалось сохранить"),
  });

  if (!form || !query.data) {
    return <Loader2 className="mx-auto mt-20 size-6 animate-spin text-muted-foreground" aria-label="Загрузка" />;
  }

  const dirty = JSON.stringify(form) !== JSON.stringify(pick(query.data));
  const set = <K extends keyof Form>(k: K, v: Form[K]) => setForm({ ...form, [k]: v });
  const num = (k: keyof Form) => ({
    value: String(form[k]),
    inputMode: "numeric" as const,
    className: "h-11 text-sm",
    onChange: (e: ChangeEvent<HTMLInputElement>) =>
      set(k, (e.target.value === "" ? 0 : Number(e.target.value.replace(/\D/g, ""))) as never),
  });
  const toggleRequired = (key: string) =>
    set(
      "required_fields",
      form.required_fields.includes(key)
        ? form.required_fields.filter((f) => f !== key)
        : [...form.required_fields, key],
    );

  return (
    <div className="flex flex-col gap-6">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div className="flex flex-col gap-1.5">
          <span className="text-[13px] text-muted-foreground">Изменения применяются к новым анализам</span>
          <h1 className="text-[32px] font-extrabold uppercase tracking-tight">Параметры проверки</h1>
        </div>
        <div className="flex flex-wrap items-center gap-2.5">
          {dirty && <span className="text-[13px] font-semibold text-fit-tight-fg">Есть несохранённые изменения</span>}
          {saved && <span role="status" className="text-[13px] font-semibold text-fit-perfect-fg">Сохранено</span>}
          <Button variant="ghost" disabled={!dirty} onClick={() => setForm(pick(query.data))}>
            Сбросить
          </Button>
          <Button disabled={!dirty || save.isPending} onClick={() => save.mutate(form)}>
            {save.isPending && <Loader2 className="size-4 animate-spin" aria-hidden="true" />}
            Сохранить
          </Button>
        </div>
      </div>
      <FieldError message={error} />

      <div className="flex flex-col gap-6 xl:flex-row xl:items-start">
        <section className="min-w-0 flex-1 rounded-xl border border-border bg-white px-7 pb-3 pt-2">
          <h2 className="mb-1 mt-5 text-sm font-bold uppercase tracking-wide text-muted-foreground">Модель</h2>
          <Row label="Модель Claude" hint="Используется для распознавания и анализа" htmlFor="s-model">
            <Select id="s-model" value={form.model} onChange={(e) => set("model", e.target.value)}>
              {[...new Set([form.model, ...MODELS])].map((m) => (
                <option key={m}>{m}</option>
              ))}
            </Select>
          </Row>
          <Row label="Temperature" hint="Ниже — стабильнее ответы" htmlFor="s-temp">
            <div className="flex items-center gap-3">
              <input
                id="s-temp"
                type="range"
                min={0}
                max={1}
                step={0.1}
                value={form.temperature}
                onChange={(e) => set("temperature", Number(e.target.value))}
                className="h-11 flex-1 accent-primary"
              />
              <span className="w-8 text-right font-mono text-sm">{form.temperature.toFixed(1)}</span>
            </div>
          </Row>
          <Row label="max_tokens" hint="Лимит длины ответа" htmlFor="s-max">
            <Input id="s-max" {...num("max_tokens")} />
          </Row>

          <h2 className="mb-1 mt-7 text-sm font-bold uppercase tracking-wide text-muted-foreground">Форма</h2>
          <Row label="Обязательные поля" hint="Без них анализ не запустится">
            <div className="flex flex-col gap-2.5">
              {REQUIRED.map(([key, label]) => (
                <label key={key} className="flex min-h-7 items-center gap-2.5 text-sm">
                  <input
                    type="checkbox"
                    className="size-[18px] accent-primary"
                    checked={form.required_fields.includes(key)}
                    onChange={() => toggleRequired(key)}
                  />
                  {label}
                </label>
              ))}
            </div>
          </Row>
          <Row label="Максимум скринов товара" htmlFor="s-screens">
            <Input id="s-screens" {...num("max_screens")} />
          </Row>
          <Row label="Максимум фото покупателя" hint="0 — скрыть загрузку фото" htmlFor="s-photos">
            <Input id="s-photos" {...num("max_photos")} />
          </Row>
        </section>

        <section className="min-w-0 rounded-xl border border-border bg-white px-7 pb-3 pt-2 xl:w-[440px]">
          <h2 className="mb-1 mt-5 text-sm font-bold uppercase tracking-wide text-muted-foreground">Лимиты и хранение</h2>
          <Row label="Запросов в час с одного IP" htmlFor="s-rate">
            <Input id="s-rate" {...num("rate_limit_per_hour")} />
          </Row>
          <Row label="Срок хранения фото, дней" hint="Затем фото удаляются автоматически" htmlFor="s-ret">
            <Input id="s-ret" {...num("photo_retention_days")} />
          </Row>
          <Row label="TTL кеша, секунд" hint="Одинаковый запрос + версия промпта + модель" htmlFor="s-ttl">
            <Input id="s-ttl" {...num("cache_ttl_seconds")} />
          </Row>
          <div className="mb-4 mt-2 flex items-start gap-2.5 rounded-lg bg-surface p-3.5">
            <Info className="mt-0.5 size-[18px] shrink-0 text-[#55554F]" aria-hidden="true" />
            <span className="text-[13px] leading-normal text-body-2">
              Последнее изменение: {formatDateTime(query.data.updated_at)}
              {query.data.updated_by ? `, ${query.data.updated_by}` : ""}
            </span>
          </div>
        </section>
      </div>
    </div>
  );
}
