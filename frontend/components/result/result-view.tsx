"use client";

import { useMutation } from "@tanstack/react-query";
import { ThumbsDown, ThumbsUp } from "lucide-react";
import Link from "next/link";
import { useState, type ReactNode } from "react";
import ReactMarkdown from "react-markdown";

import { ArrowUpRight, Button } from "@/components/ui/button";
import { Plane } from "@/components/ui/editorial";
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
    <span
      className={cn(
        "inline-flex h-8 items-center whitespace-nowrap rounded-full px-3.5 text-[13px]",
        ZONE_STATUS_CLASS[status],
      )}
    >
      {ZONE_STATUS_LABEL[status]}
    </span>
  );
}

function ZoneScale({ status }: { status: ZoneFit["status"] }) {
  const pos = ZONE_MARKER[status];
  return (
    <div aria-hidden="true" className="relative grid h-px grid-cols-3 gap-1">
      <span className="bg-input" />
      <span className="bg-foreground" />
      <span className="bg-input" />
      {pos !== null && (
        <span
          className="absolute -top-[3px] size-[7px] -translate-x-1/2 border border-foreground bg-white"
          style={{ left: `${pos}%` }}
        />
      )}
    </div>
  );
}

/** H2 inside a plane: uppercase, line under it. */
function PlaneTitle({ id, children, aside }: { id?: string; children: ReactNode; aside?: ReactNode }) {
  return (
    <div className="flex flex-wrap items-end justify-between gap-4 border-b border-border pb-4 md:pb-5">
      <h2 id={id} className="text-[26px] font-medium uppercase leading-[0.95] tracking-[-0.04em] md:text-[40px]">
        {children}
      </h2>
      {aside}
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
      "flex size-12 cursor-pointer items-center justify-center rounded-full border transition-colors duration-150",
      on ? "border-foreground bg-foreground text-white" : "border-foreground bg-white text-foreground hover:bg-ghost",
    );
  return (
    <Plane className="flex flex-wrap items-center justify-between gap-4 px-5 py-6 md:px-16 md:py-10">
      <div className="flex flex-col gap-1.5">
        <span className="text-[22px] font-medium tracking-[-0.03em] md:text-2xl">
          {value ? "Спасибо за отзыв!" : "Рекомендация помогла?"}
        </span>
        <span className="hidden text-base text-body-2 md:inline">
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
          <ThumbsUp className="size-5" strokeWidth={1.4} aria-hidden="true" />
        </button>
        <button
          type="button"
          aria-label="Не помогло"
          aria-pressed={value === "down"}
          className={btn(value === "down")}
          onClick={() => mutation.mutate("down")}
        >
          <ThumbsDown className="size-5" strokeWidth={1.4} aria-hidden="true" />
        </button>
      </div>
    </Plane>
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
    ? "text-[120px] md:text-[160px]"
    : sizeMain && sizeMain.length <= 7
      ? "text-6xl md:text-[88px]"
      : "text-4xl md:text-5xl";
  const sizeChips = [size && !insufficient ? size : null, r.alternative_size].filter(Boolean) as string[];

  return (
    <div className="container-fit flex flex-col gap-5 pt-2 md:gap-6 md:pt-6">
      {/* product line */}
      <Plane className="flex flex-col gap-4 px-5 py-5 md:flex-row md:items-center md:gap-8 md:px-16 md:py-7">
        <div className="flex min-w-0 items-center gap-4">
          <div className="h-14 w-11 shrink-0 bg-muted md:h-[72px] md:w-14" aria-hidden="true" />
          <div className="flex min-w-0 flex-col gap-1">
            <span className="mono-label">{analysis.product.marketplace ?? "Товар"}</span>
            <span className="text-base font-medium md:text-lg">{productLine(analysis.product)}</span>
          </div>
        </div>
        <div className="hidden flex-1 md:block" />
        <ul className="flex flex-wrap gap-2">
          {chips.map((c) => (
            <li key={c} className="inline-flex h-9 items-center rounded-full border border-input px-3.5 text-[13px] text-body-2">
              {c}
            </li>
          ))}
        </ul>
      </Plane>

      <div className="grid gap-5 md:gap-6 lg:grid-cols-[minmax(0,5fr)_minmax(0,7fr)]">
        {/* size card */}
        <Plane className="flex flex-col gap-6 px-5 py-7 md:px-12 md:py-12">
          <span className="mono-label">{insufficient ? "Размер не определён" : "Рекомендуем размер"}</span>
          {/* Side by side only next to a size letter: a sentence would squeeze the rows. */}
          <div className={cn("flex flex-col gap-6", size && "sm:flex-row sm:items-end sm:gap-8")}>
            {size ? (
              <span className="flex min-w-0 flex-col gap-1">
                <span
                  className={cn(
                    "font-medium leading-[0.85] tracking-[-0.06em] [overflow-wrap:anywhere]",
                    sizeClass,
                  )}
                >
                  {sizeMain}
                </span>
                {sizeNote && <span className="font-mono text-sm font-medium text-accent-text">{sizeNote}</span>}
              </span>
            ) : (
              <span className="text-lg leading-snug md:text-xl">
                Добавьте данные из списка ниже — и мы подберём точнее.
              </span>
            )}
            <dl className="flex min-w-0 flex-1 flex-col text-[15px]">
              <div className="border-t border-border py-3">
                <dt className="sr-only">Вердикт</dt>
                <dd className="font-medium">{VERDICT_LABEL[r.verdict]}</dd>
              </div>
              <div className="border-y border-border py-3">
                <dt className="sr-only">Уверенность</dt>
                <dd className="text-body-2">Уверенность: {CONFIDENCE_LABEL[r.confidence]}</dd>
              </div>
            </dl>
          </div>
          {sizeChips.length > 0 && (
            <div className="flex flex-wrap gap-2" aria-hidden="true">
              {sizeChips.map((s, i) => (
                <span
                  key={s}
                  className={cn(
                    "inline-flex h-10 min-w-12 items-center justify-center rounded-full border px-4 text-sm [overflow-wrap:anywhere]",
                    i === 0 && !insufficient
                      ? "border-foreground bg-foreground text-white"
                      : "border-border text-foreground",
                  )}
                >
                  {s}
                </span>
              ))}
            </div>
          )}
          {r.alternative_size && (
            <div className="flex flex-col gap-1.5 border-t border-border pt-5">
              <span className="mono-label">
                Альтернатива · <span className="text-foreground">{r.alternative_size}</span>
              </span>
              {r.alternative_reason && (
                <span className="text-[15px] leading-normal text-body-2">{r.alternative_reason}</span>
              )}
            </div>
          )}
        </Plane>

        {/* zones */}
        {zones.length > 0 && (
          <Plane as="section" aria-labelledby="zones-title" className="flex min-w-0 flex-col gap-2 px-5 py-7 md:px-12 md:py-12">
            <PlaneTitle
              id="zones-title"
              aside={
                <div aria-hidden="true" className="hidden gap-4 font-mono text-[11px] font-medium uppercase tracking-[0.03em] text-muted-foreground md:flex">
                  <span>← тесно</span>
                  <span>в самый раз</span>
                  <span>свободно →</span>
                </div>
              }
            >
              Посадка по зонам
            </PlaneTitle>
            <ul className="flex flex-col">
              {zones.map((z) => (
                <li key={z.zone} className="flex flex-col gap-2.5 border-b border-border py-4 last:border-b-0">
                  <div className="flex items-center justify-between gap-3">
                    <span className="text-base font-medium capitalize">{z.zone}</span>
                    <ZoneChip status={z.status} />
                  </div>
                  <div className="hidden md:block">
                    <ZoneScale status={z.status} />
                  </div>
                  {z.note && <span className="text-sm leading-normal text-body-2">{z.note}</span>}
                </li>
              ))}
            </ul>
          </Plane>
        )}
      </div>

      {/* explanation + tips */}
      <div className="grid gap-5 md:gap-6 lg:grid-cols-[minmax(0,7fr)_minmax(0,5fr)]">
        <Plane as="section" className="flex min-w-0 flex-col gap-5 px-5 py-7 md:px-12 md:py-12">
          <PlaneTitle>{size && !insufficient ? `Почему ${size}` : "Что мы увидели"}</PlaneTitle>
          <div className="flex max-w-[680px] flex-col gap-4 text-base leading-[1.5] text-body-2 md:text-[17px] [&_strong]:font-medium [&_strong]:text-foreground [&_ul]:list-disc [&_ul]:pl-5">
            <ReactMarkdown skipHtml>{r.explanation}</ReactMarkdown>
          </div>
        </Plane>
        <div className="flex min-w-0 flex-col gap-5 md:gap-6">
          {r.style_tips.length > 0 && (
            <Plane as="section" className="flex flex-col gap-2 px-5 py-7 md:px-12 md:py-12">
              <PlaneTitle>Советы по стилю</PlaneTitle>
              <ol className="flex flex-col">
                {r.style_tips.map((tip, i) => (
                  <li key={tip} className="flex gap-5 border-b border-border py-4 text-[15px] leading-normal last:border-b-0">
                    <span className="w-6 shrink-0 pt-0.5 font-mono text-[13px] font-medium text-accent-text">
                      {String(i + 1).padStart(2, "0")}
                    </span>
                    <span className="text-body-2">{tip}</span>
                  </li>
                ))}
              </ol>
            </Plane>
          )}
          {r.missing_data.length > 0 && (
            <section className="flex flex-col gap-3 border border-dashed border-foreground/40 bg-field px-5 py-6 md:px-8 md:py-8">
              <h2 className="mono-label text-foreground">Чего не хватило для точности</h2>
              <ul className="flex flex-col gap-1.5 text-[15px] leading-normal text-body-2">
                {r.missing_data.map((m) => (
                  <li key={m} className="flex gap-2.5">
                    <span aria-hidden="true" className="mt-2 size-1 shrink-0 bg-foreground" />
                    {m}
                  </li>
                ))}
              </ul>
              {insufficient && (
                <Button asChild variant="outline" className="mt-2 self-start">
                  <Link href="/size#product" className="no-underline">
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
          <Link href="/size" className="no-underline">
            Проверить другую вещь
            <ArrowUpRight />
          </Link>
        </Button>
        <Button size="lg" variant="outline" onClick={onShare}>
          Поделиться
        </Button>
      </div>
    </div>
  );
}
