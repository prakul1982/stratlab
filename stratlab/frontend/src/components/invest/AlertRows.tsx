import type { CSSProperties, ReactNode } from "react";
import { Link } from "react-router-dom";
import { fmtDate, price } from "../../lib/format";
import { isNear, KIND_NAMES, nearShare, type AlertLine } from "../../lib/alertPage";
import type { AnyAlert } from "../../lib/alerts";
import { BoxRow, DATED, DateTile, Rows, Tag, type IconName, type Tint } from "../kit/blocks";
import { EvenGrid } from "./EvenGrid";

const at = (n: number): CSSProperties => ({ width: `${(n * 100).toFixed(1)}%` });
/** An alert's colour is what it waits for: a price, a day's move, a line on the chart, a filing, a fund. */
export const kindTint = (kind: AnyAlert["kind"]): Tint => (kind === "price" ? "blue" : kind === "move" ? "gold" : ["ma", "rsi", "stage", "high52", "low52"].includes(kind) ? "purple" : kind === "rule" ? "grey" : kind === "etfgap" || kind === "mtf" || kind === "mwpl" ? "teal" : "red");

/** The alerts that are on, one box each (picture 103): what it waits for, the price now and its level at the two ends of a bar that fills as they meet, how far is left, and its own buttons. */
export function AlertRows({ rows, near, wait, words, acts, held }: { rows: AlertLine[]; near: string; wait: boolean; words: (a: AnyAlert) => ReactNode; acts: (a: AnyAlert) => ReactNode; held: boolean }) {
  return (
    <div className={held ? "alert-rows alert-held" : "alert-rows"} aria-busy={held || undefined}>
      <Rows label="Alerts that are on" scroll={640} testId="alert-rows">{rows.map((r) => {
        const cur = r.a.region === "IN" ? "INR" : "USD", share = nearShare(r), close = isNear(r, near), px = (v: number | null) => (v == null ? (wait ? "…" : "–") : price(v, cur));
        return <div key={r.id} className="alert-row"><BoxRow icon="bell" tint={close ? "orange" : kindTint(r.a.kind)} name={<Link className="link" to={`/research/${r.a.region}/${encodeURIComponent(r.a.symbol)}`}><b>{r.a.symbol}</b></Link>}
          tags={<>{r.a.region === "US" && <Tag>US</Tag>}<Tag tint={r.a.repeat ? "green" : "grey"}>{r.a.repeat ? "Repeats" : "Once"}</Tag></>} actions={acts(r.a)}
          value={r.go != null ? r.past ? "Past it" : <span className={close ? "alert-near" : undefined}>{Math.abs(r.go).toFixed(1)}%</span> : wait ? "…" : undefined} under={r.go != null ? (r.past ? "waits for the next cross" : `to ${r.go >= 0 ? "rise" : "fall"}`) : wait ? "\u00a0" : undefined}
          below={r.level != null || wait ? <div className="alert-way"><span>Now <b>{px(r.price)}</b></span><span>{r.what ? r.what[0].toUpperCase() + r.what.slice(1) : "Level"} <b>{px(r.level)}</b></span><i data-near={close ? "" : undefined} aria-hidden="true">{share != null && <em style={at(share)} />}</i></div>
            : <p className="alert-way k-small">{r.now ?? <>{r.price != null && <>Now <b>{px(r.price)}</b>. </>}{KIND_NAMES[r.a.kind]}: no price level to reach</>}</p>}>{words(r.a)}</BoxRow></div>; })}</Rows>
    </div>);
}

/** Alerts that went off: today's with a tick, an earlier one with its day; each can be set again or deleted. */
export function FiredRows({ rows, label, words, acts, dated }: { rows: AnyAlert[]; label: string; words: (a: AnyAlert) => ReactNode; acts: (a: AnyAlert) => ReactNode; dated?: boolean }) {
  return <Rows label={label} scroll={420}>{rows.map((a) => <div key={a.id} className="alert-row"><BoxRow icon="check" tint="green" lead={dated && a.triggered_at ? <DateTile date={a.triggered_at.slice(0, 10)} tint="gold" /> : undefined}
    name={<Link className="link" to={`/research/${a.region}/${encodeURIComponent(a.symbol)}`}><b>{a.symbol}</b></Link>} tags={<>{a.region === "US" && <Tag>US</Tag>}{a.repeat && <Tag tint="green">Repeats</Tag>}</>} actions={acts(a)}>{words(a)}{dated && !a.triggered_at && <span className="k-sub-line">{fmtDate(a.created_at)}</span>}</BoxRow></div>)}</Rows>;
}

/** The kinds a person can set: those the form has open it with that kind chosen, the rest are switched on where their figures are. */
const KINDS: { name: string; what: string; icon: IconName; tint: Tint; cond?: string; to?: string }[] = [
  { name: "A price", what: "Above or below a level", icon: "line", tint: "orange", cond: "price_above" },
  { name: "A day's move", what: "Up, down or either way", icon: "swap", tint: "gold", cond: "move_either" },
  { name: "A chart rule", what: "Averages, RSI, stage, highs", icon: "candles", tint: "purple", cond: "ma_above" },
  { name: "A filing or a deal", what: "Insiders, block deals, updates", icon: "doc", tint: "red", cond: "insider" },
  { name: "ETFs and margin", what: "Gap to NAV, shares on loan", icon: "layers", tint: "teal", cond: "etfgap_either" },
  { name: "The market", what: "Shares above their average", icon: "bars", tint: "green", to: "/invest/breadth" },
  { name: "Results", what: "When a company you follow files", icon: "calendar", tint: DATED.result, to: "/research/results" },
  { name: "Your own rule", what: "From any of your notebooks", icon: "sliders", tint: "grey", to: "/notebooks" },
];
export const KindBoxes = ({ onPick }: { onPick: (cond: string) => void }) => (
  <EvenGrid cols={4} label="Kinds you can set" testId="alert-kinds">{KINDS.map((k) => <BoxRow key={k.name} icon={k.icon} tint={k.tint} name={k.name} to={k.to} onOpen={k.cond ? () => onPick(k.cond!) : undefined}>{k.what}</BoxRow>)}</EvenGrid>);
