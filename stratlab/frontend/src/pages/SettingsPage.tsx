import { homeRegion } from "../lib/homeMarket";
import { useEffect, useState } from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";
import { api, CFG, supabase } from "../lib/api";
import { useApp } from "../lib/app";
import { ago, daysOld, fmtDate, HOLDINGS_OLD_DAYS, sourceWords } from "../lib/format";
import { aiCountText, aiMissingRow, checkSum, serverRow } from "../lib/connection";
import { HELP } from "../lib/help";
import { planLabel } from "../lib/account";
import { viewForFocus } from "../lib/spaces";
import { COMPANIES_HINT, companiesPref, SCOPE_OPTIONS, type CompanyScope } from "../lib/companyScope";
import type { Focus, Level } from "../lib/types";
import { FOCUSES, LEVELS } from "../components/LevelPrompt";
import { AlertSettingsCard } from "../components/AlertSettings";
import { NewslettersCard } from "../components/NewslettersCard";
import { FollowsCard } from "../components/FollowsCard";
import { UsageCards } from "../components/UsageCards";
import { ConnectCards } from "../components/ConnectedAccounts";
import { FamilyCard } from "../components/FamilyCard";
import { Card, CardHead, PageHeader, TitleNote } from "../components/kit";
import { Tag, type IconName, type Tint } from "../components/kit/blocks";
import { ChoiceBoxes, SetBox, SetBoxes, StandLine, type Choice } from "../components/SetBox";
import { useFamily } from "../lib/member";
import { AccountWait } from "../components/AccountWait";
import "./settings.css";

/* /settings: the things you set once. Six sections as six boxes (the owner's pictures of 29 Dec 2026): where alerts and emails go, what you see first and the
 * theme, the accounts and files StratLab reads, the family, the connection check and what the plan allows. The section is in the address (#notifications). */

const SECTIONS = [
  { value: "notifications", label: "Notifications", line: "What is sent, and where", icon: "bell", tint: "orange" },
  { value: "experience", label: "Experience", line: "What you see first", icon: "sliders", tint: "gold" },
  { value: "accounts", label: "Connected accounts", line: "Brokers and statements", icon: "link", tint: "blue" },
  { value: "family", label: "Family", line: "The people you keep", icon: "people", tint: "purple" },
  { value: "check", label: "Connection check", line: "Is everything working", icon: "check", tint: "green" },
  { value: "usage", label: "Your usage", line: "What your plan allows", icon: "list", tint: "grey" },
] as const;
/** Older links and the ids of the cards inside a section. */
const ALIAS: Record<string, string> = { quota: "usage", limits: "usage", theme: "experience", newsletters: "notifications", emails: "notifications", follows: "notifications", alerts: "notifications", connected: "accounts", inbox: "accounts", zerodha: "accounts", upstox: "accounts", dhan: "accounts", angelone: "accounts", ibkr: "accounts", docs: "accounts", "pick-broker": "accounts", connection: "check", members: "family", portfolios: "family" };

type Row = { t: string; s: "pass" | "fail" | "warn"; d: string };
const TONE = { pass: "green", warn: "orange", fail: "red" } as const;
const WORD = { pass: "OK", warn: "Check", fail: "Problem" } as const;

export function SettingsPage() {
  const { me } = useApp();
  const loc = useLocation();
  const nav = useNavigate();
  const asked = loc.hash.replace("#", "");
  const section = SECTIONS.some((s) => s.value === asked) ? asked : ALIAS[asked] ?? "notifications";
  // each section is its own history entry, so Back returns to the section before (and then to the page before Settings)
  const go = (v: string) => { if (v !== section) nav({ hash: v }); };
  // a link to one card (#alerts, #emails, #newsletters: the emails' "Manage emails" links) opens its section and
  // scrolls to the card once it is on the page
  useEffect(() => {
    if (!me || !asked || asked === section) return;
    let tries = 0, timer = 0;
    const find = () => {
      const card = document.getElementById(asked);
      if (card) card.scrollIntoView({ block: "start" });
      else if (tries++ < 20) timer = window.setTimeout(find, 100);
    };
    find();
    return () => window.clearTimeout(timer);
  }, [me, asked, section]);

  return (
    <div className="k-page">
      <PageHeader title="Settings" lede="Set these once. Every page follows them." />
      <Sections section={section} go={go} />
      {!me ? <Card label="Loading your settings"><AccountWait label="Loading your settings" /></Card> : <>
        {section === "notifications" && <><AlertSettingsCard /><NewslettersCard /><FollowsCard /></>}
        {section === "experience" && <ExperienceCards />}
        {section === "accounts" && <><ConnectedAccounts /><ConnectCards /></>}
        {section === "family" && <FamilyCard />}
        {section === "check" && <ConnectionCheck />}
        {section === "usage" && <UsageCards />}
      </>}
    </div>
  );
}

/** The six boxes. Family's line is the person's own count once it is known. */
function Sections({ section, go }: { section: string; go: (v: string) => void }) {
  const { me } = useApp(), { family } = useFamily();
  const limit = family?.limit ?? me?.plan_info?.family_members ?? 0;
  const people = !family ? undefined : limit > 0 ? `${family.members.length} of ${limit} added` : "On Basic and Pro";
  return <ChoiceBoxes label="Settings sections" look="tabs" n={6} value={section} onChange={go} options={SECTIONS.map((x): Choice => ({ value: x.value, name: x.label, icon: x.icon, tint: x.tint, line: x.value === "family" && people ? people : x.line }))} />;
}

const FOCUS_LOOK: Record<Focus, [IconName, Tint]> = { trade: ["candles", "orange"], invest: ["building", "green"], money: ["wallet", "gold"], both: ["grid", "blue"] };
const LEVEL_LOOK: Record<Level, [IconName, Tint]> = { new: ["flag", "green"], some: ["line", "blue"], pro: ["bolt", "purple"] };
/** A small page in the theme's own colours, so the choice is seen before it is made. */
const ThemeArt = ({ of }: { of: "light" | "dark" | "system" }) => <span className="set-art" data-of={of} aria-hidden="true"><i /><span><b /><u /></span></span>;

function ExperienceCards() {
  const { me, focus, level, savePrefs: savePrefsApp, setLevel: setLevelApp, theme, setTheme } = useApp();
  const companies = companiesPref(me);
  // LIVE10A-023: each change says it was kept, or that it wasn't (a failed save showed nothing on the page)
  const [saved, setSaved] = useState<"saving" | "saved" | "failed" | null>(null);
  const track = (p: Promise<boolean>) => { setSaved("saving"); return p.then((ok) => setSaved(ok ? "saved" : "failed")); };
  const savePrefs = (p: Parameters<typeof savePrefsApp>[0]) => track(savePrefsApp(p));
  const setLevel = (l: Level) => track(setLevelApp(l));
  const keeping = saved && <span className={`k-note${saved === "failed" ? " k-warn-text" : ""}`} role="status" data-testid="prefs-saved">{saved === "saving" ? "Saving…" : saved === "saved" ? "Saved" : "Couldn't save the change. Pick it again to retry."}</span>;
  return (
    <>
      <Card id="experience" label="What you're here for">
        <CardHead title={<>What you're here for <TitleNote>{focus ? "sets the space the menu and home page open in" : "Not set yet: pick one."}</TitleNote></>} info="Changes only which space the menu and home page open in, which settings start open, and which companies the calendars and Invest home open on. Every tool stays available." actions={keeping} />
        <ChoiceBoxes label="What you're here for" n={4} value={focus ?? ""} onChange={(f) => void savePrefs({ focus: f as Focus, space: viewForFocus(f as Focus)! })}
          options={FOCUSES.map(([f, name, line]) => ({ value: f, name, line, icon: FOCUS_LOOK[f][0], tint: FOCUS_LOOK[f][1] }))} />
      </Card>
      {/* LIVE1B-041: named for what it asks, not for the tab it is in */}
      <Card label="How experienced you are">
        <CardHead title={<>How experienced you are <TitleNote>{level ? "every tool stays, only what starts open changes" : "Not set yet: pick one."}</TitleNote></>} />
        <ChoiceBoxes label="How experienced you are" n={3} value={level ?? ""} onChange={(l) => void setLevel(l as Level)} options={LEVELS.map(([l, name, line]) => ({ value: l, name, line, icon: LEVEL_LOOK[l][0], tint: LEVEL_LOOK[l][1] }))} />
      </Card>
      <div className="k-two">
        {/* Release 225: a US reader picked the US on page after page and each new page opened on India */}
        <Card label="Your market">
          <CardHead title={<>Your market <TitleNote>the one that opens first</TitleNote></>} info="Pages with both markets open on this one. You can still switch on any page." />
          <ChoiceBoxes label="Your market" n={2} value={me?.prefs?.market ?? homeRegion()} onChange={(v) => void savePrefs({ market: v as "IN" | "US" })}
            options={[{ value: "IN", name: "India", line: "Prices in rupees, India time.", icon: "building", tint: "orange" }, { value: "US", name: "United States", line: "Prices in dollars, New York time.", icon: "globe", tint: "blue" }]} />
        </Card>
        {/* owner, 5 Nov: "give a global option": which companies the results, corporate actions, all-dates and filings pages and Invest home open
            on. Each page's own switch still changes that page only */}
        <Card label="Companies in calendars and Invest home">
          <CardHead title={<>Companies in calendars <TitleNote>and Invest home</TitleNote></>} info={`All companies: ${COMPANIES_HINT.all} My stocks: ${COMPANIES_HINT.mine} Each page's own switch still changes that page only.`} />
          <ChoiceBoxes label="Companies in calendars and Invest home" n={2} value={companies} onChange={(v) => void savePrefs({ companies: v as CompanyScope })}
            options={SCOPE_OPTIONS.map((o) => ({ value: o.value, name: o.label, line: o.value === "all" ? "Every company, yours marked." : "Only what you watch, hold or test.", icon: o.value === "all" ? "list" : "book", tint: o.value === "all" ? "gold" : "purple" }))} />
        </Card>
      </div>
      <Card id="theme" label="Theme">
        <CardHead title={<>Theme <TitleNote>light or dark</TitleNote></>} />
        <ChoiceBoxes label="Theme" n={3} value={theme} onChange={(t) => setTheme(t as "light" | "dark" | "system")}
          options={[{ value: "system", name: "Same as my device", line: "Changes when your device does", art: <ThemeArt of="system" /> }, { value: "light", name: "Light", line: "Warm paper", art: <ThemeArt of="light" /> }, { value: "dark", name: "Dark", line: "Easy at night", art: <ThemeArt of="dark" /> }]} />
      </Card>
    </>
  );
}

type Held = { updated_at: string | null; source?: string | null; count?: number | null };
const noun = (n: number | null | undefined, one: string, many: string) => (n == null ? "" : `${n.toLocaleString("en-IN")} ${n === 1 ? one : many}`);

/** The files StratLab reads your accounts from, with when each last changed. The connections that update them by themselves
 * are the cards after it (ConnectedAccounts.tsx). */
function ConnectedAccounts() {
  const [h, setH] = useState<Held | null | undefined>(undefined);
  const [mf, setMf] = useState<Held | null | undefined>(undefined);
  const [tax, setTax] = useState<Held | null | undefined>(undefined);
  useEffect(() => {
    let live = true;
    const get = <T,>(path: string, pick: (x: T) => Held, set: (v: Held | null) => void) =>
      api<T>(path).then((x) => { if (live) set(pick(x)); }).catch(() => { if (live) set(null); });
    void get<{ updated_at: string | null; source: string | null; totals: { count: number } }>("/holdings", (x) => ({ updated_at: x.updated_at, source: x.source, count: x.totals?.count }), setH);
    void get<{ updated_at: string | null; total: { schemes: number } }>("/money/mutual-funds", (x) => ({ updated_at: x.updated_at, count: x.total?.schemes }), setMf);
    void get<{ updated_at: string | null; files: unknown[] }>("/tax", (x) => ({ updated_at: x.updated_at, count: x.files?.length }), setTax);
    return () => { live = false; };
  }, []);
  const note = (v: Held | null | undefined, none: string) => v === undefined ? "Checking…" : v === null ? "Couldn't be read just now. What is saved is still there." : v.updated_at ? `Updated ${ago(v.updated_at)}` : none;
  const tag = (v: Held | null | undefined, one: string, many: string) => v === undefined || v === null ? undefined : v.updated_at && v.count != null ? <Tag tint="blue">{noun(v.count, one, many)}</Tag> : <Tag>None yet</Tag>;
  return (
    <Card id="accounts" label="What StratLab reads now">
      <CardHead title={<>What StratLab reads now <TitleNote>each stays as it was until a newer one comes</TitleNote></>} info="Your holdings, funds and trades come from files you upload, numbers you type, or the connections below that update them by themselves. Each one shows when it last changed. Connect once below and what a connection covers updates by itself." />
      <SetBoxes n={3}>
        {/* LIVE10B-043: the import's day said once, in India's time ("on 24 Oct" over "updated 25 Oct 2026" were one import); imported once, with the day: never "From your Zerodha login"
            beside "Zerodha · Not connected" as if it still came from there (LIVE9B-021, LIVE12B-019) */}
        <SetBox icon="wallet" tint="blue" name="My Holdings" tag={tag(h, "stock", "stocks")}
          line={h?.source ? `Imported once from ${sourceWords(h.source)}${h.updated_at ? ` on ${fmtDate(h.updated_at, { year: false, tz: "Asia/Kolkata" })}` : ""}${(daysOld(h.updated_at) ?? 0) >= HOLDINGS_OLD_DAYS ? `, ${daysOld(h.updated_at)} days ago` : ""}` : note(h, "Import a broker file or type your shares in")}>
          <Link className="btn quiet" to="/holdings">Open holdings</Link></SetBox>
        <SetBox icon="percent" tint="purple" name="Mutual funds statement" tag={tag(mf, "scheme", "schemes")} line={note(mf, "Your Consolidated Account Statement, PDF or CSV")}>
          <Link className="btn quiet" to="/money/mutual-funds">Open mutual funds</Link></SetBox>
        <SetBox icon="doc" tint="orange" name="Broker tradebooks" tag={tag(tax, "file", "files")} line={note(tax, "Tradebooks and tax P&L files, for your capital gains")}>
          <Link className="btn quiet" to="/tax-report">{tax?.updated_at ? "Open the tax report" : "Upload a tradebook"}</Link></SetBox>
      </SetBoxes>
    </Card>
  );
}

const CHECK_LOOK: [RegExp, IconName, Tint][] = [[/^Signed in/, "person", "blue"], [/server$/, "pulse", "green"], [/^India/, "building", "orange"], [/^US/, "globe", "blue"], [/^Crypto/, "coins", "gold"], [/^AI/, "bolt", "purple"], [/account$/, "wallet", "blue"]];
const looks = (t: string): [IconName, Tint] => { const l = CHECK_LOOK.find(([re]) => re.test(t)); return l ? [l[1], l[2]] : ["line", "teal"]; };
function ConnectionCheck() {
  const { me, fail } = useApp();
  const [checks, setChecks] = useState<Row[] | null>(null);
  const [checking, setChecking] = useState(false);
  const [ran, setRan] = useState<string | null>(null);
  if (!me) return null;
  const u = me.usage;

  const run = async () => {
    setChecking(true);
    const rows: Row[] = [];
    const add = (r: Row) => { rows.push(r); setChecks([...rows]); };
    try {
      const { data } = await supabase.auth.getSession();
      add({ t: "Signed in", s: data.session ? "pass" : "fail", d: data.session?.user.email || "Not signed in. Sign out and in again." });
      let health: { data_online: boolean; ai_configured: boolean } | null = null;
      try { health = await (await fetch(CFG.API_BASE + "/health")).json(); add({ t: "StratLab server", ...serverRow(true, !!me.is_admin, CFG.API_BASE) }); }
      catch { add({ t: "StratLab server", ...serverRow(false, !!me.is_admin, CFG.API_BASE) }); return; }
      const markets = await api<{ name: string; status: string }[]>("/markets");
      for (const m of markets.filter((x) => x.status !== "soon")) {
        add({ t: /data$/i.test(m.name) ? m.name : `${m.name} data`, s: m.status === "live" ? "pass" : "warn", d: m.status === "live" ? "Online" : "Offline right now" });
      }
      if (!health?.ai_configured) add({ t: "AI strategy builder", ...aiMissingRow(!!me.is_admin) });
      else if (!me.is_admin) add({ t: "AI strategy builder", s: "pass", d: "Online" });
      else {
        // only the owner tests every provider: each test spends the shared free AI allowance
        add({ t: "AI strategy builder", s: "warn", d: "Testing each provider…" });
        try {
          const r = await api<{ providers: { name: string; label: string; ok: boolean; quota?: boolean; error: string | null; model: string | null; ms: number }[];
            view?: { providers: { name: string; configured: boolean; result: string | null }[] } }>("/admin/ai/test", { method: "POST" });
          rows.pop();
          // counted as Admin counts: by each provider's own reading (a short rate limit still works), not by this one test
          const seen = r.view?.providers ?? [];
          const set = seen.filter((p) => p.configured);
          const readOf = (name: string) => set.find((p) => p.name === name)?.result;
          const working = set.length ? set.filter((p) => p.result === "working").length : r.providers.filter((p) => p.ok).length;
          add({ t: "AI strategy builder", s: working ? "pass" : "fail",
            d: working ? aiCountText(working, set.length || r.providers.length, seen.length || r.providers.length) : "No provider answered, so the simple converter is used. See the reasons below." });
          for (const p of r.providers) {
            const up = p.ok || readOf(p.name) === "working";
            add({ t: `AI: ${p.label}`, s: up ? "pass" : p.quota ? "warn" : "fail",
              d: p.ok ? `Working${p.model ? ` with ${p.model}` : ""}, answered in ${(p.ms / 1000).toFixed(1)}s` : up ? (p.quota ? "Working; rate limited right now" : p.error || "Working") : p.error || "Failed" });
          }
        } catch (e) {
          rows.pop();
          add({ t: "AI strategy builder", s: "warn", d: `Couldn't run the AI test: ${(e as Error).message}` });
        }
      }
      add({ t: "Your account", s: "pass", d: `${planLabel(me)} plan, ${u.backtests_used} ${u.backtests_used === 1 ? "backtest" : "backtests"} this month` });
    } catch (e) { fail(e); } finally { setChecking(false); setRan(new Date().toISOString()); }
  };

  const sum = checks && !checking && checks.length ? checkSum(checks) : null;
  return (
    <Card id="check" label="Connection check">
      <CardHead title={<>Connection check {ran && !checking && <TitleNote>last run {ago(ran)}</TitleNote>}</>} info={HELP.connection}
        actions={<button type="button" className="btn" disabled={checking} onClick={() => void run()}>{checking ? "Checking…" : "Run check"}</button>} />
      {!checks && <p className="k-small k-muted k-hint-line">If something isn't loading: checks your sign-in, the server, each market's data and the AI builder.</p>}
      {sum && <StandLine live icon={sum.ok ? "check" : "warn"} tint={sum.ok ? "green" : sum.bad ? "red" : "orange"} name={sum.name} testId="check-sum">{sum.line}</StandLine>}
      {checks && <SetBoxes n={3}>{checks.map((r) => <SetBox key={r.t} testId="check-row" icon={looks(r.t)[0]} tint={looks(r.t)[1]} name={r.t} line={r.d} tag={<Tag tint={TONE[r.s]}>{WORD[r.s]}</Tag>} />)}</SetBoxes>}
    </Card>
  );
}
