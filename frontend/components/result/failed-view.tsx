"use client";

import { AlertCircle, RotateCcw } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";

import { Button } from "@/components/ui/button";
import { Plane } from "@/components/ui/editorial";

export function FailedView({ message, onRetry }: { message?: string; onRetry?: () => void }) {
  const router = useRouter();
  return (
    <div className="container-fit pt-2 md:pt-6">
      <Plane className="mx-auto flex max-w-[760px] flex-col gap-7 px-5 py-8 md:px-16 md:py-14">
        <span className="flex size-12 items-center justify-center rounded-full border border-foreground">
          <AlertCircle className="size-5" strokeWidth={1.4} aria-hidden="true" />
        </span>
        <div className="flex flex-col gap-3">
          <h1 className="text-[36px] font-medium uppercase leading-[0.95] tracking-[-0.045em] md:text-[56px]">
            Не получилось
          </h1>
          <p className="text-base leading-[1.5] text-body-2">
            {message ?? "Что-то пошло не так. Попробуйте ещё раз."}
          </p>
        </div>
        <div className="flex flex-col gap-3 sm:flex-row">
          <Button size="lg" onClick={onRetry ?? (() => router.push("/size#product"))}>
            <RotateCcw className="size-4" strokeWidth={1.4} aria-hidden="true" />
            Попробовать снова
          </Button>
          <Button size="lg" variant="outline" asChild>
            <Link href="/size#product" className="no-underline">
              Изменить данные
            </Link>
          </Button>
        </div>
      </Plane>
    </div>
  );
}

export function NotFoundView() {
  return (
    <div className="container-fit pt-2 md:pt-6">
      <Plane className="mx-auto flex max-w-[760px] flex-col gap-6 px-5 py-8 md:px-16 md:py-14">
        <h1 className="text-[36px] font-medium uppercase leading-[0.95] tracking-[-0.045em] md:text-[56px]">
          Анализ не найден
        </h1>
        <p className="text-base text-body-2">Возможно, ссылка устарела или в ней опечатка.</p>
        <Button size="lg" asChild className="self-start">
          <Link href="/size" className="no-underline">
            Проверить вещь
          </Link>
        </Button>
      </Plane>
    </div>
  );
}