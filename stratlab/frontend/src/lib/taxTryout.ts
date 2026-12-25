/* tax122: the advance-tax landing's calls (pages/TaxLanding.tsx): a visitor's tax file or the built-in sample to the server's try-out
 * (backend/app/tax_tryout.py), which reads it in memory and keeps nothing. A plain fetch, no sign-in library. Its own file, loaded with the page. */
import { CFG } from "./config";
import { ApiError, NO_BACKEND_MESSAGE } from "./http";

export type Instalment = { n: number; date: string; label: string; pct: number; required: number; status: "passed" | "next" | "later" };
export type TaxYear = {
  fy: number; label: string; count: number; tax: number; ltcg_taxable: number; gf_missing: number;
  stcg: { gains: number; losses: number; net: number; sales: number }; ltcg: { gains: number; losses: number; net: number; sales: number };
  exemption: { limit: number; used: number; left: number };
  intraday: { count: number; pnl: number; turnover: number }; fno: { trades: number; net: number; turnover: number } | null;
  carry_forward: { st: number; lt: number };
  /** the tax report's own steps from the gains to the tax (Release 236) */
  working?: { label: string; amount: number }[];
};
export type TryOut = {
  sample: boolean; typed?: boolean; tds?: number; other?: number; salary_tax?: number;
  /** the section 87A rebate the salary alone had and the gains take away (Release 225) */
  rebate_ended?: { lost: number; left: number; limit: number; income: number } | null; broker: string; kind: string; read: number; fno_lines: number; fy: number; label: string; as_of: string;
  year: TaxYear; other_years: TaxYear[];
  advance: { tax: number; net?: number; due: boolean; threshold: number; instalments: Instalment[]; by_dec: Instalment | null; by_mar: Instalment | null; business: boolean; interest?: number; passed?: number };
  unmatched: { companies: number; lines: number }; problem_count: number; problems: unknown[]; skipped: unknown[]; notes: string[]; disclaimer: string;
};

/** The most a file may be (the server holds it to the same). */
export const MAX_BYTES = 5 * 1024 * 1024;

async function read(r: Response): Promise<TryOut> {
  let body: any = null;
  try { body = await r.json(); } catch { /* not JSON */ }
  if (!r.ok) {
    const d = body?.detail;
    const e = new ApiError(typeof d === "string" ? d : d?.message ?? "That didn't work. Try again.");
    e.status = r.status;
    e.code = d?.code;
    throw e;
  }
  return (body?.data ?? body) as TryOut;
}

async function call(path: string, init: RequestInit): Promise<TryOut> {
  if (!CFG.API_BASE) { const e = new ApiError(NO_BACKEND_MESSAGE); e.code = "no_backend"; throw e; }
  let r: Response;
  try { r = await fetch(CFG.API_BASE + path, init); }
  catch { const e = new ApiError("Can't reach the StratLab server. Check your connection and try again."); e.code = "network"; throw e; }
  return read(r);
}

/** The built-in sample: made-up round numbers for this financial year. */
export const trySample = (): Promise<TryOut> => call("/public/tax-tryout/sample", { headers: { Accept: "application/json" } });

/** No file: the amounts a visitor typed (gains, F&O and intraday income, TDS paid), worked out by the server with the file's own code.
 * tax165: `other`, the year's salary and other income (0 when not typed): the gains are then taxed on top of it, and the tax on it is taken
 * as already cut as TDS, so the instalments are what the gains add. */
export const tryTyped = (v: { stcg: number; ltcg: number; business: number; tds: number; other?: number }): Promise<TryOut> =>
  call("/public/tax-tryout/typed", { method: "POST", headers: { "Content-Type": "application/json", Accept: "application/json" },
    body: JSON.stringify({ ...v, other: v.other ?? 0 }) });

/** A file from the broker, sent as the body itself; the name only picks the reader (the server never stores either).
 * Release 225: `on`, the salary and other income and the TDS typed on the page, counted with the file. */
export const tryFile = (file: File, on: { other: number; tds: number } = { other: 0, tds: 0 }): Promise<TryOut> =>
  call(`/public/tax-tryout?filename=${encodeURIComponent(file.name.slice(0, 200))}&other=${on.other}&tds=${on.tds}`,
    { method: "POST", headers: { "Content-Type": "application/octet-stream", Accept: "application/json" }, body: file });

/** An event sent at once, by beacon, so it survives the page leaving for sign-in (the ad landing's way, pages/AdLanding.tsx): only when
 * lib/analytics has the client running. False when not, and the caller uses the usual helper. */
export async function sendNow(event: string, props: Record<string, string | boolean>): Promise<boolean> {
  try {
    if (!Object.keys(localStorage).some((k) => /^ph_.+_posthog$/.test(k))) return false;
    const { default: ph } = await import("posthog-js/dist/module.slim.no-external");
    if (!ph.__loaded) return false;
    ph.capture(event, props, { send_instantly: true, transport: "sendBeacon" });
    return true;
  } catch {
    return false;
  }
}
