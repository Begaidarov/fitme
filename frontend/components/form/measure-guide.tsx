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
      className="m-auto w-[min(92vw,480px)] rounded-lg p-0 text-foreground backdrop:bg-black/40"
      onClick={(e) => {
        if (e.target === e.currentTarget) close();
      }}
    >
      <div className="flex flex-col gap-5 p-6">
        <div className="flex items-start justify-between gap-4">
          <h2 id="measure-title" className="text-xl font-extrabold uppercase">
            Как снять мерки
          </h2>
          <button
            type="button"
            onClick={close}
            aria-label="Закрыть"
            className="-m-2 flex size-11 cursor-pointer items-center justify-center rounded-md hover:bg-surface"
          >
            <X className="size-5" aria-hidden="true" />
          </button>
        </div>
        <p className="text-sm text-body-2">
          Мягкий сантиметр, тонкое бельё, сантиметр прилегает плотно, но не врезается.
        </p>
        <ol className="flex flex-col gap-4">
          {STEPS.map(([title, text], i) => (
            <li key={title} className="flex gap-3.5 text-sm leading-normal">
              <span className="font-bold text-primary">0{i + 1}</span>
              <span>
                <b className="font-semibold">{title}.</b> {text}
              </span>
            </li>
          ))}
        </ol>
      </div>
    </dialog>
  );
});
