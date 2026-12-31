import { useCallback, useEffect, useMemo, useState, type ReactNode } from "react";
import { useNavigate } from "react-router-dom";
import { api } from "../../lib/api";
import { endLabel, fmtDate, money, pct, when } from "../../lib/format";
import { moneyCompact } from "../../lib/chartFormat";
import { sessionPath } from "../../lib/tradeUi";
import { dayNow, daysOf, drawing, gainText, holdRet, isOn, joinRows, PERIOD, type Overview, type PaperRow } from "../../lib/paperView";
import type { LiveRow } from "../../lib/types";
import type { Figure } from "../../lib/viz";
import { TYPED, useViewState } from "../../lib/viewState";
import { Card } from "../kit";
import { Box, FigureLine, type FigureTile } from "../kit/blocks";
import { FigureStrip, Lines, Pick, ViewControls } from "../viz";
import "./paperpage.css";

/* One paper session as the paper trading page's picture, larger: its value from the money it started with, against the same money held in its share, with the account beside
 * it. Shared by a rules session, a group, an options session and a forward test. */

export interface PaperSessions { rows: PaperRow[] | null; /** the latest trading day's result is of an earlier day than today (a weekend, a holiday): that day, by currency */ last?: Record<string, string>; /** the figures have been asked for and are in, or couldn't be read */ read: boolean; again: () => void }
/** Every session of the reader's with its day values, read when the page opens and each half minute after. */
export function usePaperFacts(): PaperSessions {
  const [list, setList] = useState<LiveRow[] | null>(null), [over, setOver] = useState<Overview | null>(null), [read, setRead] = useState(false);
  const again = useCallback(() => {
    void Promise.all([api<LiveRow[]>("/live/sessions").then(setList), api<Overview>("/live/overview?rows=true").then(setOver)]).catch(() => undefined).finally(() => setRead(true));
  }, []);
  useEffect(() => { again(); const t = window.setInterval(() => { if (!document.hidden) again(); }, 30000); return () => window.clearInterval(t); }, [again]);
  const rows = useMemo(() => (list ? joinRows(list, over) : null), [list, over]);
  const last = useMemo(() => Object.fromEntries((over?.currencies ?? []).filter((c) => c.session && c.session_pnl != null).map((c) => [c.currency, c.session!])), [over]);
  return { rows, last, read, again };
}

/** How long a session has run and the worst fall of its day closes, for the tiles over its picture. */
export function useDeepest(facts: PaperSessions, sid: string, capital: number) {
  const row = facts.rows?.find((r) => r.id === sid) ?? null;
  return useMemo(() => { const d = row ? drawing([row]) : null; return { row, fall: d && !d.intraday ? daysOf(d.at, d.total, capital).fall : null }; }, [row, capital]);
}

/** What the session made today, as a tile, at the account's value now (`equity`): the market's last session, named with its day, while today has none; when it isn't running, why there is no figure. */
export function todayTile(facts: PaperSessions, row: PaperRow | null, cur: string, capital: number, equity?: number): FigureTile | null {
  if (!row || row.today == null) return null;
  const today = dayNow(row.today, row.equity, equity);
  const last = facts.last?.[cur], part = capital ? pct(today / capital * 100, 2) : "";
  return { label: last ? "Last session" : "Today", value: gainText(today, cur, Math.abs(today) < 100 ? 2 : 0), tone: today > 0 ? "up" : today < 0 ? "down" : undefined, note: last ? `${fmtDate(last, { weekday: true, year: false })}, ${part}` : part };
}

/** Another session, or back to all of them, from a session's own page. */
export function SessionSwitch({ facts, sid }: { facts: PaperSessions; sid: string }) {
  const nav = useNavigate(), rows = facts.rows ?? [], here = rows.find((r) => r.id === sid);
  const opts = [...rows].sort((a, b) => Number(isOn(b)) - Number(isOn(a))).map((r) => ({ value: r.id, label: r.name, group: isOn(r) ? "Running" : "Stopped" }));
  return <Pick label="Session" value={sid} testId="session-switch" onChange={(id) => { if (id === "") return nav("/paper"); const r = rows.find((x) => x.id === id); if (r && id !== sid) nav(sessionPath({ id, kind: r.kind, instrument: r.instrument as { type?: string; signal?: boolean } })); }}
    options={[{ value: "", label: "All sessions" }, ...(here ? [] : [{ value: sid, label: "This one" }]), ...opts]} />;
}

const DRAWN = [{ value: "", label: "Each day" }, { value: "candle", label: "Each candle" }], STEP = { candle: ["Each candle", "After each closed candle.", "The line starts after the first closed candle."], minute: ["Each minute", "Every minute the market was open.", "Fills in minute by minute while the market is open."], signal: ["Each signal", "After each signal that filled.", "The line starts after the first signal that fills."] }, VS = [{ value: "", label: "Buying and holding" }, { value: "none", label: "Money started with" }];
export function SessionPicture({ sid, facts, capital, curve, cur, tz, intraday, figures = [], children, info, step = "candle", boxed, fall = true }: { sid: string; facts: PaperSessions; capital: number; /** the value after each closed candle, as the session keeps it */ curve: { t: string; eq: number }[];
  cur: string; tz: string; intraday: boolean; /** the session's own figures, first in the strip */ figures?: Figure[]; /** the side: its value and its account */ children?: ReactNode; /** in the overhaul's box: the line with its controls, and its best, worst and deepest days on one strip under it */ boxed?: boolean; /** false: the worst fall stands elsewhere on the page */ fall?: boolean; /** what the value counts */ info?: ReactNode; /** what the kept values follow: a closed candle, a minute the market is open, a signal */ step?: "candle" | "minute" | "signal" }) {
  const { view: f, set } = useViewState("paper-one", { draw: "", period: "", vs: "" }, { draw: ["", "candle"], period: [...PERIOD.map((x) => x.value), TYPED], vs: ["", "none"] });
  const row = facts.rows?.find((r) => r.id === sid) ?? null, one = useMemo(() => (row ? [row] : []), [row]);
  const days = useMemo(() => drawing(one, f.period), [one, f.period]), whole = useMemo(() => drawing(one), [one]), byDay = f.draw === "" && days && !days.intraday ? days : null;
  const m = (v: number) => money(v, cur, 2), span = curve.length ? Math.max(...curve.map((p) => p.eq), capital) - Math.min(...curve.map((p) => p.eq), capital) : 0;
  // a few dollars of movement on $10,000 reads as one "$10k" label: whole amounts then
  const axis = (x: number) => (span < capital * 0.05 ? money(x, cur, 0) : moneyCompact(x, cur));
  const held = byDay && f.vs === "" ? byDay.held : null, h = row ? holdRet(row) : null;
  const d = whole && !whole.intraday ? daysOf(whole.at, whole.total, capital) : null, on = (x: string) => fmtDate(x, { year: false });
  const strip: Figure[] = [...figures,
    ...(h != null ? [{ label: "Holding instead", value: pct(h, 2), tone: h > 0 ? "up" as const : h < 0 ? "down" as const : undefined, note: gainText(capital * h / 100, cur) }] : []),
    { label: endLabel("Best", "day", d?.best?.pnl, "in a day"), value: d?.best ? gainText(d.best.pnl, cur) : "–", tone: d?.best ? "up" : undefined, note: d?.best ? on(d.best.date) : "None yet" }, { label: endLabel("Worst", "day", d?.worst?.pnl, "in a day"), value: d?.worst ? money(d.worst.pnl, cur) : "–", tone: d?.worst ? "down" : undefined, note: d?.worst ? on(d.worst.date) : "None yet" },
    ...(!fall ? [] : [{ label: "Worst fall", value: d?.fall ? pct(d.fall.pct, 1) : "–", note: d?.fall ? `${money(d.fall.pnl, cur)}, to the close on ${on(d.fall.date)}` : "None yet" }])];
  const controls = (
    <ViewControls>
      {days && !days.intraday && curve.length > 1 && <Pick label="Draw" value={f.draw} fallback="" onChange={(x) => set({ draw: x })} options={DRAWN.map((x) => (x.value ? { ...x, label: STEP[step][0] } : x))} />}
      {byDay && <Pick label="Period" value={f.period} fallback="" onChange={(x) => set({ period: x })} options={PERIOD} custom={{ kind: "dates", min: whole?.at[0], max: whole?.at[whole.at.length - 1] }} />}
      {byDay?.held && <Pick label="Compare" value={f.vs} fallback="" onChange={(x) => set({ vs: x })} options={VS} />}
    </ViewControls>);
  const line = <>
    {byDay ? <Lines days={byDay.at} label="The paper account's value" fmt={m} mark={axis} testId="paper-lines" base={held ? undefined : { value: capital, label: "Started with" }}
      lines={[...(held ? [{ id: "hold", name: "Held in the share", text: "Held in the share", values: held, tone: "muted" }] : []), { id: "own", name: "This session", text: held ? "This session" : undefined, values: byDay.total, tone: "s1" }]} />
      : curve.length > 1 && span > 0 ? <Lines days={curve.map((p) => p.t)} dayText={(t) => when(t, tz, intraday, intraday)} tz={tz} label="The paper account's value" fmt={m} mark={axis} testId="paper-lines" base={{ value: capital, label: "Started with" }} lines={[{ id: "own", name: "This session", values: curve.map((p) => p.eq), tone: "s1" }]} />
      : <p className="k-note pp-none">{curve.length > 1
        ? `No trades yet: the account is still at the starting ${money(capital, cur, 0)}. The line appears once an order fills and the value moves.`   // (LIVE2-014: a flat line on a $0 to $1 axis looked broken)
        : STEP[step][2]}</p>}
    <p className="k-note">{info}{byDay ? " Each day's closing value." : curve.length > 1 && span > 0 ? ` ${STEP[step][1]}` : ""}{held ? " Grey is the same money put into the share at the close of the first day." : ""}</p></>;
  if (boxed) return (
    <Box testId="session-picture" title="What the account was worth" note={held ? "pretend money, against holding the share" : "pretend money"} tools={controls}>
      {line}
      <FigureLine label="The session in figures" figures={strip.map((x) => ({ label: x.label, value: x.value, note: x.note, tone: x.tone === "up" || x.tone === "down" ? x.tone : undefined }))} />
    </Box>);
  return (
    <Card className="viz-hero pp-card pp" label="The session's value" testId="session-picture">
      <div className="viz-hero-top">
        <div className="viz-hero-side pp-side">{children}</div>
        <div className="viz-hero-main">
          <div className="viz-headline"><h2>{held ? "Against holding the share" : "Value of the session"}</h2>
            {controls}</div>
          {line}
        </div>
      </div>
      <FigureStrip label="The session in figures" figures={strip} wait={facts.read ? 0 : Math.min(6, strip.length)} />
    </Card>);
}
