"use client";

import { Check, X } from "lucide-react";
import { forwardRef } from "react";

import { BODY_TYPES } from "@/lib/labels";
import type { BodyType } from "@/lib/types";
import { cn } from "@/lib/utils";

import { BodyFigure } from "./body-figure";

type Props = {
  value: BodyType | "";
  onChange: (value: BodyType | "") => void;
};

export const BodyTypePicker = forwardRef<HTMLDialogElement, Props>(function BodyTypePicker(
  { value, onChange },
  ref,
) {
  const close = () => {
    if (ref && typeof ref !== "function") ref.current?.close();
  };
  const pick = (v: BodyType | "") => {
    onChange(v);
    close();
  };
  return (
    <dialog
      ref={ref}
      aria-labelledby="body-type-title"
      className="m-auto w-[min(94vw,960px)] rounded-lg p-0 text-foreground backdrop:bg-black/40"
      onClick={(e) => {
        if (e.target === e.currentTarget) close();
      }}
    >
      <div className="flex flex-col gap-5 p-5 md:gap-7 md:p-8">
        <div className="flex items-start justify-between gap-4">
          <div className="flex flex-col gap-1.5">
            <h2 id="body-type-title" className="text-xl font-extrabold uppercase md:text-[28px]">
              Выберите тип фигуры
            </h2>
            <p className="text-sm text-body-2 md:text-base">
              Выберите силуэт, который больше всего похож на ваш
            </p>
          </div>
          <button
            type="button"
            onClick={close}
            aria-label="Закрыть"
            className="-m-2 flex size-11 shrink-0 cursor-pointer items-center justify-center rounded-md hover:bg-surface"
          >
            <X className="size-5" aria-hidden="true" />
          </button>
        </div>

        <div role="radiogroup" aria-labelledby="body-type-title" className="grid grid-cols-2 gap-2.5 md:grid-cols-5 md:gap-3">
          {BODY_TYPES.map((t) => {
            const on = value === t.value;
            return (
              <button
                key={t.value}
                type="button"
                role="radio"
                aria-checked={on}
                onClick={() => pick(t.value)}
                className={cn(
                  "flex cursor-pointer flex-col items-center gap-3 rounded-lg border bg-white px-2 pb-3.5 pt-4 transition-colors",
                  on ? "border-2 border-secondary" : "border-border hover:border-foreground",
                )}
              >
                <BodyFigure type={t.value} active={on} className="h-44 w-auto md:h-56" />
                <span className="flex items-center gap-2 text-left text-[13px] font-semibold leading-tight md:text-sm">
                  <span
                    className={cn(
                      "flex size-5 shrink-0 items-center justify-center rounded-full border-[1.5px]",
                      on ? "border-primary bg-primary text-white" : "border-input",
                    )}
                    aria-hidden="true"
                  >
                    {on && <Check className="size-3" strokeWidth={3} />}
                  </span>
                  {t.label}
                </span>
              </button>
            );
          })}
        </div>

        <button
          type="button"
          onClick={() => pick("")}
          className="mx-auto cursor-pointer text-sm text-primary underline underline-offset-2 hover:text-primary-hover"
        >
          Не уверен(а)
        </button>
      </div>
    </dialog>
  );
});
