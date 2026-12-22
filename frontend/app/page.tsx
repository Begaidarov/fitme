import { ServiceCards } from "@/components/site/services";
import { SiteFooter, SiteHeader } from "@/components/site/site-chrome";
import { ArrowUpRight } from "@/components/ui/button";
import { Bracket, Counter, SectionHeader } from "@/components/ui/editorial";

const MARKETPLACES = ["Wildberries", "Ozon", "Kaspi"];

const STEPS = [
  ["Выберите сервис", "Найти вещи из понравившегося образа или подобрать размер для вещи, которую уже нашли."],
  ["Покажите вещь или образ", "Вставьте ссылку или загрузите скрин. Для размера — ещё рост, вес и обхваты."],
  ["Получите ответ", "Вещи из образа со ссылками на магазины или размер, посадка по зонам и примерка на вас."],
] as const;

const FACTS = ["Ссылка или скрин", "Вещи со ссылками на магазины", "Размер до заказа"];

export default function HomePage() {
  return (
    <>
      <SiteHeader />
      <main className="overflow-hidden">
        {/* Screen 1: pick a service */}
        <section
          id="services"
          aria-labelledby="home-title"
          className="container-fit flex scroll-mt-4 flex-col pt-2 md:min-h-[calc(100svh-100px)] md:pt-6"
        >
          <div className="flex flex-1 flex-col gap-1.5">
            <div className="flex flex-col gap-8 bg-white px-5 py-8 md:gap-10 md:px-16 md:py-14">
              <div className="flex items-start justify-between gap-4">
                <p className="mono-label flex flex-wrap gap-x-2 gap-y-1">
                  <span>Для покупок на</span>
                  {MARKETPLACES.map((m) => (
                    <span key={m} className="text-foreground">
                      {m}
                    </span>
                  ))}
                </p>
                <Counter n={1} total={2} prefix="LOOQ" className="shrink-0" />
              </div>
              <div className="flex flex-col gap-5 md:flex-row md:items-end md:justify-between md:gap-10">
                <h1
                  id="home-title"
                  className="max-w-[900px] text-[44px] font-medium uppercase leading-[0.95] tracking-[-0.045em] md:text-[76px]"
                >
                  Найдите образ и купите в размер
                </h1>
                <p className="max-w-[340px] text-base leading-[1.5] text-body-2 md:pb-2 md:text-lg">
                  LOOQ найдёт вещи из образа в магазинах и подскажет размер до заказа. Выберите, с чего начать.
                </p>
              </div>
            </div>
            <ServiceCards />
          </div>
          <a
            href="#about"
            className="mono-label hidden min-h-11 items-center justify-center self-center no-underline transition-opacity duration-150 hover:opacity-60 md:flex"
          >
            <Bracket>Как это работает ↓</Bracket>
          </a>
        </section>

        {/* Screen 2: what LOOQ is */}
        <section
          id="about"
          aria-labelledby="about-title"
          className="container-fit scroll-mt-4 pt-20 md:min-h-[100svh] md:pt-[120px]"
        >
          <SectionHeader
            id="about-title"
            title="Как это работает"
            n={2}
            total={2}
            prefix="LOOQ"
          />
          <ol className="grid md:grid-cols-3">
            {STEPS.map(([title, text], i) => (
              <li
                key={title}
                className="flex flex-col gap-3 border-b border-border py-7 md:gap-4 md:border-b-0 md:border-l md:px-8 md:pb-10 md:pt-10 md:first:border-l-0 md:first:pl-0"
              >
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

          <div className="mt-10 flex flex-col gap-6 bg-white px-5 py-8 md:mt-16 md:flex-row md:items-center md:justify-between md:px-16 md:py-12">
            <ul className="flex flex-wrap gap-2">
              {FACTS.map((f) => (
                <li key={f} className="rounded-full border border-input px-4 py-2.5 text-[15px]">
                  {f}
                </li>
              ))}
            </ul>
            <a
              href="#services"
              className="inline-flex h-12 w-full items-center justify-center gap-2.5 rounded-full bg-foreground px-6 text-sm font-medium uppercase tracking-[0.02em] text-white no-underline transition-colors duration-150 hover:bg-primary-hover md:w-auto"
            >
              Выбрать сервис
              <ArrowUpRight />
            </a>
          </div>
        </section>
      </main>
      <SiteFooter />
    </>
  );
}
