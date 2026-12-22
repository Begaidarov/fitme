import * as React from "react";

import { cn } from "@/lib/utils";

/** White flat plane: no radius, no shadow. */
export function Plane({
  className,
  as: Comp = "div",
  ...props
}: React.HTMLAttributes<HTMLElement> & { as?: "div" | "section" | "article" }) {
  return <Comp className={cn("bg-white", className)} {...props} />;
}

/** "FIT 02/04" — the section counter. */
export function Counter({
  n,
  total,
  prefix = "FIT",
  className,
}: {
  n: number;
  total: number;
  prefix?: string;
  className?: string;
}) {
  const pad = (v: number) => String(v).padStart(2, "0");
  return (
    <span className={cn("mono-label", className)} aria-hidden="true">
      {prefix} {pad(n)}/{pad(total)}
    </span>
  );
}

/** Section H2: 40–48px uppercase, 1px line under it, counter on the right. */
export function SectionHeader({
  title,
  id,
  n,
  total,
  prefix,
  className,
}: {
  title: React.ReactNode;
  id?: string;
  n: number;
  total: number;
  prefix?: string;
  className?: string;
}) {
  return (
    <div className={cn("flex items-end justify-between gap-6 border-b border-border pb-5 md:pb-7", className)}>
      <h2
        id={id}
        className="text-[32px] font-medium uppercase leading-[0.95] tracking-[-0.04em] md:text-[48px]"
      >
        {title}
      </h2>
      <Counter n={n} total={total} prefix={prefix} className="shrink-0 pb-1" />
    </div>
  );
}

/** Option chip: 44px pill, outline; chosen = black fill. */
export function chipClass(on: boolean, className?: string) {
  return cn(
    "inline-flex min-h-11 cursor-pointer items-center justify-center rounded-full border px-5 text-[15px] transition-colors duration-150",
    on
      ? "border-foreground bg-foreground text-white"
      : "border-border bg-white text-foreground hover:border-foreground",
    className,
  );
}

/** "( text )" — the bracketed caption. */
export function Bracket({ children, className }: { children: React.ReactNode; className?: string }) {
  return (
    <span className={className}>
      <span aria-hidden="true">(&nbsp;</span>
      {children}
      <span aria-hidden="true">&nbsp;)</span>
    </span>
  );
}

/** Detection-frame corners: 7×7 white squares with a black outline. */
export function FrameCorners({ className }: { className?: string }) {
  const sq = "absolute size-[7px] border border-foreground bg-white";
  return (
    <span aria-hidden="true" className={cn("pointer-events-none absolute inset-0", className)}>
      <span className={cn(sq, "-left-[4px] -top-[4px]")} />
      <span className={cn(sq, "-right-[4px] -top-[4px]")} />
      <span className={cn(sq, "-bottom-[4px] -left-[4px]")} />
      <span className={cn(sq, "-bottom-[4px] -right-[4px]")} />
    </span>
  );
}

/** Thin 3-segment progress for the form steps: black = done, grey = not yet. */
export function StepProgress({ step, total = 3 }: { step: number; total?: number }) {
  return (
    <div className="grid grid-cols-3 gap-1.5" aria-hidden="true">
      {Array.from({ length: total }).map((_, i) => (
        <span key={i} className={cn("h-0.5", i < step ? "bg-foreground" : "bg-input")} />
      ))}
    </div>
  );
}
