/* A paper session's finished trades, read from its orders: the order that closed one says what it made after charges, and the order before it on the same share opened it. */

export interface PaperEvent { t: string; side?: "buy" | "sell"; qty: number; px: number; why: string; sym: string; pnl?: number | null; kind?: "corp" | "skip" }
export interface ClosedTrade {
  sym: string; side: "long" | "short"; /** null when the order that opened it is no longer kept */ openedAt: string | null; /** the order that opened it, in the session's words */ openedBy: string | null; entry: number | null; closedAt: string; exit: number; qty: number; why: string; pnl: number;
  /** what both orders paid: the gain between the two prices less what the trade made. Not known without the opening order, or once a bonus, split or dividend changed the position in between */ charges: number | null;
  /** the bonus, split or dividend in between, in the session's words */ corp: string | null;
}
/** Every closed trade, newest first. */
export function closedTrades(events: PaperEvent[]): ClosedTrade[] {
  const open = new Map<string, { e: PaperEvent; corp: string | null }>(), out: ClosedTrade[] = [];
  for (const e of events) {
    const now = open.get(e.sym);
    if (e.kind === "corp") { if (now) now.corp = now.corp ? `${now.corp} ${e.why}` : e.why; continue; }
    if (!e.side) continue;
    if (e.pnl == null) { open.set(e.sym, { e, corp: null }); continue; }
    const side = e.side === "sell" ? "long" as const : "short" as const, gross = now ? (side === "long" ? 1 : -1) * e.qty * (e.px - now.e.px) : null;
    const paid = gross == null || now!.corp || now!.e.qty !== e.qty ? null : gross - e.pnl;
    out.push({ sym: e.sym, side, openedAt: now?.e.t ?? null, openedBy: now?.e.why ?? null, entry: now?.e.px ?? null, closedAt: e.t, exit: e.px, qty: e.qty, why: e.why, pnl: e.pnl, charges: paid != null && paid >= -0.005 ? Math.max(0, paid) : null, corp: now?.corp ?? null });
    open.delete(e.sym);
  }
  return out.reverse();
}

/** The colour of why a trade closed: the rules' own exit blue, a stop red, a target green, anything else (the day's end, the session stopped) grey. */
export const whyTint = (why: string): "blue" | "red" | "green" | "grey" => (/target/i.test(why) ? "green" : /stop loss|trailing|loss cap/i.test(why) ? "red" : /rule/i.test(why) ? "blue" : "grey");

/** Whole days a session has run: from its start to now, or to its stop. */
export const daysRun = (from: string, to: string | number): number => Math.max(0, Math.floor((new Date(to).getTime() - new Date(from).getTime()) / 86400_000));

