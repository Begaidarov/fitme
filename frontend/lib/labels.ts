import type { Confidence, FitPreference, Verdict, Zone, ZoneStatus } from "./types";

export const VERDICT_LABEL: Record<Verdict, string> = {
  fits: "Подойдёт",
  fits_with_caveats: "Подойдёт, с оговоркой",
  not_recommended: "Не рекомендуем",
  insufficient_data: "Мало данных",
};

export const VERDICT_SHORT: Record<Verdict, string> = {
  fits: "Подойдёт",
  fits_with_caveats: "С оговоркой",
  not_recommended: "Не рекомендуем",
  insufficient_data: "Мало данных",
};

export const CONFIDENCE_LABEL: Record<Confidence, string> = {
  high: "высокая",
  medium: "средняя",
  low: "низкая",
};

export const ZONE_STATUS_LABEL: Record<ZoneStatus, string> = {
  perfect: "В самый раз",
  tight: "Впритык",
  loose: "Свободно",
  unknown: "Нет данных",
};

/** Tailwind classes for status chips (tokens from docs/design/tokens.md). */
export const ZONE_STATUS_CLASS: Record<ZoneStatus, string> = {
  perfect: "bg-fit-perfect-bg text-fit-perfect-fg",
  tight: "bg-fit-tight-bg text-fit-tight-fg",
  loose: "bg-fit-loose-bg text-fit-loose-fg",
  unknown: "bg-fit-unknown-bg text-fit-unknown-fg",
};

export const VERDICT_CLASS: Record<Verdict, string> = {
  fits: "bg-fit-perfect-bg text-fit-perfect-fg",
  fits_with_caveats: "bg-[#FBEBD9] text-[#7A4205]",
  not_recommended: "bg-fit-tight-bg text-fit-tight-fg",
  insufficient_data: "bg-fit-unknown-bg text-fit-unknown-fg",
};

/** Marker position on the tight | perfect | loose scale, %. */
export const ZONE_MARKER: Record<ZoneStatus, number | null> = {
  tight: 18,
  perfect: 50,
  loose: 76,
  unknown: null,
};

export const ZONE_ORDER: Zone[] = ["плечи", "грудь", "талия", "бёдра", "длина", "рукав"];

export const FIT_PREFERENCES: { value: FitPreference; label: string }[] = [
  { value: "tight", label: "облегающе" },
  { value: "regular", label: "по фигуре" },
  { value: "loose", label: "свободно" },
  { value: "oversize", label: "oversize" },
];

export const FIT_PREFERENCE_LABEL: Record<FitPreference, string> = Object.fromEntries(
  FIT_PREFERENCES.map((f) => [f.value, f.label]),
) as Record<FitPreference, string>;

export function shortId(id: string): string {
  return `#${id.replace(/-/g, "").slice(0, 6).toUpperCase()}`;
}
