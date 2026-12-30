import { Link } from "react-router-dom";
import { useApp } from "../lib/app";
import { planLabel, trialLeft } from "../lib/account";
import { closest, isClose, usageLines, type UsageLine } from "../lib/usageRows";
import { useUsage } from "../lib/usage";
import { Card, CardHead, Skeleton } from "./kit";
import { SlimRow, SplitBar } from "./kit/blocks";
import { LineRow, LineRows, TitleNote } from "./SetBox";
import "./usage.css";

/** How full a limit is: blue, and orange from four fifths on. */
export function LimitBar({ row }: { row: UsageLine }) {
  if (!row.limit || row.used == null) return null;
  const used = Math.min(row.used, row.limit);
  return <span className="use-bar"><SplitBar thin label={row.name} parts={[{ id: "used", name: "used", value: used, tint: isClose(row) ? "orange" : "blue" }, { id: "left", name: "left", value: row.limit - used, tint: "grey" }]} /></span>;
}

/** Settings → Your usage: every limit the app keeps for the person, those that start again by themselves beside those that are kept. */
export function UsageCards() {
  const { me } = useApp(), { usage, error } = useUsage();
  const near = usage && me ? closest(usageLines(usage, me)).filter(isClose) : [];
  const said = !usage ? "" : near.length ? `Close to a limit: ${near.map((r) => `${r.name.replace(/^[A-Z](?=[a-z])/, (c) => c.toLowerCase())}, ${r.text}`).join("; ")}.` : "Nothing is close to a limit.";
  const rows = usage && me ? usageLines(usage, me) : [];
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
        {/* View as shows the viewed plan's limits beside the account's own use: said, so "5 of 2" never reads as a fault (R6O-013) */}
        {me?.view_as && <p className="k-small k-muted k-hint-line">Your own use this month, against the {me.plan_info.name} plan's limits you're viewing as. Your real plan's limits are unchanged.</p>}
        {error ? <p className="k-small k-muted">Your usage can't be shown just now. Open this page again in a minute.</p> : !usage && <Skeleton label="Reading your usage" lines={4} />}
      </Card>
      {rows.length > 0 && <div className="k-two use-two">
        {list("Starts again by itself", "daily or monthly", rows.filter((r) => r.again))}
        {list("Kept at one time", "frees up when you remove one", rows.filter((r) => !r.again))}
      </div>}
    </>
  );
}
