import { useMemo, useRef, useState, type ReactNode } from "react";
import { Link, useNavigate } from "react-router-dom";
import { dayIso } from "../../lib/ipoView";
import { actionsLine, aheadGone, means, type ActionMark } from "../../lib/actionsLine";
import { fmtDate } from "../../lib/format";
import { shortName } from "../../lib/ipoView";
import { fitTicks } from "../../lib/spread";
import { Key, Scroller, useSize, ViewControls, type SpreadTone } from "./index";
import { KIND_NAME, actionAside, exDay, type ActionKind, type CorpAction } from "../CorpActions";
import "./actionsPicture.css";

const TONE: Record<ActionKind, SpreadTone> = { dividend: "gold", bonus: "up", split: "blue", buyback: "pink", rights: "orange", demerger: "sand" };
const SIGN: Record<ActionKind, string> = { dividend: "₹", bonus: "+", split: "÷", buyback: "B", rights: "R", demerger: "D" };
const HIGH = 156, HEAD = 22, FOOT = 26;
const to = (region: string, symbol: string) => `/research/${region}/${encodeURIComponent(symbol)}`;

export interface AheadCard extends CorpAction { /** the payment over the price now, in words */ pct: string | null; now: string | null }

/** The corporate actions page's picture (Release 241): every ex-date on one line of days, a card an action ahead with its exact terms, and what has just gone. */
export function ActionsPicture({ marks, ahead, aheadTotal, onMore, today, region, cur, lookBack, note, controls }: { /** every action the filters leave */ marks: ActionMark[]; /** the ones ahead read so far, in the page's order */ ahead: AheadCard[];
  aheadTotal: number; onMore: () => void; today: string; region: "IN" | "US"; cur: string; lookBack: string; note?: ReactNode; controls: ReactNode }) {
  const n = aheadGone(marks, today), gone = useMemo(() => marks.filter((m) => m.ex_date < today).reverse(), [marks, today]);
  const kinds = (Object.keys(TONE) as ActionKind[]).filter((k) => marks.some((m) => m.kind === k));
  return (
    <div data-testid="actions-picture">
      <div className="viz-part">
        <div className="viz-headline"><h2>{n.ahead === 0 ? "Nothing ahead" : `${n.ahead.toLocaleString("en-IN")} ${n.ahead === 1 ? "action" : "actions"} ahead`}, {n.gone === 0 ? "nothing just gone" : `${n.gone.toLocaleString("en-IN")} just gone`}</h2><ViewControls>{controls}</ViewControls></div>
        <p className="k-note">To get a dividend, bonus or split you must own the share before its ex-date. That is the day marked here.</p>
        <Line marks={marks} today={today} region={region} />
        {kinds.length > 0 && <Key items={kinds.map((k) => ({ tone: TONE[k], text: KIND_NAME[k] }))} />}
      </div>
      {ahead.length > 0 && (
        <Scroller high={480} label="What is ahead" testId="act-cards" className="act-ahead" onNear={ahead.length < aheadTotal ? onMore : undefined}><ol className="act-cards">
          {ahead.map((a) => {
            const aside = actionAside(a, cur), said = aside && !a.text.includes(aside);
            return (
              <li key={a.id} data-tone={TONE[a.kind]}>
                <span className="act-day">{exDay(a.ex_date)}{a.ex_date === today ? ", today" : ""}</span>
                <Link to={to(a.region, a.symbol)}>{shortName(a.name ?? a.symbol)}</Link>
                <b title={a.purpose ? `As the company filed it: ${a.purpose}` : undefined}>{a.text}</b>
                <span>{means(a.kind, a.pct)}{a.now ? (a.pct ? `, ${a.now}` : `. Price now ${a.now}`) : ""}</span>
                {said && <span>{aside}</span>}
                {a.now_note && <span>{a.now_note}</span>}
                <span>{a.record_date ? (a.record_date === a.ex_date ? "Record date the same day" : `Record date ${exDay(a.record_date)}`) : "Record date not given"}{a.pay_date ? `, paid ${exDay(a.pay_date)}` : ""}{a.mine ? ". Yours" : ""}</span>
              </li>
            );
          })}
        </ol></Scroller>
      )}
      {note && <p className="k-note act-note">{note}</p>}
      {gone.length > 0 && (
        <div className="viz-part">
          <h3 className="act-gone-t">Just gone <span className="k-note">{lookBack.toLowerCase()}</span></h3>
          <Scroller high={330} label="Just gone" testId="act-gone"><ul className="act-gone">
            {gone.map((m) => <li key={m.id} data-tone={TONE[m.kind]}><Link to={to(region, m.symbol)}>{shortName(m.name ?? m.symbol)}</Link><span>{m.text}</span><span className="act-when">{fmtDate(m.ex_date, { weekday: true, year: false })}</span></li>)}
          </ul></Scroller>
        </div>
      )}
    </div>
  );
}

/** A circle an action, stacked on its ex-date: the days gone by left of the line for today, what is ahead right of it. */
function Line({ marks, today, region }: { marks: ActionMark[]; today: string; region: "IN" | "US" }) {
  const [box, { w }] = useSize<HTMLDivElement>();
  const [on, setOn] = useState<string | null>(null);
  const was = useRef(false);
  const nav = useNavigate();
  const line = useMemo(() => actionsLine(marks, today, w, HIGH - 6), [marks, today, w]);
  if (!marks.length) return null;
  const deep = HEAD + HIGH, wide = line ? w / (line.to - line.from + 1) : 0, X = (n: number) => (line ? (n - line.from) * wide : 0);
  const now = line ? Math.round(Date.parse(`${today}T00:00:00Z`) / 864e5) : 0, hit = line?.put.find((p) => p.m.id === on);
  const sign = (k: ActionKind) => (k === "dividend" && region === "US" ? "$" : SIGN[k]);
  return (
    <div className="viz-spread act-line" ref={box} style={{ height: deep + FOOT }} data-testid="actions-line" data-n={line?.put.length ?? 0} onPointerLeave={(e) => { if (e.pointerType === "mouse") setOn(null); }}>
      {line && (
        <svg width={w} height={deep + FOOT} role="img" aria-label={`${marks.length} actions by ex-date, from ${exDay(marks[0].ex_date)} to ${exDay(marks[marks.length - 1].ex_date)}. The tables below list each one.`}>
          {line.weekends.map(([a, b]) => <rect key={a} className="act-weekend" x={X(a)} width={X(b + 1) - X(a)} y={HEAD} height={HIGH} />)}
          <line className="viz-spread-rule" x1={0} x2={w} y1={deep} y2={deep} />
          <line className="act-now" x1={X(now)} x2={X(now)} y1={6} y2={deep} />
          <text className="viz-strong" x={X(now) + (X(now) > w - 60 ? -6 : 6)} y={14} textAnchor={X(now) > w - 60 ? "end" : "start"}>Today</text>
          {line.put.map((p) => (
            <g key={p.m.id} data-id={p.m.id} data-tone={TONE[p.m.kind]} className={on === p.m.id ? "on" : undefined} onPointerEnter={(e) => { if (e.pointerType === "mouse") setOn(p.m.id); }}
              onPointerDown={(e) => { was.current = e.pointerType === "mouse" || on === p.m.id; setOn(p.m.id); }} onClick={() => { if (was.current) nav(to(region, p.m.symbol)); }}>
              <circle cx={p.x} cy={deep - 3 - p.y} r={Math.max(1, line.d / 2 - 1)} />
              {line.d >= 16 && <text className="in" x={p.x} y={deep - 3 - p.y + line.d * 0.17} textAnchor="middle" style={{ fontSize: Math.min(13.5, line.d * 0.55) }}>{sign(p.m.kind)}</text>}
            </g>))}
          {fitTicks(line.mondays.map((d) => ({ at: d, text: fmtDate(dayIso(d), { year: false }) })), (d) => X(d) + wide / 2, w).map((t) => <text key={t.text} x={t.x} y={deep + 19} textAnchor={t.anchor}>{t.text}</text>)}
        </svg>
      )}
      {hit && (
        <div className="viz-tip" role="status" style={{ ...(hit.x > w / 2 ? { right: Math.min(w - 190, w - hit.x + 16) } : { left: Math.min(w - 190, hit.x + 16) }), top: Math.max(0, Math.min(deep - 70, deep - hit.y - 40)) }}>
          <b>{hit.m.name ?? hit.m.symbol}</b><span>{hit.m.text}</span><span>Ex-date {exDay(hit.m.ex_date)}</span>
          {hit.m.record_date && hit.m.record_date !== hit.m.ex_date && <span>Record date {exDay(hit.m.record_date)}</span>}{hit.m.mine && <span>Yours</span>}
        </div>)}
    </div>
  );
}
