import Link from "next/link";
import type { ReactNode } from "react";

import { cn } from "@/lib/utils";

/** "LOOQ" 26px / 600 with the mono "[BETA]" index top right. */
export function Logo({ className }: { className?: string }) {
  return (
    <span className={cn("relative inline-flex items-start text-[26px] font-semibold leading-none tracking-[-0.04em]", className)}>
      LOOQ
      <sup className="ml-1 font-mono text-[9px] font-medium uppercase leading-none tracking-[0.03em]">
        [BETA]
      </sup>
    </span>
  );
}

const navLink =
  "flex min-h-11 items-center text-sm uppercase text-foreground no-underline transition-opacity duration-150 hover:opacity-60";

export function SiteHeader({ actions }: { actions?: ReactNode }) {
  return (
    <header>
      <div className="container-fit flex h-[72px] items-center justify-between gap-6 md:h-[100px]">
        <Link href="/" className="text-foreground no-underline" aria-label="LOOQ — на главную">
          <Logo />
        </Link>
        {actions ?? (
          <>
            <nav aria-label="Основное меню" className="hidden items-center gap-10 md:flex">
              {/* /look is the pin.me zone (proxied in middleware): a plain <a>, not <Link>. */}
              <a href="/look" className={navLink}>
                Найти образ
              </a>
              <Link href="/#services" className={navLink}>
                Сервисы
              </Link>
              <Link href="/#about" className={navLink}>
                Как это работает
              </Link>
            </nav>
            <Link
              href="/size#product"
              className="hidden h-11 items-center rounded-full border border-foreground px-5 text-sm uppercase text-foreground no-underline transition-colors duration-150 hover:bg-foreground hover:text-white md:inline-flex"
            >
              Подобрать размер
            </Link>
            <Link href="/#services" className={cn(navLink, "text-[13px] md:hidden")}>
              Сервисы
            </Link>
          </>
        )}
      </div>
    </header>
  );
}

export function SiteFooter({ note }: { note?: string }) {
  return (
    <footer id="footer" className="mt-20 md:mt-[120px]">
      <div className="container-fit flex flex-col gap-4 pb-10 pt-8 md:flex-row md:items-center md:gap-8 md:pb-14">
        <span className="text-xl font-semibold tracking-[-0.04em]">LOOQ</span>
        <span aria-hidden="true" className="hidden h-px flex-1 bg-border md:block" />
        <div className="flex flex-col gap-2 text-[13px] text-body-2 md:flex-row md:items-center md:gap-6">
          <span>{note ?? "Фото покупателей удаляются автоматически"}</span>
          <Link href="/privacy" className="flex min-h-11 items-center text-body-2 underline-offset-4 hover:underline md:min-h-0">
            Политика конфиденциальности
          </Link>
          <span>© {new Date().getFullYear()} LOOQ</span>
        </div>
      </div>
    </footer>
  );
}
