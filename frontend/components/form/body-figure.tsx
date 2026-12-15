import { useId } from "react";

import type { BodyType } from "@/lib/types";

type Width = "s" | "b" | "w" | "h";

/**
 * Half-widths (viewBox units, centre x = 60) at shoulders, bust, waist and hips,
 * and which of them get a dashed measuring arrow (what defines the type).
 */
const SHAPES: Record<BodyType, Record<Width, number> & { lines: Width[] }> = {
  hourglass: { s: 25, b: 25, w: 14, h: 27, lines: ["b", "w", "h"] },
  rectangle: { s: 24, b: 23, w: 21, h: 23, lines: ["b", "w", "h"] },
  pear: { s: 19, b: 19, w: 14, h: 30, lines: ["s", "h"] },
  inverted_triangle: { s: 30, b: 26, w: 18, h: 21, lines: ["s", "h"] },
  apple: { s: 23, b: 24, w: 28, h: 25, lines: ["w"] },
};
const LINE_Y: Record<Width, number> = { s: 62, b: 76, w: 106, h: 136 };

const SKIN = "#e6dfd6";
const SUIT = "#2e2f2a"; // --band
const SUIT_ACTIVE = "#c9430b"; // --primary
const LINE = "#f08a5d"; // --primary-on-dark
const LINE_ACTIVE = "#ffffff";

type Pt = [number, number];
const f = (n: number) => n.toFixed(1);
const mirror = (pts: Pt[]): Pt[] => pts.map(([x, y]) => [120 - x, y] as Pt).reverse();

/** Smooth curve through the points (Catmull-Rom → cubic Bézier), starting at pts[0]. */
function smooth(pts: Pt[]): string {
  let d = "";
  for (let i = 0; i < pts.length - 1; i++) {
    const p0 = pts[i - 1] ?? pts[i];
    const p1 = pts[i];
    const p2 = pts[i + 1];
    const p3 = pts[i + 2] ?? p2;
    const c1 = [p1[0] + (p2[0] - p0[0]) / 6, p1[1] + (p2[1] - p0[1]) / 6];
    const c2 = [p2[0] - (p3[0] - p1[0]) / 6, p2[1] - (p3[1] - p1[1]) / 6];
    d += ` C${f(c1[0])},${f(c1[1])} ${f(c2[0])},${f(c2[1])} ${f(p2[0])},${f(p2[1])}`;
  }
  return d;
}

/** Torso and legs as one closed outline (head and arms are drawn separately). */
function bodyPath({ s, b, w, h }: Record<Width, number>): string {
  const at = (dx: number, y: number): Pt => [60 - dx, y];
  const knee = Math.max(11, h * 0.45);
  const outer = [
    at(6, 38), at(6.5, 48), at(s - 6, 54), at(s, 62), at(s - 2, 70), at(b, LINE_Y.b),
    at(w, LINE_Y.w), at(h, LINE_Y.h), at(h - 2, 160), at(knee + 1.5, 205), at(10, 238),
    at(10.5, 248),
  ];
  const inner = [at(4.5, 248), at(5, 238), at(5.5, 205), at(3, 168), at(0, 157)];
  const outerR = mirror(outer);
  const innerR = mirror(inner);
  return (
    `M${f(outer[0][0])},${f(outer[0][1])}${smooth(outer)}` +
    ` L${f(60 - 13)},253 L${f(60 - 4)},253 L${f(inner[0][0])},${f(inner[0][1])}${smooth(inner)}` +
    `${smooth(innerR)} L${f(60 + 4)},253 L${f(60 + 13)},253` +
    ` L${f(outerR[0][0])},${f(outerR[0][1])}${smooth(outerR)} Z`
  );
}

function Arrow({ y, half, color }: { y: number; half: number; color: string }) {
  const x1 = 60 - half + 3;
  const x2 = 60 + half - 3;
  return (
    <g stroke={color} strokeWidth={1.6} fill="none" strokeLinecap="round" strokeLinejoin="round">
      <line x1={x1 + 3} y1={y} x2={x2 - 3} y2={y} strokeDasharray="3 2.2" />
      <path
        d={`M${f(x1 + 4)},${y - 3} L${f(x1)},${y} L${f(x1 + 4)},${y + 3} M${f(x2 - 4)},${y - 3} L${f(x2)},${y} L${f(x2 - 4)},${y + 3}`}
      />
    </g>
  );
}

export function BodyFigure({
  type,
  active = false,
  arrows = true,
  className,
}: {
  type: BodyType;
  active?: boolean;
  /** Measuring arrows; off for the small icon in the form field. */
  arrows?: boolean;
  className?: string;
}) {
  const clip = useId();
  const p = SHAPES[type];
  const body = bodyPath(p);
  const suit = active ? SUIT_ACTIVE : SUIT;
  const hand = Math.max(p.s, p.h) + 6; // arms hang clear of the hips
  const arm = (sg: number) =>
    `M${f(60 + sg * (p.s - 3))},60 Q${f(60 + sg * (p.s + 4))},95 ${f(60 + sg * hand)},148`;
  const half: Record<Width, number> = { s: p.s - 1, b: p.b, w: p.w, h: p.h };
  return (
    // The small icon (no arrows) shows head to mid-thigh, so the silhouette stays readable.
    <svg viewBox={arrows ? "0 0 120 260" : "16 2 88 168"} className={className} aria-hidden="true">
      <defs>
        <clipPath id={clip}>
          <path d={body} />
        </clipPath>
      </defs>
      <g stroke={SKIN} strokeWidth={8.5} strokeLinecap="round" fill="none">
        <path d={arm(-1)} />
        <path d={arm(1)} />
      </g>
      <circle cx={60 - hand} cy={153} r={5} fill={SKIN} />
      <circle cx={60 + hand} cy={153} r={5} fill={SKIN} />
      <ellipse cx={60} cy={22} rx={12.5} ry={16} fill={SKIN} />
      <path d={body} fill={SKIN} />
      <path
        clipPath={`url(#${clip})`}
        fill={suit}
        d={`M${f(60 - p.s + 8)},50 Q60,66 ${f(60 + p.s - 8)},50 L${f(60 + p.s - 3)},70 L120,72 L120,166 L0,166 L0,72 L${f(60 - p.s + 3)},70 Z`}
      />
      {arrows &&
        p.lines.map((k) => (
          <Arrow key={k} y={LINE_Y[k]} half={half[k]} color={active ? LINE_ACTIVE : LINE} />
        ))}
    </svg>
  );
}
