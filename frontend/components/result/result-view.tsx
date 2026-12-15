"use client";

import { useMutation } from "@tanstack/react-query";
import { ThumbsDown, ThumbsUp } from "lucide-react";
import Link from "next/link";
import { useState } from "react";
import ReactMarkdown from "react-markdown";

import { GhostWord } from "@/components/site/site-chrome";
import { Button } from "@/components/ui/button";
import { api } from "@/lib/api";
import {
  bodyTypeLabel,
  CONFIDENCE_LABEL,
  FIT_PREFERENCE_LABEL,
  GARMENT_TYPE_LABEL,
  GENDER_LABEL,
  VERDICT_LABEL,
  ZONE_MARKER,
  ZONE_ORDER,
  ZONE_STATUS_CLASS,
  ZONE_STATUS_LABEL,
} from "@/lib/labels";
import type { AnalysisPublic, ZoneFit } from "@/lib/types";
import { cn } from "@/lib/utils";

import { TryOnSection } from "./try-on";
import { productLine } from "./waiting-view";

const cm = (v: number) => String(v).replace(".", ",");

function sortZones(zones: ZoneFit[]): ZoneFit[] {
  return [...zones].sort((a, b) => ZONE_ORDER.indexOf(a.zone) - ZONE_ORDER.indexOf(b.zone));
}

function ZoneChip({ status }: { status: ZoneFit["status"] }) {
  return (
    <span className={cn("whitespace-nowrap rounded-full px-2.5 py-1 text-xs font-bold", ZONE_STATUS_CLASS[status])}>
      {ZONE_STATUS_LABEL[status]}
    </span>
  );
}

function ZoneScale({ status }: { status: ZoneFit["status"] }) {
  const pos = ZONE_MARKER[status];
  return (
    <div aria-hidden="true" className="relative grid h-2 grid-cols-3 gap-[3px]">
      <span className="rounded-l bg-[#F3D3C4]" />
      <span className="bg-[#CFE3D3]" />
      <span className="rounded-r bg-[#CFDDF0]" />
      {pos !== null && (
        <span
          className="absolute -top-[5px] size-[18px] -translate-x-1/2 rounded-full border-[3px] border-white bg-secondary"
          style={{ left: `${pos}%` }}
        />
      )}
    </div>
  );
}

function Feedback({ analysis }: { analysis: AnalysisPublic }) {
  const [value, setValue] = useState(analysis.feedback);
  const mutation = useMutation({
    mutationFn: (v: "up" | "down") => api.feedback(analysis.id, v),
    onMutate: (v) => setValue(v),
    onError: () => setValue(analysis.feedback),
  });
  const btn = (on: boolean) =>
    cn(
      "flex size-11 cursor-pointer items-center justify-center rounded-lg border transition-colors md:size-[52px]",
      on
        ? "border-primary-on-dark bg-primary-on-dark text-foreground"
        : "border-[#6A6B63] bg-transparent text-[#F4F4F1] hover:border-[#F4F4F1]",
    );
  return (
    <div className="flex flex-wrap items-center justify-between gap-4 rounded-[14px] bg-band px-5 py-5 text-[#F4F4F1] md:px-8 md:py-7">
      <div className="flex flex-col gap-1">
        <span className="text-base font-semibold md:text-xl">
          {value ? "Спасибо за отзыв!" : "Рекомендация помогла?"}
        </span>
        <span className="hidden text-sm text-band-text md:inline">
          Ваша оценка помогает нам подбирать точнее.
        </span>
      </div>
      <div className="flex gap-2.5">
        <button
          type="button"
          aria-label="Полезно"
          aria-pressed={value === "up"}
          className={btn(value === "up")}
          onClick={() => mutation.mutate("up")}
        >
          <ThumbsUp className="size-5" strokeWidth={1.8} aria-hidden="true" />
        </button>
        <button
          type="button"
          aria-label="Не помогло"
          aria-pressed={value === "down"}
          className={btn(value === "down")}
          onClick={() => mutation.mutate("down")}
        >
          <ThumbsDown className="size-5" strokeWidth={1.8} aria-hidden="true" />
        </button>
      </div>
    </div>
  );
}

export function ResultView({ analysis, onShare }: { analysis: AnalysisPublic; onShare: () => void }) {
  const r = analysis.result!;
  const size = r.recommended_size?.trim();
  const insufficient = r.verdict === "insufficient_data" || !size;
  const b = analysis.buyer;
  const chips = [
    analysis.product.garment_type ? GARMENT_TYPE_LABEL[analysis.product.garment_type] : null,
    `${b.height_cm} см · ${b.weight_kg} кг`,
    b.chest || b.waist || b.hips ? `${b.chest ?? "—"} / ${b.waist ?? "—"} / ${b.hips ?? "—"}` : null,
    b.shoulders ? `Ширина плеч ${b.shoulders}` : null,
    b.sleeve_length ? `Рукав ${b.sleeve_length}` : null,
    b.inseam ? `По шву ${b.inseam}` : null,
    b.thigh ? `Бедро ${b.thigh}` : null,
    b.neck ? `Шея ${b.neck}` : null,
    b.foot_length || b.foot_width
      ? `Стопа ${b.foot_length ? cm(b.foot_length) : "—"}${b.foot_width ? ` × ${cm(b.foot_width)}` : ""}`
      : null,
    [
      b.gender && GENDER_LABEL[b.gender],
      b.body_type && `фигура: ${bodyTypeLabel(b.body_type, b.gender).toLowerCase()}`,
    ]
      .filter(Boolean)
      .join(" · ") || null,
    [b.usual_size && `Обычно ${b.usual_size}`, b.fit_preference && FIT_PREFERENCE_LABEL[b.fit_preference]]
      .filter(Boolean)
      .join(" · ") || null,
  ].filter(Boolean) as string[];
  const zones = sortZones(r.fit_by_zone);
  // "56/5XL (RUS)" → "56/5XL" large + "(RUS)" small, so long sizes don't break the card.
  const sizeMatch = size?.match(/^(.*?)\s*(\([^()]*\))?$/);
  const sizeMain = sizeMatch?.[1] || size;
  const sizeNote = sizeMatch?.[1] ? sizeMatch[2] : undefined;
  const bigSize = sizeMain && sizeMain.length <= 4;
  const sizeClass = bigSize
    ? "text-[88px] md:text-[160px]"
    : sizeMain && sizeMain.length <= 7
      ? "text-6xl md:text-7xl"
      : "text-4xl md:text-5xl";

  return (
    <div className="mx-auto flex max-w-[1280px] flex-col gap-8 px-5 pb-12 pt-6 md:gap-14 md:px-8 md:pb-24 md:pt-12">
      {/* product line */}
      <div className="flex flex-wrap items-center gap-3 md:gap-4">
        <div className="h-[58px] w-11 shrink-0 rounded-md bg-[#E3E3DE] md:h-[72px] md:w-14" aria-hidden="true" />
        <div className="flex min-w-0 flex-col gap-0.5 md:gap-1">
          <span className="text-[11px] font-semibold uppercase tracking-wider text-muted-foreground md:text-xs">
            {analysis.product.marketplace ?? "Товар"}
          </span>
          <span className="text-sm font-semibold md:text-lg">{productLine(analysis.product)}</span>
        </div>
        <div className="hidden flex-1 md:block" />
        <div className="flex flex-wrap gap-2">
          {chips.map((c) => (
            <span key={c} className="rounded-md bg-ghost px-3 py-2 text-xs md:text-[13px]">
              {c}
            </span>
          ))}
        </div>
      </div>

      <div className="flex flex-col gap-8 md:flex-row md:flex-wrap md:items-stretch">
        {/* size card */}
        <div className="flex min-w-0 flex-col gap-4 md:flex-[1_1_380px]">
          <div className="relative flex flex-1 flex-col gap-5 overflow-hidden rounded-xl bg-secondary p-[22px] text-white md:gap-6 md:rounded-[14px] md:p-9">
            {bigSize && (
              <div
                aria-hidden="true"
                className="pointer-events-none absolute -bottom-10 -right-3.5 text-[200px] font-extrabold leading-none text-[#262624] md:-bottom-20 md:-right-7 md:text-[380px]"
              >
                {sizeMain}
              </div>
            )}
            <span className="relative text-xs font-semibold uppercase tracking-widest text-[#BDBDB6] md:text-[13px]">
              {insufficient ? "Размер не определён" : "Рекомендуем размер"}
            </span>
            {size ? (
              <span className="relative flex flex-col gap-2">
                <span
                  className={cn(
                    "font-extrabold leading-[0.9] [overflow-wrap:anywhere]",
                    sizeClass,
                  )}
                >
                  {sizeMain}
                </span>
                {sizeNote && (
                  <span className="text-lg font-semibold text-[#BDBDB6] md:text-2xl">{sizeNote}</span>
                )}
              </span>
            ) : (
              <span className="relative text-lg leading-snug md:text-xl">
                Добавьте данные из списка ниже — и мы подберём точнее.
              </span>
            )}
            <div className="relative flex flex-wrap gap-2">
              <span className="rounded-full bg-primary-on-dark px-3 py-2 text-xs font-bold text-foreground md:text-[13px]">
                {VERDICT_LABEL[r.verdict]}
              </span>
              <span className="rounded-full border border-band-line px-3 py-2 text-xs font-semibold md:text-[13px]">
                Уверенность: {CONFIDENCE_LABEL[r.confidence]}
              </span>
            </div>
          </div>
          {r.alternative_size && (
            <div className="flex flex-wrap items-start gap-3.5 rounded-[10px] border border-border p-4 md:rounded-xl md:p-5">
              <span className="flex min-w-10 max-w-full items-center justify-center rounded-md border-[1.5px] border-foreground px-2 py-2 text-lg font-extrabold [overflow-wrap:anywhere] md:min-w-12 md:text-[22px]">
                {r.alternative_size}
              </span>
              <div className="flex min-w-[min(100%,14rem)] flex-1 flex-col gap-1">
                <span className="text-xs font-semibold uppercase tracking-wider text-muted-foreground">
                  Альтернатива
                </span>
                {r.alternative_reason && (
                  <span className="text-sm leading-normal md:text-[15px]">{r.alternative_reason}</span>
                )}
              </div>
            </div>
          )}
        </div>

        {/* zones */}
        {zones.length > 0 && (
          <section aria-labelledby="zones-title" className="flex min-w-0 flex-col gap-4 md:flex-[999_1_560px] md:gap-5">
            <div className="flex flex-wrap items-baseline justify-between gap-4">
              <h2 id="zones-title" className="text-xl font-extrabold uppercase tracking-tight md:text-[28px]">
                Посадка по зонам
              </h2>
              <div aria-hidden="true" className="hidden gap-4 text-xs text-muted-foreground md:flex">
                <span>← тесно</span>
                <span>в самый раз</span>
                <span>свободно →</span>
              </div>
            </div>
            <ul className="flex flex-col md:grid md:grid-cols-2 md:gap-3">
              {zones.map((z) => (
                <li
                  key={z.zone}
                  className="flex flex-col gap-1.5 border-b border-border py-3.5 md:gap-3 md:rounded-xl md:border md:p-[18px]"
                >
                  <div className="flex items-center justify-between gap-3">
                    <span className="text-[15px] font-semibold capitalize md:text-base md:font-bold">{z.zone}</span>
                    <ZoneChip status={z.status} />
                  </div>
                  <div className="hidden md:block">
                    <ZoneScale status={z.status} />
                  </div>
                  {z.note && <span className="text-[13px] leading-normal text-body-2 md:text-sm">{z.note}</span>}
                </li>
              ))}
            </ul>
          </section>
        )}
      </div>

      {/* explanation + tips */}
      <div className="flex flex-col gap-8 md:flex-row md:flex-wrap">
        <section className="relative -mx-5 flex min-w-0 flex-col gap-3.5 overflow-hidden bg-surface px-5 py-7 md:mx-0 md:flex-[999_1_560px] md:gap-4 md:rounded-[14px] md:p-10">
          <GhostWord className="-right-2.5 -top-2.5 hidden text-[140px] text-muted md:block">Почему</GhostWord>
          <h2 className="relative text-xl font-extrabold uppercase tracking-tight md:text-[28px]">
            {size && !insufficient ? `Почему ${size}` : "Что мы увидели"}
          </h2>
          <div className="relative flex max-w-[680px] flex-col gap-3.5 text-[15px] leading-relaxed md:text-[17px] [&_strong]:font-semibold [&_ul]:list-disc [&_ul]:pl-5">
            <ReactMarkdown skipHtml>{r.explanation}</ReactMarkdown>
          </div>
        </section>
        <div className="flex min-w-0 flex-col gap-6 md:flex-[1_1_360px]">
          {r.style_tips.length > 0 && (
            <section className="flex flex-col gap-3.5 md:gap-4">
              <h2 className="text-xl font-extrabold uppercase">Советы по стилю</h2>
              <ol className="flex flex-col gap-3 md:gap-3.5">
                {r.style_tips.map((tip, i) => (
                  <li
                    key={tip}
                    className="flex gap-3.5 border-border pb-3 text-sm leading-normal md:border-b md:text-[15px] md:last:border-b-0"
                  >
                    <span className="font-bold text-primary">{String(i + 1).padStart(2, "0")}</span>
                    <span>{tip}</span>
                  </li>
                ))}
              </ol>
            </section>
          )}
          {r.missing_data.length > 0 && (
            <section className="flex flex-col gap-2.5 rounded-[10px] border border-dashed border-[#BDBDB6] p-[18px] md:rounded-xl md:p-5">
              <h2 className="text-sm font-bold md:text-[15px]">Чего не хватило для точности</h2>
              <ul className="list-disc pl-[18px] text-sm leading-relaxed text-body-2">
                {r.missing_data.map((m) => (
                  <li key={m}>{m}</li>
                ))}
              </ul>
              {insufficient && (
                <Button asChild variant="outline" className="mt-2 self-start">
                  <Link href="/#product" className="no-underline">
                    Дополнить данные
                  </Link>
                </Button>
              )}
            </section>
          )}
        </div>
      </div>

      <TryOnSection analysis={analysis} />

      <Feedback analysis={analysis} />

      <div className="flex flex-col gap-3 md:hidden">
        <Button asChild size="lg">
          <Link href="/" className="no-underline">
            Проверить другую вещь
          </Link>
        </Button>
        <Button size="lg" variant="outline" onClick={onShare}>
          Поделиться
        </Button>
      </div>
    </div>
  );
}
