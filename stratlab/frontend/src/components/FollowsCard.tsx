import { useState } from "react";
import { Link } from "react-router-dom";
import { useApp } from "../lib/app";
import { fmtDate } from "../lib/format";
import { FOLLOW_OFTEN, followLimitLine, useFollows, type FollowItem } from "../lib/follows";
import { Card, CardHead, ErrorState, Skeleton, TitleNote } from "./kit";
import { EmptyBox, Tag } from "./kit/blocks";
import { SetBox, SetBoxes } from "./SetBox";
import { Switch } from "./Switch";
import { Pick } from "./viz";

/** follow211: Settings → Notifications → Companies you follow: the list, one Stop each, and one switch for all of them. */
export function FollowsCard() {
  const { notify, fail } = useApp();
  const { follows: f, failed, load, unfollow, pause } = useFollows();
  const [busy, setBusy] = useState<string | null>(null);
  const run = async (key: string, fn: () => Promise<unknown>, said: string) => {
    setBusy(key);
    try { await fn(); notify(said); } catch (e) { fail(e); } finally { setBusy(null); }
  };
  const over = !!f && f.used > f.limit;
  const [order, setOrder] = useState("listed");
  const items: FollowItem[] = !f ? [] : order === "name" ? [...f.items].sort((a, b) => a.name.localeCompare(b.name)) : order === "new" ? [...f.items].sort((a, b) => (b.since ?? "").localeCompare(a.since ?? "")) : f.items;
  return (
    <Card id="follows" label="Companies you follow" testId="follows-card">
      <CardHead title={<>Companies you follow {f && <TitleNote>{f.used} of {f.limit} on your plan, one email a morning at most</TitleNote>}</>} info={f ? `${FOLLOW_OFTEN} Results, dividends and corporate actions, holding changes, credit ratings, and what changed in the company's analysis. ${followLimitLine(f.limits)}` : undefined}
        actions={f && f.items.length > 0 && <>
          {f.items.length > 3 && <Pick label="Order" value={order} fallback="listed" onChange={setOrder} options={[{ value: "listed", label: "As followed" }, { value: "new", label: "Newest first" }, { value: "name", label: "By name" }]} />}
          <span className="set-switch"><span aria-hidden="true">Email me what they file</span><Switch label="Email me what they file" on={!f.paused} disabled={busy === "pause"} onChange={(on) => void run("pause", () => pause(!on), on ? "Follow emails are on." : "Follow emails are paused. Your list is kept.")} /></span></>} />
      {!f && !failed && <Skeleton label="Loading the companies you follow" lines={2} />}
      {!f && failed && <ErrorState title="Couldn't load the companies you follow" action={{ label: "Try again", onClick: () => void load() }}>They couldn't be read just now.</ErrorState>}
      {f && f.items.length === 0 && <EmptyBox icon="mail" name="None yet" action={<Link className="btn quiet" to="/research">Find a company</Link>}>Open a company and press Follow by email: one email a morning at most, only when it files something new. Your watchlist is separate and sends none of these.</EmptyBox>}
      {f && f.items.length > 0 && <>
        <div className="set-scroll" role="group" aria-label="Companies you follow" tabIndex={f.items.length > 12 ? 0 : undefined}><SetBoxes n={3}>
          {items.map((i) => { const key = `${i.region}:${i.symbol}`; return (
            <SetBox key={key} testId="follow-row" name={<Link className="link" to={`/research/${i.region}/${encodeURIComponent(i.symbol)}`}>{i.name}</Link>} line={[i.name !== i.symbol && i.symbol, i.since && `since ${fmtDate(i.since)}`].filter(Boolean).join(", ")}
              tag={<>{over && !i.mailed && <Tag tint="orange">Over your plan's number</Tag>}<button type="button" className="btn quiet" disabled={busy === key} aria-label={`Stop following ${i.name}`}
                onClick={() => void run(key, () => unfollow(i.region, i.symbol), `You no longer follow ${i.name}.`)}>Stop</button></>} />); })}
        </SetBoxes></div>
        <p className="k-note">Only when a company files something new. Your watchlist is separate and sends none of these.{f.email ? <> Sent to <b>{f.email}</b>.</> : ""}{f.last ? ` The last email went on ${fmtDate(f.last)}.` : " No email has gone yet."}</p>
      </>}
    </Card>
  );
}
