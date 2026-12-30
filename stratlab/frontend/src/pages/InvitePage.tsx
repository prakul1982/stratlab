import { useEffect, useState } from "react";
import { api } from "../lib/api";
import { useApp } from "../lib/app";
import { shareLink, siteUrl } from "../lib/share";
import { track } from "../lib/analytics";
import { bonusLine, earned, FRIEND_GETS, youGet, youStart, type Invites } from "../lib/invite";
import { Share } from "../components/Icons";
import "./invite.css";
import { Card, CardHead, ErrorState, Field, PageHeader, Skeleton, TitleNote } from "../components/kit";
import { FigureTiles, IconSquare, SplitBar, type IconName, type Tint } from "../components/kit/blocks";
import { LineRow, LineRows, SetBox, SetBoxes } from "../components/SetBox";

/** /invite: your own link, what a friend gets and what you get on your plan, and this year's count. */
export function InvitePage() {
  return (
    <div className="k-page">
      <PageHeader title="Invite friends" lede="Your friend gets a free month, and you earn free time too." />
      <InviteCard />
    </div>
  );
}

const EARNED: Record<string, [IconName, Tint]> = { joined: ["person", "blue"], months: ["gift", "purple"], use: ["calendar", "gold"], paid: ["check", "orange"], extra: ["plus", "gold"], waiting: ["clock", "grey"], bonus: ["pulse", "green"], ran: ["pulse", "green"], kept: ["wallet", "green"], until: ["wallet", "green"] };
const GET: Record<string, [IconName, Tint]> = { use: ["person", "blue"], paid: ["wallet", "gold"], extra: ["gift", "purple"] };

function InviteCard() {
  const { me, notify } = useApp();
  const [v, setV] = useState<Invites | null>(null);
  const [bad, setBad] = useState(false);
  const [tries, setTries] = useState(0);
  useEffect(() => {
    let live = true;
    setBad(false);
    api<Invites>("/me/referrals").then((x) => { if (live && x?.code) setV(x); else if (live) setBad(true); }).catch(() => { if (live) setBad(true); });
    return () => { live = false; };
  }, [tries]);
  if (!v && bad) return <Card label="Invite friends"><ErrorState title="Your invite link isn't available right now" action={{ label: "Try again", onClick: () => setTries((n) => n + 1) }}>It couldn't be read just now.</ErrorState></Card>;
  if (!v || !me) return <Card label="Invite friends"><Skeleton label="Loading invite details" lines={3} /></Card>;
  const paid = me.paid_plan ?? me.plan;       // the plan they have; me.plan is Pro for everyone during the launch offer
  const link = `${siteUrl()}/?ref=${v.code}`;
  const share = async () => {
    const r = await shareLink({ url: link, title: "StratLab", text: "I use StratLab to test trading ideas and read company facts. Join with my link and use it on 3 different days in your first 2 weeks to get a month of Basic free:" });
    if (r !== "cancelled") track("invite link shared", { channel: r });
    if (r === "copied") notify("Invite link copied.");
    else if (r === "shown") notify(`Your invite link: ${link}`);
  };
  const copy = async () => {
    try { await navigator.clipboard.writeText(link); track("invite link shared", { channel: "copied" }); notify("Invite link copied."); } catch { notify(`Your invite link: ${link}`); }
  };
  const tiles = earned(v, paid);
  return (
    <>
    <Card id="invite" label="Invite friends">
      <div className="inv-top"><IconSquare icon="gift" tint="purple" size={48} /><div className="set-words"><h2 className="k-card-title">Your invite link</h2><span>{FRIEND_GETS}</span></div></div>
      <form className="set-line set-bare" aria-label="Sharing" onSubmit={(e) => { e.preventDefault(); void share(); }}>
        <Field label="Your invite link" wide readOnly value={link} onFocus={(e) => e.target.select()} />
        <button type="button" className="btn quiet" onClick={() => void copy()}>Copy</button>
        <button type="submit" className="btn"><Share size={16} /> Share your link</button>
      </form>
    </Card>
    <Card label="How it works">
      <CardHead title="How it works" />
      <SetBoxes n={3} testId="invite-steps">
        <SetBox tall icon="link" tint="blue" tag="Step 1" name="They join with your link" line="They sign up from the link you sent." />
        <SetBox tall icon="pulse" tint="green" tag="Step 2" name="They run a first backtest" line={<span data-testid="invite-bonus-line">{bonusLine(v)}</span>} />
        <SetBox tall icon="gift" tint="purple" tag="Step 3" name="They use it on 3 different days" line="In their first 2 weeks. They get a month of Basic free, and you earn free time too." />
      </SetBoxes>
    </Card>
    <Card label="What you have earned">
      <CardHead title={<>What you have earned <TitleNote>so far</TitleNote></>} />
      {/* TABLE-SWEEP (owner, 29 Oct): what your invites have earned, never a sentence with the counts in it */}
      <FigureTiles label="Your invites" testId="invite-status" cols={tiles.length % 3 ? undefined : 3} tiles={tiles.map((t) => ({ label: t.name, value: t.cap == null ? t.value : <><span>{t.value}</span><small className="inv-of"> of {t.cap}</small></>, note: t.note, icon: EARNED[t.id]?.[0] ?? "list", tint: EARNED[t.id]?.[1], testId: `earned-${t.id}`,
        under: t.cap ? <SplitBar thin label={t.name} parts={[{ id: "done", name: "so far", value: Math.min(t.used ?? 0, t.cap), tint: "blue" }, { id: "left", name: "left", value: Math.max(0, t.cap - (t.used ?? 0)), tint: "grey" }]} /> : undefined }))} />
    </Card>
    <Card label="What you get">
      <CardHead title="What you get" />
      <LineRows label="What you get" testId="invite-reward-line">{youGet(v).map((g) => <LineRow key={g.id} icon={GET[g.id][0]} tint={GET[g.id][1]} name={g.name} line={g.line}><b className="inv-gets">{g.gets}</b></LineRow>)}</LineRows>
      <p className="k-small k-muted" data-testid="invite-start">{youStart(paid)}</p>
    </Card>
    </>
  );
}
