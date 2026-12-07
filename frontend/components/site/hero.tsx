import { ArrowRight } from "lucide-react";

import { GhostWord } from "./site-chrome";

const MARKETPLACES = ["Wildberries", "Ozon", "Kaspi"];

export function TeeIllustration({ className }: { className?: string }) {
  return (
    <svg viewBox="0 0 400 420" role="img" aria-label="Футболка с замерами груди и длины" className={className}>
      <path
        d="M150 40 L104 58 L40 118 L84 168 L112 148 L112 380 L288 380 L288 148 L316 168 L360 118 L296 58 L250 40 Q200 84 150 40 Z"
        fill="#FFFFFF"
        stroke="#141414"
        strokeWidth="2"
        strokeLinejoin="round"
      />
      <path d="M150 40 Q200 84 250 40" fill="none" stroke="#141414" strokeWidth="2" />
      <line x1="118" y1="190" x2="282" y2="190" stroke="#C9430B" strokeWidth="2" strokeDasharray="6 5" />
      <path d="M126 184 L118 190 L126 196 M274 184 L282 190 L274 196" fill="none" stroke="#C9430B" strokeWidth="2" />
      <line x1="336" y1="62" x2="336" y2="380" stroke="#141414" strokeWidth="1.5" strokeDasharray="4 5" />
      <path d="M330 70 L336 62 L342 70 M330 372 L336 380 L342 372" fill="none" stroke="#141414" strokeWidth="1.5" />
      <line x1="112" y1="290" x2="288" y2="290" stroke="#141414" strokeWidth="1.5" strokeDasharray="4 5" />
    </svg>
  );
}

export function Hero({ imageSrc }: { imageSrc?: string }) {
  return (
    <section id="top" className="relative">
      <div className="mx-auto flex max-w-[1280px] flex-col-reverse gap-6 px-5 pb-10 pt-7 md:flex-row md:flex-wrap md:items-center md:gap-14 md:px-8 md:pb-24 md:pt-[72px]">
        <div className="flex min-w-0 flex-col gap-5 md:flex-[1_1_480px] md:gap-7">
          <div className="flex flex-wrap items-center gap-2">
            <span className="hidden text-xs font-semibold uppercase tracking-widest text-muted-foreground md:inline">
              Для покупок на
            </span>
            {MARKETPLACES.map((m) => (
              <span key={m} className="rounded-full border border-input px-2.5 py-1.5 text-xs font-semibold">
                {m}
              </span>
            ))}
          </div>
          <h1 className="text-[34px] font-extrabold uppercase leading-[1.05] tracking-[-0.02em] md:text-[64px] md:leading-[1.02]">
            Подойдёт или нет — узнайте <span className="text-primary">до заказа</span>
          </h1>
          <p className="max-w-[520px] text-base leading-relaxed text-body-2 md:text-[19px]">
            Вставьте ссылку на товар и укажите свои параметры. ИИ-стилист подскажет, какой
            размер взять, и честно скажет, как сядет вещь.
          </p>
          <div className="flex flex-col gap-3 md:flex-row md:items-center md:gap-5">
            <a
              href="#product"
              className="inline-flex h-14 items-center justify-center gap-2.5 rounded-md bg-primary px-7 text-base font-semibold text-white no-underline hover:bg-primary-hover"
            >
              Подобрать размер
              <ArrowRight className="size-[18px]" aria-hidden="true" />
            </a>
            <span className="text-center text-sm text-muted-foreground">
              Бесплатно · без регистрации · 10–30 секунд
            </span>
          </div>
        </div>

        <div className="relative h-[300px] min-w-0 overflow-hidden rounded-sm bg-muted md:h-[560px] md:flex-[1_1_460px]">
          {imageSrc ? (
            // eslint-disable-next-line @next/next/no-img-element
            <img src={imageSrc} alt="" className="absolute inset-0 h-full w-full object-cover" />
          ) : (
            <>
              <GhostWord className="-bottom-5 -left-1.5 text-[92px] text-[#E3E3DE] md:-bottom-9 md:-left-2.5 md:text-[168px]">
                Размер
              </GhostWord>
              <TeeIllustration className="absolute left-1/2 top-[54%] w-[230px] -translate-x-1/2 -translate-y-1/2 md:w-[78%] md:max-w-[420px]" />
              <div className="absolute left-1/2 top-[46%] hidden -translate-x-1/2 rounded-md bg-primary px-3 py-1.5 text-[13px] font-semibold text-white md:block">
                грудь 92 см
              </div>
              <div className="absolute right-6 top-[40%] hidden rounded-md bg-secondary px-3 py-1.5 text-[13px] font-semibold text-white md:block">
                длина 104
              </div>
            </>
          )}
          <div className="absolute left-4 top-4 flex items-center gap-2.5 rounded-lg bg-white px-3 py-2.5 shadow-[0_12px_32px_rgba(20,20,20,0.10)] md:left-7 md:top-7 md:gap-4 md:rounded-[10px] md:px-5 md:py-[18px]">
            <div className="flex size-10 items-center justify-center rounded-md bg-primary text-xl font-extrabold text-white md:size-14 md:rounded-lg md:text-[28px]">
              M
            </div>
            <div className="flex flex-col gap-0.5 md:gap-1">
              <span className="text-[11px] font-semibold uppercase tracking-wider text-muted-foreground md:text-xs">
                Рекомендуем
              </span>
              <span className="text-[13px] font-bold md:text-base">Подойдёт по фигуре</span>
              <span className="hidden text-[13px] font-semibold text-fit-perfect-fg md:inline">
                Уверенность высокая
              </span>
            </div>
          </div>
          <div className="absolute bottom-7 right-7 hidden gap-1.5 md:flex" aria-hidden="true">
            {["S", "M", "L"].map((s) => (
              <span
                key={s}
                className={
                  s === "M"
                    ? "flex h-9 w-11 items-center justify-center rounded-md bg-secondary text-[13px] font-bold text-white"
                    : "flex h-9 w-11 items-center justify-center rounded-md border border-[#C9C9C3] bg-white text-[13px] font-semibold text-muted-foreground"
                }
              >
                {s}
              </span>
            ))}
          </div>
        </div>
      </div>
    </section>
  );
}

const STEPS = [
  ["Покажите вещь", "Вставьте ссылку на товар. Скрин размерной сетки — по желанию, с ним ответ точнее."],
  ["Расскажите о себе", "Рост, вес, обхваты, привычный размер и как хотите, чтобы сидело: облегающе, по фигуре или свободно."],
  ["Получите ответ", "Подходящий размер, запасной вариант, посадка по зонам и советы, с чем носить."],
] as const;

export function HowItWorks() {
  return (
    <section id="how" className="bg-band text-[#F4F4F1]">
      <div className="mx-auto flex max-w-[1280px] flex-col gap-7 px-5 py-11 md:gap-14 md:px-8 md:pb-24 md:pt-[88px]">
        <div className="flex flex-wrap items-baseline justify-between gap-6">
          <h2 className="text-[26px] font-light tracking-tight md:text-[40px]">Как это работает</h2>
          <span className="text-[26px] font-light text-[#A9A99F] md:text-[40px]">03</span>
        </div>
        <div className="grid gap-7 md:grid-cols-[repeat(auto-fit,minmax(260px,1fr))] md:gap-8">
          {STEPS.map(([title, text], i) => (
            <div key={title} className="flex flex-col gap-2 border-t border-band-line pt-[18px] md:gap-4 md:pt-7">
              <span className="text-[13px] font-semibold text-primary-on-dark md:text-sm">Шаг {i + 1}</span>
              <h3 className="text-[19px] font-semibold md:text-2xl">{title}</h3>
              <p className="text-sm leading-relaxed text-band-text md:text-[15px]">{text}</p>
            </div>
          ))}
        </div>
      </div>
    </section>
  );
}
