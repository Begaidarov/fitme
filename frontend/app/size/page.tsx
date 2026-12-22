import type { Metadata } from "next";

import { AnalysisForm } from "@/components/form/analysis-form";
import { Hero, HowItWorks } from "@/components/site/hero";
import { SiteFooter, SiteHeader } from "@/components/site/site-chrome";

export const metadata: Metadata = {
  title: "Подобрать размер — LOOQ",
  description:
    "Вставьте ссылку на товар и укажите свои параметры — ИИ-стилист подскажет размер и как сядет вещь.",
};

export default async function SizePage({
  searchParams,
}: {
  searchParams: Promise<{ service?: string }>;
}) {
  const { service } = await searchParams;
  return (
    <>
      <SiteHeader />
      <main className="overflow-hidden">
        <Hero tryOn={service === "try-on"} />
        <HowItWorks />
        <AnalysisForm />
      </main>
      <SiteFooter />
    </>
  );
}
