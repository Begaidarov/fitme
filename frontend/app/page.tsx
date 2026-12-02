import { AnalysisForm } from "@/components/form/analysis-form";
import { Hero, HowItWorks } from "@/components/site/hero";
import { SiteFooter, SiteHeader } from "@/components/site/site-chrome";

export default function HomePage() {
  return (
    <>
      <SiteHeader />
      <main className="overflow-hidden">
        <Hero />
        <AnalysisForm />
        <HowItWorks />
      </main>
      <SiteFooter />
    </>
  );
}
