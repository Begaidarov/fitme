import type {
  AdminMe,
  AnalysisCreate,
  AnalysisDetail,
  AnalysisList,
  AnalysisPublic,
  CheckSettings,
  Prompt,
  ProductPreview,
  PromptTestOut,
  PublicConfig,
  TestCase,
  TryOn,
  UploadOut,
} from "./types";

// Empty in production: the frontend and /api live on the same domain behind Caddy.
const API_URL = (process.env.NEXT_PUBLIC_API_URL ?? "").replace(/\/$/, "");

export class ApiError extends Error {
  status: number;
  fieldErrors: Record<string, string>;

  constructor(status: number, message: string, fieldErrors: Record<string, string> = {}) {
    super(message);
    this.status = status;
    this.fieldErrors = fieldErrors;
  }
}

type Detail = string | { loc?: (string | number)[]; msg?: string }[] | undefined;

function parseDetail(status: number, detail: Detail): ApiError {
  if (Array.isArray(detail)) {
    const fields: Record<string, string> = {};
    for (const item of detail) {
      const path = (item.loc ?? []).filter((p) => p !== "body").join(".");
      if (path && item.msg) fields[path] = item.msg.replace(/^Value error, /, "");
    }
    const first = Object.values(fields)[0] ?? "Проверьте заполнение формы";
    return new ApiError(status, first, fields);
  }
  if (typeof detail === "string") return new ApiError(status, detail);
  if (status === 429) return new ApiError(status, "Слишком много запросов. Попробуйте позже.");
  if (status === 413) return new ApiError(status, "Файл слишком большой");
  return new ApiError(status, "Что-то пошло не так. Попробуйте ещё раз.");
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  let res: Response;
  try {
    res = await fetch(`${API_URL}${path}`, {
      credentials: "include",
      ...init,
      headers:
        init.body instanceof FormData
          ? init.headers
          : { "Content-Type": "application/json", ...(init.headers ?? {}) },
    });
  } catch {
    throw new ApiError(0, "Нет связи с сервером. Проверьте интернет.");
  }
  if (!res.ok) {
    let detail: Detail;
    try {
      detail = (await res.json()).detail;
    } catch {
      detail = undefined;
    }
    throw parseDetail(res.status, detail);
  }
  if (res.status === 204) return undefined as T;
  return (await res.json()) as T;
}

const json = (body: unknown) => JSON.stringify(body);

export const api = {
  config: () => request<PublicConfig>("/api/config"),

  upload(file: File, kind: UploadOut["kind"], onProgress?: (pct: number) => void) {
    // XHR instead of fetch: we need upload progress.
    return new Promise<UploadOut>((resolve, reject) => {
      const xhr = new XMLHttpRequest();
      xhr.open("POST", `${API_URL}/api/uploads`);
      xhr.withCredentials = true;
      xhr.upload.onprogress = (e) => {
        if (e.lengthComputable && onProgress) onProgress(Math.round((e.loaded / e.total) * 100));
      };
      xhr.onload = () => {
        let body: { detail?: Detail } & Partial<UploadOut> = {};
        try {
          body = JSON.parse(xhr.responseText);
        } catch {
          /* empty */
        }
        if (xhr.status >= 200 && xhr.status < 300) resolve(body as UploadOut);
        else reject(parseDetail(xhr.status, body.detail));
      };
      xhr.onerror = () => reject(new ApiError(0, "Нет связи с сервером"));
      const form = new FormData();
      form.append("file", file);
      form.append("kind", kind);
      xhr.send(form);
    });
  },

  productPreview: (url: string) =>
    request<ProductPreview>(`/api/product-preview?url=${encodeURIComponent(url)}`),
  createAnalysis: (body: AnalysisCreate) =>
    request<{ id: string; status: string }>("/api/analyses", { method: "POST", body: json(body) }),
  getAnalysis: (id: string) => request<AnalysisPublic>(`/api/analyses/${id}`),
  feedback: (id: string, value: "up" | "down") =>
    request<void>(`/api/analyses/${id}/feedback`, { method: "POST", body: json({ value }) }),
  createTryOn: (analysisId: string, body: { size: string; photo_id?: string; consent: boolean }) =>
    request<{ id: string; status: string }>(`/api/analyses/${analysisId}/try-ons`, {
      method: "POST",
      body: json(body),
    }),
  getTryOn: (id: string) => request<TryOn>(`/api/try-ons/${id}`),
  /** Absolute URL of a same-origin API path (the try-on picture). */
  url: (path: string) => `${API_URL}${path}`,

  admin: {
    login: (email: string, password: string) =>
      request<AdminMe>("/api/admin/login", { method: "POST", body: json({ email, password }) }),
    logout: () => request<void>("/api/admin/logout", { method: "POST" }),
    me: () => request<AdminMe>("/api/admin/me"),
    prompts: () => request<Prompt[]>("/api/admin/prompts"),
    createPrompt: (body: { system_prompt: string; user_template: string; comment?: string }) =>
      request<Prompt>("/api/admin/prompts", { method: "POST", body: json(body) }),
    activatePrompt: (id: number) =>
      request<Prompt>(`/api/admin/prompts/${id}`, {
        method: "PATCH",
        body: json({ is_active: true }),
      }),
    testPrompt: (body: {
      system_prompt: string;
      user_template: string;
      analysis_id?: string;
      case_name?: string;
    }) => request<PromptTestOut>("/api/admin/prompts/test", { method: "POST", body: json(body) }),
    cases: () => request<TestCase[]>("/api/admin/cases"),
    settings: () => request<CheckSettings>("/api/admin/settings"),
    saveSettings: (body: Omit<CheckSettings, "updated_by" | "updated_at">) =>
      request<CheckSettings>("/api/admin/settings", { method: "PUT", body: json(body) }),
    analyses: (params: Record<string, string | number | undefined>) => {
      const qs = new URLSearchParams();
      for (const [k, v] of Object.entries(params)) if (v !== undefined && v !== "") qs.set(k, String(v));
      return request<AnalysisList>(`/api/admin/analyses?${qs.toString()}`);
    },
    analysis: (id: string) => request<AnalysisDetail>(`/api/admin/analyses/${id}`),
  },
};
