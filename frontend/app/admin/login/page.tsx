"use client";

import { AlertCircle, Loader2 } from "lucide-react";
import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useState, type FormEvent } from "react";

import { GhostWord, Logo } from "@/components/site/site-chrome";
import { Button } from "@/components/ui/button";
import { Input, Label } from "@/components/ui/field";
import { api, ApiError } from "@/lib/api";

function LoginForm() {
  const router = useRouter();
  const params = useSearchParams();
  const [error, setError] = useState<string>();
  const [loading, setLoading] = useState(false);

  const onSubmit = async (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    const form = new FormData(e.currentTarget);
    setLoading(true);
    setError(undefined);
    try {
      await api.admin.login(String(form.get("email") ?? ""), String(form.get("password") ?? ""));
      const next = params.get("next");
      router.replace(next && next.startsWith("/admin") ? next : "/admin/prompts");
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Не удалось войти");
      setLoading(false);
    }
  };

  return (
    <form onSubmit={onSubmit} className="flex w-full max-w-[400px] flex-col gap-[22px]">
      <div className="flex flex-col gap-2">
        <h1 className="text-[32px] font-extrabold uppercase tracking-tight">Вход</h1>
        <p className="text-[15px] text-muted-foreground">Только для администраторов FitMe.</p>
      </div>
      <div>
        <Label htmlFor="email">Email</Label>
        <Input id="email" name="email" type="email" autoComplete="username" required placeholder="admin@fitme.ru" />
      </div>
      <div>
        <Label htmlFor="password">Пароль</Label>
        <Input id="password" name="password" type="password" autoComplete="current-password" required />
      </div>
      {error && (
        <div role="alert" className="flex items-center gap-2.5 rounded-md bg-fit-tight-bg px-3.5 py-3 text-sm text-fit-tight-fg">
          <AlertCircle className="size-[18px] shrink-0" aria-hidden="true" />
          {error}
        </div>
      )}
      <Button type="submit" variant="dark" className="h-[52px] text-base" disabled={loading}>
        {loading && <Loader2 className="size-[18px] animate-spin" aria-hidden="true" />}
        Войти
      </Button>
    </form>
  );
}

export default function LoginPage() {
  return (
    <div className="flex min-h-screen flex-col md:flex-row">
      <div className="relative flex flex-col justify-between gap-10 overflow-hidden bg-band p-8 text-[#F4F4F1] md:flex-1 md:p-12">
        <span className="relative text-[26px]">
          <Logo dark /> <span className="font-normal text-[#A9A99F]">admin</span>
        </span>
        <GhostWord className="-left-4 bottom-20 hidden text-[220px] text-[#363731] md:block">Admin</GhostWord>
        <div className="relative hidden max-w-[440px] flex-col gap-3 md:flex">
          <span className="text-[40px] font-light leading-tight">Промпты, параметры и история анализов</span>
          <span className="text-[15px] leading-relaxed text-band-text">
            Меняйте логику подбора без участия разработчика.
          </span>
        </div>
      </div>
      <main className="flex flex-1 items-center justify-center px-6 py-12">
        <Suspense>
          <LoginForm />
        </Suspense>
      </main>
    </div>
  );
}
