"use client";

import { AlertCircle, RotateCcw } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";

import { GhostWord } from "@/components/site/site-chrome";
import { Button } from "@/components/ui/button";

export function FailedView({ message, onRetry }: { message?: string; onRetry?: () => void }) {
  const router = useRouter();
  return (
    <div className="relative mx-auto flex max-w-[560px] flex-col gap-6 overflow-hidden px-5 pb-20 pt-12">
      <GhostWord className="-left-2 bottom-2 text-[110px]">Упс</GhostWord>
      <span className="relative flex size-12 items-center justify-center rounded-full bg-fit-tight-bg text-fit-tight-fg">
        <AlertCircle className="size-6" aria-hidden="true" />
      </span>
      <div className="relative flex flex-col gap-2.5">
        <h1 className="text-[28px] font-extrabold uppercase leading-[1.1] md:text-4xl">Не получилось</h1>
        <p className="text-[15px] leading-relaxed text-body-2">
          {message ?? "Что-то пошло не так. Попробуйте ещё раз."}
        </p>
      </div>
      <div className="relative flex flex-col gap-3 sm:flex-row">
        <Button size="lg" onClick={onRetry ?? (() => router.push("/#product"))}>
          <RotateCcw className="size-[18px]" aria-hidden="true" />
          Попробовать снова
        </Button>
        <Button size="lg" variant="outline" asChild>
          <Link href="/#product" className="no-underline">
            Изменить данные
          </Link>
        </Button>
      </div>
    </div>
  );
}

export function NotFoundView() {
  return (
    <div className="mx-auto flex max-w-[560px] flex-col gap-5 px-5 pb-20 pt-12">
      <h1 className="text-[28px] font-extrabold uppercase md:text-4xl">Анализ не найден</h1>
      <p className="text-[15px] text-body-2">Возможно, ссылка устарела или в ней опечатка.</p>
      <Button size="lg" asChild className="self-start">
        <Link href="/" className="no-underline">
          Проверить вещь
        </Link>
      </Button>
    </div>
  );
}
