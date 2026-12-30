import { useEffect, useRef, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { useApp } from "../lib/app";
import { track } from "../lib/analytics";
import { fmtDate } from "../lib/format";
import { FOLLOW_KINDS, FOLLOW_KINDS_US, FOLLOW_OFTEN, followLimitLine, isFollowed, useFollows } from "../lib/follows";
import { Dialog, PlanNote } from "./kit";
import { Mail } from "./Icons";

/** follow211: "Follow by email" on a company's page. The button only opens a sheet: what is mailed, how often, where to and the plan's
 * number are said there, and nothing is followed until the person presses Follow on it. The public page's link (?follow=1) opens the same
 * sheet after sign-in. Followed, the button says so and the sheet stops it. Hidden while the emails are off (Admin), unless followed. */
export function FollowButton({ region, symbol, name, row }: { region: "IN" | "US"; symbol: string; name: string; /** a second one, in the row of its next results: short words, and the public page's link is the first one's to answer */ row?: boolean }) {
  const { notify, fail } = useApp();
  const { follows, follow, unfollow } = useFollows();
  const [open, setOpen] = useState(false);
  const [busy, setBusy] = useState(false);
  const [params, setParams] = useSearchParams();
  const asked = useRef(false);
  const wants = !row && params.get("follow") === "1";
  useEffect(() => {
    if (!wants || !follows || asked.current) return;
    asked.current = true;
    setOpen(true);
    setParams((p) => { p.delete("follow"); return p; }, { replace: true });
  }, [wants, follows, setParams]);
  // its place is held from the first paint: drawn when the list came, it took the row of buttons to a second line and moved the page (0.2)
  if (!follows) return row ? null : <span className="btn quiet sm star-btn follow-hold" aria-hidden="true"><Mail size={17} />Follow by email</span>;
  const mine = isFollowed(follows, region, symbol);
  if (!follows.available && !mine) return null;
  const full = !mine && follows.used >= follows.limit;
  const act = async (what: "follow" | "unfollow") => {
    setBusy(true);
    try {
      if (what === "follow") { await follow(region, symbol); track("company follow", { region }); } else await unfollow(region, symbol);
      setOpen(false);
      notify(what === "follow" ? `You follow ${name}. The first email comes the morning after something new is filed.` : `You no longer follow ${name}.`);
    } catch (e) { fail(e); } finally { setBusy(false); }
  };
  const kinds = region === "US" ? FOLLOW_KINDS_US : FOLLOW_KINDS;
  return (
    <>
      <button type="button" className={`btn quiet sm star-btn${mine ? " on" : ""}`} aria-haspopup="dialog" onClick={() => setOpen(true)} data-testid={row ? "follow-results" : "follow-company"}
        title={mine ? `You get an email when ${name} files something new` : `An email when ${name} files something new`}>
        <Mail size={17} />{mine ? "Following" : row ? "Email me" : "Follow by email"}
      </button>
      {open && (
        <Dialog title={mine ? `You follow ${name}` : `Follow ${name} by email?`} onClose={() => setOpen(false)}>
          <div className="k-stack" data-testid="follow-sheet">
            {mine ? (
              <p className="k-small">
                {follows.paused ? "Your follow emails are paused, so nothing is sent about it now." : !mine.mailed
                  ? `It is over the ${follows.limit} companies your plan mails about, so nothing is sent about it now.`
                  : <>What it files goes to <b>{follows.email}</b>, one email a morning at most.</>}
                {mine.since ? ` Followed since ${fmtDate(mine.since)}.` : ""}
              </p>
            ) : full ? (
              <PlanNote plan={follows.limit < follows.limits.basic ? "basic" : "pro"}>You already follow {follows.used} companies, the most your plan mails about. Stop one in
                Settings, or {follows.limit < follows.limits.basic ? `Basic follows up to ${follows.limits.basic}` : `Pro follows up to ${follows.limits.pro}`}.</PlanNote>
            ) : <>
              <p className="k-small">You will get an email when {name} files something new:</p>
              <ul className="k-list" data-testid="follow-kinds">{kinds.map(([k, v]) => <li key={k}><b>{k}</b>: {v}</li>)}</ul>
              <p className="k-small">{FOLLOW_OFTEN}{follows.email ? <> It goes to <b>{follows.email}</b>.</> : ""} Every email stops it in one click.
                {follows.paused ? " Your follow emails are paused; following a company turns them back on." : ""}</p>
              <p className="k-small k-muted">Facts with a link to each filing, nothing on what to do about them. {followLimitLine(follows.limits)} You follow {follows.used} of {follows.limit}.</p>
            </>}
            <div className="k-row">
              {mine
                ? <button type="button" className="btn outline" disabled={busy} onClick={() => void act("unfollow")} data-testid="follow-stop">{busy ? "Stopping…" : "Stop following"}</button>
                : !full && <button type="button" className="btn" data-autofocus disabled={busy} onClick={() => void act("follow")} data-testid="follow-confirm">{busy ? "Saving…" : "Follow"}</button>}
              <button type="button" className="btn quiet" onClick={() => setOpen(false)}>{mine ? "Keep following" : "Not now"}</button>
              {(mine || full) && <Link className="link k-small" to="/settings#follows">Everything you follow</Link>}
            </div>
          </div>
        </Dialog>
      )}
    </>
  );
}
