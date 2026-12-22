import type { BodyType, Gender } from "./types";

type Girths = {
  chest: number | null;
  waist: number | null;
  hips: number | null;
};

/**
 * Body type from the girths the buyer typed in (cm), or null when they are not enough.
 *
 * Women: bust, waist and hips are needed. Men: chest and waist; hips only tell
 * the "triangle" (pear) apart. Thresholds follow the usual stylist rules of thumb:
 * bust and hips within 5 cm count as balanced, a waist at 90 % of the wider of
 * them has no waistline.
 */
export function detectBodyType(gender: Gender | "", m: Girths): BodyType | null {
  const { chest, waist, hips } = m;
  if (!gender || !chest || !waist) return null;

  if (gender === "female") {
    if (!hips) return null;
    const widest = Math.max(chest, hips);
    if (waist >= widest * 0.9) return "apple";
    if (hips - chest > 5) return "pear";
    if (chest - hips > 5) return "inverted_triangle";
    if (waist <= widest * 0.75) return "hourglass";
    return "rectangle";
  }

  if (waist >= chest * 0.97) return "apple"; // "Овал"
  if (hips && hips - chest >= 3) return "pear"; // "Треугольник"
  const drop = chest - waist;
  if (drop >= 20) return "inverted_triangle";
  if (drop >= 10) return "trapezoid";
  return "rectangle";
}
