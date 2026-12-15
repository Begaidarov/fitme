"use client";

import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { Loader2, Search } from "lucide-react";
import Link from "next/link";
import { useState } from "react";

import { Button } from "@/components/ui/button";
import { Input, Select } from "@/components/ui/field";
import { api } from "@/lib/api";
import {
  bodyTypeLabel,
  GARMENT_TYPE_LABEL,
  GENDER_LABEL,
  shortId,
  VERDICT_CLASS,
  VERDICT_SHORT,
} from "@/lib/labels";
import type { AnalysisStatus, BodyType, GarmentType, Gender } from "@/lib/types";
import { cn, formatCompact, formatDateTime, formatNumber } from "@/lib/utils";

const STATUS_CLASS: Record<AnalysisStatus, string> = {
  done: "bg-fit-perfect-bg text-fit-perfect-fg",
  processing: "bg-fit-loose-bg text-fit-loose-fg",
  failed: "bg-fit-tight-bg text-fit-tight-fg",
  queued: "bg-fit-unknown-bg text-fit-unknown-fg",
};

const chip = "whitespace-nowrap rounded-full px-2.5 py-1 text-xs font-bold";
const th = "whitespace-nowrap border-b border-border px-3.5 py-3 text-left text-xs font-semibold uppercase tracking-wide text-muted-foreground";
const td = "h-[52px] whitespace-nowrap border-b border-[#F0F0EC] px-3.5 text-sm";

type Filters = {
  q: string;
  period_days: string;
  status: string;
  verdict: string;
  feedback: string;
  prompt_version: string;
};

export default function HistoryPage() {
  const [filters, setFilters] = useState<Filters>({
    q: "",
    period_days: "7",
    status: "",
    verdict: "",
    feedback: "",
    prompt_version: "",
  });
  const [page, setPage] = useState(1);
  const [selected, setSelected] = useState<string | null>(null);

  const list = useQuery({
    queryKey: ["admin", "analyses", filters, page],
    queryFn: () => api.admin.analyses({ ...filters, page, page_size: 20 }),
    placeholderData: keepPreviousData,
  });
  const prompts = useQuery({ queryKey: ["admin", "prompts"], queryFn: api.admin.prompts });

  const items = list.data?.items ?? [];
  const selectedId = selected ?? items[0]?.id ?? null;
  const detail = useQuery({
    queryKey: ["admin", "analysis", selectedId],
    queryFn: () => api.admin.analysis(selectedId!),
    enabled: Boolean(selectedId),
  });

  const set = (k: keyof Filters) => (e: { target: { value: string } }) => {
    setFilters((f) => ({ ...f, [k]: e.target.value }));
    setPage(1);
  };

  const s = list.data?.summary;
  const total = list.data?.total ?? 0;
  const pages = Math.max(1, Math.ceil(total / 20));

  return (
    <div className="flex flex-col gap-6">
      <h1 className="text-[32px] font-extrabold uppercase tracking-tight">История анализов</h1>

      <div className="grid grid-cols-[repeat(auto-fit,minmax(170px,1fr))] gap-3">
        <Stat label="Анализов за период" value={s ? formatNumber(s.count) : "—"} />
        <Stat
          label="Доля «помогло»"
          value={s && s.feedback_total ? `${Math.round((s.feedback_up / s.feedback_total) * 100)}%` : "—"}
          hint={s ? `из ${formatNumber(s.feedback_total)} оценок` : undefined}
        />
        <Stat
          label="Токены вход / выход"
          value={s ? formatCompact(s.tokens_in) : "—"}
          extra={s ? ` / ${formatCompact(s.tokens_out)}` : undefined}
        />
        <Stat label="Стоимость" value={s ? `$${s.cost_usd.toFixed(2)}` : "—"} hint="оценка по тарифу из .env" />
        <Stat
          label="Ошибки"
          value={s ? `${(s.error_rate * 100).toFixed(1).replace(".", ",")}%` : "—"}
          danger={Boolean(s && s.error_rate > 0.05)}
        />
      </div>

      <form role="search" className="flex flex-wrap items-center gap-2.5" onSubmit={(e) => e.preventDefault()}>
        <label className="relative flex min-w-[220px] flex-1">
          <span className="sr-only">Поиск по ID или ссылке</span>
          <Search className="absolute left-3.5 top-3.5 size-4 text-muted-foreground" aria-hidden="true" />
          <Input className="h-11 pl-10 text-sm" placeholder="Поиск по ID или ссылке" value={filters.q} onChange={set("q")} />
        </label>
        <Select aria-label="Период" className="w-auto" value={filters.period_days} onChange={set("period_days")}>
          <option value="1">Сегодня</option>
          <option value="7">7 дней</option>
          <option value="30">30 дней</option>
          <option value="3650">Всё время</option>
        </Select>
        <Select aria-label="Статус" className="w-auto" value={filters.status} onChange={set("status")}>
          <option value="">Все статусы</option>
          <option value="done">done</option>
          <option value="processing">processing</option>
          <option value="queued">queued</option>
          <option value="failed">failed</option>
        </Select>
        <Select aria-label="Вердикт" className="w-auto" value={filters.verdict} onChange={set("verdict")}>
          <option value="">Все вердикты</option>
          {Object.entries(VERDICT_SHORT).map(([k, v]) => (
            <option key={k} value={k}>
              {v}
            </option>
          ))}
        </Select>
        <Select aria-label="Отзыв" className="w-auto" value={filters.feedback} onChange={set("feedback")}>
          <option value="">Любой отзыв</option>
          <option value="up">Помогло</option>
          <option value="down">Не помогло</option>
          <option value="none">Без отзыва</option>
        </Select>
        <Select aria-label="Версия промпта" className="w-auto" value={filters.prompt_version} onChange={set("prompt_version")}>
          <option value="">Все версии</option>
          {(prompts.data ?? []).map((p) => (
            <option key={p.id} value={p.version}>
              v{p.version}
            </option>
          ))}
        </Select>
      </form>

      <div className="flex flex-col gap-5 xl:flex-row xl:items-start">
        <section aria-label="Список анализов" className="min-w-0 flex-1 overflow-x-auto rounded-xl border border-border bg-white">
          <table className="w-full border-collapse">
            <thead>
              <tr>
                {["ID", "Время", "Товар", "Размер", "Вердикт", "Статус", "Токены", "Ответ", "Отзыв"].map((h) => (
                  <th key={h} className={th}>
                    {h}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {items.map((a) => {
                const on = a.id === selectedId;
                return (
                  <tr key={a.id} className={cn(on ? "bg-ghost shadow-[inset_3px_0_0_var(--primary)]" : "bg-white")}>
                    <td className={td}>
                      <button
                        type="button"
                        onClick={() => setSelected(a.id)}
                        aria-pressed={on}
                        className="flex min-h-11 cursor-pointer items-center font-mono text-[13px] font-medium hover:text-primary"
                      >
                        {shortId(a.id)}
                      </button>
                    </td>
                    <td className={cn(td, "text-muted-foreground")}>{formatDateTime(a.created_at)}</td>
                    <td className={cn(td, "max-w-[240px] truncate")}>
                      {a.marketplace ? `${a.marketplace} · ` : ""}
                      {a.product_label}
                    </td>
                    <td className={cn(td, "font-bold")}>{a.recommended_size ?? "—"}</td>
                    <td className={td}>
                      {a.verdict ? <span className={cn(chip, VERDICT_CLASS[a.verdict])}>{VERDICT_SHORT[a.verdict]}</span> : "—"}
                    </td>
                    <td className={td}>
                      <span className={cn(chip, STATUS_CLASS[a.status])}>{a.status}</span>
                      {a.cached && <span className="ml-1.5 text-xs text-muted-foreground">кеш</span>}
                    </td>
                    <td className={cn(td, "font-mono text-[13px]")}>
                      {a.tokens_in ? `${formatNumber(a.tokens_in)} / ${formatNumber(a.tokens_out)}` : "—"}
                    </td>
                    <td className={cn(td, "font-mono text-[13px]")}>
                      {a.latency_ms !== null ? `${(a.latency_ms / 1000).toFixed(1).replace(".", ",")} с` : "—"}
                    </td>
                    <td className={td}>{a.feedback === "up" ? "Помогло" : a.feedback === "down" ? "Не помогло" : "—"}</td>
                  </tr>
                );
              })}
              {!items.length && (
                <tr>
                  <td colSpan={9} className="px-4 py-12 text-center text-sm text-muted-foreground">
                    {list.isLoading ? "Загрузка…" : "Ничего не найдено"}
                  </td>
                </tr>
              )}
            </tbody>
          </table>
          <div className="flex items-center justify-between px-4 py-3 text-[13px] text-muted-foreground">
            <span>
              {total ? `${(page - 1) * 20 + 1}–${Math.min(page * 20, total)} из ${formatNumber(total)}` : "0"}
            </span>
            <div className="flex gap-1.5">
              <Button size="sm" variant="ghost" disabled={page <= 1} onClick={() => setPage(page - 1)}>
                Назад
              </Button>
              <Button size="sm" variant="ghost" disabled={page >= pages} onClick={() => setPage(page + 1)}>
                Вперёд
              </Button>
            </div>
          </div>
        </section>

        <aside aria-label="Карточка анализа" className="flex min-w-0 flex-col gap-[18px] rounded-xl border border-border bg-white p-[22px] xl:w-[400px] xl:shrink-0">
          {!selectedId ? (
            <span className="text-sm text-muted-foreground">Выберите анализ в таблице</span>
          ) : !detail.data ? (
            <Loader2 className="mx-auto size-5 animate-spin text-muted-foreground" aria-label="Загрузка" />
          ) : (
            <>
              <div className="flex items-center justify-between gap-3">
                <span className="font-mono text-[15px] font-medium">{shortId(detail.data.id)}</span>
                <span className={cn(chip, STATUS_CLASS[detail.data.status])}>{detail.data.status}</span>
              </div>
              <dl className="grid grid-cols-2 gap-x-4 gap-y-3 text-[13px]">
                <Meta label="Промпт" value={detail.data.prompt_version ? `fit_analysis v${detail.data.prompt_version}` : "—"} />
                <Meta label="Модель" value={detail.data.model} />
                <Meta label="Токены" value={`${formatNumber(detail.data.tokens_in)} / ${formatNumber(detail.data.tokens_out)}`} />
                <Meta
                  label="Время ответа"
                  value={detail.data.latency_ms !== null ? `${(detail.data.latency_ms / 1000).toFixed(1)} с` : "—"}
                />
              </dl>
              <div className="flex flex-col gap-2">
                <h3 className="text-[13px] font-bold uppercase tracking-wide">Запрос</h3>
                <pre className="whitespace-pre-wrap rounded-lg bg-surface p-3 font-sans text-[13px] leading-relaxed text-body-2">
                  {requestText(detail.data.product, detail.data.buyer)}
                </pre>
              </div>
              {detail.data.error && (
                <div className="flex flex-col gap-2">
                  <h3 className="text-[13px] font-bold uppercase tracking-wide">Ошибка</h3>
                  <pre className="whitespace-pre-wrap rounded-lg bg-fit-tight-bg p-3 font-mono text-xs text-fit-tight-fg">
                    {detail.data.error}
                  </pre>
                </div>
              )}
              <div className="flex flex-col gap-2">
                <h3 className="text-[13px] font-bold uppercase tracking-wide">Ответ (result_json)</h3>
                <pre className="max-h-[360px] overflow-auto whitespace-pre-wrap rounded-lg bg-footer p-3.5 font-mono text-xs leading-relaxed text-[#E8E8E0]">
                  {detail.data.result_json ? JSON.stringify(detail.data.result_json, null, 2) : "—"}
                </pre>
              </div>
              <div className="flex flex-wrap gap-2">
                <Button asChild size="sm" variant="ghost" className="h-10">
                  <Link href={`/result/${detail.data.id}`} target="_blank" className="no-underline">
                    Открыть результат
                  </Link>
                </Button>
                <Button asChild size="sm" variant="ghost" className="h-10">
                  <Link href={`/admin/prompts?analysis=${detail.data.id}`} className="no-underline">
                    Прогнать на черновике
                  </Link>
                </Button>
              </div>
            </>
          )}
        </aside>
      </div>
    </div>
  );
}

function Stat({
  label,
  value,
  extra,
  hint,
  danger,
}: {
  label: string;
  value: string;
  extra?: string;
  hint?: string;
  danger?: boolean;
}) {
  return (
    <div className="flex flex-col gap-1.5 rounded-xl border border-border bg-white px-5 py-[18px]">
      <span className="text-[13px] text-muted-foreground">{label}</span>
      <span className={cn("text-[30px] font-extrabold leading-tight", danger && "text-fit-tight-fg")}>
        {value}
        {extra && <span className="text-lg font-semibold text-muted-foreground">{extra}</span>}
      </span>
      {hint && <span className="text-xs text-muted-foreground">{hint}</span>}
    </div>
  );
}

function Meta({ label, value }: { label: string; value: string }) {
  return (
    <div className="flex flex-col gap-0.5">
      <dt className="text-muted-foreground">{label}</dt>
      <dd className="font-semibold">{value}</dd>
    </div>
  );
}

function requestText(product: Record<string, unknown>, buyer: Record<string, unknown>): string {
  const v = (x: unknown) => (x === null || x === undefined || x === "" ? "—" : String(x));
  return [
    `Товар: ${v(product.marketplace)} · скринов ${v(product.screens_count)}`,
    product.source_url ? `Ссылка: ${String(product.source_url)}` : null,
    product.garment_type
      ? `Тип вещи: ${GARMENT_TYPE_LABEL[product.garment_type as GarmentType] ?? String(product.garment_type)}`
      : null,
    product.size_text ? `Размеры: ${String(product.size_text)}` : null,
    product.characteristics ? `Характеристики: ${String(product.characteristics)}` : null,
    product.details ? `Детали: ${String(product.details)}` : null,
    "",
    `Покупатель: ${v(buyer.height_cm)} см · ${v(buyer.weight_kg)} кг`,
    `Обхваты: ${v(buyer.chest)} / ${v(buyer.waist)} / ${v(buyer.hips)}`,
    `Ширина плеч: ${v(buyer.shoulders)}`,
    `Длина рукава: ${v(buyer.sleeve_length)}`,
    `По шву / бедро / шея: ${v(buyer.inseam)} / ${v(buyer.thigh)} / ${v(buyer.neck)}`,
    `Стопа, длина / ширина: ${v(buyer.foot_length)} / ${v(buyer.foot_width)}`,
    buyer.reference_item ? `Хорошо сидит: ${String(buyer.reference_item)}` : null,
    `Пол: ${buyer.gender ? (GENDER_LABEL[buyer.gender as Gender] ?? String(buyer.gender)) : "—"}`,
    `Тип фигуры: ${buyer.body_type ? bodyTypeLabel(buyer.body_type as BodyType, buyer.gender as Gender | null) : "—"}`,
    `Обычно: ${v(buyer.usual_size)} · посадка: ${v(buyer.fit_preference)}`,
    buyer.description ? `Пожелания: ${String(buyer.description)}` : null,
    `Фото: ${v(buyer.photos_count)}${buyer.consent ? " (согласие есть)" : ""}`,
  ]
    .filter((l) => l !== null)
    .join("\n");
}
