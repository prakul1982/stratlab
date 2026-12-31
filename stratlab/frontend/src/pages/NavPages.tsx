import { useMemo, useState, type CSSProperties, type ReactNode } from "react";
import { Link, Navigate, useLocation, useSearchParams } from "react-router-dom";
import { Card, CardHead, EmptyState, PageHeader, TitleNote } from "../components/kit";
import { Box, BoxRow, IconSquare, Tag, Turn } from "../components/kit/blocks";
import { ChoiceBoxes } from "../components/SetBox";
import { PageTags } from "../components/PageTags";
import { TileGrid } from "../components/TileGrid";
import { ALL_GROUPS, NAV, SPACE_LIST, groupPath, locateGroup, startOf, type NavPage, type SpaceId } from "../lib/nav";
import { useApp } from "../lib/app";
import { factsOf } from "../lib/pageFacts";
import { pageLook, SPACE_LOOK } from "../lib/pageLook";
import { HOME_LINE, MINE_PAGES } from "../lib/minePages";
import { MINE_NAME } from "../lib/spaces";
import "./features.css";

/* The two pages that list the menu as cards: a group's own page (/trade/g/practise, from the group's title in the sidebar)
 * and "All features" (/features). Both are drawn from lib/nav.ts, so a page added there appears in the sidebar, here,
 * in the breadcrumb and in ⌘K together. */

/** One page as a card, the whole of it a press (picture 104): its drawing and name, what it is for in a sentence, and a few short facts. */
function FeatureCard({ page, space }: { page: NavPage; space: SpaceId }) {
  const { me, notebooks, notebooksFailed } = useApp(), [icon, tint] = pageLook(page.to, space), facts = factsOf(page.to, me, notebooks?.length || (notebooksFailed ? null : notebooks?.length ?? null));
  return (
    <Box testId="group-card" label={page.label} title={<><IconSquare icon={icon} tint={tint} /><Link className="kb-cover" to={page.to}>{page.label}</Link></>} note={page.was && `was ${page.was}`} tools={<Turn />}>
      <div className="nav-card">
        <p className="nav-card-line">{page.blurb}</p>
        <div className="nav-card-foot">{facts.map((x) => <Tag key={x} tint="grey">{x}</Tag>)}<PageTags page={page} /></div>
      </div>
    </Box>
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
        {g.group.pages.map((p) => <FeatureCard key={p.to} page={p} space={g.space} />)}
      </TileGrid>
    </div>
  );
}

const COUNT = (n: number) => `${n} page${n === 1 ? "" : "s"}`;
/** One group's pages, up to four in a row. Small groups that fit one row together share it, as the picture has them (`--span`: how many of its row's columns a group takes). A group of more has rows of three when
 * four would leave one or two alone (5 as 3 and 2, 6 as 3 and 3). */
const cols = (n: number) => ({ "--span": Math.min(n, 4), "--at": n <= 4 ? n : n % 4 === 0 || n % 4 === 3 ? 4 : 3 }) as CSSProperties;
function PageBoxes({ label, title, n, children }: { label: string; title?: ReactNode; n: number; children: ReactNode }) {
  return <section className="feat-group" aria-label={label} style={cols(n)}>{title && <h3 className="k-sub">{title}</h3>}<div className="feat-boxes" data-at={n <= 4 ? n : n % 4 === 0 || n % 4 === 3 ? 4 : 3}>{children}</div></section>;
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
  const mine = useMemo(() => MINE_PAGES.filter((p) => !t || `${p.label} ${p.line} ${p.words ?? ""}`.toLowerCase().includes(t)), [t]);
  const counts = [{ id: "mine" as const, label: MINE_NAME, n: mine.length }, ...spaces];
  const asked = params.get("space"), at = counts.find((c) => c.id === asked)?.id ?? "mine";
  const shown = (id: string) => (t ? true : id === at);
  const none = counts.every((c) => !c.n);
  return (
    <div className="stack nav-page" data-testid="features-page">
      <PageHeader title="All features" lede="Every page, by space. Ctrl K or ⌘K goes to any of them by name." />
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
