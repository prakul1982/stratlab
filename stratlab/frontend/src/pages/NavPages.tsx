import { useMemo, useState, type CSSProperties, type ReactNode } from "react";
import { Link, Navigate, useLocation, useSearchParams } from "react-router-dom";
import { Card, CardHead, EmptyState, PageHeader } from "../components/kit";
import { BoxRow } from "../components/kit/blocks";
import { ChoiceBoxes, TitleNote } from "../components/SetBox";
import { PageTags } from "../components/PageTags";
import { TileGrid } from "../components/TileGrid";
import { ALL_GROUPS, NAV, SPACE_LIST, groupPath, locateGroup, startOf, type NavPage } from "../lib/nav";
import { pageLook, SPACE_LOOK } from "../lib/pageLook";
import { MINE_NAME } from "../lib/spaces";
import "./features.css";

/* The two pages that list the menu as cards: a group's own page (/trade/g/practise, from the group's title in the sidebar)
 * and "All features" (/features). Both are drawn from lib/nav.ts, so a page added there appears in the sidebar, here,
 * in the breadcrumb and in ⌘K together. */

/** One page as a card: its name, what it is for in a line, and the way in. */
function FeatureCard({ page }: { page: NavPage }) {
  return (
    <Card testId="group-card">
      <div className="nav-card">
        <h2 className="k-card-title"><Link to={page.to}>{page.label}</Link>{page.was && <span className="k-note k-muted nav-was"> was {page.was}</span>}</h2>
        <p className="nav-card-line">{page.blurb}</p>
        <div className="nav-card-foot">
          <Link className="btn quiet sm" to={page.to} aria-label={`Open ${page.label}`}>Open</Link>
          <PageTags page={page} />
        </div>
      </div>
    </Card>
  );
}

/** /trade/g/<entry>, /invest/g/<entry>, /money/g/<entry>: one card for each tab of a menu entry. An old group's address
 * (IA-1: /trade/g/build-and-test) moves to the entry that took it over. */
export function GroupPage() {
  const { pathname } = useLocation();
  const g = locateGroup(pathname);
  if (!g) return <Navigate to="/features" replace />;
  // cal94: the Calendar has no page of cards: its old entry page (/trade/g/calendar) opens it on that space's dates
  if (g.group.fixed) return <Navigate to={startOf(g.group, g.space)} replace />;
  if (pathname.replace(/\/$/, "") !== groupPath(g.space, g.group)) return <Navigate to={groupPath(g.space, g.group)} replace />;
  return (
    <div className="stack nav-page" data-testid="group-page" data-group={g.group.id}>
      <PageHeader eyebrow={`${NAV[g.space].label} · ${g.group.label}`} title={g.group.label} lede={g.group.blurb} />
      <TileGrid className="nav-cards" fill>
        {g.group.pages.map((p) => <FeatureCard key={p.to} page={p} />)}
      </TileGrid>
    </div>
  );
}

/** My space's own pages and the account's, listed beside the three spaces' groups: every page, as the lede says (DI-015:
 * Settings, Account, Plans, Help, Contact and the assistant were missing). */
const MINE_PAGES: { to: string; label: string; line: string }[] = [
  { to: "/mine", label: MINE_NAME, line: "Your net worth, today's change, the markets, what is coming up and your watchlist, in the order you choose." },
  { to: "/news", label: "Today's brief", line: "A short brief after each market close, for India, the US and the companies you follow." },
  { to: "/research/watchlist", label: "Watchlist", line: "The companies you follow, and the Alerts tab: a message when a stock or the market does what you asked about." },
  { to: "/calendar", label: "Calendar", line: "Results, corporate actions, IPO dates, market events and your own money dates, day by day." },
  { to: "/settings#accounts", label: "Connected accounts", line: "Your broker's holdings file and tradebooks, your funds statement, the statements inbox, and the connections that update them by themselves: Zerodha, Upstox, Dhan, IBKR, EPF, NPS and the tax statement." },
  { to: "/settings", label: "Settings", line: "Where alerts and emails go, what you see first, the theme and the connection check." },
  { to: "/account", label: "Account", line: "Your profile, plan, usage, invoices, how you sign in and your data." },
  { to: "/plans", label: "Plans", line: "What each plan includes, and the prices." },
  { to: "/invite", label: "Invite friends", line: "Your invite link, and the free months you earn when friends join." },
  { to: "/app", label: "Get the app", line: "Put StratLab on your phone's home screen and get notifications." },
  { to: "/assistant", label: "Connect an AI assistant", line: "Keys that let Claude or ChatGPT use your StratLab, each one revocable." },
  { to: "/help", label: "Help", line: "The tour, every explanation StratLab has written, and how to reach a person." },
  { to: "/contact", label: "Contact us", line: "Write to a person at StratLab." },
];
/** Each space's own home, first in its card. */
const HOME_LINE: Record<string, string> = {
  trade: "Your notebooks, paper trading and options in one place.",
  invest: "Your watchlist at a glance, today's results and red flags, and any company to look up.",
  money: "Your holdings, this year's tax estimate and everything you own.",
};

const COUNT = (n: number) => `${n} page${n === 1 ? "" : "s"}`;
/** One group's pages, up to four in a row. Small groups that fit one row together share it, as the picture has them (`--span`: how many of its row's columns a group takes). A group of more has rows of three when
 * four would leave one or two alone (5 as 3 and 2, 6 as 3 and 3). */
const cols = (n: number) => ({ "--span": Math.min(n, 4), "--at": n <= 4 ? n : n % 4 === 0 || n % 4 === 3 ? 4 : 3 }) as CSSProperties;
function PageBoxes({ label, title, n, children }: { label: string; title?: ReactNode; n: number; children: ReactNode }) {
  return <section className="feat-group" aria-label={label} style={cols(n)}>{title && <h3 className="k-sub">{title}</h3>}<div className="feat-boxes">{children}</div></section>;
}

/** /features: every page by space and group with what it is for: a box a space, one open at a time (its address keeps which); the search looks across all four. */
export function FeaturesPage() {
  const [q, setQ] = useState("");
  const [params, setParams] = useSearchParams();
  const t = q.trim().toLowerCase();
  const spaces = useMemo(() => {
    const has = (p: { label: string; line: string; words?: string; was?: string }) => !t || `${p.label} ${p.line} ${p.words ?? ""} ${p.was ?? ""}`.toLowerCase().includes(t);
    return SPACE_LIST.map((s) => {
      // each entry once: the Calendar every space shares is listed under Invest, where its own page is
      const groups = ALL_GROUPS.filter((x) => x.space === s).map(({ group: g }) => ({ g, pages: g.pages.filter((p) => has(p) || has({ label: g.label, line: g.blurb })) })).filter((x) => x.pages.length);
      const homeShown = has({ label: `${NAV[s].label} home`, line: HOME_LINE[s] });
      return { id: s, label: NAV[s].label, home: NAV[s].home, homeShown, groups, n: groups.reduce((k, x) => k + x.pages.length, homeShown ? 1 : 0) };
    });
  }, [t]);
  const mine = useMemo(() => MINE_PAGES.filter((p) => !t || `${p.label} ${p.line}`.toLowerCase().includes(t)), [t]);
  const counts = [{ id: "mine" as const, label: MINE_NAME, n: mine.length }, ...spaces];
  const asked = params.get("space"), at = counts.find((c) => c.id === asked)?.id ?? "mine";
  const shown = (id: string) => (t ? true : id === at);
  const none = counts.every((c) => !c.n);
  return (
    <div className="stack nav-page" data-testid="features-page">
      <PageHeader title="All features" lede="Every page in StratLab, by space, with what it is for. Ctrl K or ⌘K goes to any of them by name." />
      <div className="k-field wide">
        <input className="k-input" type="search" value={q} onChange={(e) => setQ(e.target.value)} placeholder="Find a page, or a word like tax or options" aria-label="Narrow the list of features" />
      </div>
      <ChoiceBoxes look="tabs" n={4} label="Spaces" value={t ? "" : at} onChange={(v) => { setQ(""); setParams((p) => { p.set("space", v); return p; }, { replace: true }); }}
        options={counts.map((c) => ({ value: c.id, name: c.label, line: t ? `${c.n} found` : COUNT(c.n), icon: SPACE_LOOK[c.id][0], tint: SPACE_LOOK[c.id][1] }))} />
      {none && <EmptyState title="No page matches that" action={{ label: "Show everything", onClick: () => setQ("") }}>Try a shorter word, or press Ctrl K to ask in your own words.</EmptyState>}
      {mine.length > 0 && shown("mine") && (
        <Card testId="features-mine">
          <CardHead title={<><Link to="/mine">{MINE_NAME}</Link> <TitleNote>your day, your account and your settings</TitleNote></>} actions={<Link className="btn quiet" to="/mine">Open {MINE_NAME}</Link>} />
          <div className="feat-groups"><PageBoxes label={`${MINE_NAME} pages`} n={Math.max(4, mine.length)}>{mine.map((p) => <BoxRow key={p.to} testId="feature" to={p.to} icon={pageLook(p.to, "mine")[0]} tint={pageLook(p.to, "mine")[1]} name={p.label}>{p.line}</BoxRow>)}</PageBoxes></div>
        </Card>
      )}
      {spaces.filter((s) => s.n > 0 && shown(s.id)).map((s) => (
        <Card key={s.id} testId={`features-${s.id}`}>
          <CardHead title={<><Link to={s.home}>{s.label}</Link> <TitleNote>{HOME_LINE[s.id]}</TitleNote></>} actions={<Link className="btn quiet" to={s.home}>Open {s.label}</Link>} />
          <div className="feat-groups">{s.groups.map(({ g, pages }) => (
            <PageBoxes key={g.id} n={pages.length} label={`${s.label}: ${g.label}`} title={<Link to={groupPath(s.id, g)}>{g.label}</Link>}>
              {pages.map((p) => { const [icon, tint] = pageLook(p.to, s.id); return <BoxRow key={p.to} testId="feature" to={p.to} icon={icon} tint={tint} name={p.label} tags={<>{p.was && <span className="feat-was">was {p.was}</span>}<PageTags page={p} /></>}>{p.line}</BoxRow>; })}
            </PageBoxes>))}</div>
        </Card>
      ))}
    </div>
  );
}
