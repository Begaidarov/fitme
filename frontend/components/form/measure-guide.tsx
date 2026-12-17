"use client";

import { X } from "lucide-react";
import { forwardRef } from "react";

const STEPS = [
  ["Грудь", "Сантиметр горизонтально по самым выступающим точкам груди, под мышками."],
  ["Талия", "По самому узкому месту, обычно на 2–3 см выше пупка. Не втягивайте живот."],
  ["Бёдра", "По самым выступающим точкам ягодиц, ноги вместе."],
  [
    "Ширина плеч",
    "По спине, по прямой: от края одного плеча до края другого. Не обхват — обычно 36–46 см.",
  ],
  ["Длина рукава", "От края плеча до запястья, рука слегка согнута в локте."],
  [
    "Длина ног по шву",
    "Без обуви, по внутренней стороне ноги: от паха до пола. Для брюк и джинсов.",
  ],
  ["Обхват бедра", "Одной ноги, по самому широкому месту, сразу под ягодицей."],
  ["Обхват шеи", "У основания шеи, оставьте под сантиметром один палец. Для рубашек."],
  [
    "Длина стопы",
    "Вечером, стоя, в носке: поставьте ногу на лист бумаги пяткой к стене, отметьте самый длинный палец и измерьте от стены до отметки. Точность — до 0,5 см.",
  ],
  ["Ширина стопы", "На том же листе: расстояние между самыми широкими точками стопы у пальцев."],
] as const;

export const MeasureGuide = forwardRef<HTMLDialogElement>(function MeasureGuide(_, ref) {
  const close = () => {
    if (ref && typeof ref !== "function") ref.current?.close();
  };
  return (
    <dialog
      ref={ref}
      aria-labelledby="measure-title"
      className="m-auto max-h-[92vh] w-[min(94vw,960px)] bg-white p-0 text-foreground backdrop:bg-[#0b0b0f]/50"
      onClick={(e) => {
        if (e.target === e.currentTarget) close();
      }}
    >
      <div className="flex flex-col gap-6 p-5 md:gap-8 md:p-12">
        <div className="flex items-start justify-between gap-4 border-b border-border pb-5">
          <div className="flex flex-col gap-2">
            <h2
              id="measure-title"
              className="text-[26px] font-medium uppercase leading-[0.95] tracking-[-0.04em] md:text-[40px]"
            >
              Как снять мерки
            </h2>
            <p className="text-base text-body-2">
              Мягкий сантиметр, тонкое бельё, сантиметр прилегает плотно, но не врезается.
            </p>
          </div>
          <button
            type="button"
            onClick={close}
            aria-label="Закрыть"
            className="-m-2 flex size-11 shrink-0 cursor-pointer items-center justify-center transition-opacity duration-150 hover:opacity-60"
          >
            <X className="size-5" strokeWidth={1.4} aria-hidden="true" />
          </button>
        </div>
        <ol className="grid md:grid-cols-2 md:gap-x-12">
          {STEPS.map(([title, text], i) => (
            <li key={title} className="flex gap-5 border-b border-border py-4 text-[15px] leading-normal">
              <span className="w-6 shrink-0 pt-0.5 font-mono text-[13px] font-medium text-accent-text">
                {String(i + 1).padStart(2, "0")}
              </span>
              <span className="text-body-2">
                <b className="font-medium text-foreground">{title}.</b> {text}
              </span>
            </li>
          ))}
        </ol>
      </div>
    </dialog>
  );
});