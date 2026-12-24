import { homeRegion } from "../lib/homeMarket";
import { useEffect, useState } from "react";
import { useLocation, useNavigate } from "react-router-dom";
import { api, CFG, supabase } from "../lib/api";
import { useApp } from "../lib/app";
import { ago, daysOld, fmtDate, HOLDINGS_OLD_DAYS, sourceWords } from "../lib/format";
import { aiCountText, aiMissingRow, serverRow } from "../lib/connection";
import { HELP } from "../lib/help";
import { planLabel } from "../lib/account";
import { viewForFocus } from "../lib/spaces";
import { COMPANIES_HINT, companiesPref, SCOPE_OPTIONS, type CompanyScope } from "../lib/companyScope";
import type { Focus, Level } from "../lib/types";
import { FOCUSES, LEVELS } from "../components/LevelPrompt";
import { AlertSettingsCard } from "../components/AlertSettings";
import { NewslettersCard } from "../components/NewslettersCard";
import { FollowsCard } from "../components/FollowsCard";
import { TipsCard } from "../components/TipsCard";
import { UsageTable } from "../components/StoredStamp";
import { ConnectCards } from "../components/ConnectedAccounts";
import { FamilyCard } from "../components/FamilyCard";
import { Badge, Card, CardHead, FieldGroup, LinkCard, Notice, PageHeader, Seg } from "../components/kit";
import { AccountWait } from "../components/AccountWait";
import { TileGrid } from "../components/TileGrid";

/* /settings: the things you set once. Four sections behind one Seg: where alerts and emails go, what you see first and the
 * theme, the accounts and files StratLab reads, and the connection check. The section is in the address (#notifications). */

const SECTIONS = [
  { value: "notifications", label: "Notifications" },
  { value: "experience", label: "Experience" },
  { value: "accounts", label: "Connected accounts" },
  { value: "family", label: "Family" },
  { value: "check", label: "Connection check" },
  { value: "usage", label: "Your usage" },
];
/** Older links and the ids of the cards inside a section. */
const ALIAS: Record<string, string> = { quota: "usage", limits: "usage", theme: "experience", newsletters: "notifications", emails: "notifications", follows: "notifications", alerts: "notifications", connected: "accounts", inbox: "accounts", zerodha: "accounts", connection: "check", members: "family", portfolios: "family" };

type Row = { t: string; s: "pass" | "fail" | "warn"; d: string };
const TONE = { pass: "ok", warn: "warn", fail: "warn" } as const;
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
      <PageHeader title="Settings" lede="Where your alerts and emails go, what you see first, the accounts and files StratLab reads, and what your plan allows." />
      <div className="k-section-nav"><Seg label="Settings sections" options={SECTIONS} value={section} onChange={go} /></div>
      {!me ? <Card label="Loading your settings"><AccountWait label="Loading your settings" /></Card> : <>
        {section === "notifications" && <><AlertSettingsCard /><FollowsCard /><TipsCard /><NewslettersCard /></>}
        {section === "experience" && <ExperienceCards />}
        {section === "accounts" && <><ConnectedAccounts /><ConnectCards /></>}
        {section === "family" && <FamilyCard />}
        {section === "check" && <ConnectionCheck />}
        {section === "usage" && (
          <Card id="usage" label="Your usage">
            <CardHead title="Your usage" info="Every limit your plan has, what you've used and when it starts again. Refreshes are for reads kept for everyone (an AI read, a theme): a Refresh writes it again for everyone who opens it next." />
            <UsageTable />
          </Card>
        )}
      </>}
    </div>
  );
}

function ExperienceCards() {
  const { me, focus, level, savePrefs: savePrefsApp, setLevel: setLevelApp, theme, setTheme } = useApp();
  const companies = companiesPref(me);
  // LIVE10A-023: each change says it was kept, or that it wasn't (a failed save showed nothing on the page)
  const [saved, setSaved] = useState<"saving" | "saved" | "failed" | null>(null);
  const track = (p: Promise<boolean>) => { setSaved("saving"); return p.then((ok) => setSaved(ok ? "saved" : "failed")); };
  const savePrefs = (p: Parameters<typeof savePrefsApp>[0]) => track(savePrefsApp(p));
  const setLevel = (l: Level) => track(setLevelApp(l));
  return (
    <>
      <Card id="experience" label="What you see first">
        <CardHead title="What you see first" info="Changes only which space the menu and home page open in, which settings start open, and which companies the calendars and Invest home open on. Every tool stays available."
          actions={saved && <span className={`k-note${saved === "failed" ? " k-warn-text" : ""}`} role="status" data-testid="prefs-saved">{saved === "saving" ? "Saving…" : saved === "saved" ? "Saved" : "Couldn't save the change. Pick it again to retry."}</span>} />
        {/* the choices two by two: one under the other left a wide card holding small switches in its left third (UI-FIX-1, R2) */}
        <div className="k-two">
        <FieldGroup label="What you're here for">
          <Seg label="What you're here for" options={FOCUSES.map(([f, title]) => ({ value: f, label: title }))} value={focus ?? ""}
            onChange={(f) => void savePrefs({ focus: f as Focus, space: viewForFocus(f as Focus)! })} />
          <p className="k-small k-muted k-hint-line">{focus ? FOCUSES.find(([f]) => f === focus)?.[2] : "Not set yet: pick one."}</p>
        </FieldGroup>
        {/* LIVE1B-041: named for what it asks, not for the tab it is in */}
        <FieldGroup label="How experienced you are">
          <Seg label="How experienced you are" options={LEVELS.map(([l, title]) => ({ value: l, label: title }))} value={level ?? ""} onChange={(l) => void setLevel(l as Level)} />
          <p className="k-small k-muted k-hint-line">{level ? LEVELS.find(([l]) => l === level)?.[2] : "Not set yet: pick one."}</p>
        </FieldGroup>
        {/* owner, 5 Nov: "give a global option": which companies the results, corporate actions, all-dates and filings pages and Invest home open
            on. Each page's own switch still changes that page only */}
        <FieldGroup label="Companies in calendars and Invest home">
          <Seg label="Companies in calendars and Invest home" options={SCOPE_OPTIONS} value={companies} onChange={(v) => void savePrefs({ companies: v as CompanyScope })} />
          <p className="k-small k-muted k-hint-line">{COMPANIES_HINT[companies]}</p>
        </FieldGroup>
        {/* Release 225: a US reader picked the US on page after page and each new page opened on India */}
        <FieldGroup label="Your market">
          <Seg label="Your market" options={[{ value: "IN", label: "India" }, { value: "US", label: "United States" }]} value={me?.prefs?.market ?? homeRegion()} onChange={(v) => void savePrefs({ market: v as "IN" | "US" })} />
          <p className="k-small k-muted k-hint-line">Pages with both markets open on this one. You can still switch on any page.</p>
        </FieldGroup>
        <FieldGroup label="Theme">
          <span id="theme" className="sr-only" />
          <Seg label="Theme" options={[{ value: "system", label: "Same as my device" }, { value: "light", label: "Light" }, { value: "dark", label: "Dark" }]}
            value={theme} onChange={(t) => setTheme(t as "light" | "dark" | "system")} />
        </FieldGroup>
        </div>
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
  const note = (v: Held | null | undefined, what: string) => v === undefined ? "Checking…" : v === null ? "" : v.updated_at ? `${what} · updated ${ago(v.updated_at)}` : "Nothing uploaded yet";
  return (
    <Card id="accounts" label="Connected accounts">
      <CardHead title="Connected accounts" info="Your holdings, funds and trades come from files you upload, numbers you type, or the connections below that update them by themselves. Each one shows when it last changed." />
      {/* the three files share the card's width: in four 240px columns they left the right quarter empty (VR3-009) */}
      <TileGrid className="k-linkcards" fill>
        {/* LIVE10B-043: the import's day said once, in India's time ("on 24 Oct" over "updated 25 Oct 2026" were one import) */}
        <LinkCard to="/holdings" title="My Holdings" note={h?.source && h.updated_at ? noun(h.count, "stock", "stocks") : note(h, noun(h?.count, "stock", "stocks"))}>
          {/* imported once, with the day: never "From your Zerodha login" beside "Zerodha · Not connected" as if it still came from there (LIVE9B-021);
              "once" said (LIVE12B-019: "Imported from your Zerodha login" beside "Not connected" still read as a live link) */}
          {h?.source ? `Imported once from ${sourceWords(h.source)}${h.updated_at ? ` on ${fmtDate(h.updated_at, { year: false, tz: "Asia/Kolkata" })}` : ""}${(daysOld(h.updated_at) ?? 0) >= HOLDINGS_OLD_DAYS ? `, ${daysOld(h.updated_at)} days ago` : ""}. Import a broker file or type them in.` : "Import a broker file or type your shares in."}
        </LinkCard>
        <LinkCard to="/money/mutual-funds" title="Mutual funds statement" note={note(mf, noun(mf?.count, "scheme", "schemes"))}>Upload your Consolidated Account Statement (PDF or CSV).</LinkCard>
        <LinkCard to="/tax-report" title="Broker tradebooks" note={note(tax, noun(tax?.count, "file", "files"))}>Upload tradebooks and tax P&amp;L files from any broker for your capital gains.</LinkCard>
      </TileGrid>
      <Notice label="Keeping up to date">A file stays as it was until you upload a newer one. Connect once below and what a connection covers updates by itself.</Notice>
    </Card>
  );
}

function ConnectionCheck() {
  const { me, fail } = useApp();
  const [checks, setChecks] = useState<Row[] | null>(null);
  const [checking, setChecking] = useState(false);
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
      add({ t: "Your account", s: "pass", d: `${planLabel(me)} plan, ${u.backtests_used} Backtests this month` });
    } catch (e) { fail(e); } finally { setChecking(false); }
  };

  return (
    <Card id="check" label="Connection check">
      <CardHead title="Connection check" info={HELP.connection}
        actions={<button type="button" className="btn quiet sm" disabled={checking} onClick={() => void run()}>{checking ? "Checking…" : "Run check"}</button>} />
      {!checks && <p className="k-small k-muted k-hint-line">If something isn't loading: checks your sign-in, the server, each market's data and the AI builder.</p>}
      {checks?.map((r) => (
        <div key={r.t} className="k-line-row">
          <span className="k-line-text"><b>{r.t}</b><span className="k-sub-line">{r.d}</span></span>
          <Badge tone={TONE[r.s]}>{WORD[r.s]}</Badge>
        </div>
      ))}
    </Card>
  );
}
