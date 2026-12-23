/* feat207cal: "Add to my calendar" on the tax pages. The dates come from the server (backend/app/tax_calendar.py), which works them out by
 * rule: the next four advance-tax due dates (15 Jun, 15 Sep, 15 Dec, 15 Mar) and the next ITR due date (31 Jul, or the CBDT's extension
 * when its table has one). The calendar file is the server's public address (an all-day event each, a reminder 3 days before, a link back
 * to the calculator); each date also has a Google Calendar link. A plain fetch, no sign-in library: the tax landing loads it too. */
import { CFG } from "./config";

export type TaxCalEvent = { id: string; kind: "advance" | "itr"; date: string; label: string; fy: string; title: string; short: string; google: string };
export type TaxCal = { as_of: string; remind_days: number; ics: string; filename: string; events: TaxCalEvent[] };

/** The analytics event for the control: kind "open" (the panel opened), "ics" (the file), "google" (one date's Google link). */
export const TAX_CAL_TRACK = "tax_calendar";
export const TAX_CAL_LABEL = "Add to my calendar";
export const TAX_CAL_LEAD = "The next four advance-tax due dates and the ITR due date, each with a reminder 3 days before and a link back to the calculator.";
export const TAX_CAL_GOOGLE_NOTE = "A Google Calendar link adds one date and uses your calendar's own reminder. The file adds all five with their reminders.";
export const TAX_CAL_SOURCE = "Dates from the Income-tax Act; the ITR date follows the CBDT when it extends it. Not tax advice.";

let cached: { day: string; v: TaxCal } | null = null;

/** The calendar file's address on the server (a download; nothing about the visitor in it). */
export const icsUrl = (v: Pick<TaxCal, "ics">) => (CFG.API_BASE ?? "") + v.ics;

/** The dates, asked once per page load and day. */
export async function loadTaxCal(today = new Date().toISOString().slice(0, 10)): Promise<TaxCal> {
  if (cached && cached.day === today) return cached.v;
  if (!CFG.API_BASE) throw new Error("The dates can't be loaded here.");
  let r: Response;
  try { r = await fetch(CFG.API_BASE + "/public/tax-calendar", { headers: { Accept: "application/json" } }); }
  catch { throw new Error("Can't reach the StratLab server. Check your connection and try again."); }
  if (!r.ok) throw new Error("The dates couldn't be loaded. Try again in a moment.");
  const v = (await r.json()) as TaxCal;
  cached = { day: today, v };
  return v;
}

/** "Advance tax, 4th instalment · FY 2026-27": a row's words. */
export const rowWords = (e: TaxCalEvent) => `${e.short} · ${e.fy}`;
