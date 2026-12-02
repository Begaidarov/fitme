import Link from "next/link";

import { SiteFooter, SiteHeader } from "@/components/site/site-chrome";

export default function NotFound() {
  return (
    <>
      <SiteHeader />
      <main className="mx-auto flex min-h-[60vh] max-w-[560px] flex-col gap-5 px-5 py-16">
        <h1 className="text-4xl font-extrabold uppercase">Страница не найдена</h1>
        <Link href="/" className="text-primary underline">
          На главную
        </Link>
      </main>
      <SiteFooter />
    </>
  );
}
