// Mirrors backend Pydantic schemas. Regenerate exact types with `npm run gen:api`
// (writes lib/api-schema.d.ts) when the API changes.

export type Zone =
  | "плечи"
  | "грудь"
  | "талия"
  | "бёдра"
  | "длина"
  | "рукав"
  | "стопа"
  | "полнота";
export type ZoneStatus = "loose" | "perfect" | "tight" | "unknown";
export type Verdict = "fits" | "fits_with_caveats" | "not_recommended" | "insufficient_data";
export type Confidence = "high" | "medium" | "low";
export type FitPreference = "tight" | "regular" | "loose" | "oversize";
export type AnalysisStatus = "queued" | "processing" | "done" | "failed";
export type GarmentType = "top" | "bottom" | "full" | "shoes";
export type Gender = "female" | "male";
export type BodyType =
  | "hourglass"
  | "trapezoid"
  | "rectangle"
  | "pear"
  | "inverted_triangle"
  | "apple";
export type Measure =
  | "chest"
  | "waist"
  | "hips"
  | "shoulders"
  | "sleeve_length"
  | "inseam"
  | "thigh"
  | "neck"
  | "foot_length"
  | "foot_width";

/** Product import status: ok / partial = the card was read; the rest = screenshots needed. */
export type ImportStatus =
  | "ok"
  | "partial"
  | "blocked"
  | "not_found"
  | "unsupported"
  | "invalid_url"
  | "throttled"
  | "error";

export interface ProductPreview {
  title: string | null;
  garment_type: GarmentType | null;
  status?: ImportStatus | null;
  message?: string | null;
  sizes?: string[];
  size_table?: boolean;
}

export interface ZoneFit {
  zone: Zone;
  status: ZoneStatus;
  note?: string | null;
}

export interface FitResult {
  recommended_size: string | null;
  alternative_size: string | null;
  alternative_reason: string | null;
  confidence: Confidence;
  verdict: Verdict;
  fit_by_zone: ZoneFit[];
  size_chart_extracted: Record<string, unknown> | null;
  explanation: string;
  style_tips: string[];
  missing_data: string[];
  size_looks?: SizeLook[];
}

export interface SizeLook {
  size: string;
  summary: string;
  look: string;
}

export interface PublicConfig {
  max_screens: number;
  max_photos: number;
  required_fields: string[];
  photo_retention_days: number;
  max_upload_mb: number;
  try_on_enabled?: boolean;
  try_on_provider?: "openai" | "gemini" | null;
}

export interface TryOnSize {
  size: string;
  summary: string;
}

export interface TryOn {
  id: string;
  status: AnalysisStatus;
  size: string;
  fit_summary: string | null;
  image_url: string | null;
  error: string | null;
}

export interface UploadOut {
  id: string;
  kind: "product_screen" | "buyer_photo";
  width: number;
  height: number;
  size: number;
}

export interface AnalysisCreate {
  product: {
    source_url?: string | null;
    screen_ids: string[];
    size_text?: string | null;
    characteristics: { composition?: string | null; fit?: string | null; length?: string | null };
    details?: string | null;
    garment_type?: GarmentType | null;
  };
  buyer: {
    height_cm: number;
    weight_kg: number;
    chest?: number | null;
    waist?: number | null;
    hips?: number | null;
    shoulders?: number | null;
    sleeve_length?: number | null;
    inseam?: number | null;
    thigh?: number | null;
    neck?: number | null;
    foot_length?: number | null;
    foot_width?: number | null;
    gender?: Gender | null;
    body_type?: BodyType | null;
    usual_size?: string | null;
    reference_item?: string | null;
    fit_preference?: FitPreference | null;
    description?: string | null;
    photo_ids: string[];
    consent: boolean;
  };
}

export interface AnalysisPublic {
  id: string;
  status: AnalysisStatus;
  created_at: string;
  result: FitResult | null;
  error: string | null;
  feedback: "up" | "down" | null;
  product: {
    marketplace: string | null;
    source_url: string | null;
    title: string | null;
    characteristics: string | null;
    screens_count: number;
    garment_type?: GarmentType | null;
  };
  buyer: {
    height_cm: number;
    weight_kg: number;
    chest: number | null;
    waist: number | null;
    hips: number | null;
    shoulders?: number | null;
    sleeve_length?: number | null;
    inseam?: number | null;
    thigh?: number | null;
    neck?: number | null;
    foot_length?: number | null;
    foot_width?: number | null;
    reference_item?: string | null;
    gender?: Gender | null;
    body_type?: BodyType | null;
    usual_size: string | null;
    fit_preference: FitPreference | null;
    photos_count?: number;
  };
  try_on_sizes?: TryOnSize[];
  try_ons?: { id: string; size: string; status: AnalysisStatus }[];
}

// ---- admin ----

export interface AdminMe {
  email: string;
  role: string;
}

export interface Prompt {
  id: number;
  key: string;
  version: number;
  system_prompt: string;
  user_template: string;
  is_active: boolean;
  comment: string | null;
  created_by: string | null;
  created_at: string;
}

export interface PromptTestOut {
  result: FitResult | null;
  error: string | null;
  tokens_in: number;
  tokens_out: number;
  latency_ms: number;
  expected_size: string | null;
  size_matched: boolean | null;
}

export interface TestCase {
  name: string;
  expected_size: string | null;
}

export interface CheckSettings {
  model: string;
  temperature: number;
  max_tokens: number;
  required_fields: string[];
  max_photos: number;
  max_screens: number;
  rate_limit_per_hour: number;
  photo_retention_days: number;
  cache_ttl_seconds: number;
  updated_by: string | null;
  updated_at: string;
}

export interface AnalysisListItem {
  id: string;
  created_at: string;
  marketplace: string | null;
  product_label: string;
  recommended_size: string | null;
  verdict: Verdict | null;
  status: AnalysisStatus;
  tokens_in: number;
  tokens_out: number;
  latency_ms: number | null;
  feedback: "up" | "down" | null;
  prompt_version: number | null;
  cached: boolean;
}

export interface AnalysisList {
  items: AnalysisListItem[];
  total: number;
  page: number;
  page_size: number;
  summary: {
    count: number;
    feedback_up: number;
    feedback_total: number;
    tokens_in: number;
    tokens_out: number;
    cost_usd: number;
    error_rate: number;
  };
}

export interface AnalysisDetail {
  id: string;
  status: AnalysisStatus;
  created_at: string;
  finished_at: string | null;
  model: string;
  prompt_version: number | null;
  tokens_in: number;
  tokens_out: number;
  latency_ms: number | null;
  cached: boolean;
  feedback: string | null;
  error: string | null;
  product: Record<string, unknown>;
  buyer: Record<string, unknown>;
  result_json: FitResult | null;
  result_text: string | null;
}
