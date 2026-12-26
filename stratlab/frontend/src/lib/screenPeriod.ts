/* A price change over a period the reader types (Release 241: "people can input whatever they want to"). The server's name for one is chg_d90 (the last 90
 * days, moving on with each session) or chg_20260303_20261119 (between two days); what is typed under "Custom…" is turned into it here, and it into words. */
import { customLabel, parseCustom } from "../components/viz/chips";

export type OwnPeriod = `chg_${string}`;
const ID = /^chg_(?:d(\d{1,3})|(\d{4})(\d\d)(\d\d)_(\d{4})(\d\d)(\d\d))$/;
/** The most of them in one screen (the server's MAX_PERIODS). */
export const MOST_PERIODS = 6;

export const isOwn = (id: string): id is OwnPeriod => { const m = ID.exec(id); return !!m && (m[1] ? Number(m[1]) > 0 : parseCustom(typedOf(id)) != null); };
/** What "Custom…" gave ("c:90", "c:2026-03-03..2026-11-19"), or a plain number of days, as the measure's id; null for anything else. */
export function ownId(typed: string): OwnPeriod | null {
  const c = parseCustom(typed), n = c?.kind === "number" ? c.n : /^\d{1,3}$/.test(typed) ? Number(typed) : null;
  if (c?.kind === "dates") return `chg_${c.from.replace(/-/g, "")}_${c.to.replace(/-/g, "")}`;
  return n != null && Number.isInteger(n) && n > 0 && n < 1000 ? `chg_d${n}` : null;
}
/** Its two days as "Custom…" writes them; "" for one that is a number of days. */
export function typedOf(id: string): string {
  const m = ID.exec(id);
  return m && !m[1] ? `c:${m[2]}-${m[3]}-${m[4]}..${m[5]}-${m[6]}-${m[7]}` : "";
}
/** "90-day change", "Change 3 Mar to 19 Nov 2026". */
export const ownName = (id: string): string => { const m = ID.exec(id); return !m ? id : m[1] ? `${Number(m[1])}-day change` : `Change ${customLabel(typedOf(id))}`; };
/** A list of them as it stands in the address, whatever isn't one left out. */
export const ownList = (text: string): OwnPeriod[] => [...new Set(text.split(",").filter(isOwn))].slice(0, MOST_PERIODS);
