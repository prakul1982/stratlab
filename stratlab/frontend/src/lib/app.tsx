import { rememberMarket } from "./homeMarket";
import { createContext, useCallback, useContext, useEffect, useLayoutEffect, useMemo, useRef, useState, type ReactNode } from "react";
import type { Session } from "@supabase/auth-js";
import { turns, type Turns } from "./saves";
import { api, ApiError, bootPublic, setApiHandlers, supabase } from "./api";
import { publicGet } from "./http";
import { clearLocalData } from "./localData";
import { signOutHere, signingOutOnPurpose } from "./signout";
import { clearSignInEnded, noteSignInEnded, noteSignInUnfinished } from "./signin";
import type { Focus, Level, Market, Me, NotebookItem } from "./types";
import { setPassWelcome, welcomed } from "./passWelcome";
import { dropPass, keptPass, passLine, takeRef, type PassAnswer } from "./share";
import { identify, resetAnalytics, track, trackSignup } from "./analytics";
import { accountSettled, holdForAccount } from "./analyticsGate";
import { canBuy, plansCall } from "./offer";
import { planPriceFor } from "./currency";
import { pausedByAccount, refusedAsPaused } from "./payPause";
import { JOINED, JOIN_LABEL, joinInterest, resetInterest } from "./planInterest";
import { readViewAs, writeViewAs, type ViewAs } from "./viewAs";
import { CFG } from "./config";
import { emailLinkIn, hasSavedSession, hasSignInCode, withoutEmailLink, withoutSignInCode } from "./entry";
import { useLiveRefresh } from "./liveRefresh";
import { saveView, savedView, viewForFocus, viewFromSaved, viewToServer, type SpaceView } from "./spaces";
import { toastMs } from "./toastTime";
import { readMe, keepMe } from "./meCache";
import { markNudge, nudgeFor, nudgeSeen } from "./upgradeNudge";
import { foundingOf } from "./founding";
import { LIMITS } from "./planCore";
import { FOCUS_SAVED } from "./focusSaved";

const ME_RETRY_MS = 1500;
const SESSION_RETRY_MS = [2000, 5000];
/** The longest the signed-in page waits for the public data-status answer before drawing without it (LIVE11B-004). */
export const DATA_STATUS_WAIT_MS = 1500;
export type DataNote = { closed: "weekend" | "holiday" | null; back_at: string | null } | null;

/** No session, but one is saved in this browser: the sign-in service didn't answer while it was renewed (R20-002). The
 * person is still signed in; the page says it couldn't load instead of offering sign-in. */
export const sessionUnconfirmed = (ready: boolean, session: Session | null): boolean =>
  ready && !session && hasSavedSession(CFG.SUPABASE_URL, (() => { try { return localStorage; } catch { return null; } })());

type Toast = { msg: string; action?: { label: string; run: () => void } } | null;

interface AppState {
  session: Session | null;
  ready: boolean;
  me: Me | null;
  meError: string | null;
  notebooks: NotebookItem[] | null;
  /** the last read of the list failed: an empty `notebooks` is then not "no notebooks" */
  notebooksFailed: boolean;
  markets: Market[];
  /** the markets' hours have answered, or failed to: a page whose words depend on them waits for this, so a line doesn't change length under a drawn picture */
  marketsRead: boolean;
  dataOffline: boolean;
  /** the offline note (India closed today anyway, when data comes back): /me's, or the public data-status answer's before /me is in */
  dataNote: DataNote;
  /** whether the data status is known (or stopped being waited for): the page's first frame then carries the offline line, so it
   * doesn't arrive a second later and push the page down (LIVE11B-004: /new moved 0.294 when the line came with /me) */
  dataKnown: boolean;
  toast: Toast;
  notify: (msg: string, action?: { label: string; run: () => void }) => void;
  fail: (e: unknown) => void;
  refreshMe: () => Promise<void>;
  refreshNotebooks: () => Promise<void>;
  /** every indicator beyond price, SMA, EMA and RSI (Basic and up) */
  allIndicators: boolean;
  /** Indian futures and options (Pro) */
  fno: boolean;
  level: Level | null;
  setLevel: (l: Level) => Promise<boolean>;
  /** What the user came for. Orders the menu, the home page and the examples; never hides anything. */
  focus: Focus | null;
  setFocus: (f: Focus) => Promise<boolean>;
  /** Several preferences in one save, like the welcome question's answers. */
  /** whether the server kept it (LIVE10A-023: Settings says "Saved" or that it couldn't save) */
  savePrefs: (p: Prefs, quiet?: boolean) => Promise<boolean>;
  /** The menu showing: one space (Trade, Invest, Money) or all of them. */
  space: SpaceView;
  /** Show another space's menu. `save` keeps it as the account's choice too (the switcher); a deep link into another
   * space only switches on this device. */
  setSpace: (s: SpaceView, save?: boolean) => void;
  /** The plan the site owner is viewing the app as, as the server confirms it (null: off, and always null for anyone else). */
  viewAs: ViewAs | null;
  /** Turn "View as" on for a plan, or off (null). Checked with the server, kept on this device, then the page reloads so every
   * lock, limit and number is read again as that plan. */
  setViewAs: (v: ViewAs | null) => Promise<void>;
  theme: "light" | "dark" | "system";
  setTheme: (t: "light" | "dark" | "system") => void;
}

type Prefs = { level?: Level; focus?: Focus; space?: SpaceView; /** My space's layout, on the account (DI-006) */ mine?: { order: string[]; hidden: string[] }; /** "Pick your broker" (lib/brokerGuide.ts) */ broker?: string;
  /** Which companies the calendars and Invest home open on (lib/companyScope) */ companies?: "all" | "mine"; /** the market pages open on (lib/homeMarket) */ market?: "IN" | "US"; /** the pages pinned to My space's menu (lib/pins) */ pins?: string[] };

const Ctx = createContext<AppState | null>(null);
export const useApp = () => useContext(Ctx)!;

/** The browser's bar colour follows the app's own paper colour: an explicit choice sets both variants, "system" puts back the
 *  light/dark pair that index.html carries for the OS scheme. */
export const THEME_COLOR = { light: "#F5F1E8", dark: "#141311" } as const;
export function applyThemeColor(t: "light" | "dark" | "system") {
  document.querySelectorAll<HTMLMetaElement>('meta[name="theme-color"]').forEach((m) => {
    const dark = m.media.includes("dark");
    m.content = t === "system" ? (dark ? THEME_COLOR.dark : THEME_COLOR.light) : THEME_COLOR[t];
  });
}
export function AppProvider({ children, goToPlans }: { children: ReactNode; goToPlans: () => void }) {
  const [session, setSession] = useState<Session | null>(null);
  const [ready, setReady] = useState(false);
  const [me, setMe] = useState<Me | null>(null);
  const [meError, setMeError] = useState<string | null>(null);
  const [notebooks, setNotebooks] = useState<NotebookItem[] | null>(null);
  const [notebooksFailed, setNotebooksFailed] = useState(false);
  const [markets, setMarkets] = useState<Market[]>([]);
  const [marketsRead, setMarketsRead] = useState(false);
  const [dataOffline, setDataOffline] = useState(false);
  const [dataNote, setDataNote] = useState<DataNote>(null);
  const [dataKnown, setDataKnown] = useState(false);
  const meIn = useRef(false);
  const [toast, setToast] = useState<Toast>(null);
  const timer = useRef<number>(undefined);
  const [spaceHere, setSpaceHere] = useState<SpaceView | null>(savedView);
  const [theme, setThemeState] = useState<"light" | "dark" | "system">(() => {
    try { return (localStorage.getItem("stratlab-theme") as "light" | "dark") || "system"; } catch { return "system"; }
  });

  const notify = useCallback((msg: string, action?: { label: string; run: () => void }) => {
    setToast({ msg, action });
    window.clearTimeout(timer.current);
    timer.current = window.setTimeout(() => setToast(null), toastMs(msg, !!action));
  }, []);

  // goToPlans changes with every page change; read it through a ref so `fail` stays the same function and
  // pages that load data with it don't load again each time the address changes
  const plans = useRef(goToPlans);
  plans.current = goToPlans;
  const offer = useRef<Me["offer"]>(undefined);
  offer.current = me?.offer;
  const fail = useCallback((e: unknown) => {
    const err = e as ApiError;
    if (refusedAsPaused(e)) return;               // new payments are paused: the shared notice opens, not a toast
    if (err?.status === 402) {
      // while no plan can be bought, "See plans" leads nowhere: offer to tell them when plans open instead
      const show = (msg: string) => {
        if (plansCall(offer.current, false).kind === "see") notify(msg, { label: "See plans", run: () => { track("upgrade clicked", { source: "limit" }); plans.current(); } });
        else notify(msg, { label: JOIN_LABEL, run: () => void joinInterest("limit").then(() => notify(JOINED)).catch(() => notify("Something went wrong. Try again.")) });
      };
      // the one lock wording (DP2-022, DP1-018): the server's words, then the plan's price in the visitor's own currency while a
      // plan can be bought (while none can, the server's words already say how to get early access)
      if (canBuy(offer.current) && err.plan) void planPriceFor(err.plan).then((p) => show(p ? `${err.message} ${p}` : err.message));
      else show(err.message);
    }
    else notify(err?.message || "Something went wrong. Try again.");
  }, [notify]);

  const uidRef = useRef<string | undefined>(undefined);
  // an answer that comes after a later ask's is dropped: it is how the account stood before (31 Dec: a slow /me from before the payments opened, or a plan was paid for, put the old state back)
  const meAsked = useRef(0), meKept = useRef(0);
  const refreshMe = useCallback(async () => {
    const n = ++meAsked.current;
    try {
      // one quiet second try when the server or the network had a moment (a 503 or no answer): the person sees the
      // error and its Retry button only if that fails too (R5O-002)
      const m = await api<Me>("/me").catch(async (e: ApiError) => {
        if (e?.status && e.status !== 503 && e.status !== 502 && e.status !== 504) throw e;
        await new Promise((ok) => window.setTimeout(ok, ME_RETRY_MS));
        return api<Me>("/me");
      });
      if (n < meKept.current) return;
      meKept.current = n;
      setMe(m);
      rememberMarket(m.prefs?.market);
      keepMe(uidRef.current, m);
      setMeError(null);
      meIn.current = true;
      setDataOffline(!m.data_online);
      setDataNote(m.data_note ?? null);
      setDataKnown(true);
    } catch (e) {
      if (n > meKept.current) setMeError((e as Error).message);
    }
  }, []);

  // the newest /me says whether new payments are paused (lib/payPause.ts), before the page that shows them is painted
  useLayoutEffect(() => { pausedByAccount(me?.offer); }, [me?.offer]);

  // the newest ask's answer is the one kept: an older list landing after it put a renamed notebook's old name back in the
  // sidebar until a reload (DB-024)
  const nbSeq = useRef(0);
  const refreshNotebooks = useCallback(async () => {
    const n = ++nbSeq.current;
    try { const got = await api<NotebookItem[]>("/notebooks"); if (n === nbSeq.current) { setNotebooks(got); setNotebooksFailed(false); } }
    catch (e) { if (n !== nbSeq.current) return; setNotebooks((x) => x ?? []); setNotebooksFailed(true); fail(e); }
  }, [fail]);

  // LIVE11B-004: the data status from the public answer entry.tsx asked for as the page started (beside the sign-in check), so the
  // offline line is in the page's first frame; /me's own answer, when it comes, is the one kept
  useEffect(() => {
    let live = true;
    const cap = window.setTimeout(() => setDataKnown(true), DATA_STATUS_WAIT_MS);
    // site81: the answer public/early.js asked as /config.js ran, when there is one
    (bootPublic<{ data_online: boolean; data_note?: DataNote }>("/public/data-online") ?? publicGet<{ data_online: boolean; data_note?: DataNote }>("/public/data-online")).then((st) => {
      if (!live || meIn.current) return;
      setDataOffline(!st.data_online);
      setDataNote(st.data_note ?? null);
    }).catch(() => undefined).finally(() => { window.clearTimeout(cap); if (live) setDataKnown(true); });
    return () => { live = false; window.clearTimeout(cap); };
  }, []);

  useEffect(() => {
    setApiHandlers({
      unauthorized: () => { noteSignInEnded(); void signOutHere(supabase.auth); },
      offline: () => setDataOffline(true),
    });
    // a saved sign-in that can't be renewed right now (no answer) comes back as "no session" with the saved one kept: ask
    // again a little later before anything is decided
    let live = true;
    // a sign-in arriving in the address (Google's one-time code, an emailed link): by the time the session is read the library
    // has tried it; the code comes out of the address either way, and one that brought no session is said in words on the
    // page that opens, with Continue with Google, never a silent sign-in wall with ?code= left in the address (LIVE3-009)
    const link = emailLinkIn(location.search);
    let arriving = hasSignInCode(location.search) || !!link;
    const check = (tries: number) => supabase.auth.getSession().catch(() => ({ data: { session: null } })).then(({ data }) => {
      if (!live) return;
      if (arriving) {
        arriving = false;
        if (hasSignInCode(location.search)) history.replaceState(history.state, "", withoutSignInCode(location.href));
        if (!data.session) noteSignInUnfinished();
      }
      if (data.session || tries >= SESSION_RETRY_MS.length || !sessionUnconfirmed(true, null)) { setSession(data.session); setReady(true); return; }
      window.setTimeout(() => check(tries + 1), SESSION_RETRY_MS[tries]);
    });
    // an emailed one-time sign-in link: its hashed token is traded for the session first, and taken out of the address
    // whether it worked or not (used once, it can't sign in again); a link that failed leaves the page signed out, saying so (SECMEM 1b, LIVE3-009)
    if (link) {
      history.replaceState(history.state, "", withoutEmailLink(location.href));
      void supabase.auth.verifyOtp(link).catch(() => undefined).then(() => check(0));
    } else check(0);
    const { data } = supabase.auth.onAuthStateChange((e, s) => {
      if (e === "SIGNED_OUT") { writeViewAs(null); clearLocalData(); }          // "View as" is the owner's, on this device: it doesn't outlive the sign-in
      // signed out without anyone here asking (the saved sign-in left this browser mid-visit): the page says "You were signed out",
      // never the first-visit "Sign in to see …" (rel1)
      if (e === "SIGNED_OUT" && !signingOutOnPurpose()) noteSignInEnded();
      setSession(s);
      if (s) { setReady(true); clearSignInEnded(); }        // signed in again: a later sign-out is the person's own
    });
    return () => { live = false; data.subscription.unsubscribe(); };
  }, []);

  useEffect(() => {
    if (!session) { setMe(null); setNotebooks(null); resetAnalytics(); resetInterest(); return; }
    uidRef.current = session.user?.id;
    holdForAccount();         // R205: this account's events wait for /me to say whose it is (lib/analyticsGate)
    // perf116: the copy of /me this tab kept a moment ago draws the pages at once; the answer asked for below replaces it
    const kept = readMe<Me>(session.user?.id);
    if (kept) { setMe((cur) => cur ?? kept); }
    const ref = takeRef();          // arrived by a friend's invite link: say so once (the server counts new accounts only)
    if (ref) api("/me/referral", { method: "POST", body: { code: ref } }).catch(() => undefined);
    const pass = keptPass();        // arrived by a private Pro link: the account's plan is read again once it is on
    if (pass) api<PassAnswer>("/me/pass", { method: "POST", body: { code: pass } })
      .then((a) => { dropPass(); const w = welcomed(a); if (w) setPassWelcome(w); else notify(passLine(a)); return refreshMe(); }).catch(() => undefined);
    refreshMe();
    refreshNotebooks();
    api<Market[]>("/markets").then(setMarkets).catch(() => {}).finally(() => setMarketsRead(true));
  }, [session?.user?.id]); // eslint-disable-line react-hooks/exhaustive-deps

  // the markets' list again each minute while the tab is in view (LIVE-1): the side menu's and the pages' "open / closes in" read the
  // hours from it, and a feed that was off at sign-in, a holiday added or a market's status changing reaches a page left open. The list
  // is replaced only when it changed, so nothing that reads it runs again for nothing.
  useLiveRefresh(!!session, () => {
    api<Market[]>("/markets").then((m) => setMarkets((cur) => (JSON.stringify(cur) === JSON.stringify(m) ? cur : m))).catch(() => undefined);
  });

  // R205: no session once the saved sign-in was checked: nothing waits for an account's answer any more
  useEffect(() => { if (ready && !session) accountSettled(); }, [ready, session]);

  // usage analytics: this account by its id only, with its plan (does nothing without a key)
  useEffect(() => {
    if (!me?.id || !session) return;
    identify(me.id, { plan: me.plan, backtests: me.usage?.backtests_used, createdAt: session.user?.created_at, internal: me.internal === true });
    // a new account: "signed up" recorded by the server, once per account, with where the visit came from (conv101, T3)
    trackSignup(me.id, session.user?.created_at, (from) => api<{ first: boolean }>("/analytics/signup", { method: "POST", body: { from } }));
  }, [me?.id, me?.plan]); // eslint-disable-line react-hooks/exhaustive-deps

  // conv101 (P8): a Free account that has used 3 of its 5 backtests or AI builds this month is told so once, with what Basic gives (lib/upgradeNudge)
  useEffect(() => {
    if (!me || me.offer?.paused) return;          // not while payments are paused: said once they are on again
    const n = nudgeFor({ plan: me.plan, viewAs: me.view_as, usage: me.usage, seen: nudgeSeen,
      basic: { backtests: LIMITS.basic.backtests_per_month, ai: LIMITS.basic.ai_builds_per_month },
      founding: foundingOf(me.offer)?.year.basic ?? null });        // auto105: the prompt names the founding price while it runs
    if (!n) return;
    markNudge(n.key);
    track("upgrade prompt shown", { kind: n.kind });
    if (plansCall(me.offer, false).kind === "see") notify(n.text, { label: "See plans", run: () => { track("upgrade clicked", { source: "nudge", kind: n.kind }); plans.current(); } });
    else notify(n.text, { label: JOIN_LABEL, run: () => void joinInterest("limit").then(() => notify(JOINED)).catch(() => notify("Something went wrong. Try again.")) });
  }, [me?.usage?.backtests_used, me?.usage?.ai_used, me?.plan]); // eslint-disable-line react-hooks/exhaustive-deps

  // the choice is kept on this device; an account that isn't the owner's can't use it, so a stale one is dropped
  useEffect(() => { if (me && !me.is_admin && readViewAs()) writeViewAs(null); }, [me]);
  const setViewAs = useCallback(async (v: ViewAs | null) => {
    try { await api("/admin/view-as", { method: "PUT", body: { plan: v } }); } catch (e) { fail(e); return; }
    writeViewAs(v);
    window.location.reload();
  }, [fail]);

  const setTheme = useCallback((t: "light" | "dark" | "system") => {
    setThemeState(t);
    try {
      if (t === "system") { localStorage.removeItem("stratlab-theme"); delete document.documentElement.dataset.theme; }
      else { localStorage.setItem("stratlab-theme", t); document.documentElement.dataset.theme = t; }
    } catch { /* private mode */ }
    applyThemeColor(t);
  }, []);

  /** Save some of the preferences in one request (two at once could each overwrite the other's change). The requests go one at a
   * time, in the order they were made: two quick changes (My space's card moved up twice) sent at once could land the other way
   * round, and the account kept the older layout while this screen showed the newer one. */
  const prefsLine = useRef<Turns | null>(null);
  prefsLine.current ??= turns();
  const savePrefs = useCallback(async (p: Prefs, quiet = false) => {
    if (p.space) { setSpaceHere(p.space); saveView(p.space); }
    if (p.market) { rememberMarket(p.market); try { localStorage.removeItem("stratlab.research.region"); } catch { /* storage off */ } }
    setMe((m) => (m ? { ...m, prefs: { level: m.prefs?.level ?? null, ...(m.prefs ?? {}), ...p, space: p.space ? viewToServer(p.space) : m.prefs?.space } } : m));
    const body = p.space ? { ...p, space: viewToServer(p.space) } : p;
    try { await prefsLine.current!.send(() => api("/me/prefs", { method: "PUT", body })); if (p.focus) window.dispatchEvent(new Event(FOCUS_SAVED)); return true; } catch (e) { if (!quiet) fail(e); return false; }
  }, [fail]);
  const setLevel = useCallback((l: Level) => savePrefs({ level: l }), [savePrefs]);
  const setFocus = useCallback((f: Focus) => savePrefs({ focus: f }), [savePrefs]);
  const setSpace = useCallback((s: SpaceView, save = true) => {
    if (save) { savePrefs({ space: s }, true); return; }       // only a default: a failed save isn't worth a message
    setSpaceHere(s);
    saveView(s);
  }, [savePrefs]);
  // this device's last menu, else the account's choice, else what the person came for, else Trade
  const space: SpaceView = spaceHere ?? viewFromSaved(me?.prefs?.space) ?? viewForFocus(me?.prefs?.focus) ?? "trade";

  const value = useMemo<AppState>(() => ({
    session, ready, me, meError, notebooks, notebooksFailed, markets, marketsRead, dataOffline, dataNote, dataKnown, toast, notify, fail, refreshMe, refreshNotebooks,
    allIndicators: !!me?.plan_info.indicators, fno: !!me?.plan_info.fno, level: me?.prefs?.level ?? null, setLevel,
    focus: me?.prefs?.focus ?? null, setFocus, savePrefs, space, setSpace, theme, setTheme,
    viewAs: me?.is_admin ? me.view_as ?? null : null, setViewAs,
  }), [session, ready, me, meError, notebooks, notebooksFailed, markets, marketsRead, dataOffline, dataNote, dataKnown, toast, notify, fail, refreshMe, refreshNotebooks, setLevel, setFocus, savePrefs, space, setSpace, theme, setTheme, setViewAs]);

  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}
