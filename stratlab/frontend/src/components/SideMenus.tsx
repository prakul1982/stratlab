import { useEffect, useId, useRef, useState, type KeyboardEvent as ReactKeyboardEvent } from "react";
import { Link, useLocation } from "react-router-dom";
import { supabase } from "../lib/api";
import { useApp } from "../lib/app";
import { signOutHere } from "../lib/signout";
import { VIEW_AS_CHOICES, choiceToPlan, planToChoice } from "../lib/viewAs";
import { inWords, marketState } from "../lib/marketHours";
import { useMinute } from "../lib/clock";
import type { Market, Me } from "../lib/types";
import { Close, Compass, Download, Gear, Help, Layers, LogOut, Share, Shield, User, Wallet } from "./Icons";
import { openFeedback } from "./FeedbackOpen";
import { Square } from "./SideIcons";
import "./acctmenu.css";
import { trialChip, trialLeft } from "../lib/account";

/** Feedback's icon, here and not in Icons.tsx: Icons rides in the file every visitor downloads, and the landing page's budget
 * (R5V-020, 450 kB) had no room for a drawing only the signed-in menu shows. */
const Chat = ({ size }: { size?: number }) => (
  <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={1.8} strokeLinecap="round" strokeLinejoin="round" aria-hidden>
    <path d="M4 5h16v11H9l-5 4z" /><path d="M8 9h8M8 12h5" />
  </svg>
);

// The two small menus at the foot of the sidebar: which markets are open, and the account. Each is one line until
// opened; opened, it floats above the line (a sheet from the bottom on a phone) and closes with Esc or a click outside.

// the old fold-out list remembered whether it was open; the pop-up always starts shut, so that note is dropped
try { localStorage.removeItem("stratlab.markets.open"); } catch { /* storage off */ }

const SHORT: Record<string, string> = { IN: "India", CRYPTO: "Crypto", US: "US", UK: "UK", EU: "Europe", JP: "Japan", FX: "Forex", MCX: "MCX", CDS: "Currency F&O", CMDTY: "Commodities" };

/** Open and close a pop-up: Esc or a click outside closes it, and Esc hands focus back to the button that opened it. */
function usePop() {
  const [open, setOpen] = useState(false);
  const btn = useRef<HTMLButtonElement>(null);
  const panel = useRef<HTMLDivElement>(null);
  // a new page shuts it, so it isn't left floating over the sidebar there (R48-016)
  const { pathname } = useLocation();
  useEffect(() => { setOpen(false); }, [pathname]);
  useEffect(() => {
    if (!open) return;
    // the first thing to act on gets focus, so the keyboard carries on inside
    (panel.current?.querySelector<HTMLElement>("[role=menuitem]") ?? panel.current)?.focus();
    const key = (e: KeyboardEvent) => {
      if (e.key !== "Escape") return;
      e.stopPropagation();          // only the pop-up closes, not the drawer behind it
      setOpen(false);
      btn.current?.focus();
    };
    const down = (e: PointerEvent) => {
      const t = e.target as Node;
      if (!panel.current?.contains(t) && !btn.current?.contains(t)) setOpen(false);
    };
    document.addEventListener("keydown", key, true);
    document.addEventListener("pointerdown", down);
    return () => { document.removeEventListener("keydown", key, true); document.removeEventListener("pointerdown", down); };
  }, [open]);
  return { open, setOpen, btn, panel };
}

/** What a market is doing, in a few words: "Closes in 3h", "Opens in 1d 4h", "Holiday · opens in 2d". */
function when(m: Market, now: number) {
  const st = marketState(m);
  if (st.always) return { st, text: "Open 24/7" };
  if (st.offline) {
    // LIVE18A-021: offline on a trading day still says when the market opens or that it is open, by its hours ("Data offline" alone at 05:55 IST
    // while the page's banner said data reconnects at 08:00); the data's state follows
    const h = m.hours?.open ? marketState({ ...m, status: "live" }) : null;
    const left = h?.change ? (h.change.getTime() - now) / 60000 : null;
    if (!h || left === null) return { st, text: "Data offline" };
    return { st, text: `${h.open ? "Open" : `Opens in ${inWords(left)}`} · data offline` };
  }
  const mins = st.change ? (st.change.getTime() - now) / 60000 : null;
  if (st.open) return { st, text: mins === null ? "Open" : `Closes in ${inWords(mins)}` };
  const opens = mins === null ? "Closed" : `Opens in ${inWords(mins)}`;
  return { st, text: st.closedFor === "holiday" ? `Holiday · ${opens.toLowerCase()}` : opens };
}

/** "Crypto open" when one market is open, else "3/10 markets open". */
export const marketsOpenText = (open: string[], total: number): string => (open.length === 1 ? `${open[0]} open` : `${open.length}/${total} markets open`);

/** "● 1 of 10 markets open": one line that opens the list of markets. */
export function MarketsNow({ markets }: { markets: Market[] }) {
  const { open, setOpen, btn, panel } = usePop();
  const id = useId();
  const now = useMinute();
  const live = markets.filter((m) => m.status !== "soon" && m.id !== "CSV");
  if (!live.length) return null;
  const rows = live.map((m) => ({ m, ...when(m, now) }));
  const openCount = rows.filter((r) => r.st.open).length;
  // India leads (the dot is India's), so the line agrees with "Indian markets open in …" on My space (R1-070)
  const india = rows.find((r) => r.m.id === "IN");
  return (
    <div className="side-pop-wrap">
      <button ref={btn} className="mkt-btn" aria-haspopup="dialog" aria-expanded={open} aria-controls={open ? id : undefined} onClick={() => setOpen(!open)}>
        <span className={`mkt-dot${(india ? india.st.open : openCount) ? " on" : ""}`} aria-hidden="true" />
        {/* one market open (crypto on a weekend) is named, not counted (LIVE8B-027: "1/10 markets open" on a Saturday with no stock market open) */}
        {/* the box shows India's state; how many are open is in the button's name and in what it opens */}
        {india && <span>India {india.st.open ? "open" : "closed"}</span>}
        <span className={india ? "sr-only" : undefined}>{india ? " · " : ""}{marketsOpenText(rows.filter((r) => r.st.open).map((r) => SHORT[r.m.id] ?? r.m.name), live.length)}</span>
      </button>
      {open && <>
        <div className="side-pop-back" aria-hidden="true" />
        <div ref={panel} id={id} className="side-pop mkt-pop" role="dialog" aria-label="Markets now" tabIndex={-1}>
          <div className="side-pop-head">
            <b>Markets now</b><span className="muted">in your time</span>
            <button className="side-pop-x" aria-label="Close" onClick={() => { setOpen(false); btn.current?.focus(); }}><Close size={16} /></button>
          </div>
          <ul className="mkt-list">
            {rows.map(({ m, st, text }) => (
              <li key={m.id} title={[m.name, st.hoursLocal, st.hoursYours].filter(Boolean).join(" · ")}>
                <span className={`mkt-dot${st.open ? " on" : ""}${st.offline ? " off" : ""}`} aria-hidden="true" />
                <span className="mkt-name">{SHORT[m.id] ?? m.name}</span>
                <span className={st.open ? "mkt-when" : "mkt-when muted"}>{text}</span>
              </li>
            ))}
          </ul>
        </div>
      </>}
    </div>
  );
}

/** The letter on the person's round badge. */
export const initialOf = (me: Me | null): string => (me?.email?.match(/[a-z0-9]/i)?.[0] ?? "?").toUpperCase();

/** The person's initials button, with the plan, opening Account, Settings, Plan, Invite, Get the app, All features, Help, the
 * tour and Sign out. The plan is named once, on Plan (DI-022); Help opens the help page, the tour is its own item (DI-014). */
export function AccountMenu({ me, onTour, onGo }: { me: Me | null; onTour: () => void; onGo: () => void }) {
  const { open, setOpen, btn, panel } = usePop();
  const id = useId();
  const email = me?.email ?? "";
  // auto105: a new account's Pro trial says so, with its days left (the Plan item has the full words)
  const plan = me?.pro_trial && !me.promo ? trialChip(me.pro_trial) : me?.plan_info.name;
  const planFull = me?.pro_trial && !me.promo ? trialLeft(me.pro_trial) : plan;
  const { viewAs, setViewAs } = useApp();
  // the item goes with the menu, so focus goes back to the button first (and a dialog the item opens returns it there)
  const done = (f?: () => void) => () => { setOpen(false); btn.current?.focus(); f?.(); };
  // up and down move between the items, as in any menu
  const keys = (e: ReactKeyboardEvent) => {
    const items = Array.from(panel.current?.querySelectorAll<HTMLElement>("[role=menuitem], [role=menuitemradio]") ?? []);
    const i = items.indexOf(document.activeElement as HTMLElement);
    const to = e.key === "ArrowDown" ? (i + 1) % items.length : e.key === "ArrowUp" ? (i - 1 + items.length) % items.length
      : e.key === "Home" ? 0 : e.key === "End" ? items.length - 1 : null;
    if (to !== null) { e.preventDefault(); items[to]?.focus(); }
    else if (e.key === "Tab") setOpen(false);
  };
  return (
    <div className="side-pop-wrap">
      {/* named by what it shows, then what it opens: "owner Pro plan, account menu" */}
      <button ref={btn} className="acct-btn" aria-haspopup="menu" aria-expanded={open} aria-controls={open ? id : undefined} onClick={() => setOpen(!open)}>
        <span className="avatar" aria-hidden="true">{initialOf(me)}</span>
        {/* "Account", not the start of the sign-in email: the chip is on every screen, and a screen share showed the owner's address (RC2A-041); the full address is in the menu */}
        <span className="acct-words">
          <span className="acct-name">Account</span><span className="acct-more"> and settings<br /></span>{" "}
          {plan && <span className="plan-tag" data-testid="plan-chip" title={planFull}>{plan}</span>}
          <span className="sr-only">{plan ? " plan" : ""}, account menu</span>
          <span className="acct-more acct-what" aria-hidden="true">{plan && !me?.pro_trial ? " plan, connections, help" : ""}</span>
        </span>
      </button>
      {open && <>
        <div className="side-pop-back" aria-hidden="true" />
        <div ref={panel} id={id} className="side-pop acct-pop" role="menu" aria-label="Account" onKeyDown={keys}>
          {email && <div className="acct-top" role="presentation"><span className="avatar" aria-hidden="true">{initialOf(me)}</span><span className="acct-email">{email}</span>{planFull && <span className="plan-tag" aria-hidden="true" data-testid="plan-item-tag">{planFull}</span>}</div>}
          <div className="acct-tiles" role="presentation">
            <Link role="menuitem" to="/account" onClick={done(onGo)}><Square icon={User} tint="blue" />Account</Link>
            <Link role="menuitem" to="/settings" onClick={done(onGo)}><Square icon={Gear} tint="grey" />Settings</Link>
            {/* the plan is said at the top; a screen reader hears it on the item it belongs to */}
            <Link role="menuitem" to="/plans" onClick={done(onGo)}><Square icon={Wallet} tint="gold" />Plan{planFull && <span className="sr-only">{planFull}</span>}</Link>
          </div>
          <Link role="menuitem" to="/invite" onClick={done(onGo)}><Square icon={Share} tint="purple" />Invite friends<span className="acct-also" aria-hidden="true">earn free time</span></Link>
          <Link role="menuitem" to="/app" onClick={done(onGo)}><Square icon={Download} tint="green" />Get the app</Link>
          <hr />
          {me?.is_admin && <Link role="menuitem" to="/admin" onClick={done(onGo)}><Square icon={Shield} tint="grey" />Admin</Link>}
          {/* the owner sees the app as a Free, Basic or Pro user would; the page reloads as that plan (lib/viewAs.ts) */}
          {me?.is_admin && (
            <div className="acct-viewas" role="group" aria-label="View as plan">
              <span className="acct-viewas-t" aria-hidden="true">View as:</span>
              {VIEW_AS_CHOICES.map((c) => (
                <button key={c.value} type="button" role="menuitemradio" aria-checked={planToChoice(viewAs) === c.value}
                  onClick={done(() => { void setViewAs(choiceToPlan(c.value)); })}>{c.label}</button>
              ))}
            </div>
          )}
          <Link role="menuitem" to="/features" onClick={done(onGo)}><Square icon={Layers} tint="blue" />All features</Link>
          <Link role="menuitem" to="/help" onClick={done(onGo)}><Square icon={Help} tint="gold" />Help</Link>
          {/* Help & feedback in the account menu, beside Help (owner, 5 Nov: "put this in accounts section"; it crowded the logo) */}
          <button role="menuitem" title="Report something broken, or suggest a feature" onClick={done(openFeedback)}><Square icon={Chat} tint="green" />Feedback</button>
          <button role="menuitem" onClick={done(onTour)}><Square icon={Compass} tint="orange" />Take the tour</button>
          <hr />
          <button role="menuitem" className="acct-out" onClick={done(() => { void signOutHere(supabase.auth); })}><span className="side-sq" aria-hidden="true"><LogOut size={16} /></span>Sign out</button>
        </div>
      </>}
    </div>
  );
}
