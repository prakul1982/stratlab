import { fall, pct, signCls } from "../../lib/format";
import { HELP } from "../../lib/help";
import { CHECKS, checksLine, checkTone } from "../../lib/tradeUi";
import { checkLine, nearbyRow } from "../../lib/runView";
import type { Check, Trade, Verdict } from "../../lib/types";
import { Badge } from "../kit";
import { Info, STATUS_NAME } from "../ui";
import "./runpicture.css";

const wide = (v: number, top: number) => ({ width: `${top > 0 ? Math.max(2, Math.abs(v) / top * 100) : 0}%` });

const shade = (v: number) => ({ ["--k" as string]: `${Math.min(46, 12 + Math.abs(v) * 1.6).toFixed(0)}%` });

/** The part it was built on beside the part it had not seen: a bar, its return, and how many trades. */
function Unseen({ d }: { d: Check["data"] }) {
  const rows: [string, number, number][] = [["Built on", d.built_ret, d.built_trades], ["Unseen", d.unseen_ret, d.unseen_trades]], top = Math.max(...rows.map((r) => Math.abs(r[1])));
  return <ul className="rp-two">{rows.map(([n, v, k]) => <li key={n}><span>{n}</span><i aria-hidden="true"><em className={v < 0 ? "down" : "up"} style={wide(v, top)} /></i><b className={signCls(v, "")}>{pct(v)}</b><small>{k} trade{k === 1 ? "" : "s"}</small></li>)}</ul>;
}
/** The settings next to yours: each one's return, on the colour of a gain or a loss, yours outlined. */
function Nearby({ d }: { d: Check["data"] }) {
  return <ul className="rp-near">{nearbyRow(d).map((x) => (
    <li key={x.name} data-mine={x.mine ? "" : undefined} data-tone={(d.hold == null ? x.v : x.v - d.hold) > 0 ? "up" : "down"} style={shade(d.hold == null ? x.v : x.v - d.hold)} title={`${d.col_label} ${x.name}: ${pct(x.v)}${x.mine ? ", your setting" : ""}`}>
      <b>{pct(x.v, Math.abs(x.v) >= 100 ? 0 : 1).replace(/%|^\+/g, "")}</b><span>{x.name}</span></li>))}</ul>;
}
/** How far it fell, on the scale of how far the same trades could have. */
function Luck({ d }: { d: Check["data"] }) {
  const top = Math.max(d.worst ?? d.p95, d.yours, 1) * 1.02, x = (v: number) => `${Math.min(100, v / top * 100)}%`, at = (v: number) => ({ width: x(v) }), from = (v: number) => ({ left: x(v) });
  return (
    <div className="rp-luck" role="img" aria-label={`It fell ${fall(d.yours)} at worst; 95 of 100 other orders fell no more than ${fall(d.p95)}`}>
      <i><em style={at(d.p95)} /><u style={from(d.yours)} /></i>
      <p><span>This run <b>{fall(d.yours)}</b></span><span>Up to <b>{fall(d.p95)}</b></span></p>
    </div>);
}
/** A square a trade, won or lost, oldest first; a long list is a bar of the two. */
function Enough({ d, trades }: { d: Check["data"]; trades?: Trade[] }) {
  const done = (trades ?? []).filter((t) => t.exit_t), won = done.filter((t) => t.pnl > 0).length;
  if (!done.length || done.length !== d.trades) return <b className="rp-big">{d.trades}</b>;
  if (done.length > 48) return <ul className="rp-two"><li><span>Won</span><i aria-hidden="true"><em className="up" style={wide(won, done.length)} /></i><b>{won}</b></li><li><span>Lost</span><i aria-hidden="true"><em className="down" style={wide(done.length - won, done.length)} /></i><b>{done.length - won}</b></li></ul>;
  return <div className="rp-dots" role="img" aria-label={`${won} of ${done.length} trades won`}>{done.map((t, i) => <i key={i} className={t.pnl > 0 ? "up" : "down"} title={`${t.symbol ? `${t.symbol} ` : ""}${pct(t.ret)}`} />)}</div>;
}

/** The four checks side by side: what each asked as a small picture, whether it passed, and a line in words. Used by a backtest, an options backtest and a published one. */
export function FourChecks({ v, trades, label = "The four checks" }: { v: Pick<Verdict, "checks" | "passed" | "total">; trades?: Trade[]; label?: string }) {
  return (
    <section className="viz-part rp-checks" aria-label={label}>
      <div className="viz-headline"><h2>Skill or luck</h2>
        <span className="rp-strength"><span className="dots" role="img" aria-label={checksLine(v.passed, v.total)}>{Array.from({ length: CHECKS }, (_, k) => <span key={k} className={k < v.passed ? "on" : k >= v.total ? "skip" : ""} />)}</span>
          <span className="k-note">{checksLine(v.passed, v.total)}</span><Info label="About the strength of evidence">{HELP.strength}</Info></span></div>
      <ul className="rp-four" data-testid="four-checks">{v.checks.map((c) => (
        <li key={c.id} data-check={c.id}>
          <div><h3>{c.id === "shuffle" ? "Bad luck" : c.title}</h3><Badge tone={checkTone(c.status)}>{STATUS_NAME[c.status]}</Badge></div>
          {c.data && c.status !== "skip" && (c.id === "unseen" ? <Unseen d={c.data} /> : c.id === "nearby" ? <Nearby d={c.data} /> : c.id === "shuffle" ? <Luck d={c.data} /> : <Enough d={c.data} trades={trades} />)}
          <p>{checkLine(c)}</p>
        </li>))}</ul>
    </section>
  );
}
