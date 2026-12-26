import { useCallback, useEffect, useState } from "react";
import { api } from "../../lib/api";
import { useApp } from "../../lib/app";
import { dateOnly } from "../../lib/format";
import { Badge, Card, CardHead, ConfirmDialog, ErrorState, FactTable, Skeleton } from "../../components/kit";

/* auto105: Admin → Emails and posts → Growth and sign-up emails. The owner's two switches (both off until they approve: the lifecycle emails' new wording, and the
 * weekly theme articles in search) and what the hands-free loops did: invites and the invite bonus, guest tests saved after sign-in, and
 * visits from shared links (people only). Backend: GET /admin/growth, PUT /admin/growth/flags (app/growth.py). */

type Growth = {
  flags: { emails: boolean; weekly_index: boolean }; month: string;
  invites: { inviters: number; joined: number; joined_this_month: number };
  bonus: { size: number; cap: number; friends_this_month: number; inviters_capped: number; ever: number };
  guest_saves: { ever: number; this_month: number };
  share_visits: { r: number; v: number; days: [string, number, number][] };
  articles: { slug: string; title: string; at: string; indexable: boolean; published: boolean; url: string }[];
};

const SWITCH: Record<keyof Growth["flags"], { name: string; on: string; off: string }> = {
  emails: { name: "New lifecycle emails",
    off: "Off: the welcome and day-2 emails go in their old words; the founding-offer reminder and the free deck note are not sent. Read all four in Emails, then turn on.",
    on: "On: new accounts get the new welcome and day-2 emails; active Free accounts get the founding-offer reminder 7 days before it ends and the free deck note in the first week of a month." },
  weekly_index: { name: "Weekly articles in search",
    off: "Off: each Wednesday's theme article is published at its address but kept out of search, the blog's lists, the sitemap and the feed.",
    on: "On: the weekly theme articles are listed on the blog and open to search, the ones already made too." },
};

export function GrowthPanel() {
  const { fail, notify } = useApp();
  const [g, setG] = useState<Growth | null>(null);
  const [failed, setFailed] = useState(false);
  const [ask, setAsk] = useState<keyof Growth["flags"] | null>(null);
  const [busy, setBusy] = useState(false);
  const load = useCallback(async () => {
    setFailed(false);
    try { setG(await api<Growth>("/admin/growth")); } catch { setFailed(true); }
  }, []);
  useEffect(() => { void load(); }, [load]);
  const flip = async () => {
    if (!g || !ask) return;
    setBusy(true);
    try {
      setG(await api<Growth>("/admin/growth/flags", { method: "PUT", body: { name: ask, on: !g.flags[ask] } }));
      notify(`${SWITCH[ask].name}: ${g.flags[ask] ? "off" : "on"}.`);
    } catch (e) { fail(e); } finally { setBusy(false); setAsk(null); }
  };
  if (!g) return <Card label="Growth loops">{failed ? <ErrorState title="The growth loops couldn't be read" action={{ label: "Try again", onClick: () => void load() }} /> : <Skeleton label="Loading the growth loops" lines={3} />}</Card>;
  const rows = [
    { id: "inv", k: "Friends who joined through invite links", v: `${g.invites.joined} (${g.invites.joined_this_month} this month) from ${g.invites.inviters} inviter${g.invites.inviters === 1 ? "" : "s"}` },
    { id: "bonus", k: `Invite bonus this month (+${g.bonus.size} backtests each side)`, v: `${g.bonus.friends_this_month} friend${g.bonus.friends_this_month === 1 ? "" : "s"}${g.bonus.inviters_capped ? `, ${g.bonus.inviters_capped} at the cap of ${g.bonus.cap}` : ""} · ${g.bonus.ever} ever` },
    { id: "guest", k: "Guest tests saved after sign-in", v: `${g.guest_saves.this_month} this month · ${g.guest_saves.ever} ever` },
    { id: "share", k: "Visits from shared links, last 30 days (people)", v: `${g.share_visits.r + g.share_visits.v}: ${g.share_visits.r} to themes and company analyses, ${g.share_visits.v} to backtest verdicts` },
  ];
  return (
    <Card testId="admin-growth" label="Growth loops">
      <CardHead title="Growth loops" info="What the hands-free loops did, and your two switches. Both switches are off until you turn them on: the new emails after you've read their words in Emails, the weekly articles in search after you've read one on the blog. Nothing here sends anything by itself." />
      {(Object.keys(SWITCH) as (keyof Growth["flags"])[]).map((k) => (
        <div key={k} className="k-spread" data-testid={`growth-flag-${k}`}>
          <span className="k-small"><b>{SWITCH[k].name}</b> {g.flags[k] ? <Badge tone="ok">On</Badge> : <Badge>Off</Badge>}<br /><span className="k-muted">{g.flags[k] ? SWITCH[k].on : SWITCH[k].off}</span></span>
          <button type="button" className={`btn sm${g.flags[k] ? " quiet danger" : " outline"}`} onClick={() => setAsk(k)}>{g.flags[k] ? "Turn off" : "Turn on"}</button>
        </div>
      ))}
      <FactTable label="Growth loops this month" itemHead="Loop" figureHead="So far" rows={rows} />
      <p className="k-small k-muted" data-testid="growth-articles">
        {g.articles.length ? <>Weekly theme articles: {g.articles.slice(0, 3).map((a, i) => <span key={a.slug}>{i ? " · " : ""}<a className="link" href={a.url} target="_blank" rel="noreferrer">{a.title}<span className="sr-only"> (opens in a new tab)</span></a> ({dateOnly(a.at)}{a.indexable ? "" : ", not in search"})</span>)}</>
          : "No weekly theme article yet: the first is written on Wednesday from 9:00 IST."}
      </p>
      {ask && (
        <ConfirmDialog title={`Turn ${g.flags[ask] ? "off" : "on"} ${SWITCH[ask].name.toLowerCase()}?`} confirmLabel={g.flags[ask] ? "Turn off" : "Turn on"} danger={g.flags[ask]} busy={busy}
          onConfirm={() => void flip()} onClose={() => setAsk(null)}>{g.flags[ask] ? SWITCH[ask].off : SWITCH[ask].on}</ConfirmDialog>
      )}
    </Card>
  );
}
