"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Loader2, Play } from "lucide-react";
import { useEffect, useMemo, useRef, useState } from "react";

import { Button } from "@/components/ui/button";
import { FieldError, Input, Label, Select } from "@/components/ui/field";
import { api, ApiError } from "@/lib/api";
import { diffLines } from "@/lib/diff";
import { CONFIDENCE_LABEL, VERDICT_LABEL } from "@/lib/labels";
import type { Prompt, PromptTestOut } from "@/lib/types";
import { cn, formatDateTime, formatNumber } from "@/lib/utils";

const VARIABLES = [
  "product.source_url",
  "product.size_text",
  "product.characteristics",
  "product.details",
  "product.screens_count",
  "product.garment_type",
  "buyer.height_cm",
  "buyer.weight_kg",
  "buyer.chest",
  "buyer.waist",
  "buyer.hips",
  "buyer.shoulders",
  "buyer.sleeve_length",
  "buyer.inseam",
  "buyer.thigh",
  "buyer.neck",
  "buyer.foot_length",
  "buyer.foot_width",
  "buyer.reference_item",
  "buyer.gender",
  "buyer.body_type",
  "buyer.usual_size",
  "buyer.fit_preference",
  "buyer.description",
  "buyer.photos_count",
];

const codeArea =
  "w-full resize-y rounded-md border border-input bg-[#FBFBF9] px-4 py-3.5 font-mono text-[13px] leading-[1.65] focus-visible:border-primary";

type Draft = { system_prompt: string; user_template: string; comment: string };

export default function PromptsPage() {
  const qc = useQueryClient();
  const prompts = useQuery({ queryKey: ["admin", "prompts"], queryFn: api.admin.prompts });
  const cases = useQuery({ queryKey: ["admin", "cases"], queryFn: api.admin.cases });

  const [selectedId, setSelectedId] = useState<number | null>(null);
  const [tab, setTab] = useState<"edit" | "diff">("edit");
  const [draft, setDraft] = useState<Draft | null>(null);
  const [source, setSource] = useState<string>("");
  const [testResult, setTestResult] = useState<PromptTestOut | null>(null);
  const [error, setError] = useState<string>();
  const userRef = useRef<HTMLTextAreaElement>(null);

  const list = prompts.data ?? [];
  const active = list.find((p) => p.is_active) ?? list[0];
  const selected = list.find((p) => p.id === selectedId) ?? active;
  const nextVersion = (list[0]?.version ?? 0) + 1;

  useEffect(() => {
    if (selected && draft === null) {
      setDraft({ system_prompt: selected.system_prompt, user_template: selected.user_template, comment: "" });
    }
  }, [selected, draft]);

  // /admin/prompts?analysis=<id> — "Прогнать на черновике" from the history page.
  useEffect(() => {
    const id = new URLSearchParams(window.location.search).get("analysis");
    if (id) setSource(`analysis:${id}`);
  }, []);

  useEffect(() => {
    if (!source && cases.data?.[0]) setSource(`case:${cases.data[0].name}`);
  }, [cases.data, source]);

  const dirty =
    !!draft && !!selected &&
    (draft.system_prompt !== selected.system_prompt || draft.user_template !== selected.user_template);

  const pick = (p: Prompt) => {
    setSelectedId(p.id);
    setDraft({ system_prompt: p.system_prompt, user_template: p.user_template, comment: "" });
    setTestResult(null);
    setError(undefined);
  };

  const save = useMutation({
    mutationFn: () =>
      api.admin.createPrompt({
        system_prompt: draft!.system_prompt,
        user_template: draft!.user_template,
        comment: draft!.comment || undefined,
      }),
    onSuccess: async (p) => {
      await qc.invalidateQueries({ queryKey: ["admin", "prompts"] });
      pick(p);
    },
    onError: (e) => setError(e instanceof ApiError ? e.message : "Не удалось сохранить"),
  });

  const activate = useMutation({
    mutationFn: (id: number) => api.admin.activatePrompt(id),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["admin", "prompts"] }),
    onError: (e) => setError(e instanceof ApiError ? e.message : "Не удалось активировать"),
  });

  const test = useMutation({
    mutationFn: () => {
      const [kind, value] = [source.slice(0, source.indexOf(":")), source.slice(source.indexOf(":") + 1)];
      return api.admin.testPrompt({
        system_prompt: draft!.system_prompt,
        user_template: draft!.user_template,
        ...(kind === "case" ? { case_name: value } : { analysis_id: value }),
      });
    },
    onMutate: () => {
      setTestResult(null);
      setError(undefined);
    },
    onSuccess: setTestResult,
    onError: (e) => setError(e instanceof ApiError ? e.message : "Тестовый прогон не удался"),
  });

  const insertVar = (name: string) => {
    const el = userRef.current;
    if (!el || !draft) return;
    const token = `{{ ${name} }}`;
    const start = el.selectionStart ?? draft.user_template.length;
    const end = el.selectionEnd ?? start;
    const value = draft.user_template.slice(0, start) + token + draft.user_template.slice(end);
    setDraft({ ...draft, user_template: value });
    requestAnimationFrame(() => {
      el.focus();
      el.setSelectionRange(start + token.length, start + token.length);
    });
  };

  const diffs = useMemo(() => {
    if (!draft || !active) return null;
    return {
      system: diffLines(active.system_prompt, draft.system_prompt),
      user: diffLines(active.user_template, draft.user_template),
    };
  }, [draft, active]);

  if (prompts.isLoading || !draft || !selected) {
    return <Loader2 className="mx-auto mt-20 size-6 animate-spin text-muted-foreground" aria-label="Загрузка" />;
  }

  const editingLabel = dirty ? `v${nextVersion}` : `v${selected.version}`;

  return (
    <div className="flex flex-col gap-6">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div className="flex flex-col gap-1.5">
          <span className="font-mono text-[13px] text-muted-foreground">key: fit_analysis</span>
          <h1 className="text-[32px] font-extrabold uppercase tracking-tight">Промпты</h1>
        </div>
        <div role="tablist" aria-label="Режим" className="flex rounded-lg bg-border p-1">
          {(
            [
              ["edit", "Редактор"],
              ["diff", `Сравнить ${editingLabel} ↔ v${active?.version ?? 1}`],
            ] as const
          ).map(([key, label]) => (
            <button
              key={key}
              type="button"
              role="tab"
              aria-selected={tab === key}
              onClick={() => setTab(key)}
              className={cn(
                "h-9 cursor-pointer rounded-md px-4 text-[13px] font-semibold",
                tab === key ? "bg-white shadow-sm" : "text-[#55554F]",
              )}
            >
              {label}
            </button>
          ))}
        </div>
      </div>

      <div className="flex flex-col gap-6 xl:flex-row xl:items-start">
        <section aria-label="Версии" className="overflow-hidden rounded-xl border border-border bg-white xl:w-[300px] xl:shrink-0">
          <div className="flex items-center justify-between border-b border-border px-[18px] py-4">
            <h2 className="text-sm font-bold uppercase tracking-wide">Версии</h2>
            <span className="text-xs text-muted-foreground">{list.length}</span>
          </div>
          <ul className="flex max-h-[480px] flex-col overflow-y-auto p-1.5">
            {list.map((p) => (
              <li key={p.id}>
                <button
                  type="button"
                  onClick={() => pick(p)}
                  className={cn(
                    "flex w-full cursor-pointer flex-col items-start gap-1 rounded-lg border p-3 text-left",
                    p.id === selected.id ? "border-foreground bg-ghost" : "border-transparent hover:bg-surface",
                  )}
                >
                  <span className="flex w-full items-center justify-between gap-2">
                    <span className="text-[15px] font-bold">v{p.version}</span>
                    {p.is_active && (
                      <span className="rounded-full bg-fit-perfect-bg px-2 py-0.5 text-[11px] font-bold text-fit-perfect-fg">
                        Активна
                      </span>
                    )}
                  </span>
                  {p.comment && <span className="text-[13px] text-body-2">{p.comment}</span>}
                  <span className="text-xs text-muted-foreground">
                    {formatDateTime(p.created_at)} · {p.created_by ?? "—"}
                  </span>
                </button>
              </li>
            ))}
          </ul>
        </section>

        {tab === "edit" ? (
          <section aria-label="Редактор версии" className="flex min-w-0 flex-1 flex-col gap-5 rounded-xl border border-border bg-white p-6">
            <div className="flex flex-wrap items-center gap-3">
              <span className="text-lg font-extrabold">{editingLabel}</span>
              {dirty ? (
                <>
                  <span className="rounded-full bg-muted px-2.5 py-1 text-xs font-bold text-[#55554F]">Черновик</span>
                  <span className="text-[13px] text-muted-foreground">на основе v{selected.version} · ещё не сохранена</span>
                </>
              ) : selected.is_active ? (
                <span className="rounded-full bg-fit-perfect-bg px-2.5 py-1 text-xs font-bold text-fit-perfect-fg">Активна</span>
              ) : null}
            </div>

            <div>
              <Label htmlFor="p-comment">Комментарий к версии</Label>
              <Input
                id="p-comment"
                className="h-11 text-sm"
                value={draft.comment}
                maxLength={500}
                placeholder="Что изменили и зачем"
                onChange={(e) => setDraft({ ...draft, comment: e.target.value })}
              />
            </div>
            <div>
              <Label htmlFor="p-system">System prompt</Label>
              <textarea
                id="p-system"
                rows={12}
                className={codeArea}
                value={draft.system_prompt}
                onChange={(e) => setDraft({ ...draft, system_prompt: e.target.value })}
              />
            </div>
            <div>
              <Label htmlFor="p-user">
                User template <span className="font-normal text-muted-foreground">(Jinja2)</span>
              </Label>
              <textarea
                id="p-user"
                ref={userRef}
                rows={10}
                className={codeArea}
                value={draft.user_template}
                onChange={(e) => setDraft({ ...draft, user_template: e.target.value })}
              />
              <div className="mt-2.5 flex flex-wrap items-center gap-1.5">
                <span className="mr-1 text-xs text-muted-foreground">Переменные:</span>
                {VARIABLES.map((v) => (
                  <button
                    key={v}
                    type="button"
                    onClick={() => insertVar(v)}
                    className="min-h-7 cursor-pointer rounded border border-[#E0E0DA] bg-surface px-2 py-1 font-mono text-xs hover:border-foreground"
                  >
                    {v}
                  </button>
                ))}
              </div>
            </div>

            <FieldError message={error} />

            <div className="flex flex-wrap items-center gap-2.5 border-t border-border pt-4">
              <Button variant="dark" disabled={!dirty || save.isPending} onClick={() => save.mutate()}>
                {save.isPending && <Loader2 className="size-4 animate-spin" aria-hidden="true" />}
                Сохранить как v{nextVersion}
              </Button>
              <Select
                aria-label="Данные для тестового прогона"
                value={source}
                onChange={(e) => setSource(e.target.value)}
                className="w-auto max-w-[260px]"
              >
                <option value="" disabled>
                  Выберите кейс
                </option>
                {(cases.data ?? []).map((c) => (
                  <option key={c.name} value={`case:${c.name}`}>
                    Кейс: {c.name}
                  </option>
                ))}
                {source.startsWith("analysis:") && <option value={source}>Анализ из истории</option>}
              </Select>
              <Button variant="ghost" disabled={!source || test.isPending} onClick={() => test.mutate()}>
                {test.isPending ? (
                  <Loader2 className="size-4 animate-spin" aria-hidden="true" />
                ) : (
                  <Play className="size-4" aria-hidden="true" />
                )}
                Тестовый прогон
              </Button>
              <div className="flex-1" />
              <Button
                disabled={selected.is_active || dirty || activate.isPending}
                onClick={() => activate.mutate(selected.id)}
                title={dirty ? "Сначала сохраните версию" : undefined}
              >
                {selected.is_active ? "Активна" : `Активировать v${selected.version}`}
              </Button>
            </div>

            {testResult && <TestResultPanel result={testResult} source={source} />}
          </section>
        ) : (
          <section aria-label="Сравнение версий" className="min-w-0 flex-1 overflow-hidden rounded-xl border border-border bg-white">
            {diffs && (
              <>
                <DiffBlock title="System prompt" lines={diffs.system} />
                <DiffBlock title="User template" lines={diffs.user} />
              </>
            )}
          </section>
        )}
      </div>
    </div>
  );
}

function DiffBlock({ title, lines }: { title: string; lines: ReturnType<typeof diffLines> }) {
  const added = lines.filter((l) => l.kind === "add").length;
  const removed = lines.filter((l) => l.kind === "del").length;
  return (
    <div className="border-b border-border last:border-b-0">
      <div className="flex justify-between border-b border-border px-[18px] py-3.5 text-sm">
        <span className="font-bold">{title}</span>
        <span className="text-muted-foreground">
          {added || removed ? `+${added} −${removed} строк` : "без изменений"}
        </span>
      </div>
      <pre className="overflow-x-auto py-2.5 font-mono text-xs leading-[1.7]">
        {lines.map((l, i) => (
          <div
            key={i}
            className={cn(
              "whitespace-pre-wrap px-[18px] py-0.5",
              l.kind === "add" && "bg-fit-perfect-bg text-[#1D4626]",
              l.kind === "del" && "bg-fit-tight-bg text-[#7A2905]",
            )}
          >
            {l.kind === "add" ? "+ " : l.kind === "del" ? "− " : "  "}
            {l.text || " "}
          </div>
        ))}
      </pre>
    </div>
  );
}

function TestResultPanel({ result, source }: { result: PromptTestOut; source: string }) {
  const r = result.result;
  return (
    <div className="flex flex-col gap-3 rounded-[10px] bg-surface p-[18px]">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <span className="text-sm font-bold">Тестовый прогон · {source.replace(/^case:/, "кейс ").replace(/^analysis:/, "анализ ")}</span>
        <span className="text-xs text-muted-foreground">
          без активации · {(result.latency_ms / 1000).toFixed(1)} с · {formatNumber(result.tokens_in)} /{" "}
          {formatNumber(result.tokens_out)} токенов
        </span>
      </div>
      {r ? (
        <div className="flex flex-wrap gap-2">
          <span className="rounded-full bg-secondary px-2.5 py-1 text-xs font-bold text-white">
            Размер {r.recommended_size ?? "—"}
          </span>
          {result.expected_size && (
            <span
              className={cn(
                "rounded-full px-2.5 py-1 text-xs font-bold",
                result.size_matched ? "bg-fit-perfect-bg text-fit-perfect-fg" : "bg-fit-tight-bg text-fit-tight-fg",
              )}
            >
              Ожидалось {result.expected_size} — {result.size_matched ? "совпало" : "не совпало"}
            </span>
          )}
          <span className="rounded-full border border-input px-2.5 py-1 text-xs font-semibold">
            {VERDICT_LABEL[r.verdict]} · {CONFIDENCE_LABEL[r.confidence]}
          </span>
        </div>
      ) : (
        <FieldError message={result.error ?? "Нет ответа"} />
      )}
      {r && (
        <pre className="max-h-[320px] overflow-auto whitespace-pre-wrap rounded-md border border-border bg-white p-3 font-mono text-xs leading-relaxed text-body-2">
          {JSON.stringify(r, null, 2)}
        </pre>
      )}
    </div>
  );
}
