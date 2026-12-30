import type { IconName, Tint } from "../components/kit/blocks";

/* What the ITR export page (/money/itr) says from GET /money/itr: its types, and the plain name each schedule has on its box (30 Dec 2026). The server's own title and columns stand
 * inside the box, word for word. */
export type Cell = string | number | null;
export type Sheet = { key: string; title: string; count: number; columns?: string[]; rows?: Cell[][]; notes?: string[] };
export type Glance = { paid: { advance: number; self: number; tds: number; tcs: number }; interest: number; fee: number; who: { resident: boolean; age: "below60" | "60to79" | "80plus"; regime: "new" | "old"; saved: boolean };
  due: { date: string; said: string; kind: string; past: boolean; belated: string; audit: string | null } };
export type Line = { label: string; value: string };

const PLAIN: Record<string, [string, string]> = {
  "112a": ["Long-term share sales", "Schedule 112A"], "112a_portal": ["The portal's 112A upload", "Schedule 112A, its layout"], cg: ["Capital gains", "Schedule CG"], cg_periods: ["When the gains arose", "Schedule CG, Table F"],
  os: ["Dividends", "Schedule OS"], business: ["Intraday and F&O", "Business income, ITR-3"], general: ["Tax audit details", "Part A-General"], setoff: ["Losses set off", "Schedules CYLA and BFLA"],
  cfl: ["Losses carried forward", "Schedule CFL"], tax_paid: ["Tax paid and TDS", "Schedule IT and TDS"], tti: ["Tax and interest", "Part B-TTI"], foreign: ["Foreign income", "Schedules FSI and TR"],
  form67: ["Foreign tax credit", ""], fa: ["Foreign shares", "Schedule FA, Table A3"],
};
/** A schedule's box: its plain name, and the return's own under it. The credit form's name is the server's (Form 67, or Form 44 from FY 2026-27); a schedule not named here keeps its title. */
export function plainSheet(t: Pick<Sheet, "key" | "title">): { name: string; under: string } {
  const [name, under] = PLAIN[t.key] ?? [t.title, ""];
  return { name, under: under || t.title.match(/^Form \d+/)?.[0] || "" };
}
export const linesText = (n: number): string => `${n} line${n === 1 ? "" : "s"}`;

/** A summary line that is a figure (₹1,000, −₹1,000, 12): the others are words (the year, the return that fits, the audit). */
export const isFigure = (value: string) => /^[−+-]?[₹$\d]/.test(value) && value.length < 18;
/** The return that fits, in two: the form, and why. "Nothing in your files for this year" names none. */
export function whichReturn(value: string): { form: string; why: string } {
  const forms = value.match(/ITR-\d/g), why = value.match(/\(([^)]*)\)/)?.[1] ?? "";
  if (!forms) return { form: "None yet", why: value };
  return { form: forms.length > 1 ? `${forms[0]} or ${forms[1].slice(4)}` : forms[0], why: forms.length > 1 ? value : why };
}
export const AGE_TEXT = { below60: "Below 60", "60to79": "60 to 79", "80plus": "80 or more" } as const;

/** What a note is about, for its drawing. */
export function noteLook(text: string): { icon: IconName; tint: Tint } {
  const LOOK: [RegExp, IconName, Tint][] = [[/matched|^Your file/i, "list", "blue"], [/\bF&O|commodity|turnover|speculative|intraday/i, "bolt", "orange"], [/dividend/i, "coins", "green"], [/loss/i, "scale", "purple"], [/foreign|\bUS\b|treaty|country/i, "globe", "gold"], [/bonus|split/i, "layers", "blue"],
    [/due date|filed|return|portal/i, "doc", "blue"], [/rate|cess|tax|surcharge|exempt/i, "percent", "orange"], [/file|trades|match/i, "list", "blue"]];
  const hit = LOOK.find(([re]) => re.test(text));
  return hit ? { icon: hit[1], tint: hit[2] } : { icon: "book", tint: "grey" };
}
