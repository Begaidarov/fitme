import { ArrowUpRight } from "@/components/ui/button";
import { Bracket, Counter, FrameCorners, SectionHeader } from "@/components/ui/editorial";

const MARKETPLACES = ["Wildberries", "Ozon", "Kaspi"];
export const SECTIONS = 4; // hero, how it works, form step 1, form step 2

export function TeeIllustration({ className }: { className?: string }) {
  return (
    <svg viewBox="0 0 400 420" role="img" aria-label="Футболка с замерами груди и длины" className={className}>
      <path
        d="M150 40 L104 58 L40 118 L84 168 L112 148 L112 380 L288 380 L288 148 L316 168 L360 118 L296 58 L250 40 Q200 84 150 40 Z"
        fill="#FFFFFF"
        stroke="#0B0B0F"
        strokeWidth="1.4"
        strokeLinejoin="round"
      />
      <path d="M150 40 Q200 84 250 40" fill="none" stroke="#0B0B0F" strokeWidth="1.4" />
      <line x1="118" y1="190" x2="282" y2="190" stroke="#0B0B0F" strokeWidth="1.4" strokeDasharray="5 5" />
      <path d="M126 184 L118 190 L126 196 M274 184 L282 190 L274 196" fill="none" stroke="#0B0B0F" strokeWidth="1.4" />
      <line x1="336" y1="62" x2="336" y2="380" stroke="#595959" strokeWidth="1.2" strokeDasharray="3 5" />
      <path d="M330 70 L336 62 L342 70 M330 372 L336 380 L342 372" fill="none" stroke="#595959" strokeWidth="1.2" />
      <line x1="112" y1="290" x2="288" y2="290" stroke="#595959" strokeWidth="1.2" strokeDasharray="3 5" />
    </svg>
  );
}

/** A mono tag on the picture: "( грудь 92 см )". */
function Tag({ children, className }: { children: string; className: string }) {
  return (
    <span className={`absolute whitespace-nowrap bg-white px-2.5 py-1.5 font-mono text-[11px] font-medium uppercase tracking-[0.03em] text-foreground ${className}`}>
      <Bracket>{children}</Bracket>
    </span>
  );
}

export function Hero({ imageSrc, tryOn = false }: { imageSrc?: string; tryOn?: boolean }) {
  return (
    <section id="top" className="container-fit pt-2 md:pt-6">
      <div className="grid bg-white md:grid-cols-2">
        {/* left: the pitch */}
        <div className="flex min-w-0 flex-col gap-8 px-5 py-8 md:gap-10 md:px-16 md:py-14">
          <div className="flex items-start justify-between gap-4">
            <p className="mono-label flex flex-wrap gap-x-2 gap-y-1">
              <span>Для покупок на</span>
              {MARKETPLACES.map((m) => (
                <span key={m} className="text-foreground">
                  {m}
                </span>
              ))}
            </p>
            <Counter n={1} total={SECTIONS} className="shrink-0" />
          </div>
          <h1 className="text-[44px] font-medium uppercase leading-[0.95] tracking-[-0.045em] md:text-[76px]">
            Подойдёт или нет — узнайте до заказа
          </h1>
          <p className="max-w-[460px] text-base leading-[1.5] text-body-2 md:text-lg">
            Вставьте ссылку на товар и укажите свои параметры. ИИ-стилист подскажет, какой
            размер взять, и честно скажет, как сядет вещь.
          </p>
          {tryOn && (
            <p className="max-w-[460px] border-l-2 border-foreground pl-4 text-[15px] leading-[1.5] text-foreground">
              Для примерки добавьте своё фото в шаге «Ваши параметры» — когда размер будет готов, покажем
              вещь на вас.
            </p>
          )}
          <div className="mt-auto flex flex-col gap-3">
            <a
              href="#product"
              className="inline-flex h-12 w-full items-center justify-center gap-2.5 rounded-full bg-foreground px-6 text-sm font-medium uppercase tracking-[0.02em] text-white no-underline transition-colors duration-150 hover:bg-primary-hover md:w-auto md:self-start"
            >
              Подобрать размер
              <ArrowUpRight />
            </a>
            <span className="text-[13px] text-muted-foreground">
              Бесплатно · без регистрации · 10–30 секунд
            </span>
          </div>
        </div>

        {/* right: the picture with detection frames */}
        <div className="relative min-h-[360px] overflow-hidden bg-muted md:min-h-[640px]">
          {imageSrc ? (
            // eslint-disable-next-line @next/next/no-img-element
            <img src={imageSrc} alt="" className="absolute inset-0 h-full w-full object-cover" />
          ) : (
            <div className="absolute left-1/2 top-[56%] w-[240px] -translate-x-1/2 -translate-y-1/2 md:w-[62%] md:max-w-[400px]">
              <TeeIllustration className="w-full" />
              <span className="absolute inset-[8%_6%_6%_6%] border border-foreground/70">
                <FrameCorners />
              </span>
              <Tag className="left-[30%] top-[37%] hidden md:block">грудь 92 см</Tag>
              <Tag className="right-[-4%] top-[64%] hidden md:block">длина 104</Tag>
            </div>
          )}

          <div className="absolute left-4 right-4 top-4 flex items-center gap-4 bg-white px-4 py-3 md:left-auto md:right-6 md:top-6 md:px-5 md:py-4">
            <span className="text-[40px] font-medium leading-none tracking-[-0.04em] md:text-[52px]">M</span>
            <span className="flex flex-col gap-1">
              <span className="mono-label">Рекомендуем</span>
              <span className="text-[15px] font-medium">Подойдёт по фигуре</span>
              <span className="hidden text-[13px] text-body-2 md:inline">Уверенность высокая</span>
            </span>
          </div>

          <div className="absolute bottom-5 right-5 hidden gap-1.5 md:flex" aria-hidden="true">
            {["S", "M", "L"].map((s) => (
              <span
                key={s}
                className={
                  s === "M"
                    ? "flex h-10 min-w-12 items-center justify-center rounded-full bg-foreground px-4 text-sm text-white"
                    : "flex h-10 min-w-12 items-center justify-center rounded-full border border-border bg-white px-4 text-sm text-foreground"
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
    <section id="how" aria-labelledby="how-title" className="container-fit scroll-mt-4 pt-20 md:pt-[120px]">
      <SectionHeader id="how-title" title="Как это работает" n={2} total={SECTIONS} />
      <ol className="grid md:grid-cols-3">
        {STEPS.map(([title, text], i) => (
          <li
            key={title}
            className="flex flex-col gap-3 border-b border-border py-7 md:gap-4 md:border-b-0 md:border-l md:px-8 md:pb-10 md:pt-10 md:first:border-l-0 md:first:pl-0"
          >
            {/* #595959, not #6B6B6B: on the grey page #6B6B6B is below 4.5:1 */}
            <span className="font-mono text-[13px] font-medium text-muted-foreground">
              {String(i + 1).padStart(2, "0")}
            </span>
            <h3 className="text-[22px] font-medium leading-tight tracking-[-0.03em] md:text-2xl">
              <Bracket>{title}</Bracket>
            </h3>
            <p className="max-w-[380px] text-base leading-[1.5] text-body-2">{text}</p>
          </li>
        ))}
      </ol>
    </section>
  );
}
