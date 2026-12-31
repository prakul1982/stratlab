import { useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { useLocation, useNavigate } from "react-router-dom";
import { api, supabase } from "../lib/api";
import { searchAiNotice } from "../lib/aiReason";
import { useApp } from "../lib/app";
import { readRecent } from "../lib/recent";
import { match, OWN_PAGES, resolve } from "../lib/features";
import { toldBy, wordAsked } from "../content/words";
import { matchHelp } from "../lib/helpTopics";
import { askExamples, useRotating } from "../lib/rotating";
import type { Experiment, Instrument, Notebook } from "../lib/types";
import { buildIdea, findInstrument } from "./IdeaComposer";
import { track, trackBacktest } from "../lib/analytics";
import { Book, Close, Compass, Lens, Search, Sparkle, Upload } from "./Icons";
import { SPACES, spaceOf, type Space } from "../lib/spaces";
import { pageAt } from "../lib/nav";
import { placeLabel } from "../lib/placeTrail";
import { useDialogFocus } from "./kit/Dialog";
import { asksContract, companyFirst, companyHits, compareTo, firstForQuestion, isCompany, namesFeature, offerIdeas, pickCompany, strongPage, type CompanyHit } from "../lib/paletteRank";
import { signOutHere } from "../lib/signout";
import { stopIsDefault } from "../lib/rules";
import { fitGaps } from "../lib/notebookSave";

interface Idea { title: string; text: string; why: string; market: string; symbol: string | null; tf: string }
/** `space`: which of Trade, Invest and Money the result opens in, shown as a small label. */
interface Row { key: string; icon: ReactNode; title: string; sub?: string; space?: Space | null; run: () => void }
interface Ask { action: string; text?: string; market?: string | null; symbol?: string | null; page?: string | null; answer?: string; title?: string | null; fallback?: boolean; limit?: boolean; message?: string }

const PAGES: Record<string, string> = { paper: "/paper", options: "/options", library: "/library", research: "/research", import: "/import",
  notebooks: "/notebooks", new: "/new", trade: "/trade", invest: "/invest", money: "/money", account: "/account", settings: "/settings", plans: "/plans", themes: "/research/themes", pulse: "/research/pulse", watchlist: "/research/watchlist" };
const HISTORY = { "1d": 1825, "1h": 365 } as Record<string, number>;

const LAST_MARKET = "stratlab.lastMarket";
const lastMarket = () => { try { return localStorage.getItem(LAST_MARKET) || "IN"; } catch { return "IN"; } };
/** Investor phrasings that should open a page directly, before any AI guessing. `name` is a company to look up. */
type Intent = { title: string; sub: string; to?: string; deep?: string; compare?: [string, string] };
/** A page's name where it is now (IA-1): "Market today › Sectors (Sector rotation)". */
const here = (to: string) => { const l = pageAt(to); return l ? placeLabel(l, true) : to; };
function intentFor(q: string): Intent | null {
  const t = q.trim();
  let m = t.match(/^(?:deep ?dive|deepdive)(?:\s+(?:on|of|into|for))?\s+(.+)$/i) || t.match(/^(.+?)\s+deep ?dive$/i);
  if (m) return { title: `Full analysis: ${m[1]}`, sub: "Its business, 10 years of numbers, capex plans and whether management delivered", deep: m[1] };
  m = t.match(/^compare\s+(.+?)\s+(?:and|vs\.?|versus|with)\s+(.+)$/i);
  if (m) return { title: `Compare ${m[1]} and ${m[2]}`, sub: "Side by side, with an AI read", compare: [m[1], m[2]] };
  if (/\bsector(s)?\b.*\b(lead|leading|rotat|strong|weak|lagging|improving)|sector rotation/i.test(t))
    return { title: here("/research/rotation"), sub: "Which sectors lead, weaken, lag or improve against the market", to: "/research/rotation" };
  if (/market breadth|advances?.{0,3}declines?|\ba\/?d line\b|mcclellan|new (52.week )?highs (and|vs\.?) lows|stocks above (the |their )?(20|50|200)/i.test(t))
    return { title: here("/invest/breadth"), sub: "How many stocks rose, fell, sit above their averages or made new highs and lows", to: "/invest/breadth" };
  if (/red flags?|\bqip\b|pledge|fund ?raise|auditor resign/i.test(t))
    return { title: here("/research/filings"), sub: "Fund raises, pledges, resignations and defaults filed in the last 3 months", to: "/research/filings" };
  if (/stage ?(2|two)|supertrend|\bst ?s2\b/i.test(t))
    return { title: here("/research/scan"), sub: "Which stocks are in Stage 2 with the Supertrend up",
             to: /nifty ?50/i.test(t) ? "/research/scan?set=nifty50" : /bank ?nifty/i.test(t) ? "/research/scan?set=banknifty" : "/research/scan" };
  if (/dividend|ex[- ]?date|record date|bonus (issue|share)|stock split|corporate action/i.test(t))
    return { title: here("/research/corporate-actions"), sub: "Dividends, bonus issues and splits by ex-date, for your stocks or every company", to: "/research/corporate-actions" };
  if (/capital gains?|\b(st|lt)cg\b|tax (report|p&l|loss|harvest)|tradebook|grandfather/i.test(t))
    return { title: here("/tax-report"), sub: "Short- and long-term capital gains by financial year, from your tradebooks", to: "/tax-report" };
  if (/my holdings|my portfolio|(import|upload) (my )?(holdings|portfolio)|holdings (file|csv)/i.test(t))
    return { title: "My Holdings", sub: "Your stocks from your broker's file: value, P&L, sectors and filings", to: "/holdings" };
  if (/investor home|at a glance|my watchlist|watchlist overview/i.test(t))
    return { title: "Watchlist at a glance", sub: "Every watchlist company: trend, sector, red flags, checklist", to: "/research/investor" };
  return null;
}

/** The company directory "Look up a company" uses: it answers when the India feed is off and allows for a typo (DI-001). */
type Suggested = { symbol: string; id: string; name: string; exchange: string; market: "IN" | "US"; match?: number };
const suggestCompanies = (q: string) =>
  api<{ rows: Suggested[] }>(`/suggest/companies?ranked=true&q=${encodeURIComponent(q.trim().slice(0, 40))}`).then((r) => r.rows ?? []).catch(() => [] as Suggested[]);

/** A listed company (a stock or ETF with a company page) for a name, in any market: the exact symbol first, else the best
 * match the search gives, else the company directory's (the feed off at a weekend, DI-001). Null when nothing like it is listed. */
async function findCompany(name: string): Promise<{ symbol: string; market: "IN" | "US" } | null> {
  const rows = await api<Instrument[]>(`/instruments/search?q=${encodeURIComponent(name.trim().slice(0, 40))}`).catch(() => [] as Instrument[]);
  const hit = pickCompany(rows, name) as (Instrument & { market: "IN" | "US" }) | null;
  if (hit) return hit;
  const s = (await suggestCompanies(name))[0];
  return s ? { symbol: s.id || s.symbol, market: s.market } : null;
}

/** What to look up as a company: the line without a leading "research", "open", "show me"… ("research HDFC Bank"). */
const companyPart = (q: string) => q.trim().replace(/^(?:research|open|show(?: me)?|find|search(?: for)?|look ?up|about|quote(?: for| of)?|price of|chart(?: of)?)\s+/i, "").trim();
/** How well the search matched (the server's groups, 0 best): the symbol, a short name, or the start of a symbol or name. */
const STRONG = 3;

/** A question asked in words ("what is a walk-forward test?"), not a name or an instruction. */
const asks = (q: string) => /\?\s*$|^(what|which|how|why|when|is|are|does|do|can|should|explain)\b/i.test(q.trim());

const isQuestion = (q: string) => /\?|^(what|which|how|why|best|good|suggest|give|show|find|any)\b|\b(ideas?|strateg(y|ies) for|suggestions?)\b/i.test(q.trim());
const looksLikeCode = (q: string) => /\n.*\n/.test(q) || /(\/\/@version|strategy\(|def |import |=>|\{[\s\S]*"entry")/.test(q);

/** One box for everything: a stock, an idea, a question, a feature's name or a pasted script. Opens with Ctrl+K. */
export function SearchPalette({ onClose }: { onClose: () => void }) {
  const { notebooks, markets, fail, refreshMe, refreshNotebooks, focus, me, allIndicators } = useApp();
  const example = useRotating(askExamples(focus));
  const [steps, setSteps] = useState<string[] | null>(null);
  const [answer, setAnswer] = useState<{ q: string; text: string; title?: string; problem?: boolean } | null>(null);
  const nav = useNavigate();
  const loc = useLocation();
  const [q, setQ] = useState("");
  const [insts, setInsts] = useState<Instrument[]>([]);
  const [suggested, setSuggested] = useState<Suggested[]>([]);
  const [ideas, setIdeas] = useState<Idea[] | null>(null);
  const [ideasFor, setIdeasFor] = useState("");
  const [thinking, setThinking] = useState(false);
  const [sel, setSel] = useState(0);
  const input = useRef<HTMLTextAreaElement>(null);
  const list = useRef<HTMLDivElement>(null);
  const box = useRef<HTMLDivElement>(null);
  // the kit's dialog behaviour: focus starts in the box, Tab stays inside, Esc closes, focus goes back to what opened it
  // set when the palette is closed (Esc, a click outside, or leaving the page): the work it started stops at its next step
  // instead of saving a notebook, spending a backtest or navigating the person away from where they went
  const cancelled = useRef(false);
  useEffect(() => { cancelled.current = false; return () => { cancelled.current = true; }; }, []);
  const close = () => { cancelled.current = true; onClose(); };
  useDialogFocus(box, true, { onEscape: close, initial: () => input.current });
  const text = q.trim();
  const words = text.split(/\s+/).filter(Boolean).length;
  const code = looksLikeCode(q);
  const intent = useMemo(() => (looksLikeCode(q) ? null : intentFor(q)), [q]);

  useEffect(() => { if (!steps) input.current?.focus(); }, [steps]);   // back to typing once the work is done
  const lookup = companyPart(text);
  // each lookup is numbered: an answer for what was typed before never replaces the newer one's (review 5c)
  const asked = useRef(0);
  useEffect(() => {
    const n = ++asked.current;
    setInsts([]); setSuggested([]);
    if (code || lookup.length < 2 || lookup.split(/\s+/).length > 5 || asks(text)) return;
    const t = window.setTimeout(() => {
      api<Instrument[]>(`/instruments/search?q=${encodeURIComponent(lookup.slice(0, 40))}`)
        .then((r) => { if (n === asked.current) setInsts(r.slice(0, 8)); })
        .catch(() => { if (n === asked.current) setInsts([]); });
      // the company directory too: the instrument search has no Indian stocks while the feed is off (a weekend), and it
      // allows for a typo ("relaince") (DI-001, DI-003)
      void suggestCompanies(lookup).then((r) => { if (n === asked.current) setSuggested(r); });
    }, 220);
    return () => window.clearTimeout(t);
  }, [text, lookup, code]);

  const go = (to: string, state?: unknown) => { if (cancelled.current) return; onClose(); nav(to, state ? { state } : undefined); };
  const testIdea = (t: string, market = lastMarket(), symbol?: string | null, instrumentId?: string | null) => go("/new", { prefill: { market, symbol: symbol ?? undefined, instrumentId: instrumentId ?? null, text: t } });
  const getIdeas = async () => {
    if (cancelled.current) return;
    setThinking(true); setIdeasFor(text);
    try {
      const r = await api<{ ideas: Idea[]; limit?: boolean; message?: string }>("/search/ideas", { method: "POST", body: { q: text } });
      setIdeas(r.ideas); setSel(0);
      if (r.limit && r.message) setAnswer({ q: text, text: r.message, problem: true });
    }
    catch (e) { fail(e); } finally { setThinking(false); }
  };

  const step = (s: string) => { if (!cancelled.current) setSteps((x) => [...(x ?? []), s]); };

  /** Build the rules, save them as a notebook, then test them (or start paper trading), and open the result. */
  const buildAndRun = async (a: Ask, paper: boolean) => {
    if (cancelled.current) return;
    step("Turning your words into exact rules…");
    const r = await buildIdea(a.text || text, a.market ?? lastMarket(), { allIndicators: me ? allIndicators : undefined });
    refreshMe();                                     // the builds left as the server counts them, closed or not (DP1-001)
    if (cancelled.current) return;
    if (!r.built) throw new Error(r.note);
    const b = r.built;
    const inst = b.instrument ?? (a.symbol ? await findInstrument(a.symbol, a.market) : null);
    if (cancelled.current) return;
    step(`Saving it as a notebook${inst ? ` on ${inst.symbol}` : ""}…`);
    const nb = await api<Notebook>("/notebooks", { method: "POST", body: { name: b.strategy.name, question: b.question, strategy: b.strategy, instrument: inst?.id ?? null,
      gaps: fitGaps(b.gaps) } });          // what the words didn't say is kept: a stop StratLab added is said on the test and in the rules
    await refreshNotebooks();                        // the notebook now exists, so the list is refreshed even if the palette was closed
    if (cancelled.current) return;
    // nothing named to trade: the notebook asks what to test it on. Rules the simple converter made are opened to be
    // checked first, never tested or traded unseen: it can get an idea wrong (DP1-004)
    if (!inst || r.confirm) {
      go(`/n/${nb.id}`, { gaps: b.gaps });
      return;
    }
    if (paper) {
      step("Starting paper trading with fake money…");
      const snap = await api<{ id: string }>("/live/sessions", { method: "POST", body: { strategy: b.strategy, instrument: inst.id, stopDefault: stopIsDefault(b.strategy, b.gaps) } });
      track("paper trading started", { kind: "single", source: "search" });
      refreshMe();                                   // the session exists, closed or not
      go(`/paper/${snap.id}`);
      return;
    }
    const tf = b.strategy.tf, market = markets.find((m) => m.id === inst.market);
    const want = HISTORY[tf] ?? 60, days = Math.min(want, market?.max_days?.[tf as keyof typeof market.max_days] ?? want);
    if (cancelled.current) return;
    step(`Testing it on ${days >= 365 ? `${Math.round(days / 365)} years` : `${days} days`} of real ${inst.symbol} prices…`);
    const out = await api<{ experiment: Experiment }>(`/notebooks/${nb.id}/experiments`, { method: "POST", body: { days, label: "From search" } });
    trackBacktest("search");
    refreshMe();
    go(`/n/${nb.id}/e/${out.experiment.v}`);
  };

  const runIntent = async (it: Intent) => {
    if (it.to) return go(it.to);
    if (cancelled.current) return;
    setSteps([it.deep ? `Finding ${it.deep}…` : "Finding both companies…"]);
    try {
      // searched in every market: the company's own market makes the address (review 5c: "deep dive apple" only looked in India)
      if (it.deep) {
        const inst = await findCompany(it.deep);
        if (cancelled.current) return;
        setSteps(null);
        return go(inst ? `/research/${inst.market}/${encodeURIComponent(inst.symbol)}?view=analysis` : `/research?q=${encodeURIComponent(it.deep)}`);
      }
      const [a, b] = await Promise.all(it.compare!.map((n) => findCompany(n)));
      if (cancelled.current) return;
      setSteps(null);
      return go(compareTo(a, b, lastMarket()));          // a name that wasn't found (or is in the other market) is left for the user to pick
    } catch (e) { if (cancelled.current) return; setSteps(null); fail(e); }
  };

  /** Work out what the line means, then do it. */
  const doIt = async () => {
    if (steps || !text || cancelled.current) return;
    if (intent) return runIntent(intent);
    setAnswer(null);
    setSteps(["Working out what you mean…"]);
    try {
      const a = await api<Ask>("/ask", { method: "POST", body: { q: text } });
      if (cancelled.current) return;
      if (a.action === "test" || a.action === "paper") return await buildAndRun(a, a.action === "paper");
      setSteps(null);
      if (a.action === "import") return go("/import", { importText: q });
      if (a.action === "answer") {
        // at the day's limit the words say so (and when the count starts again), not that the AI is unavailable
        setAnswer(a.limit && a.message ? { q: text, text: a.message, problem: true } : { q: text, text: a.answer || searchAiNotice(a) });
        return;
      }
      if (a.action === "ideas") return getIdeas();
      if (a.action === "research" && a.symbol) {
        const inst = await findInstrument(a.symbol, a.market === "US" ? "US" : "IN");
        if (cancelled.current) return;
        const mk = inst?.market === "US" ? "US" : "IN";
        return go(inst && !inst.fno ? `/research/${mk}/${encodeURIComponent(inst.symbol)}` : "/research");
      }
      if (a.action === "library") return go(`/library?q=${encodeURIComponent(a.text ?? "")}`);
      if (a.action === "options") return go("/options");
      if (a.action === "open") return go(PAGES[a.page ?? ""] ?? "/");
      getIdeas();
    } catch (e) {
      if (cancelled.current) return;
      setSteps(null);
      setAnswer({ q: text, text: `Couldn't finish that: ${(e as Error).message}`, problem: true });
    }
  };

  const rows = useMemo(() => {
    const out: { group: string; items: Row[] }[] = [];
    if (!text) {
      const subs: Record<string, string> = {
        "Deep dive Apollo Hospitals": "Business, 10 years of numbers, capex plans, management's record",
        "Which sectors are leading right now?": "Sector rotation against the market",
        "Red flags in my watchlist": "Fund raises, pledges, resignations, defaults",
        "Stage 2 stocks in NIFTY 50": "The Trend scan",
        "Compare TCS and Infosys": "Side by side, with an AI read",
        "Test: buy NIFTY when RSI drops below 30": "Builds the rules, runs the test, shows the verdict",
        "Paper trade a 20/50 EMA cross on Bitcoin": "Builds it and starts paper trading",
        "Short straddle on BANKNIFTY": "Opens options paper trading",
        "What is a walk-forward test?": "Ask anything about investing, trading or StratLab",
        "Momentum ideas for bank stocks": "Ideas you can test in one click",
      };
      const recent = readRecent(me?.id).slice(0, 5);
      if (recent.length) out.push({ group: "Opened lately", items: recent.map((c) => ({
        key: `r-${c.region}-${c.symbol}`, icon: <Lens size={18} />, title: c.name, sub: `${c.symbol} · ${c.region === "US" ? "US" : "India"}`, run: () => go(`/research/${c.region}/${encodeURIComponent(c.symbol)}`) })) });
      out.push({ group: "Try", items: askExamples(focus).slice(0, 6).map((ex, n) => ({
        key: `t${n}`, icon: intentFor(ex) ? <Lens size={18} /> : <Sparkle size={18} />, title: ex, sub: subs[ex], run: () => setQ(ex) })) });
      out.push({ group: "Browse", items: [{ key: "features", icon: <Compass size={18} />, title: "All features", sub: "Every page by space and group, with what it is for in a line", run: () => go("/features") }] });
      return out;
    }
    // the page an intent opens is not listed again as a feature of the same name ("tax report" showed two Tax report rows, RC2B-030)
    const feats = code ? [] : match(text, 6).filter((f) => !(intent?.to && resolve(f.to, loc.pathname, null) === intent.to)).slice(0, 5);
    // companies by symbol or name ("hdfc bank", "infosys") from the live search and the company directory, each opening its page
    const companies: CompanyHit[] = code ? [] : companyHits(insts, suggested, 5);
    // a feature named by the words typed ("sip" → Test a SIP, "tax" → Tax report) beats a company that merely has those
    // letters as its symbol or in its name (SIPL, the TAX ETF) (R5O-024)
    const exactFeature = feats.some((f) => f.title.toLowerCase() === text.toLowerCase() || namesFeature(f.title, text));
    // a page of the person's own named ("settings", "invoice", "dark mode") is where to go, not an idea to test (DI-003)
    const strong = !code && !asks(text) && !/\?\s*$/.test(text) && !!feats[0] && strongPage(feats[0], text);
    const ownPage = exactFeature || strong || (!!feats[0] && OWN_PAGES.includes(feats[0].id) && words <= 2);
    const act: Row[] = [];
    if (code) act.push({ key: "imp", icon: <Upload size={18} />, title: "Import this strategy", sub: "Pine Script, Python, a config file…", run: () => go("/import", { importText: q }) });
    else {
      act.push({ key: "do", icon: <Sparkle size={18} />, title: `Do it: “${text.length > 60 ? text.slice(0, 60) + "…" : text}”`,
        sub: isQuestion(text) ? "Get an answer, or ideas you can test" : words >= 3 ? "StratLab works out what you mean and does it: test, paper trade, research…" : "Research it, test it, or get ideas",
        run: () => { doIt(); } });
      if (words >= 3 && !isQuestion(text)) act.push({ key: "edit", icon: <Book size={18} />, title: "Write it up in a new notebook first", sub: "Check the rules before anything runs", run: () => testIdea(text) });
      // not for a lone word that matched nothing ("zzzzqq"): there is nothing to have ideas about (R5O-024)
      if (offerIdeas(text, { features: feats.length, companies: companies.length, helps: matchHelp(text, 2).length, intent: !!intent, page: ownPage }))
        act.push({ key: "ideas", icon: <Compass size={18} />, title: thinking ? "Thinking of ideas…" : `Get strategy ideas for “${text.length > 40 ? text.slice(0, 40) + "…" : text}”`,
        sub: "4 testable ideas, each one click from a verdict", run: () => { if (!thinking) getIdeas(); } });
    }
    // search inside the companies' filed documents for the words typed (pages/DocSearchPage.tsx; Free sees the first 3 results)
    if (!code && text.length >= 3 && words <= 8) act.push({ key: "docs", icon: <Lens size={18} />, title: `Search filings for “${text.length > 50 ? text.slice(0, 50) + "…" : text}”`,
      sub: "Call transcripts, presentations, annual reports and earnings releases", space: "invest", run: () => go(`/research/search?q=${encodeURIComponent(text)}`) });
    if (intent) act.unshift({ key: "intent", icon: <Lens size={18} />, title: intent.title, sub: intent.sub, space: intent.to ? spaceOf(intent.to.split("?")[0]) : "invest", run: () => { runIntent(intent); } });
    out.push({ group: "Do", items: act });
    if (ideas && ideasFor === text) out.push({ group: "Ideas", items: ideas.map((i, n) => ({
      key: `idea${n}`, icon: <Sparkle size={18} />, title: i.title, sub: `${i.symbol ? i.symbol + " · " : ""}${i.text}`, space: "trade", run: () => testIdea(i.text, i.market, i.symbol) })) });
    if (feats.length) {
      const latest = notebooks?.[0] ? { id: notebooks[0].id } : null;
      out.push({ group: "Features", items: feats.map((f) => {
        if (f.to === "@signout") return { key: f.id, icon: <Search size={18} />, title: f.title, sub: f.what, run: () => { if (!cancelled.current) { onClose(); void signOutHere(supabase.auth); } } };
        const to = resolve(f.to, loc.pathname, latest);
        return { key: f.id, icon: <Search size={18} />, title: f.title, sub: f.what, space: spaceOf(to.split(/[?#]/)[0]), run: () => go(to) };
      }) });
    }
    // the (i) explanations a question names ("what is a walk-forward test?"): Enter shows it here, no AI needed
    // a word a beginner looks up ("TDS", "what is a mutual fund?") is told as Help tells it, unless a longer explanation has that name
    const clear = matchHelp(text, 1, true)[0], asked = code ? null : wordAsked(text), told = asked && !toldBy(asked, clear?.title) ? asked : null;
    const helps: { key: string; title: string; text: string }[] = code ? [] : [...(told ? [{ key: `w-${told.word}`, title: told.word, text: told.text }] : []), ...matchHelp(text, asks(text) ? 3 : 2)];
    if (helps.length) out.push({ group: "Help", items: helps.map((h) => ({
      key: `h-${h.key}`, icon: <Book size={18} />, title: h.title, sub: h.text.length > 110 ? h.text.slice(0, 110).replace(/\s+\S*$/, "") + "…" : h.text,
      run: () => setAnswer({ q: text, title: h.title, text: h.text }) })) });
    const nbs = (notebooks ?? []).filter((n) => !code && n.name.toLowerCase().includes(text.toLowerCase())).slice(0, 4);
    if (nbs.length) out.push({ group: "Your notebooks", items: nbs.map((n) => ({ key: n.id, icon: <Book size={18} />, title: n.name, sub: n.question ?? undefined, space: "trade", run: () => go(`/n/${n.id}`) })) });
    // each company opens its page; then something to test on
    if (companies.length) out.push({ group: "Companies", items: companies.map((c) => {
      const named = !!c.name && c.name.toUpperCase() !== c.symbol.toUpperCase();
      return { key: `r-${c.key}`, icon: <Lens size={18} />, title: named ? c.name! : c.symbol,
        sub: [named ? c.symbol : null, c.exchange || c.market, "Company page"].filter(Boolean).join(" · "), space: "invest" as Space,
        run: () => go(c.to) };
    }) });
    // futures and options only when the search asks for a contract: "tcs" is the company, not three TCS futures (R5O-024)
    const tradable = [...insts.filter(isCompany).slice(0, 1), ...insts.filter((i) => !isCompany(i) && (!i.fno || asksContract(text) || !companies.length))].slice(0, 4);
    if (tradable.length) out.push({ group: "Markets", items: tradable.map((i) => {
      const mk = i.market || "IN";
      return { key: `t-${i.id}`, icon: <Sparkle size={18} />, title: `Test an idea on ${i.symbol}`, sub: [i.name, mk].filter(Boolean).join(" · "), space: "trade" as Space, run: () => testIdea("", mk, i.symbol, i.id) };
    }) });
    const first = (group: string) => { const n = out.findIndex((g) => g.group === group); if (n > 0) out.unshift(...out.splice(n, 1)); };
    if ((words <= 2 || strong) && feats.length) first("Features");          // a short search that names a feature ("walk forward") opens it on Enter
    // a company named by its symbol or name comes first: "hdfc bank" is HDFC Bank, not the Holdings page
    // a single everyday word that several pages are about ("gold") puts those pages before a company that only has it in its name
    // (RC2B-030: Gold.com and a Kotak ETF above Net worth and Test a SIP); a symbol or a name people use is still the company
    const topicWord = words === 1 && feats.length >= 2 && (companies[0]?.match ?? 9) > 2;
    if (companies.length && (companies[0].match ?? 9) <= STRONG && !exactFeature && !strong && !intent && !topicWord) first("Companies");
    // a term an explanation is written for, typed as its words ("pe ratio", "max drawdown"), opens that explanation, not a
    // feature that only shares letters with it (R52-004: "pe ratio" led with Paper trading)
    const term = text.toLowerCase().trim();
    const named = matchHelp(text, 1, true)[0];
    if (!exactFeature && ((named && ` ${named.title.toLowerCase()} ${named.words} `.includes(` ${term} `)) || (told && (asks(text) || !feats.some((f) => f.title.toLowerCase().includes(term))))/* "mutual fund" still opens its page */)) first("Help");
    // a question gets an explanation already written first only when it clearly matches; else the AI's answer is first (R31-001)
    const lead = code ? null : firstForQuestion(asks(text) || /\?\s*$/.test(text), clear || told ? 1 : 0);
    if (lead === "help") first("Help");
    else if (lead === "ai") { first("Do"); const d = out[0].items.findIndex((r) => r.key === "do"); if (d > 0) out[0].items.unshift(...out[0].items.splice(d, 1)); }
    // a company it found is never below the AI's "Do it": Enter on "infosys" opens Infosys (DI-002)
    if (lead !== "ai" && companyFirst({ companies, words, firstGroup: out[0]?.group, intent: !!intent })) first("Companies");
    return out;
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [text, q, code, words, ideas, ideasFor, thinking, insts, suggested, notebooks, loc.pathname, steps, intent, focus]);

  const flat = rows.flatMap((g) => g.items);
  useEffect(() => { setSel(0); setAnswer((a) => (a && a.q !== text ? null : a)); }, [text]);
  useEffect(() => { list.current?.querySelector(`[data-i="${sel}"]`)?.scrollIntoView({ block: "nearest" }); }, [sel]);
  const key = (e: React.KeyboardEvent) => {
    if (e.key === "ArrowDown") { e.preventDefault(); setSel((s) => Math.min(flat.length - 1, s + 1)); }
    else if (e.key === "ArrowUp") { e.preventDefault(); setSel((s) => Math.max(0, s - 1)); }
    else if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); flat[sel]?.run(); }
  };

  let i = -1;
  return (
    <div className="modal-back palette-back" onMouseDown={(e) => { if (e.target === e.currentTarget) close(); }}>
      <div ref={box} className="palette" role="dialog" aria-modal="true" aria-label="Ask or do anything">
        <div className="palette-in">
          <Sparkle size={20} />
          <textarea ref={input} rows={Math.min(6, Math.max(1, q.split("\n").length))} value={q} onChange={(e) => setQ(e.target.value)} onKeyDown={key}
            placeholder={typeof window !== "undefined" && window.matchMedia?.("(max-width: 640px)").matches ? "Search or ask anything" : `Try: ${example}`} aria-label="Search or ask anything" disabled={!!steps}
            aria-controls="palette-list" aria-autocomplete="list" aria-activedescendant={!steps && rows.some((g) => g.items.length) ? `palette-row-${sel}` : undefined} />
          <kbd className="small muted esc-hint">Esc</kbd>
          {/* a phone has no Esc key: a close button there instead (DI-004) */}
          <button type="button" className="icon-btn palette-x" aria-label="Close search" onClick={close}><Close size={18} /></button>
        </div>
        {steps && (
          <div className="palette-work" role="status" aria-live="polite">
            {steps.map((s, n) => <div key={n} className={`palette-step small${n === steps.length - 1 ? "" : " muted"}`}>
              {n === steps.length - 1 ? <span className="spin" aria-hidden /> : <span aria-hidden>✓</span>}{s}</div>)}
          </div>
        )}
        {answer && !steps && (
          <div className={`palette-answer${answer.problem ? " problem" : ""}`} role="status">
            <span className="eyebrow">{answer.problem ? "Not done" : "Answer"}</span>{answer.title && <b>{answer.title}</b>}<p>{answer.text}</p>
            {!answer.problem && <span className="small muted">An explanation, not advice. Test any idea before trusting it.</span>}</div>
        )}
        <div className="palette-list" id="palette-list" ref={list} role="listbox" aria-label="Results" hidden={!!steps}>
          {rows.map((g) => (
            <div key={g.group} className="palette-grp" role="group" aria-label={g.group}>
              <div className="eyebrow palette-group">{g.group}</div>
              {g.items.map((r) => {
                i += 1;
                const n = i;
                return (
                  <button key={r.key} id={`palette-row-${n}`} data-i={n} role="option" aria-selected={n === sel} className={`palette-row${n === sel ? " on" : ""}`}
                    onMouseMove={(e) => { if (e.movementX || e.movementY) setSel(n); }} onClick={r.run}>  {/* only a mouse that moves picks a row: results that come up under a resting one keep the first, which Enter opens */}
                    <span className="palette-icon">{r.icon}</span>
                    <span className="palette-text"><b>{r.title}</b>{r.sub && <span className="small muted palette-sub">{r.sub}</span>}</span>
                    {r.space && <span className="space-tag" data-space={r.space}>{SPACES[r.space].label}</span>}
                  </button>
                );
              })}
            </div>
          ))}
        </div>
        <div className="palette-foot small muted"><span>Enter does it · ↑↓ to pick something else</span><span>Shift+Enter for a new line</span></div>
      </div>
    </div>
  );
}
