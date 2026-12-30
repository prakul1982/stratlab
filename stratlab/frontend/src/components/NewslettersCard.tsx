import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api, ApiError } from "../lib/api";
import { useApp } from "../lib/app";
import { HELP } from "../lib/help";
import type { Cadence, NewsletterPrefs } from "../lib/news";
import { track } from "../lib/analytics";
import { Badge, Card, CardHead, ErrorState, PlanNote, Seg, Skeleton, TitleNote } from "./kit";
import type { IconName, Tint } from "./kit/blocks";
import { SetBox, SetBoxes } from "./SetBox";

type Key = "market_in" | "market_us" | "my_stocks";
const ROWS: [Key, string, string, IconName, Tint][] = [["market_in", "Market brief: India", "Daily about 4:15 PM India time", "building", "green"], ["market_us", "Market brief: US", "Daily by 5:15 PM New York time", "globe", "blue"],
  ["my_stocks", "My stocks", "What changed for yours, after each close", "book", "purple"]];
const CHOICES: [Cadence, string][] = [["daily", "Daily"], ["weekly", "Weekly"], ["off", "Off"]];

/** Which plan a choice needs, or null when this plan allows it. */
function needs(p: NewsletterPrefs, key: Key, c: Cadence): string | null {
  if (c === "off") return null;
  // weekly editions are for everyone; daily ones are Basic and up
  if (key === "my_stocks") return c === "daily" && p.allowed?.my_stocks_daily === false ? "Basic" : null;
  return c === "daily" && p.allowed?.market_daily === false ? "Basic" : null;
}

/** Settings → Notifications → Newsletters: how often each brief is emailed, and where to. Saves on each change. */
export function NewslettersCard() {
  const { notify, fail } = useApp();
  const [prefs, setPrefs] = useState<NewsletterPrefs | null>(null);
  const [state, setState] = useState<"loading" | "ready" | "missing" | "error">("loading");
  const [busy, setBusy] = useState<Key | "confirm" | null>(null);
  // a Daily picked on a plan with the weekly editions only: said with its plan and price, not a dead button (DP2-030)
  const [asked, setAsked] = useState<{ key: Key; plan: string } | null>(null);
  const [tries, setTries] = useState(0);

  useEffect(() => {
    let live = true;
    setState("loading");
    api<NewsletterPrefs>("/me/newsletters")
      .then((p) => { if (!live) return; if (p && p.market_in) { setPrefs(p); setState("ready"); } else setState("missing"); })
      .catch((e: ApiError) => { if (live) setState(e.status === 404 ? "missing" : "error"); });
    return () => { live = false; };
  }, [tries]);

  const set = async (key: Key, c: Cadence) => {
    if (!prefs || prefs[key] === c) return;
    const before = prefs;
    setPrefs({ ...prefs, [key]: c });
    setBusy(key);
    try {
      const p = await api<NewsletterPrefs>("/me/newsletters", { method: "PUT", body: { [key]: c } });
      // this row's answer; the other rows keep what they show now, so a save still in flight isn't overwritten
      if (p && p.market_in) setPrefs((cur) => (cur ? { ...p, ...Object.fromEntries(ROWS.filter(([k]) => k !== key).map(([k]) => [k, cur[k]])) } : p));
      if (before[key] === "off" && c !== "off") track("newsletter subscribed", { kind: key, period: c });
      notify("Newsletter settings saved.");
    } catch (e) { setPrefs((cur) => (cur && cur[key] === c ? { ...cur, [key]: before[key] } : cur)); fail(e); } finally { setBusy(null); }
  };
  const confirmEmail = async () => {
    setBusy("confirm");
    try {
      const r = await api<{ sent_to: string }>("/me/email/confirm", { method: "POST" });
      notify(`We've sent a link to ${r.sent_to || prefs?.email || "your email"}. Open it to confirm.`);
    } catch (e) { fail(e); } finally { setBusy(null); }
  };

  return (
    <Card id="newsletters" label="Newsletters">
      <CardHead title={<>Newsletters <TitleNote>sent to your sign-in email</TitleNote></>} info={HELP.newsletters} actions={<Link to="/news" className="btn quiet sm">Read past issues</Link>} />
      {state === "loading" && <Skeleton label="Loading your newsletter settings" lines={3} />}
      {state === "missing" && <p className="k-small k-muted">Newsletter settings aren't available yet. Check back soon.</p>}
      {state === "error" && <ErrorState title="Couldn't load your newsletter settings" action={{ label: "Try again", onClick: () => setTries((n) => n + 1) }}>They couldn't be read just now.</ErrorState>}
      {state === "ready" && prefs && <>
        <SetBoxes n={3}>
          {ROWS.map(([key, title, when, icon, tint]) => (
            <SetBox key={key} icon={icon} tint={tint} name={title} line={when}>
              <Seg label={title} value={prefs[key]} onChange={(v) => { const plan = needs(prefs, key, v as Cadence); if (plan) { setAsked({ key, plan }); return; } setAsked(null); void set(key, v as Cadence); }}
                options={CHOICES.map(([c, name]) => {
                  const plan = needs(prefs, key, c);
                  return { value: c, label: plan ? `${name} · ${plan}` : name, disabled: busy === key };
                })} />
            </SetBox>
          ))}
        </SetBoxes>
        {asked && <PlanNote plan="basic">The daily {asked.key === "my_stocks" ? "My Stocks email" : "Market Brief"} is on the {asked.plan} plan. The weekly one is on every plan.</PlanNote>}
        {/* the first issue after turning one on is the next close's, never today's if the close has passed (R7M-005) */}
        <p className="k-note">A daily brief goes out after each market's close: India about 4:15 PM IST, the US by 5:15 PM New York time, once the closing prices have settled and every stock is counted, on trading days. If you turn one on after that, the first one comes after the next close. The weekly digest comes on Saturday morning.</p>
        {prefs.email ? (
          <div className="k-row">
            {/* LIVE1B-041: one sentence, not "Sent to ..." and then a boxed banner saying the same */}
            <span className="k-small">Sent to <b>{prefs.email}</b>{!prefs.confirmed && ". Newsletters start once you've confirmed it."}</span>
            {prefs.confirmed ? <Badge tone="ok">Confirmed</Badge>
              : <button type="button" className="btn outline sm" disabled={busy === "confirm"} onClick={() => void confirmEmail()}>{busy === "confirm" ? "Sending…" : "Confirm this email"}</button>}
          </div>
        ) : <p className="k-small k-muted">There's no email on your account yet, so issues only show on the News page.</p>}
      </>}
    </Card>
  );
}
