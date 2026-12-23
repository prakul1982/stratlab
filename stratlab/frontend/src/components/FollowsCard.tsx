import { useEffect, useState } from "react";
import { Link, useLocation } from "react-router-dom";
import { useApp } from "../lib/app";
import { fmtDate } from "../lib/format";
import { FOLLOW_OFTEN, followLimitLine, useFollows, type FollowItem } from "../lib/follows";
import { Card, CardHead, CheckField, DataTable, ErrorState, Skeleton, type Column } from "./kit";

/** follow211: Settings → Notifications → Companies you follow: the list, one Stop each, and one switch for all of them. */
export function FollowsCard() {
  const { notify, fail } = useApp();
  const { follows: f, failed, load, unfollow, pause } = useFollows();
  const [busy, setBusy] = useState<string | null>(null);
  const loc = useLocation();
  // an email's "Manage emails" opens here: into view once the list has its height
  useEffect(() => { if (loc.hash === "#follows" && f) document.getElementById("follows")?.scrollIntoView({ block: "start" }); }, [loc.hash, !!f]); // eslint-disable-line react-hooks/exhaustive-deps
  const run = async (key: string, fn: () => Promise<unknown>, said: string) => {
    setBusy(key);
    try { await fn(); notify(said); } catch (e) { fail(e); } finally { setBusy(null); }
  };
  const over = !!f && f.used > f.limit;
  const cols: Column<FollowItem>[] = [
    { key: "c", header: "Company", rowHeader: true, wrap: true, sortValue: (i) => i.name, cell: (i) => <><Link className="link" to={`/research/${i.region}/${encodeURIComponent(i.symbol)}`}>{i.name}</Link>{i.name !== i.symbol && <span className="k-sub-line">{i.symbol}</span>}</> },
    { key: "s", header: "Since", sortValue: (i) => i.since ?? "", cell: (i) => (i.since ? fmtDate(i.since) : "–") },
    ...(over ? [{ key: "m", header: "Mailed", sortValue: (i: FollowItem) => (i.mailed ? 1 : 0), cell: (i: FollowItem) => (i.mailed ? "Yes" : "Over your plan's number") }] : []),
    { key: "x", header: <span className="sr-only">Stop</span>, cell: (i) => (
      <button type="button" className="btn quiet sm" disabled={busy === `${i.region}:${i.symbol}`} aria-label={`Stop following ${i.name}`}
        onClick={() => void run(`${i.region}:${i.symbol}`, () => unfollow(i.region, i.symbol), `You no longer follow ${i.name}.`)}>Stop</button>) },
  ];
  return (
    <Card id="follows" label="Companies you follow" testId="follows-card">
      <CardHead title="Companies you follow" info={f ? `${FOLLOW_OFTEN} Results, dividends and corporate actions, holding changes, credit ratings, and what changed in the company's analysis. ${followLimitLine(f.limits)}` : undefined} />
      {!f && !failed && <Skeleton label="Loading the companies you follow" lines={2} />}
      {!f && failed && <ErrorState title="Couldn't load the companies you follow" action={{ label: "Try again", onClick: () => void load() }}>They couldn't be read just now.</ErrorState>}
      {f && f.items.length === 0 && <p className="k-small k-muted">None yet. Open a company and press Follow by email: one email a morning at most, only when it files something new. Your watchlist is separate and sends none of these.</p>}
      {f && f.items.length > 0 && <>
        <CheckField label="Email me what they file" checked={!f.paused} disabled={busy === "pause"}
          onChange={(on) => void run("pause", () => pause(!on), on ? "Follow emails are on." : "Follow emails are paused. Your list is kept.")} />
        <DataTable label="Companies you follow" columns={cols} rows={f.items} rowKey={(i) => `${i.region}:${i.symbol}`} />
        <p className="k-note">{f.used} of {f.limit} on your plan{f.email ? <>, sent to <b>{f.email}</b></> : ""}.{f.last ? ` The last email went on ${fmtDate(f.last)}.` : " No email has gone yet."}</p>
      </>}
    </Card>
  );
}
