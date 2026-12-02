import Link from "next/link";
import type { ReactNode } from "react";

import { cn } from "@/lib/utils";

export function Logo({ className, dark = false }: { className?: string; dark?: boolean }) {
  return (
    <span className={cn("text-2xl font-extrabold tracking-tight", className)}>
      FitMe<span className={dark ? "text-primary-on-dark" : "text-primary"}>.</span>
    </span>
  );
}

export function SiteHeader({ actions }: { actions?: ReactNode }) {
  return (
    <header className="border-b border-border bg-white">
      <div className="mx-auto flex h-[60px] max-w-[1280px] items-center justify-between gap-6 px-5 md:h-[76px] md:px-8">
        <Link href="/" className="text-foreground no-underline" aria-label="FitMe — на главную">
          <Logo />
        </Link>
        {actions ?? (
          <nav aria-label="Основное меню" className="flex items-center gap-8">
            <Link
              href="/#how"
              className="hidden text-sm font-medium uppercase tracking-wide text-foreground no-underline hover:text-primary sm:inline md:inline"
            >
              Как это работает
            </Link>
            <Link
              href="/#product"
              className="hidden text-sm font-medium uppercase tracking-wide text-foreground no-underline hover:text-primary md:inline"
            >
              Проверить вещь
            </Link>
            <Link
              href="/#product"
              className="hidden h-11 items-center rounded-md bg-secondary px-5 text-sm font-semibold text-white no-underline hover:bg-black md:inline-flex"
            >
              Подобрать размер
            </Link>
            <Link
              href="/#how"
              className="flex min-h-11 items-center text-[13px] font-semibold uppercase tracking-wide text-foreground no-underline sm:hidden"
            >
              Как это работает
            </Link>
          </nav>
        )}
      </div>
    </header>
  );
}

export function SiteFooter({ note }: { note?: string }) {
  return (
    <footer id="footer" className="bg-footer text-band-text">
      <div className="mx-auto flex max-w-[1280px] flex-col gap-3 px-5 py-8 md:flex-row md:items-center md:justify-between md:gap-6 md:px-8 md:py-10">
        <span className="text-xl font-extrabold text-white">FitMe</span>
        <span className="text-[13px]">{note ?? "Фото покупателей удаляются автоматически"}</span>
        <Link href="/privacy" className="text-[13px] text-[#F4F4F1] underline-offset-2 hover:underline">
          Политика конфиденциальности
        </Link>
        <span className="text-[13px]">© {new Date().getFullYear()} FitMe</span>
      </div>
    </footer>
  );
}

export function GhostWord({ children, className }: { children: ReactNode; className?: string }) {
  return (
    <div
      aria-hidden="true"
      className={cn(
        "pointer-events-none absolute select-none whitespace-nowrap font-extrabold uppercase leading-none tracking-[-0.03em] text-ghost",
        className,
      )}
    >
      {children}
    </div>
  );
}
