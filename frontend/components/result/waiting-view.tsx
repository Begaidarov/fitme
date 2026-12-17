"use client";

import { Check } from "lucide-react";
import { useEffect, useState } from "react";

import { Plane } from "@/components/ui/editorial";
import { FIT_PREFERENCE_LABEL } from "@/lib/labels";
import type { AnalysisPublic } from "@/lib/types";
import { cn } from "@/lib/utils";

const STEPS = [
  "Загружаем скрины и фото",
  "Читаем размерную сетку",
  "Сравниваем с вашими замерами",
  "Готовим советы по стилю",
];

export function buyerLine(b: AnalysisPublic["buyer"]): string {
  const parts = [`${b.height_cm} см`, `${b.weight_kg} кг`];
  if (b.fit_preference) parts.push(FIT_PREFERENCE_LABEL[b.fit_preference]);
  return parts.join(" · ");
}

export function productLine(p: AnalysisPublic["product"]): string {
  return p.title || p.characteristics || (p.screens_count ? "Товар со скрина" : "Товар");
}

export function WaitingView({ analysis }: { analysis?: AnalysisPublic }) {
  const [step, setStep] = useState(0);
  const status = analysis?.status;

  useEffect(() => {
    if (status === "processing") setStep((s) => Math.max(s, 1));
  }, [status]);

  useEffect(() => {
    // Client-side progress; the last step waits for the real answer.
    const t = setInterval(() => setStep((s) => Math.min(s + 1, STEPS.length - 1)), 4000);
    return () => clearInterval(t);
  }, []);

  const pct = Math.round(((step + 0.5) / STEPS.length) * 100);

  return (
    <div className="container-fit pt-2 md:pt-6">
      <Plane className="mx-auto flex max-w-[760px] flex-col gap-8 px-5 py-8 md:px-16 md:py-14">
        {analysis && (
          <div className="flex items-center gap-4 border-b border-border pb-6">
            <div className="h-[68px] w-[52px] shrink-0 bg-muted" aria-hidden="true" />
            <div className="flex min-w-0 flex-col gap-1">
              <span className="mono-label">{analysis.product.marketplace ?? "Товар"}</span>
              <span className="truncate text-base font-medium">{productLine(analysis.product)}</span>
              <span className="text-[13px] text-muted-foreground">{buyerLine(analysis.buyer)}</span>
            </div>
          </div>
        )}

        <div className="flex flex-col gap-3">
          <h1 className="text-[36px] font-medium uppercase leading-[0.95] tracking-[-0.045em] md:text-[56px]">
            Подбираем размер
          </h1>
          <p className="text-base leading-[1.5] text-body-2">
            Обычно это занимает 10–30 секунд. Страницу можно не закрывать.
          </p>
        </div>

        <div
          role="progressbar"
          aria-label="Прогресс анализа"
          aria-valuemin={0}
          aria-valuemax={100}
          aria-valuenow={pct}
          className="h-0.5 bg-input"
        >
          <div className="h-full bg-foreground transition-[width] duration-700" style={{ width: `${pct}%` }} />
        </div>

        <ol aria-live="polite" className="flex flex-col">
          {STEPS.map((label, i) => {
            const done = i < step;
            const active = i === step;
            return (
              <li key={label} className="flex items-center gap-5 border-b border-border py-4 last:border-b-0">
                <span className="w-6 shrink-0 font-mono text-[13px] font-medium text-accent-text">
                  {String(i + 1).padStart(2, "0")}
                </span>
                <span
                  className={cn(
                    "flex-1 text-base",
                    active ? "font-medium" : done ? "text-body-2" : "text-muted-foreground",
                  )}
                >
                  {label}
                  {done && <span className="sr-only"> — готово</span>}
                </span>
                {done ? (
                  <Check className="size-4 shrink-0" strokeWidth={1.6} aria-hidden="true" />
                ) : active ? (
                  <span className="size-4 shrink-0 animate-spin rounded-full border border-input border-t-foreground" />
                ) : null}
              </li>
            );
          })}
        </ol>

        <p className="text-[13px] leading-normal text-muted-foreground">
          Ваши фото используются только для этого подбора и удаляются автоматически.
        </p>
      </Plane>
    </div>
  );
}