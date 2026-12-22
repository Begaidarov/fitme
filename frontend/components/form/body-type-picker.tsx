"use client";

import { X } from "lucide-react";
import Image from "next/image";
import { forwardRef, useEffect, useState } from "react";

import { Bracket, chipClass, FrameCorners } from "@/components/ui/editorial";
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
      className="m-auto max-h-[92vh] w-[min(94vw,1040px)] bg-white p-0 text-foreground backdrop:bg-[#0b0b0f]/50"
      onClick={(e) => {
        if (e.target === e.currentTarget) close();
      }}
    >
      <div className="flex flex-col gap-6 p-5 md:gap-8 md:p-12">
        <div className="flex items-start justify-between gap-4 border-b border-border pb-5">
          <div className="flex flex-col gap-2">
            <h2
              id="body-type-title"
              className="text-[26px] font-medium uppercase leading-[0.95] tracking-[-0.04em] md:text-[40px]"
            >
              Выберите тип фигуры
            </h2>
            <p className="text-base text-body-2">Выберите силуэт, который больше всего похож на ваш</p>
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

        <div>
          <span id="gender-label" className="mono-label mb-2.5 block">
            Пол
          </span>
          <div role="radiogroup" aria-labelledby="gender-label" className="flex gap-2">
            {GENDERS.map((g) => {
              const on = tab === g.value;
              return (
                <button
                  key={g.value}
                  type="button"
                  role="radio"
                  aria-checked={on}
                  onClick={() => switchGender(g.value)}
                  className={chipClass(on)}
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
          className="grid grid-cols-2 gap-3 sm:grid-cols-3 md:grid-cols-5 md:gap-4"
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
                className="group flex cursor-pointer flex-col gap-3 text-left"
              >
                <span
                  className={cn(
                    "relative flex items-center justify-center bg-muted px-2 py-4 outline-offset-0 transition-[outline-color] duration-150",
                    on
                      ? "outline-[1.5px] outline-foreground [outline-style:solid]"
                      : "group-hover:outline group-hover:outline-1 group-hover:outline-border",
                  )}
                >
                  <Image
                    src={bodyTypeImage(t.value, tab)}
                    alt=""
                    width={200}
                    height={380}
                    className="h-40 w-auto grayscale md:h-48"
                  />
                  {on && <FrameCorners />}
                </span>
                <span className={cn("text-[15px] leading-tight", on ? "font-medium" : "text-body-2")}>
                  {t.label}
                </span>
              </button>
            );
          })}
        </div>

        <button
          type="button"
          onClick={() => pick("")}
          className="mx-auto inline-flex min-h-11 cursor-pointer items-center text-[15px] transition-opacity duration-150 hover:opacity-60"
        >
          <Bracket>Определить по меркам</Bracket>
        </button>
      </div>
    </dialog>
  );
});
