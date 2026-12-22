"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";

import { ArrowUpRight } from "@/components/ui/button";
import { Bracket } from "@/components/ui/editorial";
import { api } from "@/lib/api";
import { cn } from "@/lib/utils";

type Service = {
  key: string;
  title: string;
  text: string;
  meta: string;
  href: string;
};

/** What a visitor can do on LOOQ. A new service = a new entry here. */
const SERVICES: Service[] = [
  {
    key: "size",
    title: "Подобрать размер",
    text: "Ссылка на товар и ваши параметры — скажем, какой размер взять и как вещь сядет по зонам.",
    meta: "10–30 секунд",
    href: "/size#product",
  },
  {
    key: "try-on",
    title: "Примерить на себе",
    text: "Добавьте своё фото — подберём размер и покажем, как вещь будет смотреться на вас.",
    meta: "Нужно ваше фото",
    href: "/size?service=try-on",
  },
];

const card =
  "relative flex min-h-[200px] flex-col gap-4 bg-white p-5 text-foreground no-underline md:min-h-[300px] md:gap-6 md:p-10";

function CardBody({ s, i, soon }: { s: Service; i: number; soon?: boolean }) {
  return (
    <>
      <div className="flex items-start justify-between gap-4">
        <span className="font-mono text-[13px] font-medium text-muted-foreground group-hover:text-band-text">
          {String(i + 1).padStart(2, "0")}
        </span>
        {soon ? (
          <span className="mono-label rounded-full border border-input px-3 py-1.5">Скоро</span>
        ) : (
          <span className="flex size-11 items-center justify-center rounded-full border border-foreground transition-colors duration-150 group-hover:border-white">
            <ArrowUpRight />
          </span>
        )}
      </div>
      <h2 className="text-[30px] font-medium uppercase leading-[0.95] tracking-[-0.045em] md:text-[48px]">
        {s.title}
      </h2>
      <p className="max-w-[440px] text-base leading-[1.5] text-body-2 group-hover:text-band-text">{s.text}</p>
      <span className="mono-label mt-auto group-hover:text-band-text">
        <Bracket>{s.meta}</Bracket>
      </span>
    </>
  );
}

export function ServiceCards() {
  const { data: config } = useQuery({ queryKey: ["config"], queryFn: api.config });
  // Until the config answers, try-on is shown as available; only an explicit "off" hides it.
  const tryOnOff = config?.try_on_enabled === false;

  return (
    <ul className="grid gap-1.5 md:grid-cols-2">
      {SERVICES.map((s, i) => {
        const soon = s.key === "try-on" && tryOnOff;
        return (
          <li key={s.key} className="flex">
            {soon ? (
              <div className={cn(card, "w-full")} aria-disabled="true">
                <CardBody s={s} i={i} soon />
              </div>
            ) : (
              <Link
                href={s.href}
                className={cn(card, "group w-full transition-colors duration-150 hover:bg-foreground hover:text-white")}
              >
                <CardBody s={s} i={i} />
              </Link>
            )}
          </li>
        );
      })}
    </ul>
  );
}
