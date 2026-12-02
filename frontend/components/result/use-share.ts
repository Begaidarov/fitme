"use client";

import { useCallback, useEffect, useState } from "react";

export function useShare() {
  const [toast, setToast] = useState<string | null>(null);

  useEffect(() => {
    if (!toast) return;
    const t = setTimeout(() => setToast(null), 2500);
    return () => clearTimeout(t);
  }, [toast]);

  const share = useCallback(async () => {
    const url = window.location.href;
    const data = { title: "FitMe — мой размер", text: "Посмотри, какой размер мне подобрали", url };
    if (navigator.share) {
      try {
        await navigator.share(data);
        return;
      } catch (err) {
        if ((err as DOMException).name === "AbortError") return;
      }
    }
    try {
      await navigator.clipboard.writeText(url);
      setToast("Ссылка скопирована");
    } catch {
      setToast("Не удалось скопировать ссылку");
    }
  }, []);

  return { share, toast };
}
