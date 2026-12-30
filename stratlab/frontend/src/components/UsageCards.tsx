import { Link } from "react-router-dom";
import { useApp } from "../lib/app";
import { HELP } from "../lib/help";
import { planLabel, trialLeft } from "../lib/account";
import { closest, isClose, usageLines, usageOfMe, type UsageLine } from "../lib/usageRows";
import { useUsage } from "../lib/usage";
import { Card, CardHead, Skeleton } from "./kit";
import { IconSquare, SlimRow, SplitBar, type IconName, type Tint } from "./kit/blocks";
import { LineRow, LineRows, TitleNote } from "./SetBox";
import "./usage.css";

/** How full a limit is: blue, and orange from four fifths on. */
export function LimitBar({ row }: { row: UsageLine }) {
  if (!row.limit || row.used == null) return null;
  const used = Math.min(row.used, row.limit);
  return <span className="use-bar"><SplitBar thin label={row.name} parts={[{ id: "used", name: "used", value: used, tint: isClose(row) ? "orange" : "blue" }, { id: "left", name: "left", value: row.limit - used, tint: "grey" }]} /></span>;
}

const LOOK: Record<string, [IconName, Tint]> = { research_ai: ["bolt", "blue"], search_ai: ["search", "blue"], theme: ["layers", "purple"], backtest: ["line", "blue"], ai: ["chip", "purple"], ai_day: ["chip", "purple"], deepdive: ["building", "green"],
  deck: ["doc", "orange"], stock_alerts: ["bell", "green"], screens: ["sliders", "orange"], holdings: ["wallet", "blue"], mf_schemes: ["percent", "purple"], networth_items: ["scale", "green"], journal_trades: ["book", "gold"], sessions: ["candles", "purple"] };

/** Every limit, from the server's read; from the account itself until it comes, and when it can't be read. */
function useLines() {
  const { me } = useApp(), { usage, error } = useUsage();
  return { me, error, read: !!usage, rows: me ? usageLines(usage ?? usageOfMe(me), me) : [] };
}
/** View as shows the viewed plan's limits beside the account's own use: said, so "5 of 2" never reads as a fault (R6O-013) */
const ViewedNote = ({ me }: { me: NonNullable<ReturnType<typeof useApp>["me"]> }) => (me.view_as ? <p className="k-small k-muted k-hint-line" data-testid="viewas-usage">Your own use this month, against the {me.plan_info.name} plan's limits you're viewing as. Your real plan's limits are unchanged.</p> : null);

/** Account: the four limits nearest to full. The rest are one press away, on Settings. */
export function ClosestCard() {
  const { me, rows, read, error } = useLines(), near = closest(rows);
  if (!me) return null;
  return (
    <Card id="usage" label="Closest to a limit">
      <CardHead title={<>Closest to a limit <TitleNote>this month and today</TitleNote></>} info={HELP.experimentsQuota} actions={<Link className="btn quiet" to="/settings#usage">See all usage</Link>} />
      <ViewedNote me={me} />
      {!read && !error ? <Skeleton label="Reading your usage" lines={3} /> : <ul className="use-near" aria-label="Closest to a limit">{near.map((r) => (
        <li key={r.key} data-testid={`near-${r.key}`}><IconSquare icon={isClose(r) ? "warn" : LOOK[r.key]?.[0] ?? "list"} tint={isClose(r) ? "orange" : LOOK[r.key]?.[1] ?? "grey"} size={36} />
          <span><em>{r.name}</em><b>{r.text.split(" of ")[0]}<small> of {r.text.split(" of ")[1]}</small></b></span><LimitBar row={r} /></li>))}</ul>}
    </Card>);
}

/** Settings → Your usage: every limit the app keeps for the person, those that start again by themselves beside those that are kept. */
export function UsageCards() {
  const { me, error, read, rows } = useLines();
  const near = closest(rows).filter(isClose);
  const said = !read ? "" : near.length ? `Close to a limit: ${near.map((r) => `${r.name.replace(/^[A-Z](?=[a-z])/, (c) => c.toLowerCase())}, ${r.text}`).join("; ")}.` : "Nothing is close to a limit.";
  const list = (label: string, note: string, part: UsageLine[]) => (
    <Card label={label}>
      <CardHead title={<>{label} <TitleNote>{note}</TitleNote></>} />
      <LineRows label={label}>{part.map((r) => <LineRow key={r.key} testId={`usage-${r.key}`} name={r.name} line={r.line}><LimitBar row={r} /><span className="use-n"><b>{r.text.split(/(?= of |, )/)[0]}</b>{r.text.split(/(?= of |, )/).slice(1).join("")}</span></LineRow>)}</LineRows>
    </Card>);
  return (
    <>
      <Card id="usage" label="Your usage">
        <CardHead title="Your usage" info="Every limit your plan has, what you've used and when it starts again. Refreshes are for reads kept for everyone (an AI read, a theme): a Refresh writes it again for everyone who opens it next." />
        {me && <SlimRow icon="wallet" tint="blue" name={`You are on ${me.pro_trial && !me.promo ? trialLeft(me.pro_trial) : planLabel(me)}${me.promo ? " (launch offer)" : ""}`} actions={<Link className="btn quiet" to="/plans">Compare plans</Link>}>{said}</SlimRow>}
        {me && <ViewedNote me={me} />}
        {error ? <p className="k-small k-muted">Some of your counts can't be read just now. Open this page again in a minute.</p> : !read && <Skeleton label="Reading your usage" lines={2} />}
      </Card>
      {rows.length > 0 && <div className="k-two use-two">
        {list("Starts again by itself", "daily or monthly", rows.filter((r) => r.again))}
        {list("Kept at one time", "frees up when you remove one", rows.filter((r) => !r.again))}
      </div>}
    </>
  );
}
