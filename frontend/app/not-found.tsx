import Link from "next/link";

import { SiteFooter, SiteHeader } from "@/components/site/site-chrome";

export default function NotFound() {
  return (
    <>
      <SiteHeader />
      <main className="container-fit pt-2 md:pt-6">
        <div className="mx-auto flex max-w-[760px] flex-col gap-6 bg-white px-5 py-8 md:px-16 md:py-14">
        <h1 className="text-[36px] font-medium uppercase leading-[0.95] tracking-[-0.045em] md:text-[56px]">Страница не найдена</h1>
        <Link href="/" className="inline-flex min-h-11 items-center text-[15px] text-foreground underline underline-offset-4">
          На главную
        </Link>
        </div>
      </main>
      <SiteFooter />
    </>
  );
}
