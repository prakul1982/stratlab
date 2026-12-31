import type { ReactNode } from "react";
import { fall, pct, signCls } from "../../lib/format";
import { HELP } from "../../lib/help";
import { CHECKS, checksLine, unseenRet } from "../../lib/tradeUi";
import { checkLine, nearbyRow } from "../../lib/runView";
import type { Check, Trade, Verdict } from "../../lib/types";
import { Box, BoxRow, Tag, type IconName, type Tint } from "../kit/blocks";
import { Info, STATUS_NAME } from "../ui";
import "./runpicture.css";

const wide = (v: number, top: number) => ({ width: `${top > 0 ? Math.max(2, Math.abs(v) / top * 100) : 0}%` });

const shade = (v: number) => ({ ["--k" as string]: `${Math.min(46, 12 + Math.abs(v) * 1.6).toFixed(0)}%` });

/** The part it was built on beside the part it had not seen: a bar, its return, and how many trades. */
function Unseen({ d }: { d: Check["data"] }) {
  const rows: [string, number, number][] = [["Built on", d.built_ret, d.built_trades], ["Unseen", unseenRet(d), d.unseen_trades]], top = Math.max(...rows.map((r) => Math.abs(r[1])));
  return <ul className="rp-two">{rows.map(([n, v, k]) => <li key={n}><span>{n}</span><i aria-hidden="true"><em className={v < 0 ? "down" : "up"} style={wide(v, top)} /></i><b className={signCls(v, "")}>{pct(v)}</b><small>{k} trade{k === 1 ? "" : "s"}</small></li>)}</ul>;
}
/** The settings next to yours: each one's return, on the colour of a gain or a loss, yours outlined. */
function Nearby({ d }: { d: Check["data"] }) {
  return <ul className="rp-near">{nearbyRow(d).map((x) => (
    <li key={x.name} data-mine={x.mine ? "" : undefined} data-tone={(d.hold == null ? x.v : x.v - d.hold) > 0 ? "up" : "down"} style={shade(d.hold == null ? x.v : x.v - d.hold)} title={`${d.col_label} ${x.name}: ${pct(x.v)}${x.mine ? ", your setting" : ""}`}>
      <b>{pct(x.v, Math.abs(x.v) >= 100 ? 0 : 1).replace(/%|^\+/g, "")}</b><span>{String(x.name).replace(/^-/, "−")}</span></li>))}</ul>;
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
type Done = Pick<Trade, "exit_t" | "pnl"> & Partial<Pick<Trade, "symbol" | "ret">>;
export function Enough({ d, trades, most = 48 }: { d: { trades: number }; trades?: Done[]; /** more than this many are a bar */ most?: number }) {
  const done = (trades ?? []).filter((t) => t.exit_t), won = done.filter((t) => t.pnl > 0).length;
  if (!done.length || done.length !== d.trades) return <b className="rp-big">{d.trades}</b>;
  if (done.length > most) return <ul className="rp-two"><li><span>Won</span><i aria-hidden="true"><em className="up" style={wide(won, done.length)} /></i><b>{won}</b></li><li><span>Lost</span><i aria-hidden="true"><em className="down" style={wide(done.length - won, done.length)} /></i><b>{done.length - won}</b></li></ul>;
  return <div className="rp-dots" role="img" aria-label={`${won} of ${done.length} trades won`}>{done.map((t, i) => <i key={i} className={t.pnl > 0 ? "up" : "down"} title={t.ret == null ? undefined : `${t.symbol ? `${t.symbol} ` : ""}${pct(t.ret)}`} />)}</div>;
}

const LOOKS: Record<string, [IconName, Tint]> = { unseen: ["lock", "blue"], nearby: ["sliders", "purple"], shuffle: ["warn", "orange"], sample: ["list", "teal"] };
/** What a check found, in the tint every page gives it: the card in full had blue for passed and orange for failed beside the summary's green and red. */
export const CheckTag = ({ status }: { status: Check["status"] }) => <Tag tint={SAYS[status] ?? "grey"}>{STATUS_NAME[status]}</Tag>;
const SAYS: Record<string, Tint> = { pass: "green", warn: "orange", fail: "red", skip: "grey" };

/** A check's name on every page inside: "Bad-luck drawdown" and "Bad luck" stood for the same one. */
export const checkName = (c: { id: string; title: string }): string => (c.id === "shuffle" ? "Bad luck" : c.title);

/** The four checks side by side: what each asked as a small picture, whether it passed, and a line in words. Used by a backtest, an options backtest and a published one. */
export function FourChecks({ v, trades, say, label = "The four checks" }: { v: Pick<Verdict, "checks" | "passed" | "total">; trades?: Done[]; /** the verdict in words, over the four */ say?: ReactNode; label?: string }) {
  return (
    <Box title="Skill or luck?" label={label} tools={
        <span className="rp-strength"><span className="dots" role="img" aria-label={checksLine(v.passed, v.total)}>{Array.from({ length: CHECKS }, (_, k) => <span key={k} className={k < v.passed ? "on" : k >= v.total ? "skip" : ""} />)}</span>
          <span className="k-note">{checksLine(v.passed, v.total)}</span><Info label="About the strength of evidence">{HELP.strength}</Info></span>}>
      {say}
      <ul className="rp-four" data-testid="four-checks">{v.checks.map((c) => (
        <li key={c.id} data-check={c.id}><BoxRow icon={LOOKS[c.id]?.[0] ?? "check"} tint={LOOKS[c.id]?.[1] ?? "grey"} name={checkName(c)} actions={<CheckTag status={c.status} />} below={<div className="rp-one">
          {c.data && c.status !== "skip" && (c.id === "unseen" ? <Unseen d={c.data} /> : c.id === "nearby" ? <Nearby d={c.data} /> : c.id === "shuffle" ? <Luck d={c.data} /> : <Enough d={c.data} trades={trades} />)}
          <p>{checkLine(c)}</p></div>} />
        </li>))}</ul>
    </Box>
  );
}
