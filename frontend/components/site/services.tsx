import Link from "next/link";

import { ArrowUpRight } from "@/components/ui/button";
import { Bracket } from "@/components/ui/editorial";

type Service = {
  key: string;
  /** The product's own name, shown as a small mono label. */
  brand: string;
  title: string;
  text: string;
  meta: string;
  href: string;
  /** Another site: a plain <a>, not a client-side route. */
  external?: boolean;
};

/** What a visitor can do on LOOQ. A new service = a new entry here. */
const SERVICES: Service[] = [
  {
    key: "fitme",
    brand: "FitMe",
    title: "Подобрать размер",
    text: "Ссылка на товар и ваши параметры — скажем, какой размер взять, как вещь сядет, и покажем её на вас.",
    meta: "10–30 секунд",
    href: "/size#product",
  },
  {
    key: "pinme",
    brand: "pin.me",
    title: "Найти образ",
    text: "Ссылка или скрин образа — разберём его на вещи и найдём каждую в магазинах, со ссылками.",
    meta: "Ссылка или скрин",
    href: "https://pinme-neon.vercel.app/",
    external: true,
  },
];

const card =
  "group flex min-h-[200px] w-full flex-col gap-4 bg-white p-5 text-foreground no-underline transition-colors duration-150 hover:bg-foreground hover:text-white md:min-h-[300px] md:gap-6 md:p-10";

function CardBody({ s, i }: { s: Service; i: number }) {
  return (
    <>
      <div className="flex items-start justify-between gap-4">
        <span className="font-mono text-[13px] font-medium text-muted-foreground group-hover:text-band-text">
          {String(i + 1).padStart(2, "0")} · {s.brand}
        </span>
        <span className="flex size-11 items-center justify-center rounded-full border border-foreground transition-colors duration-150 group-hover:border-white">
          <ArrowUpRight />
        </span>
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
  return (
    <ul className="grid gap-1.5 md:grid-cols-2">
      {SERVICES.map((s, i) => (
        <li key={s.key} className="flex">
          {s.external ? (
            <a href={s.href} className={card}>
              <CardBody s={s} i={i} />
            </a>
          ) : (
            <Link href={s.href} className={card}>
              <CardBody s={s} i={i} />
            </Link>
          )}
        </li>
      ))}
    </ul>
  );
}
