import type {
  BodyType,
  Confidence,
  FitPreference,
  GarmentType,
  Gender,
  Measure,
  Verdict,
  Zone,
  ZoneStatus,
} from "./types";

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

/** Status chips, monochrome: fill = good, outline = tight / loose, grey = unknown. */
export const ZONE_STATUS_CLASS: Record<ZoneStatus, string> = {
  perfect: "border border-foreground bg-fit-perfect-bg text-fit-perfect-fg",
  tight: "border border-foreground bg-fit-tight-bg text-fit-tight-fg",
  loose: "border border-dashed border-foreground bg-fit-loose-bg text-fit-loose-fg",
  unknown: "border border-transparent bg-fit-unknown-bg text-fit-unknown-fg",
};

export const VERDICT_CLASS: Record<Verdict, string> = {
  fits: "border border-foreground bg-fit-perfect-bg text-fit-perfect-fg",
  fits_with_caveats: "border border-foreground bg-white text-foreground",
  not_recommended: "border border-dashed border-foreground bg-white text-foreground",
  insufficient_data: "border border-transparent bg-fit-unknown-bg text-fit-unknown-fg",
};

/** Marker position on the tight | perfect | loose scale, %. */
export const ZONE_MARKER: Record<ZoneStatus, number | null> = {
  tight: 18,
  perfect: 50,
  loose: 76,
  unknown: null,
};

export const ZONE_ORDER: Zone[] = [
  "плечи", "грудь", "талия", "бёдра", "длина", "рукав", "стопа", "полнота",
];

export const FIT_PREFERENCES: { value: FitPreference; label: string }[] = [
  { value: "tight", label: "облегающе" },
  { value: "regular", label: "по фигуре" },
  { value: "loose", label: "свободно" },
  { value: "oversize", label: "oversize" },
];

export const FIT_PREFERENCE_LABEL: Record<FitPreference, string> = Object.fromEntries(
  FIT_PREFERENCES.map((f) => [f.value, f.label]),
) as Record<FitPreference, string>;

export const GARMENT_TYPES: { value: GarmentType; label: string; hint: string }[] = [
  { value: "top", label: "Верх", hint: "футболка, рубашка, свитер, куртка" },
  { value: "bottom", label: "Низ", hint: "брюки, джинсы, юбка, шорты" },
  { value: "full", label: "Платье, костюм", hint: "платье, комбинезон, костюм" },
  { value: "shoes", label: "Обувь", hint: "кроссовки, туфли, ботинки, сапоги" },
];

export const GARMENT_TYPE_LABEL: Record<GarmentType, string> = Object.fromEntries(
  GARMENT_TYPES.map((g) => [g.value, g.label]),
) as Record<GarmentType, string>;

export const MEASURE_LABEL: Record<Measure, string> = {
  chest: "Грудь",
  waist: "Талия",
  hips: "Бёдра",
  shoulders: "Ширина плеч",
  sleeve_length: "Длина рукава",
  inseam: "Длина ног по шву",
  thigh: "Обхват бедра",
  neck: "Обхват шеи",
  foot_length: "Длина стопы",
  foot_width: "Ширина стопы",
};

export const ALL_MEASURES: Measure[] = [
  "chest", "waist", "hips", "shoulders", "sleeve_length", "inseam", "thigh", "neck",
  "foot_length", "foot_width",
];

/** Measurements in centimetres with one decimal (half a centimetre is a shoe size). */
export const DECIMAL_MEASURES: ReadonlySet<Measure> = new Set(["foot_length", "foot_width"]);

/** Buyer measurements that matter for each garment type; the basic five when it is unknown. */
export const MEASURES_BY_TYPE: Record<GarmentType | "", Measure[]> = {
  top: ["chest", "waist", "shoulders", "sleeve_length", "neck"],
  bottom: ["waist", "hips", "inseam", "thigh"],
  full: ["chest", "waist", "hips", "shoulders", "sleeve_length"],
  shoes: ["foot_length", "foot_width"],
  "": ["chest", "waist", "hips", "shoulders", "sleeve_length"],
};

const cache = new Map<string, Measure[]>();

/** Measurements to ask for; neck (shirt collars) only for men. Stable array per input. */
export function measuresFor(type: GarmentType | "", gender: Gender | ""): Measure[] {
  const key = `${type}|${gender}`;
  let list = cache.get(key);
  if (!list) {
    list = MEASURES_BY_TYPE[type].filter((m) => m !== "neck" || gender === "male");
    cache.set(key, list);
  }
  return list;
}

export const GENDERS: { value: Gender; label: string }[] = [
  { value: "female", label: "Женский" },
  { value: "male", label: "Мужской" },
];

export const GENDER_LABEL: Record<Gender, string> = { female: "Женский", male: "Мужской" };

/** Body types per gender, in the order of the illustration (public/body-types/). */
export const BODY_TYPES: Record<Gender, { value: BodyType; label: string }[]> = {
  female: [
    { value: "inverted_triangle", label: "Перевёрнутый треугольник" },
    { value: "rectangle", label: "Прямоугольник" },
    { value: "hourglass", label: "Песочные часы" },
    { value: "apple", label: "Яблоко" },
    { value: "pear", label: "Груша" },
  ],
  male: [
    { value: "inverted_triangle", label: "Перевёрнутый треугольник" },
    { value: "rectangle", label: "Прямоугольник" },
    { value: "trapezoid", label: "Трапеция" },
    { value: "apple", label: "Овал" },
    { value: "pear", label: "Треугольник" },
  ],
};

export function bodyTypeLabel(type: BodyType, gender?: Gender | null): string {
  const list = gender ? BODY_TYPES[gender] : [...BODY_TYPES.female, ...BODY_TYPES.male];
  return list.find((b) => b.value === type)?.label ?? type;
}

export function bodyTypeImage(type: BodyType, gender: Gender): string {
  return `/body-types/${gender}-${type}.webp`;
}

export function shortId(id: string): string {
  return `#${id.replace(/-/g, "").slice(0, 6).toUpperCase()}`;
}
