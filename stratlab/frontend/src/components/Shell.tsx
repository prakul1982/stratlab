import { Fragment, lazy, Suspense, useEffect, useLayoutEffect, useRef, useState, type ReactNode } from "react";
import { TOUR_MENU, tourMenuHeld } from "../lib/tourMenu";
import { useDialogFocus } from "./kit/Dialog";
import { Link, NavLink, useLocation, useNavigate } from "react-router-dom";
import { useApp } from "../lib/app";
import { Book, Chevron, Close, Compass, Gear, Lens, Markets, News, Pin, Plus, Search, Sparkle, Wallet } from "./Icons";
import { Home, ICONS, SPACE_LOOK, Square } from "./SideIcons";
import { Logo } from "./Logo";
import { VERDICT_FACT } from "./ui";
import { AccountMenu, MarketsNow, initialOf } from "./SideMenus";
import { useScrollMemory } from "../lib/scrollMemory";
import { MINE_WHAT, NAV, locate, locateGroup, startOf, type NavGroup, type NavPage } from "../lib/nav";
import { MINE_HOME, MINE_NAME, SPACE_IDS, SPACES, homeOf, menuView, sharedPage, spaceOf, spaceParam, type SpaceView } from "../lib/spaces";
import { titleFor } from "../lib/title";
import { usePersisted } from "../lib/persist";
import { usePins } from "../lib/pins";
import { PageBreadcrumb } from "./PageBreadcrumb";
import { GroupTabs, HubTabs } from "./HubTabs";
import { Onboarding, openTour } from "./Onboarding";
import { MarketsLauncher, openMarkets } from "./watch/Launcher";
import { gateFor, gatePlan } from "../lib/gates";
import { PLAN_NAME } from "../lib/plans";
import { watchSize } from "../lib/resize";
import { importWithRetry } from "../lib/lazyRetry";
import { scrollBehavior } from "../lib/motion";
import { setSectionUser } from "../lib/sections";
import { callsInFlight, onIdle } from "../lib/inflight";
import { CAL_KEPT, calEntry, type CalKept } from "../lib/calendarShow";
import { MenuSpace } from "../lib/menuSpace";
import { ExitSurveyHost } from "./ExitSurveyHost";
import { PassWelcomeHost } from "./PassWelcomeHost";
import { firstOpenOnly, groupsWithRoom } from "../lib/menuRoom";
import { useMinute } from "../lib/clock";
import "./side.css";

// the pop-ups load when they first open, so they don't slow down the first page
const SearchPalette = lazy(() => importWithRetry(() => import("./SearchPalette")).then((m) => ({ default: m.SearchPalette })));

/** The menu lists this many notebooks (pinned first, then the latest) under Notebooks; the rest are one tap away on the notebooks page. */
const SIDE_NOTEBOOKS = 6;

/** Which menu sections the person opened or folded (IA-2, item 36), remembered on this device per person ("stratlab.side.open.<id>"),
 * so two people on one browser keep their own menus. A section with no entry follows the rule: the one you are in is open, and in Trade
 * and Money the others too while the menu has room for them. Invest shows one open at a time ("stratlab.side.at.<id>": the last one it
 * opened for the page, so a reload keeps the person's choice and only coming into another section changes it). */
const OPEN_KEY = "stratlab.side.open";
const AT_KEY = "stratlab.side.at";
const NO_CHOICE: Record<string, boolean> = {};
/** The pages Mine's own menu links to: opening one keeps Mine's menu showing. */
export const MINE_LINKS = ["/news", "/alerts", "/research/watchlist", "/calendar"];
/** Menu entries Mine's own menu has too (IA-1): moving between their tabs keeps Mine's menu showing. */
export const MINE_GROUPS = ["watch", "calendar"];
/** Pages that belong to the person, not to a space (Account, Settings, the assistant, the app, invites): they open Mine's menu. */
const MINE_PAGES = ["/account", "/settings", "/assistant", "/app", "/invite"];
/** The company and theme pages set out their own lone sentences; on every other page one rule boxes them (kit/blocks/blocks.css, data-boxed). */
const OWN_NOTES = /^\/research\/(themes|(?:IN|US)\/)/;

/** `ask`: the analytics question (Tracking), in the page column after the page (LIVE8B-004: above it, its arrival after the first paint
 * pushed the page down, CLS 0.19 a time). */
/** True once the page's calls to the server have all been back for a moment (or after CALLS_SETTLE_CAP at the most): the analytics question
 * then comes after the page's cards have their content, so their filling in never pushes it down the screen (LIVE13B-011: on a phone it
 * was drawn mid-screen at y 712 while /mine's cards loaded, then moved to y 2,496, CLS 0.117). */
const CALLS_QUIET_MS = 700, CALLS_SETTLE_CAP = 6_000;
function useCallsSettled(): boolean {
  const [on, setOn] = useState(false);
  useEffect(() => {
    if (on) return;
    let quiet = 0;
    const done = () => setOn(true);
    const wait = () => { window.clearTimeout(quiet); quiet = window.setTimeout(() => { if (!callsInFlight()) done(); }, CALLS_QUIET_MS); };
    // armed when a call comes back with none left out (the page's code may still be on its way at first, with no call asked yet)
    const stop = onIdle(wait);
    const cap = window.setTimeout(done, CALLS_SETTLE_CAP);
    return () => { stop(); window.clearTimeout(quiet); window.clearTimeout(cap); };
  }, [on]);
  return on;
}

export function Shell({ children, ask: question }: { children: ReactNode; ask?: ReactNode }) {
  const ask = useCallsSettled() ? question : null;
  useScrollMemory();
  const { notebooks, notebooksFailed, markets, me, focus, space: saved, setSpace, session } = useApp();
  const [open, setOpen] = useState(false);
  const pins = usePins();
  const [opened, setOpened] = usePersisted<Record<string, boolean>>(`${OPEN_KEY}.${me?.id ?? "guest"}`, NO_CHOICE);
  // each person's closed and moved page sections are their own (kit/Section.tsx)
  // R102 CI (fix14 /new CLS 0.095): signed in, the session's user id is known before /me answers, so a page's section controls (shown only
  // to a signed-in person, conv101 P10) are drawn with the page, not added under it a moment later
  useLayoutEffect(() => { setSectionUser(me?.id ?? session?.user?.id); }, [me?.id, session?.user?.id]);
  const [lastAt, setLastAt] = usePersisted<string>(`${AT_KEY}.${me?.id ?? "guest"}`, "");
  // on a laptop the menu folds to a strip of icons for wide tables, remembered on this device (R1-082); a phone has its own page of it
  const loc = useLocation();
  // (30 Dec 2026, picture 33) Admin has a menu of its own beside it, so there the site's menu starts as the strip, and what the person picks there is kept apart
  const siteSlim = usePersisted<boolean>("stratlab.side.slim", false), adminSlim = usePersisted<boolean>("stratlab.side.slim.admin", true);
  // (31 Dec 2026) so does a small laptop or a tablet on its side: the menu with its names took 272 of 1,024px, and the pages, laid out by the
  // window's width, put a name one letter a line beside it. What the person picks there is kept apart from a wide screen's too
  const smallSlim = usePersisted<boolean>("stratlab.side.slim.small", true), small = useMedia("(min-width: 901px) and (max-width: 1180px)");
  const [slim, setSlim] = /^\/admin(\/|$)/.test(loc.pathname) ? adminSlim : small ? smallSlim : siteSlim;
  const wide = useMedia("(min-width: 901px)");
  const rail = slim && wide;
  const [fly, setFly] = useState<string | null>(null);      // the entry whose pages show beside the strip
  const [search, setSearch] = useState(false);
  useEffect(() => {
    const k = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") { e.preventDefault(); setSearch((x) => !x); }
      else if (e.key === "/" && !e.defaultPrevented && !/^(INPUT|TEXTAREA|SELECT)$/.test((e.target as HTMLElement).tagName) && !(e.target as HTMLElement).isContentEditable) { e.preventDefault(); setSearch(true); }
    };
    const open = () => setSearch(true);
    window.addEventListener("keydown", k);
    window.addEventListener("stratlab:search", open);
    return () => { window.removeEventListener("keydown", k); window.removeEventListener("stratlab:search", open); };
  }, []);
  const [, tick] = useState(0);
  useEffect(() => { const t = window.setInterval(() => tick((x) => x + 1), 60000); return () => window.clearInterval(t); }, []);
  const nav = useNavigate();
  // a new page closes the phone's menu, unless the tour is holding it open to point into it (LIVE3-014) or a space was picked in it or on
  // the bottom bar: that opens the space's home with its list over it
  useEffect(() => { if (!tourMenuHeld()) setOpen(false); }, [loc.pathname]);
  const keepOpen = useRef(false);
  useEffect(() => { setFly(null); if (keepOpen.current) { keepOpen.current = false; setOpen(true); } }, [loc.pathname]);
  // on a phone (or zoomed in) the menu is a drawer: a modal while it's open. Focus moves in and stays in, Esc closes it
  // (a pop-up inside it closes first, on its own), and focus goes back to the menu button.
  const aside = useRef<HTMLElement>(null);
  // the menu scrolls inside its own box: the edge with more behind it fades out, so a half-hidden row reads as "more below"
  const sideScroll = useRef<HTMLElement>(null);
  const fade = useScrollFade(sideScroll);
  // LIVE18B-012: the open page's own item is in view in the menu: on /invest/ipos at 1440×900 "Calendar › IPOs" sat below the fold under
  // "More below". The menu's own box scrolls (never the page), only when the item is out of view, and not while the reader scrolls it.
  useEffect(() => {
    const box = sideScroll.current;
    if (!box) return;
    // a reveal looks once more when the fonts arrive (they change the rows' heights), unless the menu was moved in between: a reader
    // scrolling the menu is never pulled back to the open page's item
    let mine = box.scrollTop, moved = false;
    const reveal = () => {
      if (moved) return;
      const cur = box.querySelector<HTMLElement>('[aria-current="page"]');
      if (cur) revealIn(box, cur);
      mine = box.scrollTop;
    };
    const onScroll = () => { if (Math.abs(box.scrollTop - mine) > 1) moved = true; };
    box.addEventListener("scroll", onScroll, { passive: true });
    // ...and from the moment a finger or the mouse goes down in it: a menu that moved between the press and the release lost the press (31 Dec 2026, a phone)
    const pressed = () => { moved = true; };
    box.addEventListener("pointerdown", pressed, { passive: true, capture: true });
    // the fonts' look is for the fonts' own change of the rows' heights: a window made another size in between was the reader's doing, and
    // the menu stays as they left it (e2e/review-r4 R4-016 shrinks the window and expects the menu at its top; on CI the fonts came after)
    const size = `${window.innerWidth}x${window.innerHeight}`;
    // (Release 225: the first look too; on a busy machine it came after the window had changed and moved a menu nobody had scrolled)
    const look = () => { if (`${window.innerWidth}x${window.innerHeight}` === size) reveal(); };
    const t = window.setTimeout(look, 0);
    void document.fonts?.ready.then(look);
    // and once a section that opened with the page has its full height
    const grown = (e: TransitionEvent) => { if (e.propertyName === "grid-template-rows") look(); };
    box.addEventListener("transitionend", grown);
    const still = window.setTimeout(() => box.removeEventListener("transitionend", grown), 400);
    return () => { window.clearTimeout(t); window.clearTimeout(still); box.removeEventListener("scroll", onScroll); box.removeEventListener("pointerdown", pressed, { capture: true }); box.removeEventListener("transitionend", grown); };
  }, [loc.pathname]);
  // the tour opens the phone's menu to point at what is in it (DI-023); held open by the tour, the menu is not a modal of its
  // own, so the tour's note keeps the keyboard and Esc
  const [tourMenu, setTourMenu] = useState(false);
  useEffect(() => {
    const hold = (e: Event) => { const on = !!(e as CustomEvent<{ open: boolean }>).detail?.open; setTourMenu(on); setOpen(on); };
    window.addEventListener(TOUR_MENU, hold);
    // a request made before this listened (a child's effect runs first) is followed now, not lost (LIVE3-014)
    if (tourMenuHeld()) { setTourMenu(true); setOpen(true); }
    return () => window.removeEventListener(TOUR_MENU, hold);
  }, []);
  useDialogFocus(aside, open && !tourMenu, { onEscape: () => setOpen(false), initial: () => aside.current?.querySelector<HTMLElement>(".side-close") });
  const path = loc.pathname;
  const at = locate(path);
  const onGroup = locateGroup(path);
  // a link into another space shows that space's menu, so where you are is always in it. Mine keeps its own menu on the
  // pages it links to (pinned pages, Briefs, Connected accounts): that is what it is for.
  const keepsMine = !!at && (pins.has(at.page.to) || MINE_LINKS.includes(at.page.to) || MINE_GROUPS.includes(at.group.id));
  // the fixed Calendar entry: where it opens from the space showing (the filter last picked there), and marked while it is open
  const [calKept] = usePersisted<CalKept>(CAL_KEPT, {});
  const onCalendar = !!at?.group.fixed;
  // the menu comes from the address itself (lib/spaces menuView), so it can't lag behind a saved choice that loads later
  // the space of the page before this one in this visit: a page in several spaces' menus (the Calendar's tabs) opens inside it
  const lastSpace = useRef<SpaceView | null>(null);
  const space = menuView(path, saved, keepsMine, { search: loc.search, from: lastSpace.current });
  useEffect(() => {
    lastSpace.current = space;
    // ...and its address says so (?space=trade), so a bookmark, a shared link or a reload keeps it (owner, 4 Nov)
    if (space !== "mine" && sharedPage(path) && space !== spaceOf(path) && spaceParam(loc.search) !== space) {
      const q = new URLSearchParams(loc.search);
      q.set("space", space);
      nav({ pathname: path, search: `?${q}`, hash: loc.hash }, { replace: true, state: loc.state });
    }
  }, [space, path]);   // eslint-disable-line react-hooks/exhaustive-deps
  // remember it on this device, so the front door opens the space last used (only real spaces and Mine's own pages).
  // Runs when the page changes, not when the saved choice does: picking a space in the switcher saves it first and
  // navigates a moment later, and the page still showing must not save its own space over that choice.
  useEffect(() => {
    if (space !== saved && (spaceOf(path) || MINE_PAGES.includes(path) || path === MINE_HOME)) setSpace(space, false);
  }, [space, path]);   // eslint-disable-line react-hooks/exhaustive-deps
  useLayoutEffect(() => { document.title = titleFor(path); }, [path]);    // each page's own title; a page may sharpen it
  // pinned first, then the latest; the one you have open always stays in the list
  const openId = path.match(/^\/n\/([^/]+)/)?.[1];
  const sideNotebooks = notebooks && [...notebooks].sort((a, b) => Number(!!b.pinned) - Number(!!a.pinned))
    .filter((n, i) => i < SIDE_NOTEBOOKS || n.id === openId);

  // a link with its own rule for "you are here" is a plain Link marked by that rule alone: NavLink also marked every link whose
  // address starts the current one, so /research/watchlist had Look up a company and Watchlist both current, and Settings'
  // Notifications tab had Connected accounts (DI-016)
  const item = (to: string, icon: ReactNode, label: ReactNode, active?: boolean, title?: string, what?: string) => (active === undefined
    ? <NavLink key={to} to={to} title={title} end>{icon}{what ? <Words label={label} what={what} /> : label}</NavLink>
    : <Link key={to} to={to} title={title} className={active ? "active" : undefined} aria-current={active ? "page" : undefined}>{icon}{what ? <Words label={label} what={what} /> : label}</Link>);
  // `pin`: the space of a page pinned to My space, its second line and its square's colour; without it, a page listed under its section's
  // heading, with no icon (the heading has it), so the list reads as one section's pages
  const pageLink = (p: NavPage, name: string = p.label, pin?: SpaceView) => {
    // a page that is a paid feature this plan lacks carries its plan, with a lock (lib/gates.ts)
    const gate = gateFor(p.to);
    // the lock is for a page that is locked as a whole (Trend scan). A page that is free in the main and has a paid part
    // (Net worth: 5 entries free, the history on Basic) has no lock: the Plans cards say "5 free", and the page says which
    // part is paid. The part is in the link's title.
    const off = !!gate && me?.plan_info?.features?.[gate.feature] === false;
    const locked = off && gate!.whole;
    // drawn by CSS from data-plan, so the link's name stays the page's own; the plan is in its title
    const label = locked ? <>{name}<span className="side-lock" data-plan={PLAN_NAME[gatePlan(gate!)]} aria-hidden="true" /></> : name;
    // inside a notebook the notebook under Notebooks is the one selected entry: Notebooks itself isn't highlighted too
    // (owner, 26 Oct: both had the selected background)
    const here = at?.page.to === p.to && !(p.to === "/notebooks" && path.startsWith("/n/"));
    return item(p.to, pin ? <Square icon={ICONS[p.icon] ?? Compass} tint={SPACE_LOOK[pin].tint} /> : null, label, here,
      off ? `${p.line} (${gate!.whole ? "" : "part of it "}on the ${PLAN_NAME[gatePlan(gate!)]} plan)` : p.line, pin && pin !== "mine" ? SPACES[pin].label : undefined);
  };
  const allNotebooks = "/notebooks";
  const notebookList = (
    <div className="side-list side-nbs">
      {notebooks === null && <span className="small muted side-note">Loading…</span>}
      {notebooks?.length === 0 && <span className="small muted side-note">{notebooksFailed ? "Couldn't be read just now." : "None yet."}</span>}
      {sideNotebooks?.map((n) => {
        const inst = n.instrument && "symbol" in n.instrument ? n.instrument.symbol : null;
        const count = n.summary?.experiments ?? 0;
        // the dot's colour in the verdict's own words ("Too few trades"), not its code ("not enough", DA-032)
        const verdict = n.summary?.last_verdict ? `last run: ${VERDICT_FACT[n.summary.last_verdict] ?? n.summary.last_verdict}` : "no tests yet";
        return (
          <NavLink key={n.id} to={`/n/${n.id}`} title={[n.name, inst, `${count} test${count === 1 ? "" : "s"}`, verdict].filter(Boolean).join(" · ")}
            className={({ isActive }) => `nb-link${isActive || path.startsWith(`/n/${n.id}/`) ? " active" : ""}`}>
            <span className="nb-dot" title={`The dot is the ${verdict}`}><span className={`vdot ${n.summary?.last_verdict ?? "none"}`} /></span>
            {/* the dot says what it is on hover (its title) and to a screen reader here; the caption under the list that said it
                for every dot was clutter in the menu (owner, 26 Oct) */}
            <span className="nb-text">{n.name}<span className="sr-only">, {verdict}</span></span>
            {n.pinned && <span className="nb-pin" title="Pinned"><Pin size={13} filled /></span>}
          </NavLink>
        );
      })}
      {!!notebooks?.length && <Link to={allNotebooks} className="nb-more">{notebooks.length > SIDE_NOTEBOOKS ? `All ${notebooks.length} notebooks` : "All notebooks"}</Link>}
    </div>
  );
  // the notebooks list shows under Notebooks while you are in a notebook (or the list), so it never makes the menu long
  const inNotebooks = path === allNotebooks || path.startsWith("/n/") || path === "/new";
  // IA-2 (item 36, owner 30 Oct: "you have squeezed the menu bar too much"): the 14 headings stay, and under each heading are its pages,
  // the same pages, names, plan locks and order as its tabs, so nothing is reachable only through a tab or the breadcrumb's menu. The
  // section you are in is open; the others fold, each with its own open/close button, and what the person opened or folded is kept.
  // A heading with one page (Themes, Trade journal) is that page, with no list under it.
  const current = space === "mine" ? null
    : onGroup?.space === space ? onGroup.group.id
    : at && NAV[space].groups.some((g) => g.id === at.group.id) ? at.group.id : null;
  const groups = space === "mine" ? [] : NAV[space].groups;
  const oneOpen = space === "invest";
  // Trade and Money show every section's pages when the menu is tall enough for them; Invest has too many and shows one
  const room = useMenuRoom(sideScroll, aside);
  const nbRows = !inNotebooks ? 0 : notebooks?.length === 0 ? 1 : (sideNotebooks?.length ?? SIDE_NOTEBOOKS) + 1;
  const roomy = oneOpen || !wide ? null : groupsWithRoom(groups, room, opened, current, nbRows);
  const kept = oneOpen ? firstOpenOnly(groups, opened, current) : opened;   // (an older menu kept several of Invest's open)
  const isOpen = (g: NavGroup) => (rail ? fly === g.id : kept[g.id] ?? (g.id === current || !!roomy?.has(g.id)));
  // a press in Invest folds the section that was open; elsewhere the others stay just as they show (else one more would open by itself in
  // the room a folded one leaves)
  const toggle = (g: NavGroup) => {
    if (rail) { setFly(fly === g.id ? null : g.id); return; }
    const next = Object.fromEntries(groups.filter((x) => x.pages.length > 1).map((x) => [x.id, x.id === g.id ? !isOpen(x) : !oneOpen && isOpen(x)]));
    setOpened((cur) => ({ ...cur, ...next }));
  };
  // coming back into a section opens it again, even if it was folded the last time the person was in it (in Invest, and folds the others)
  useEffect(() => {
    if (!current) return;
    if (!oneOpen) { if (opened[current] === false) setOpened((cur) => { const { [current]: _, ...rest } = cur; return rest; }); return; }
    if (lastAt === current) return;
    setLastAt(current);
    if (groups.some((g) => g.id in opened)) setOpened((cur) => Object.fromEntries(Object.entries(cur).filter(([id]) => !groups.some((g) => g.id === id))));
  }, [current, me?.id]);   // eslint-disable-line react-hooks/exhaustive-deps
  // the pages beside the strip: Esc puts them away (and goes back to their button), so does a press anywhere else
  useEffect(() => {
    if (!fly || !rail) { if (fly) setFly(null); return; }
    const box = () => aside.current?.querySelector<HTMLElement>(`.side-entry[data-group="${fly}"]`);
    const key = (e: KeyboardEvent) => { if (e.key === "Escape" && !e.defaultPrevented) { box()?.querySelector<HTMLElement>(".side-toggle")?.focus(); setFly(null); } };
    const down = (e: PointerEvent) => { if (!box()?.contains(e.target as Node)) setFly(null); };
    const gone = () => setFly(null);
    const nav = sideScroll.current;
    document.addEventListener("keydown", key);
    document.addEventListener("pointerdown", down);
    nav?.addEventListener("scroll", gone, { passive: true });
    return () => { document.removeEventListener("keydown", key); document.removeEventListener("pointerdown", down); nav?.removeEventListener("scroll", gone); };
  }, [fly, rail]);
  // beside its button, and wholly on the screen
  useLayoutEffect(() => {
    const sub = fly && rail ? document.getElementById(`side-sub-${fly}`) : null, head = sub?.closest(".side-entry")?.getBoundingClientRect();
    if (sub && head) sub.style.setProperty("--fly", `${Math.max(8, Math.min(head.top, window.innerHeight - sub.offsetHeight - 8))}px`);
  }, [fly, rail]);
  // The heading opens its section's first page. It is the selected item only when its own page is showing (a one-page section, or
  // the section's page of cards); when one of its pages is, that page is the selected one and the heading is only bold (owner, 26
  // Oct: never two selected at once). Inside a notebook the notebook is selected, not Strategies or Notebooks too.
  const entryLink = (g: NavGroup, sp: Exclude<SpaceView, "mine">) => {
    const inIt = g.id === current && !(g.id === "strategies" && path.startsWith("/n/"));
    const here = inIt && (g.pages.length === 1 || onGroup?.group.id === g.id);
    // an entry is locked only when every tab of it is a paid page this plan lacks (none is today): a locked tab carries its lock on the tab
    const locks = g.pages.map((p) => { const gate = gateFor(p.to); return gate && gate.whole && me?.plan_info?.features?.[gate.feature] === false ? gate : null; });
    const locked = locks.every(Boolean) ? locks[0] : null;
    const label = locked ? <>{g.label}<span className="side-lock" data-plan={PLAN_NAME[gatePlan(locked)]} aria-hidden="true" /></> : g.label;
    const tabs = g.pages.length > 1 ? `${g.label}: ${g.pages.map((p) => p.label).join(", ")}` : g.pages[0].line;
    const to = startOf(g, sp);
    return <Link key={to} to={to} title={locked ? `${tabs} (on the ${PLAN_NAME[gatePlan(locked)]} plan)` : tabs}
      className={here ? "active" : inIt ? "in-section" : undefined} aria-current={here ? "page" : undefined}><Square icon={ICONS[g.icon] ?? Compass} tint={SPACE_LOOK[sp].tint} /><Words label={label} what={g.what} /></Link>;
  };
  const spaceGroups = space === "mine" ? null : (
    <div className="side-list side-nav side-entries">
      {groups.map((g) => {
        const many = g.pages.length > 1;
        const open = many && isOpen(g);
        return (
          <div key={g.id} className="side-entry" data-group={g.id} data-open={many ? String(open) : undefined}>
            <div className="side-head">
              {entryLink(g, space)}
              {many && (
                // named by its words (hidden), not an aria-label, so a page's own "Stock" field is the only thing labelled "Stock"
                <button type="button" className="side-toggle" aria-expanded={open} aria-controls={`side-sub-${g.id}`}
                  title={open ? `Fold ${g.label}` : `Show the pages of ${g.label}`} onClick={() => toggle(g)}>
                  <span className="side-chev" aria-hidden="true"><Chevron size={12} /></span><span className="sr-only">{g.label} pages</span>
                </button>
              )}
            </div>
            {many && (
              <div className="side-fold">
                <div id={`side-sub-${g.id}`} className="side-list side-sub" hidden={!open}>
                  {g.pages.map((p) => (
                    <Fragment key={p.to}>
                      {pageLink(p)}
                      {p.to === allNotebooks && inNotebooks && notebookList}
                    </Fragment>
                  ))}
                </div>
              </div>
            )}
          </div>
        );
      })}
    </div>
  );
  // My space: the everyday pages, what the person pinned, and what is set up once; the AI assistant only for a plan that has it, not as a
  // locked upsell on Free and Basic (DI-017, DI-018)
  const minePart = (
    <>
      <section className="side-group" data-group="mine-day">
        <div className="side-list side-nav side-rows">
          {item("/news", <Square icon={News} tint="purple" />, "Today's brief", at?.page.to === "/news", "Today's brief, past issues and the subscribe switches", MINE_WHAT["/news"])}
          {item("/research/watchlist", <Square icon={Pin} tint="blue" />, "Watchlist", at?.group.id === "watch", "Watchlist: the companies you follow, and Alerts: a message when a stock or the market does what you asked about", MINE_WHAT["/research/watchlist"])}
        </div>
      </section>
      <section className="side-group" data-group="pinned">
        <div className="side-head"><span className="side-title plain">Pinned by you</span></div>
        <div className="side-list side-nav side-rows" id="side-pinned">
          {/* a tab renamed by IA-1 is pinned with its entry's name ("Find stocks: Figures"): "Figures" alone says nothing in this menu */}
          {pins.pins.map((l) => pageLink(l.page, l.page.was ? `${l.group.label}: ${l.page.label}` : l.page.label, l.space))}
          {!pins.pins.length && <span className="small muted side-note-wrap" title="Open the menu in a page's breadcrumb to pin it here">Nothing pinned yet.<span className="side-note-how"> Pin a page from its breadcrumb menu.</span></span>}
        </div>
      </section>
      <section className="side-group" data-group="mine-more">
        <div className="side-head"><span className="side-title plain">Set up</span></div>
        <div className="side-list side-nav side-rows">
          {item("/settings#accounts", <Square icon={Wallet} tint="green" />, "Connected accounts", path === "/settings" && loc.hash === "#accounts", "Your holdings, funds and tradebooks: the files StratLab reads", MINE_WHAT["/settings#accounts"])}
          {item("/settings", <Square icon={Gear} tint="grey" />, "Settings", path === "/settings" && loc.hash !== "#accounts", "Notifications, what you see first, the theme and the connection check", MINE_WHAT["/settings"])}
          {me?.plan_info?.features?.assistant !== false && item("/assistant", <Square icon={Sparkle} tint="purple" />, "Connect an AI assistant", path === "/assistant", "Keys that let Claude or ChatGPT use your StratLab", MINE_WHAT["/assistant"])}
        </div>
      </section>
    </>
  );
  // on a phone another space opens with its list showing (the bottom bar, and the same bar at the foot of the open list); the one showing
  // goes to its home and puts the list away
  const goSpace = (s: SpaceView) => {
    keepOpen.current = !wide && s !== space;
    setOpen(keepOpen.current);
    if (s !== space) setSpace(s);
    nav(homeOf(s, focus));
  };
  const homeLabel = space === "mine" ? MINE_NAME : `${SPACES[space].label} home`;
  // the space's main action, in the menu and on a phone's top bar alike (DI-021: the phone's "+" was always New notebook)
  const main = mainAction(space, focus, !!me?.has_holdings);
  // on the page the main button opens, it goes to the place on it for that action (`data-main-action`: My Holdings' upload; a notebook's
  // idea box; else the page's first box) and puts the focus there
  const goMain = () => {
    if (path !== main.to) { nav(main.to); return; }
    setOpen(false);
    const spot = document.querySelector<HTMLElement>("main [data-main-action], main #idea, main .k-card input:not([type=hidden]):not([type=checkbox])");
    (spot ?? document.querySelector<HTMLElement>("main h1"))?.scrollIntoView({ behavior: scrollBehavior(), block: spot ? "center" : "start" });
    const field = spot && (spot.matches("input, textarea, button") ? spot : spot.querySelector<HTMLElement>("input:not([hidden]), textarea, button"));
    field?.focus({ preventScroll: true });
  };
  // a section opens and closes over 200ms once the person uses the menu; what is open as the page loads is simply there
  const [moves, setMoves] = useState(false);
  const sidebar = (
    <aside ref={aside} id="side-menu" className={`sidebar${open ? " open" : ""}`} aria-label={open ? "Menu" : "Navigation"}
      {...(open ? { role: "dialog", "aria-modal": true } : {})} data-moves={moves || undefined}
      onPointerDownCapture={moves ? undefined : () => setMoves(true)} onKeyDownCapture={moves ? undefined : () => setMoves(true)}>
      <div className="side-top">
        <div className="side-brand">
          <Link to="/" className="brand" aria-label="StratLab home"><Logo size={40} /></Link>
          <button className="side-close" aria-label="Close menu" onClick={() => setOpen(false)}><Close size={18} /></button>
          {rail ? <button className="side-show" aria-label="Show the menu" title="Show the menu with its names" onClick={() => setSlim(false)}><Chevron size={14} /></button>
            : <button className="side-hide" aria-label="Hide the menu" title="Hide the menu (icons only, more room for the page)" onClick={() => setSlim(true)}><Chevron size={14} /></button>}
        </div>
        <p className="side-where" aria-hidden="true"><span className="serif">{space === "mine" ? MINE_NAME : SPACES[space].label}</span>{groups.length > 0 && <span className="muted">{groups.length} groups</span>}</p>
        <SpaceSwitch space={space} onPick={goSpace} />
        {/* the space's main button, on every page (owner, 5 Nov: on My Holdings it vanished and left a gap); on the page it opens it
            brings that page's own place for it into view instead of opening the page again. Not marked current: the menu's own entry
            for the page is the one highlighted item (ui-lint R7) */}
        <button className="side-new" onClick={goMain}>{main.icon}<span className="side-long">{main.label}</span><span className="side-short" aria-hidden="true">{main.short}</span></button>
        <button className="search-btn" onClick={() => setSearch(true)} aria-keyshortcuts={/Mac/.test(navigator.platform) ? "Meta+K" : "Control+K"}>
          {wide ? <Sparkle size={16} /> : <Search />}<span className="sr-only">Ask or do anything: </span><span className="side-long">Company, page, question</span><span className="side-short">Search</span>
          {/* no keyboard shortcut on a touch screen (R50-016) */}
          {!window.matchMedia?.("(pointer: coarse)").matches && <kbd>{/Mac/.test(navigator.platform) ? "⌘K" : "Ctrl K"}</kbd>}
        </button>
      </div>
      <nav ref={sideScroll} className="side-groups" aria-label="Main" data-fade={fade}>
        {/* Themes is one entry, the first of Invest's menu above Companies (owner, 18 Nov: "put it at top like above the companies"), not a
            pill beside the space's home: on its page that entry is the one highlighted item (ui-lint R7) */}
        <div className="side-two">
        <div className="side-list side-home">
          <NavLink to={homeOf(space)} end><Home size={17} /><span className="side-home-label">{homeLabel}</span></NavLink>
        </div>
        {/* side97 (owner, 26 Nov): the one Calendar is pinned beside the space's home in every space, with today's date. It opens on the dates for where you are (lib/calendarShow): from
            Trade the market events and expiries, from Money your money dates, else every date */}
        <div className="side-list side-pin">
          <Link to={calEntry(space, calKept)} className={onCalendar ? "active" : undefined} aria-current={onCalendar ? "page" : undefined}
            title="Calendar: results, dividends and splits, IPOs, market events and expiries, and your own money dates" data-testid="side-calendar"><DateTile /><span>Calendar</span></Link>
        </div>
        </div>
        {spaceGroups ?? minePart}
      </nav>
      {/* the menu's faded bottom edge says there is more; this says it in words and scrolls to it (R5O-038). The mouse
          wheel and the keyboard reach the same items, so it is left out of the Tab order and of screen readers. Quiet muted words
          under the menu's visible box, with no box or line of their own (owner, 19 Nov), so it never sits over a menu item, and it
          goes once the menu's last item is in view (owner, 18 Nov: it sat over "ETF vs NAV" at 1440x900) */}
      {(fade === "bottom" || fade === "both") && (
        <div className="side-more-row">
          <button type="button" className="side-more" tabIndex={-1} aria-hidden="true"
            onClick={() => sideScroll.current?.scrollBy({ top: Math.round((sideScroll.current?.clientHeight ?? 300) * 0.6), behavior: scrollBehavior() })}>
            More below <Chevron size={12} />
          </button>
        </div>
      )}
      <div className="side-foot">
        <AccountMenu me={me} onTour={() => { setOpen(false); openTour(); }} onGo={() => setOpen(false)} />
        <MarketsNow markets={markets} />
      </div>
    </aside>
  );

  return (
    <div className={`shell${slim ? " slim" : ""}`}>
      {/* skip links: past the 30-odd menu stops straight to the page, to its own sections when it lists them, or to the
          menu (R5O-030) */}
      <a className="skip-link sr-only" href="#main" onClick={(e) => { e.preventDefault(); document.getElementById("main")?.focus(); }}>Skip to content</a>
      <a className="skip-link sr-only" href="#main" onClick={(e) => {
        e.preventDefault();
        const first = Array.from(document.querySelectorAll<HTMLElement>("#main .k-pagebar :is(a, button)")).find((x) => x.getClientRects().length > 0);
        const to = first ?? document.querySelector<HTMLElement>("#main h1") ?? document.getElementById("main");
        if (to && !first && !to.hasAttribute("tabindex")) to.setAttribute("tabindex", "-1");
        to?.focus();
      }}>Skip to the page's sections</a>
      <a className="skip-link sr-only" href="#side-menu" onClick={(e) => { e.preventDefault(); sideScroll.current?.querySelector<HTMLElement>("a, button")?.focus(); }}>Skip to the menu</a>
      <header className="topbar">
        <Link to="/" className="brand" aria-label="StratLab home"><Logo size={40} /></Link>
        <span className="row tight">
          <button className="icon-btn" aria-label="Markets" onClick={() => openMarkets({ open: "toggle" })}><Markets /></button>
          <button className="icon-btn" aria-label={main.label} title={main.label} onClick={goMain}>{main.to === "/new" ? <Plus /> : main.icon}</button>
          <Link to="/account" className="icon-btn" aria-label="Your account"><span className="avatar" aria-hidden="true">{initialOf(me)}</span></Link>
        </span>
      </header>
      {/* a phone's menu: the four spaces and Search along the foot of every page. The space showing opens its list, another one opens its
          home with its list */}
      <nav className="phone-bar" aria-label="Spaces and search">
        {VIEWS.map(({ v, label, icon: Icon }) => (
          <button key={v} type="button" data-space={v} onClick={() => (v === space ? setOpen(true) : goSpace(v))}
            {...(v === space ? { "aria-label": `${label}, open menu`, "aria-expanded": open, "aria-controls": "side-menu", className: "on" } : {})}><Icon size={20} /><span>{label}</span></button>
        ))}
        <button type="button" aria-label="Search or ask anything" onClick={() => setSearch(true)}><Search /><span>Search</span></button>
      </nav>
      {sidebar}
      <main className="main" data-space={space} data-boxed={OWN_NOTES.test(path) ? undefined : ""} id="main" tabIndex={-1}><div className="page"><div className="crumb-row"><PageBreadcrumb mine={space === "mine"} space={space} />{at ? <HubTabs at={at} path={path} /> : onGroup && !onGroup.group.fixed && <GroupTabs at={onGroup} />}</div><MenuSpace.Provider value={space}>{children}</MenuSpace.Provider></div></main>
      {ask}{/* after the page (LIVE8B-004): its coming and going never moves the page, and "Skip to content" lands on the page, not on it */}
      <Suspense fallback={null}>
        {search && <SearchPalette onClose={() => setSearch(false)} />}
      </Suspense>
      <Onboarding main={main.label} />
      {/* Market Watch: drawn once here, so it stays open and keeps its place from page to page (MW-1) */}
      <MarketsLauncher mode="app" userId={me?.id} />
      {/* feat207cal: "What stopped you?" after leaving Plans, when lib/exitSurvey.ts queues it */}
      <ExitSurveyHost />
      {/* the welcome after a private Pro link, when lib/passWelcome.ts holds one */}
      <PassWelcomeHost />
    </div>
  );
}


/** Each space's main button: what the space is for, in one action. My space's follows what the person came for. */

export function mainAction(space: SpaceView, focus: string | null | undefined, hasHoldings = false): { to: string; icon: ReactNode; label: string; short: string } {
  return space === "invest" || (space === "mine" && focus === "invest") ? { to: "/research", icon: <Lens size={16} />, label: "Look up a company", short: "Look up" }
    // the next real step: add them when there are none, update them when there are (LIVE1C-055: "Add your holdings" beside three holdings)
    : space === "money" || (space === "mine" && focus === "money") ? { to: "/holdings", icon: <Book size={16} />, label: hasHoldings ? "Update holdings" : "Add your holdings", short: hasHoldings ? "Update" : "Add" }
    : { to: "/new", icon: <Plus size={16} />, label: "New notebook", short: "New" };
}

/** Scrolls `box` (only it) so `item` is inside it with a little room, when it isn't already. */
// the "More below" row shows under a menu that scrolls and takes its height from the box (Release 81 CI: an item revealed just above
// the box's edge ended 31 px under it once the row showed), so a menu that scrolls keeps that much room at its foot
export const MORE_ROOM = 32;
export function revealIn(box: HTMLElement, item: HTMLElement, room = 24): void {
  const b = box.getBoundingClientRect(), r = item.getBoundingClientRect();
  if (box.scrollHeight <= box.clientHeight + 1) return;
  const foot = b.bottom - MORE_ROOM;
  if (r.top >= b.top && r.bottom <= foot) return;
  const top = box.scrollTop + (r.top - b.top) - (r.bottom > foot ? Math.max(room, box.clientHeight - MORE_ROOM - r.height - room) : room);
  box.scrollTop = Math.max(0, top);
}

/** Which edges of a scrolling box have more behind them ("top", "bottom", "both" or "none"): kept as the box scrolls, resizes
 * or its content changes (a group opens). The CSS fades those edges. "Below" means the last item is not wholly in view: the box's
 * own padding under it is not "more" (owner, 18 Nov: "More below" stayed up with the last item in view). */
function useScrollFade(ref: { current: HTMLElement | null }): "top" | "bottom" | "both" | "none" {
  const [fade, setFade] = useState<"top" | "bottom" | "both" | "none">("none");
  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    const look = () => {
      const above = el.scrollTop > 2;
      const kids = Array.from(el.children).filter((c) => getComputedStyle(c).position !== "absolute");
      const last = kids[kids.length - 1];
      // the words' own row takes its height from the box: a menu that fits without them doesn't need them (30 Dec 2026: at 1440x900 they came once and never again)
      const words = el.parentElement?.querySelector(".side-more-row")?.getBoundingClientRect().height ?? 0;
      const below = last ? last.getBoundingClientRect().bottom - el.getBoundingClientRect().bottom - words > 1 : el.scrollHeight - el.clientHeight - el.scrollTop > 2;
      setFade(above && below ? "both" : above ? "top" : below ? "bottom" : "none");
    };
    look();
    el.addEventListener("scroll", look, { passive: true });
    const stopSize = watchSize(el, look);           // a frame later: no "ResizeObserver loop" page error (R7T-014)
    // the menu's parts too: a group that opens or closes over a few frames changes their height and not the box's, and the words stayed as the first frame had them
    let stopKids: (() => void)[] = [];
    const watchKids = () => { stopKids.forEach((f) => f()); stopKids = Array.from(el.children).map((k) => watchSize(k as HTMLElement, look)); };
    watchKids();
    const mo = new MutationObserver((all) => { if (all.some((m) => m.type === "childList" && m.target === el)) watchKids(); look(); });
    mo.observe(el, { childList: true, subtree: true, attributes: true, attributeFilter: ["hidden"] });
    return () => { el.removeEventListener("scroll", look); stopSize(); stopKids.forEach((f) => f()); mo.disconnect(); };
  }, [ref]);
  return fade;
}

/** Mine · Trade · Invest · Money at the top of the menu: which space's menu shows. A click goes to that space's home (the
 * active one too), so these are buttons (the current one pressed), not a radio group: a radio group moves with the arrow
 * keys, and an arrow key must not open a page. Every page stays reachable from any of them (search, links, the breadcrumb). */
const VIEWS: { v: SpaceView; label: string; what: string; icon: (p: { size?: number }) => ReactNode }[] = [
  { v: "mine", label: MINE_NAME, what: "Your own space: your money, the markets and what is coming up", icon: SPACE_LOOK.mine.icon },
  ...SPACE_IDS.map((s) => ({ v: s, label: SPACES[s].label, what: SPACES[s].what, icon: SPACE_LOOK[s].icon })),
];
function SpaceSwitch({ space, onPick }: { space: SpaceView; onPick: (s: SpaceView) => void }) {
  return (
    <div className="space-switch" role="group" aria-label="Space">
      {VIEWS.map(({ v, label, what, icon: Icon }) => (
        <button key={v} type="button" aria-pressed={space === v} title={what} data-space={v} data-tint={SPACE_LOOK[v].tint} onClick={() => onPick(v)}><Icon />{label}</button>
      ))}
    </div>
  );
}

/** A menu row's words: its name, and under it what is inside. The second line is drawn by the style sheet from `data-what` (like the lock), so
 * the link's name stays the page's own. */
function Words({ label, what }: { label: ReactNode; what: string }) {
  return <span className="side-words"><span className="side-name">{label}</span><span className="side-what" data-what={what} aria-hidden="true" /></span>;
}

/** Today's date, on the Calendar's box. */
function DateTile() {
  const d = new Date(useMinute());
  return <span className="side-date" aria-hidden="true"><span>{d.toLocaleDateString("en-US", { month: "short" })}</span><b>{d.getDate()}</b></span>;
}

/** A window wide enough for the menu beside the page (over 900px); under it the menu is the phone's own page. */
function useMedia(q: string): boolean {
  const [on, setOn] = useState(() => window.matchMedia?.(q).matches ?? true);
  useEffect(() => {
    const m = window.matchMedia?.(q), f = () => setOn(!!m?.matches);
    m?.addEventListener("change", f);
    return () => m?.removeEventListener("change", f);
  }, [q]);
  return on;
}

/** How tall the menu's scrolling part can be: from its top to the foot's ("More below" comes and goes inside it, so its own height is not asked). */
function useMenuRoom(nav: { current: HTMLElement | null }, aside: { current: HTMLElement | null }): number {
  const [room, setRoom] = useState(0);
  useLayoutEffect(() => {
    const box = aside.current;
    if (!box) return;
    const look = () => { const foot = box.querySelector<HTMLElement>(".side-foot"); if (nav.current && foot) setRoom(foot.offsetTop - nav.current.offsetTop); };
    look();
    return watchSize(box, look);
  }, [nav, aside]);
  return room;
}
