"use client";

import { useQuery } from "@tanstack/react-query";
import { Share2 } from "lucide-react";
import Link from "next/link";
import { useParams } from "next/navigation";

import { FailedView, NotFoundView } from "@/components/result/failed-view";
import { ResultView } from "@/components/result/result-view";
import { WaitingView } from "@/components/result/waiting-view";
import { SiteFooter, SiteHeader } from "@/components/site/site-chrome";
import { useShare } from "@/components/result/use-share";
import { api, ApiError } from "@/lib/api";

export default function ResultPage() {
  const { id } = useParams<{ id: string }>();
  const share = useShare();

  const query = useQuery({
    queryKey: ["analysis", id],
    queryFn: () => api.getAnalysis(id),
    refetchInterval: (q) => {
      const status = q.state.data?.status;
      return status === "done" || status === "failed" ? false : 2000;
    },
    retry: (count, err) => !(err instanceof ApiError && err.status === 404) && count < 3,
  });

  const data = query.data;
  const done = data?.status === "done";

  return (
    <>
      <SiteHeader
        actions={
          done ? (
            <div className="flex items-center gap-3">
              <button
                type="button"
                onClick={share.share}
                aria-label="Поделиться"
                className="flex h-11 cursor-pointer items-center gap-2 rounded-full border border-foreground px-3.5 text-sm uppercase transition-colors duration-150 hover:bg-foreground hover:text-white md:px-5"
              >
                <Share2 className="size-4" strokeWidth={1.4} aria-hidden="true" />
                <span className="hidden md:inline">Поделиться</span>
              </button>
              <Link
                href="/size"
                className="hidden h-11 items-center rounded-full bg-foreground px-5 text-sm uppercase text-white no-underline transition-colors duration-150 hover:bg-primary-hover md:inline-flex"
              >
                Проверить другую вещь
              </Link>
            </div>
          ) : (
            <span className="mono-label">
              {data ? `Анализ #${data.id.replace(/-/g, "").slice(0, 6).toUpperCase()}` : ""}
            </span>
          )
        }
      />
      <main className="min-h-[70vh]">
        {query.isError && query.error instanceof ApiError && query.error.status === 404 ? (
          <NotFoundView />
        ) : query.isError ? (
          <FailedView message={(query.error as Error).message} onRetry={() => query.refetch()} />
        ) : !data || data.status === "queued" || data.status === "processing" ? (
          <WaitingView analysis={data} />
        ) : data.status === "failed" ? (
          <FailedView message={data.error ?? undefined} />
        ) : (
          <ResultView analysis={data} onShare={share.share} />
        )}
      </main>
      {share.toast && (
        <div
          role="status"
          className="fixed bottom-6 left-1/2 z-50 -translate-x-1/2 bg-foreground px-5 py-3 text-sm text-white"
        >
          {share.toast}
        </div>
      )}
      <SiteFooter note="Рекомендация ИИ — ориентир, а не гарантия." />
    </>
  );
}
