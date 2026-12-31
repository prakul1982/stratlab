import { pct, ratio } from "../../lib/format";
import type { Place } from "../../lib/themeCard";

/** How a figure that places a company reads, in full and on the axis, and how far each scale goes: the theme's card and its picture part by part say them alike. */
export const num = (v: number, d = 1) => v.toLocaleString("en-IN", { maximumFractionDigits: d }).replace("-", "−");
export const SAY: Record<Place, (v: number) => string> = {
  "1M": (v) => pct(v), "3M": (v) => pct(v), "6M": (v) => pct(v), "1Y": (v) => pct(v), "3Y": (v) => pct(v), growth: (v) => pct(v),
  margin: (v) => `${num(v)}%`, net: (v) => `${num(v)}%`, roce: (v) => `${num(v)}%`, high: (v) => (v >= -0.05 ? "at its high" : `${num(-v)}% under`), pe: (v) => `${num(v)}x`, debt: (v) => `${ratio(v)}x`,
};
export const TICK: Record<Place, (v: number) => string> = {
  ...SAY, "1M": (v) => pct(v, 0), "3M": (v) => pct(v, 0), "6M": (v) => pct(v, 0), "1Y": (v) => pct(v, 0), "3Y": (v) => pct(v, 0), growth: (v) => pct(v, 0), margin: (v) => `${num(v, 0)}%`, net: (v) => `${num(v, 0)}%`, roce: (v) => `${num(v, 0)}%`,
  high: (v) => (v === 0 ? "High" : `${num(v, 0)}%`), pe: (v) => `${num(v, 0)}x`, debt: (v) => `${num(v)}x`,
};
export const CAP: Partial<Record<Place, number>> = { "3Y": 600, pe: 200, debt: 5, margin: 100, net: 100, roce: 100 };
