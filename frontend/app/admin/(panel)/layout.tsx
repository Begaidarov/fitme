"use client";

import { useQuery } from "@tanstack/react-query";
import { Clock, ListOrdered, Loader2, SlidersHorizontal } from "lucide-react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, type ReactNode } from "react";

import { Logo } from "@/components/site/site-chrome";
import { api, ApiError } from "@/lib/api";
import { cn } from "@/lib/utils";

const NAV = [
  { href: "/admin/prompts", label: "Промпты", icon: ListOrdered },
  { href: "/admin/settings", label: "Параметры проверки", icon: SlidersHorizontal },
  { href: "/admin/history", label: "История", icon: Clock },
];

export default function AdminLayout({ children }: { children: ReactNode }) {
  const pathname = usePathname();
  const router = useRouter();
  const me = useQuery({ queryKey: ["admin", "me"], queryFn: api.admin.me, retry: false });

  useEffect(() => {
    if (me.error instanceof ApiError && me.error.status === 401) {
      router.replace(`/admin/login?next=${encodeURIComponent(pathname)}`);
    }
  }, [me.error, pathname, router]);

  const logout = async () => {
    await api.admin.logout().catch(() => undefined);
    router.replace("/admin/login");
  };

  if (me.isError && !(me.error instanceof ApiError && me.error.status === 401)) {
    return (
      <div className="flex min-h-screen flex-col items-center justify-center gap-3 bg-surface px-6 text-center">
        <span className="text-lg font-semibold">Сервер недоступен</span>
        <span className="text-sm text-muted-foreground">{(me.error as Error).message}</span>
        <button type="button" onClick={() => me.refetch()} className="cursor-pointer text-sm text-primary underline">
          Повторить
        </button>
      </div>
    );
  }

  if (!me.data) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-surface">
        <Loader2 className="size-6 animate-spin text-muted-foreground" aria-label="Загрузка" />
      </div>
    );
  }

  return (
    <div className="flex min-h-screen flex-col bg-surface lg:flex-row">
      <aside className="flex shrink-0 flex-col gap-4 bg-band px-4 py-4 lg:w-[260px] lg:gap-7 lg:py-7">
        <span className="px-3.5 text-[22px] text-white">
          <Logo dark className="text-[22px]" /> <span className="text-[15px] font-normal text-[#A9A99F]">admin</span>
        </span>
        <nav aria-label="Разделы" className="flex gap-1 overflow-x-auto lg:flex-col">
          {NAV.map(({ href, label, icon: Icon }) => {
            const active = pathname.startsWith(href);
            return (
              <Link
                key={href}
                href={href}
                aria-current={active ? "page" : undefined}
                className={cn(
                  "flex min-h-11 shrink-0 items-center gap-3 rounded-md px-3.5 text-sm font-medium no-underline",
                  active ? "bg-[#45463F] text-white" : "text-band-text hover:bg-[#3A3B35] hover:text-white",
                )}
              >
                <Icon className="size-[18px]" strokeWidth={1.8} aria-hidden="true" />
                {label}
              </Link>
            );
          })}
        </nav>
        <div className="hidden flex-1 lg:block" />
        <div className="flex items-center justify-between gap-1 border-t border-[#45463F] px-3.5 pt-3 lg:flex-col lg:items-start lg:pt-[18px]">
          <span className="text-[13px] text-white">{me.data.email}</span>
          <button type="button" onClick={logout} className="min-h-8 cursor-pointer text-[13px] text-primary-on-dark hover:underline">
            Выйти
          </button>
        </div>
      </aside>
      <main className="min-w-0 flex-1 px-5 py-6 lg:px-10 lg:py-8">{children}</main>
    </div>
  );
}
