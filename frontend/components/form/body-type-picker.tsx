"use client";

import { Check, X } from "lucide-react";
import Image from "next/image";
import { forwardRef, useEffect, useState } from "react";

import { BODY_TYPES, bodyTypeImage, GENDERS } from "@/lib/labels";
import type { BodyType, Gender } from "@/lib/types";
import { cn } from "@/lib/utils";

type Props = {
  gender: Gender | "";
  bodyType: BodyType | "";
  onChange: (value: { gender: Gender | ""; bodyType: BodyType | "" }) => void;
};

export const BodyTypePicker = forwardRef<HTMLDialogElement, Props>(function BodyTypePicker(
  { gender, bodyType, onChange },
  ref,
) {
  const [tab, setTab] = useState<Gender>(gender || "female");
  useEffect(() => {
    if (gender) setTab(gender);
  }, [gender]);

  const close = () => {
    if (ref && typeof ref !== "function") ref.current?.close();
  };
  const switchGender = (g: Gender) => {
    setTab(g);
    // A type that the other gender doesn't have (hourglass ↔ trapezoid) is dropped.
    const keep = bodyType && BODY_TYPES[g].some((t) => t.value === bodyType) ? bodyType : "";
    onChange({ gender: g, bodyType: keep });
  };
  const pick = (t: BodyType | "") => {
    onChange({ gender: tab, bodyType: t });
    close();
  };

  return (
    <dialog
      ref={ref}
      aria-labelledby="body-type-title"
      className="m-auto w-[min(94vw,1000px)] rounded-lg p-0 text-foreground backdrop:bg-black/40"
      onClick={(e) => {
        if (e.target === e.currentTarget) close();
      }}
    >
      <div className="flex flex-col gap-5 p-5 md:gap-6 md:p-8">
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

        <div>
          <span id="gender-label" className="mb-2 block text-[13px] font-semibold">
            Пол
          </span>
          <div role="radiogroup" aria-labelledby="gender-label" className="inline-flex rounded-full bg-ghost p-1">
            {GENDERS.map((g) => {
              const on = tab === g.value;
              return (
                <button
                  key={g.value}
                  type="button"
                  role="radio"
                  aria-checked={on}
                  onClick={() => switchGender(g.value)}
                  className={cn(
                    "h-10 cursor-pointer rounded-full px-5 text-sm font-semibold transition-colors",
                    on ? "bg-secondary text-white" : "text-foreground hover:bg-white",
                  )}
                >
                  {g.label}
                </button>
              );
            })}
          </div>
        </div>

        <div
          role="radiogroup"
          aria-label="Тип фигуры"
          className="grid grid-cols-2 gap-2.5 sm:grid-cols-3 md:grid-cols-5 md:gap-3"
        >
          {BODY_TYPES[tab].map((t) => {
            const on = gender === tab && bodyType === t.value;
            return (
              <button
                key={t.value}
                type="button"
                role="radio"
                aria-checked={on}
                onClick={() => pick(t.value)}
                className={cn(
                  "flex cursor-pointer flex-col items-center gap-3 rounded-lg border bg-white px-2 pb-3.5 pt-3 transition-colors",
                  on ? "border-2 border-secondary" : "border-border hover:border-foreground",
                )}
              >
                <Image
                  src={bodyTypeImage(t.value, tab)}
                  alt=""
                  width={200}
                  height={380}
                  className="h-44 w-auto md:h-52"
                />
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
