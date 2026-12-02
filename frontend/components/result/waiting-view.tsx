"use client";

import { Check } from "lucide-react";
import { useEffect, useState } from "react";

import { GhostWord } from "@/components/site/site-chrome";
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
    <div className="relative mx-auto flex max-w-[560px] flex-col gap-7 overflow-hidden px-5 pb-16 pt-9">
      <GhostWord className="-left-2 bottom-4 text-[110px]">Подбор</GhostWord>

      {analysis && (
        <div className="relative flex items-center gap-3.5 rounded-[10px] bg-surface p-3">
          <div className="h-[68px] w-[52px] shrink-0 rounded-md bg-[#E3E3DE]" aria-hidden="true" />
          <div className="flex min-w-0 flex-col gap-1">
            <span className="text-[11px] font-semibold uppercase tracking-wider text-muted-foreground">
              {analysis.product.marketplace ?? "Товар"}
            </span>
            <span className="truncate text-sm font-semibold">{productLine(analysis.product)}</span>
            <span className="text-xs text-muted-foreground">{buyerLine(analysis.buyer)}</span>
          </div>
        </div>
      )}

      <div className="relative flex flex-col gap-2.5">
        <h1 className="text-[28px] font-extrabold uppercase leading-[1.1] tracking-[-0.02em] md:text-4xl">
          Подбираем размер
        </h1>
        <p className="text-sm leading-normal text-body-2">
          Обычно это занимает 10–30 секунд. Страницу можно не закрывать.
        </p>
      </div>

      <div
        role="progressbar"
        aria-label="Прогресс анализа"
        aria-valuemin={0}
        aria-valuemax={100}
        aria-valuenow={pct}
        className="relative h-1.5 overflow-hidden rounded-full bg-border"
      >
        <div className="h-full rounded-full bg-primary transition-[width] duration-700" style={{ width: `${pct}%` }} />
      </div>

      <ol aria-live="polite" className="relative flex flex-col gap-[18px]">
        {STEPS.map((label, i) => {
          const done = i < step;
          const active = i === step;
          return (
            <li key={label} className="flex items-center gap-3.5">
              {done ? (
                <span className="flex size-7 shrink-0 items-center justify-center rounded-full bg-secondary text-white">
                  <Check className="size-3.5" strokeWidth={3} aria-hidden="true" />
                </span>
              ) : active ? (
                <span className="size-7 shrink-0 animate-spin rounded-full border-[3px] border-[#F3D3C4] border-t-primary" />
              ) : (
                <span className="size-7 shrink-0 rounded-full border-[1.5px] border-input" />
              )}
              <span
                className={cn(
                  "text-[15px]",
                  active ? "font-bold" : "font-medium",
                  !done && !active && "text-muted-foreground",
                )}
              >
                {label}
                {done && <span className="sr-only"> — готово</span>}
              </span>
            </li>
          );
        })}
      </ol>

      <p className="relative mt-6 text-center text-xs leading-normal text-muted-foreground">
        Ваши фото используются только для этого подбора и удаляются автоматически.
      </p>
    </div>
  );
}
