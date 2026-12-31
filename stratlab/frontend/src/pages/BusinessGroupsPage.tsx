import { useEffect, useMemo, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { api, ApiError } from "../lib/api";
import { useApp } from "../lib/app";
import { eyebrowOf } from "../lib/eyebrow";
import { CRORE, fmtDate, inrCompact, pct, price } from "../lib/format";
import { PERIOD_LABEL, PERIODS, type Tile } from "../lib/heatmap";
import { customLabel } from "../components/viz/chips";
import { filterGroups, GROUP_CAPS, GROUP_COUNTS, GROUP_FILTERS, GROUP_MOVES, GROUP_PERIODS, GROUP_SIZES, groupFull, groupPeriod, groupPeriods, GROUPS_VIEW, inWords, lineFrom, lineOver, mostOf, moveOver, spanOf, SURE, type Change, type GroupRow } from "../lib/groupsView";
import { OWN, periodCustom } from "../lib/periods";
import { PLAN_NAME } from "../lib/planCore";
import { planOf } from "../lib/plans";
import { TYPED, useViewState } from "../lib/viewState";
import { TreemapLegend } from "../components/chart/Treemap";
import { Behind, BehindPart, BlockMap, CalmHead, ColumnPick, FilterBar, FindBox, holdsOf, HowMade, Key, Lines, Pick, PictureWait, shownColumns, ViewControls, filterChips, type Block } from "../components/viz";
import { Card, DataTable, EmptyState, ErrorState, PageHeader, PlanNote, Signed, usePhone, type Column } from "../components/kit";
import { Tag } from "../components/kit/blocks";
import { BarCell } from "../components/invest/BarCell";
import { Figures } from "../components/invest/Figures";
import { DEMERGER_LINE } from "../components/DemergerNote";

/* /invest/groups and /invest/groups/:slug (f5; the picture leads since Release 241): India's business groups, made out of the promoters each listed company names in its
 * own quarterly shareholding filing (backend groups.py: one rule for every company, no hand list; the rule and how sure it is are in
 * the foot link). The index draws every group by what its companies are worth together, coloured by how that moved over any period the stored closes reach; a group's
 * page draws its companies the same way, with their last close, moves and promoter holding. Free: the groups, their members, market value and the day's change;
 * Basic: the longer changes, the promoter holding and the members' map (plans.py group_figures). Facts only. */

interface Over { held?: string[] | null; own?: { from: string; to: string } | null; as_of: string | null; note: string; rule: string[]; full: boolean; plan_needed: string | null }
interface GroupsView extends Over { groups: GroupRow[]; companies: number; read: number; left_out: number }
interface Member { symbol: string; name: string; quarter: string; promoter_pct: number | null; promoter_named_pct: number | null; anchor: boolean; ties: string[]; cap: number | null; close: number | null; change: Change; sector: string | null }
interface GroupView extends Over { slug: string; name: string; named_by: string; anchor: string | null; anchor_count: number; confidence: "high" | "medium"; companies: Member[]; tiles: Tile[]; cap: number | null; change: Change; quarter: string | null }

const cr = (v: number | null | undefined) => (v == null ? "–" : inrCompact(v * CRORE));
const move = (v: number | null | undefined) => <Signed value={v}>{v == null ? "–" : pct(v, 1)}</Signed>;
const toneOf = (v: number | null | undefined) => (!v ? undefined : v > 0 ? "up" as const : "down" as const);
/** A group known only by two of its companies, by the first of them: "BIGBLOC Construction and others". */
const brief = (name: string) => (name.includes(",") ? `${name.split(",")[0]} and others` : name);
const CONFIDENCE: Record<string, string> = { high: "High", medium: "Medium" };
/** How sure the grouping is, in the colour of the answer. */
const Sure = ({ v }: { v: string }) => <Tag tint={v === "high" ? "green" : "orange"}>{CONFIDENCE[v]}</Tag>;
/** Why a group has no change over a period: the server gives one when at least half its companies have a close that old. */
const NO_MOVE = "Fewer than half its companies have a close that old";
const co = (n: number) => `${n.toLocaleString("en-IN")} ${n === 1 ? "company" : "companies"}`;

/** An address's answer, and the same over the page's period when that isn't one of the six each answer carries: kept while it is read, `why` when it can't be had. */
function useGroups<T extends Over>(path: string, p: string) {
  const [got, setGot] = useState<{ path: string; v: T } | null>(null), [mine, setMine] = useState<{ key: string; v: T | null; why: string | null } | null>(null);
  const [error, setError] = useState<{ text: string; missing: boolean } | null>(null), [tries, setTries] = useState(0);
  useEffect(() => {
    let live = true;
    setError(null);
    api<T>(path).then((v) => live && setGot({ path, v })).catch((e) => live && setError({ text: (e as Error).message, missing: e instanceof ApiError && e.status === 404 }));
    return () => { live = false; };
  }, [path, tries]);
  const v = got?.path === path ? got.v : null, span = v?.full ? spanOf(p, v.held) : null, key = span ? `${path}?start=${span.from}&end=${span.to}` : "";
  useEffect(() => {
    if (!key) return;
    let live = true;
    api<T>(key).then((x) => live && setMine({ key, v: x, why: null })).catch((e) => live && setMine({ key, v: null, why: (e as Error).message || "The change over those days couldn't be read just now." }));
    return () => { live = false; };
  }, [key]);
  const now = key && mine?.key === key ? mine : null;
  return { v, span, own: now?.v ?? null, wait: !!key && !now, why: now?.why ?? null, error, again: () => setTries((n) => n + 1) };
}

/** The period the page draws: what is chosen where the plan and the closes held have it. */
const drawn = (p: string, v: Over | null) => (!v ? p : !v.full ? "1d" : (PERIODS as readonly string[]).includes(p) || spanOf(p, v.held) ? p : "1y");
/** The period's name: its days when it was typed, or when it is all that is held. */
const nameOf = (p: string, span: { from: string; to: string } | null) => (p === "all" && span ? customLabel(`c:${span.from}..${span.to}`) : groupPeriod(p));
const said = (v: number | null, p: string) => (v == null ? "No figure" : `${pct(v, 0)}${inWords(p) ? ` ${inWords(p)}` : ""}`);

function Made({ rule, note, days, children }: { rule: string[]; note: string; days: string[] | null | undefined; children?: React.ReactNode }) {
  return (
    <HowMade>
      <div data-testid="groups-rule"><ol className="k-small groups-rule">{rule.map((r) => <li key={r}>{r}</li>)}</ol></div>
      {children}
      <p className="k-note">On the map the smallest are drawn a little larger than their share, so each can be seen and pressed.</p>
      <p className="k-note">A group's change is worked from what its companies were worth together then and now, each from its own change. A company that listed after a period began is left out of it; the change is shown when the others are at least half the group by market value.{days?.length === 2 ? ` Daily closes are held from ${fmtDate(days[0])} to ${fmtDate(days[1])}, so any two days between them can be typed.` : ""}</p>
      <p className="k-note">{DEMERGER_LINE} The new company counts from the day it listed.</p>
      <p className="k-note">{note}</p>
    </HowMade>);
}

const EXTRA = ["1w", "3m", "ytd", "anchor", "sec", "all"];

export function BusinessGroupsPage() {
  const { view: f, set, reset } = useViewState("groups", GROUPS_VIEW, { p: GROUP_PERIODS, cap: [...GROUP_CAPS.map((o) => o.value), TYPED], n: [...GROUP_COUNTS.map((o) => o.value), TYPED], mv: [...GROUP_MOVES.map((o) => o.value), TYPED],
    conf: SURE.map((o) => o.value), size: GROUP_SIZES.map((o) => o.value) }, ["q"]);
  const { v, span, own, wait, why, error, again } = useGroups<GroupsView>("/invest/groups", f.p);
  // the plan's note stands from the first frame: arriving with the groups, it pushed the filters and the map down (Free, Release 245)
  const { me } = useApp(), locked = me?.plan_info?.features?.group_figures === false;
  const phone = usePhone(), p = drawn(f.p, v), name = nameOf(p, span), over = { place: OWN, full: groupFull(p, span) };
  const every = useMemo(() => { const m = new Map(own?.groups.map((g) => [g.slug, g.change.own ?? null])); return (v?.groups ?? []).map((g) => ({ ...g, change: { ...g.change, own: m.get(g.slug) ?? null } })); }, [v, own]);
  const rows = useMemo(() => (wait ? filterGroups(every, { ...f, mv: "" }, p) : filterGroups(every, f, p)), [every, f, p, wait]);
  const sectors = useMemo(() => [...new Set(every.flatMap((g) => (g.members ?? []).map((m) => m.sec)).filter((s): s is string => !!s))].sort(), [every]);
  const held = { cap: holdsOf(every.map((g) => g.cap)), n: holdsOf(every.map((g) => g.companies)), mv: holdsOf(every.map((g) => moveOver(g.change, p))) };
  const blocks = useMemo((): Block[] => rows.map((g) => { const m = moveOver(g.change, p); return { id: g.slug, name: g.name, href: `/invest/groups/${g.slug}`, size: f.size === "n" ? g.companies : f.size === "same" ? 1 : g.cap ?? 0, value: m,
    lines: [cr(g.cap), wait ? "Reading…" : said(m, p)], foot: co(g.companies), facts: [["Market value", cr(g.cap)], [name, m == null ? "–" : pct(m, 1)], ["Listed companies", String(g.companies)], ["Largest", g.largest.map((x) => x.name).join(", ")], ["How sure", CONFIDENCE[g.confidence]], ...(m == null && !wait ? [["Why no change", NO_MOVE] as [string, string]] : [])] }; }), [rows, p, f.size, name, wait]);
  const change = (k: (typeof PERIODS)[number]): Column<GroupRow> => ({ key: k, header: PERIOD_LABEL[k], numeric: true, cell: (g) => move(g.change[k]), sortValue: (g) => g.change[k], csv: (g) => g.change[k], csvHeader: `${PERIOD_LABEL[k]} (%)` });
  const all: Column<GroupRow>[] = [
    { key: "name", header: "Group", rowHeader: true, wrap: true, sortValue: (g) => g.name, csv: (g) => g.name, cell: (g) => (
      <><Link className="link" to={`/invest/groups/${g.slug}`}>{g.name}</Link>
        <span className="k-sub-line">{g.largest.map((c) => c.name).join(", ")}{g.companies > g.largest.length ? ` and ${g.companies - g.largest.length} more` : ""}</span></>) },
    { key: "n", header: "Companies", numeric: true, cell: (g) => g.companies },
    { key: "cap", header: "Market value", numeric: true, cell: (g) => cr(g.cap), sortValue: (g) => g.cap, csv: (g) => g.cap, csvHeader: "Market value (₹ crore)" },
    ...(v?.full && span ? [{ key: "own", header: name, numeric: true, cell: (g: GroupRow) => move(g.change.own), sortValue: (g: GroupRow) => g.change.own ?? null, csv: (g: GroupRow) => g.change.own ?? null, csvHeader: `${name} (%)` }] : []),
    ...(v?.full ? PERIODS.map(change) : [change("1d")]),
    { key: "conf", header: "How sure", cell: (g) => <Sure v={g.confidence} />, sortValue: (g) => (g.confidence === "high" ? 1 : 0), csv: (g) => CONFIDENCE[g.confidence] },
    { key: "anchor", header: "Promoter most of them name", wrap: true, cell: (g) => g.anchor ?? "–" },
    { key: "sec", header: "Sectors", wrap: true, cell: (g) => [...new Set((g.members ?? []).map((m) => m.sec).filter(Boolean))].join(", ") || "–" },
    { key: "all", header: "Every company", wrap: true, cell: (g) => (g.members ?? []).map((m) => m.n).join(", ") || "–" },
  ];
  const off = (k: (typeof GROUP_FILTERS)[number]) => () => set({ [k]: GROUPS_VIEW[k] });
  const secs = [{ value: "", label: "Any" }, ...sectors.map((s) => ({ value: s, label: s }))], periods = groupPeriods(v?.full ? v.held : null);
  const chips = filterChips([{ label: "Group or company", value: f.q, onRemove: off("q") }, !!v?.full && { label: "Period", value: p, fallback: "1y", options: periods, onRemove: off("p") }, { label: "Market value", value: f.cap, options: GROUP_CAPS, unit: "₹ cr", onRemove: off("cap") },
    { label: "Companies", value: f.n, options: GROUP_COUNTS, onRemove: off("n") }, { label: `Change, ${name}`, value: f.mv, options: GROUP_MOVES, unit: "%", onRemove: off("mv") }, { label: "Sector", value: f.sec, options: secs, onRemove: off("sec") }, { label: "How sure", value: f.conf, options: SURE, onRemove: off("conf") }]);
  const clear = () => reset([...GROUP_FILTERS]), narrowed = rows.length < every.length;
  const big = mostOf(rows, (g) => g.cap), many = mostOf(rows, (g) => g.companies), best = mostOf(rows, (g) => moveOver(g.change, p)), worst = mostOf(rows, (g) => { const m = moveOver(g.change, p); return m == null ? null : -m; });
  const end = (g: GroupRow | null, way: 1 | -1) => { const m = g && moveOver(g.change, p); return m && m * way > 0 ? { value: pct(m, 1), tone: toneOf(m), note: brief(g.name) } : { value: "None", note: `${way > 0 ? "rose" : "fell"} over ${name}` }; };
  const priced = blocks.filter((b) => b.value != null), up = priced.filter((b) => b.value! > 0).length, listed = rows.reduce((n, g) => n + g.companies, 0), which = narrowed ? `these ${rows.length}` : `India's ${rows.length}`;
  // the title and the day beside it are one line on a computer, so nothing under them moves when they come: a group named by its companies is told by its worth
  const title = !big ? "India's business groups" : big.name.length > 18 ? `${narrowed ? `The largest of these ${rows.length}` : "India's largest group"} is worth ${cr(big.cap)}` : `${big.name} is the largest of ${which} groups`;
  return (
    <div className="k-page hm-page">
      <CalmHead eyebrow={eyebrowOf("/invest/groups")} title={rows.length > 1 ? title : "Business groups"} label="Business groups" asOf={v?.as_of ?? null} asOfPending={!v && !error}
        info="India's business groups as the companies' own shareholding filings show them: the listed companies that name the same promoters, their combined market value and how it moved." infoLabel="What a group is" />
      {error ? <ErrorState title="The groups couldn't be read" action={{ label: "Try again", onClick: again }}>{error.text}</ErrorState>
        : v && !v.groups.length ? <Card><EmptyState title="No groups yet">The groups are made out of the companies' shareholding filings, which are still being read. Come back after the next read.</EmptyState></Card>
        : (<>
          {(v ? !v.full : locked) && <div data-testid="groups-locked"><PlanNote>Each group's companies, market value and the day's change are on every plan. Every longer period, each company's promoter holding and the members' own map are on the {v?.plan_needed ?? PLAN_NAME[planOf("group_figures")]} plan.</PlanNote></div>}
          <FilterBar onReset={clear} chips={chips} moreSet={[f.sec, f.conf].filter(Boolean).length} more={[
            { name: "The group", children: <><Pick label="Sector" value={f.sec} fallback="" onChange={(x) => set({ sec: x })} options={secs} /><Pick label="How sure" value={f.conf} fallback="" onChange={(x) => set({ conf: x })} options={SURE} /></> }]}>
            <FindBox label="Group or company" value={f.q} onChange={(q) => set({ q })} />
            <Pick label="Period" value={p} fallback={v && !v.full ? "1d" : "1y"} disabled={!v?.full} onChange={(x) => set({ p: x })} options={periods} custom={periodCustom(v?.full ? v.held : null)} />
            <Pick label="Market value" value={f.cap} fallback="" onChange={(x) => set({ cap: x })} options={GROUP_CAPS} custom={{ kind: "range", unit: "₹ cr", ...held.cap }} />
            <Pick label="Companies" value={f.n} fallback="" onChange={(x) => set({ n: x })} options={GROUP_COUNTS} custom={{ kind: "range", step: 1, ...held.n }} />
            <Pick label="Change" value={f.mv} fallback="" onChange={(x) => set({ mv: x })} options={GROUP_MOVES} custom={{ kind: "range", unit: "%", ...held.mv }} />
          </FilterBar>
          {why && <p className="k-note" role="status">{why}</p>}
          <Card className="viz-card inv-board" label="Every group by what it is worth" testId="groups-picture">
            <div className="viz-part">
              {!v ? <PictureWait high={phone ? 640 : 560} label="Reading the groups" />
                : !rows.length ? <EmptyState title="No group matches these filters" action={{ label: "Clear filters", onClick: clear }}>Try a wider range, or another word.</EmptyState>
                : (<>
                  <div className="viz-headline">
                    <h2>Every group, {f.size === "cap" ? "by what it is worth" : f.size === "n" ? "by how many companies it has" : "all alike"}</h2>
                    <span className="k-note">{priced.length > 0 && `${up} of ${priced.length} rose ${p === "all" || !inWords(p) ? `from ${name}` : inWords(p)}`}{priced.length < rows.length && !wait ? `, ${rows.length - priced.length} ${rows.length - priced.length === 1 ? "has" : "have"} no figure over it` : ""}</span>
                    <ViewControls><Pick label="Size by" value={f.size} fallback="cap" onChange={(x) => set({ size: x })} options={GROUP_SIZES} /></ViewControls>
                  </div>
                  <BlockMap blocks={blocks} over={over} high={[rows.length > 12 ? 460 : 340, rows.length > 12 ? 600 : 420]} testId="groups-map" label={`${rows.length} business groups by ${f.size === "cap" ? "market value" : f.size === "n" ? "number of companies" : "name"}, coloured by the change over ${name}. The list below has every figure.`} />
                  <TreemapLegend color="change" period={over} title={`Change, ${name}`} />
                </>)}
            </div>
            {rows.length > 0 && <Figures label="The groups in figures" figures={[
              { label: "Groups", value: rows.length.toLocaleString("en-IN"), note: co(listed) }, { label: "Worth together", value: cr(rows.reduce((n, g) => n + (g.cap ?? 0), 0)), note: "every company of theirs" }, { label: "Most companies", value: many ? String(many.companies) : "–", note: many ? brief(many.name) : undefined },
              { label: "Rose the most", ...end(best, 1) }, { label: "Fell the most", ...end(worst, -1) }]} />}
          </Card>
          {v && <Behind page="groups" rows={[
            rows.length > 0 && { id: "groups", testId: "groups-table", name: narrowed ? "The groups these filters leave" : "Every group", count: rows.length, what: `companies, market value, ${v.full ? "the change over every period" : "the day's change"}, how sure`,
              csv: { name: "business groups", label: "Business groups", columns: all, rows }, body: () => (
                <BehindPart label="Every group" tools={<ColumnPick all={all} value={f.cols} extra={EXTRA} onChange={(x) => set({ cols: x })} />}>
                  <DataTable stack label="Business groups by combined market value" columns={shownColumns(all, f.cols, EXTRA)} rows={rows} rowKey={(g) => g.slug} rowAttrs={(g) => ({ "data-group": g.slug })} />
                </BehindPart>) },
            { id: "made", name: "How the groups are made out", what: "the rule, the filings read, and what confidence means", body: () => (
              <Made rule={v.rule} note={v.note} days={v.full ? v.held : null}><p className="k-note">Made out of the latest shareholding filings of {co(v.read)}.{v.left_out ? ` ${v.left_out} set${v.left_out === 1 ? "" : "s"} of companies tied too loosely to be called one group ${v.left_out === 1 ? "is" : "are"} left out.` : ""}</p></Made>) }]} />}
        </>)}
    </div>
  );
}

const MEMBER_EXTRA = ["1w", "3m", "ytd", "sec", "ties", "quarter"];
const GROUP_VIEW = { q: "", p: "1y", size: "cap", cols: "" };

/** The companies together against the NIFTY 500, day by day over the page's period (the server's own line: groups.line). */
function AgainstIndex({ slug, name, p, span }: { slug: string; name: string; p: string; span: { from: string; to: string } | null }) {
  const [got, setGot] = useState<{ slug: string; v: { days: string[]; group: (number | null)[]; index: (number | null)[]; companies: number } | null } | null>(null);
  useEffect(() => { let live = true; api<NonNullable<NonNullable<typeof got>["v"]>>(`/invest/groups/${encodeURIComponent(slug)}/line`).then((v) => live && setGot({ slug, v })).catch(() => live && setGot({ slug, v: null })); return () => { live = false; }; }, [slug]);
  const v = got?.slug === slug ? got.v : undefined;
  if (v === undefined) return <PictureWait high={300} label="Reading the daily closes" />;
  const cut = v && v.days.length > 1 && v.group.some((x) => x != null) ? lineOver(v.days, { group: v.group, index: v.index }, lineFrom(p, v.days, span), span?.to) : null;
  if (!cut || cut.days.length < 2) return <EmptyState title="No daily line for this group yet">Its companies' daily closes are stored after each session.</EmptyState>;
  const end = (xs: (number | null)[]) => [...xs].reverse().find((x) => x != null) ?? null, g = end(cut.lines.group), x = end(cut.lines.index);
  return (
    <div className="grp-line">
      <Key items={[{ tone: "blue", shape: "bar", text: <>{name}{g != null && <> {pct(g, 1)}</>}</> }, ...(x != null ? [{ tone: "orange" as const, shape: "bar" as const, text: <>NIFTY 500 {pct(x, 1)}</> }] : [])]}>since {fmtDate(cut.days[0])}</Key>
      <Lines testId="group-line" days={cut.days} zero base={{ value: 0 }} fmt={(n) => pct(n, 1)} mark={(n) => `${n}%`} label={`${name}'s companies together against the NIFTY 500`}
        lines={[{ id: "group", name, values: cut.lines.group, tone: "s1" }, ...(x != null ? [{ id: "index", name: "NIFTY 500", values: cut.lines.index, tone: "s2" }] : [])]} />
    </div>);
}

export function BusinessGroupPage() {
  const { slug = "" } = useParams(), navigate = useNavigate(), phone = usePhone();
  const { view: f, set } = useViewState("group", GROUP_VIEW, { p: GROUP_PERIODS, size: ["cap", "same"] }, ["q"]);
  const { v, span, own, wait, why, error, again } = useGroups<GroupView>(`/invest/groups/${encodeURIComponent(slug)}`, f.p);
  const p = drawn(f.p, v), name = nameOf(p, span), over = { place: OWN, full: groupFull(p, span) };
  const every = useMemo(() => { const m = new Map(own?.companies.map((c) => [c.symbol, c.change.own ?? null])); return (v?.companies ?? []).map((c) => ({ ...c, change: { ...c.change, own: m.get(c.symbol) ?? null } })); }, [v, own]);
  const word = f.q.trim().toLowerCase(), rows = useMemo(() => (word ? every.filter((c) => `${c.name} ${c.symbol}`.toLowerCase().includes(word)) : every), [every, word]);
  if (error) return (
    <div className="k-page">
      <PageHeader eyebrow={eyebrowOf("/invest/groups")} title="Business group" />
      {error.missing ? <Card><EmptyState title="Not a group the filings make out" action={{ label: "All business groups", onClick: () => navigate("/invest/groups") }}>{error.text}</EmptyState></Card>
        : <ErrorState title="The group couldn't be read" action={{ label: "Try again", onClick: again }}>{error.text}</ErrorState>}
    </div>
  );
  const total = span ? own?.change.own ?? null : v?.change[p as (typeof PERIODS)[number]] ?? null, of = (m: Member) => moveOver(m.change, p);
  const held = (m: Member) => (m.promoter_pct != null ? `${m.promoter_pct.toFixed(1)}%` : m.promoter_named_pct != null ? `${m.promoter_named_pct.toFixed(1)}% named only` : "–");
  const change = (k: (typeof PERIODS)[number]): Column<Member> => ({ key: k, header: PERIOD_LABEL[k], numeric: true, cell: (m) => move(m.change[k]), sortValue: (m) => m.change[k], csv: (m) => m.change[k], csvHeader: `${PERIOD_LABEL[k]} (%)` });
  const all: Column<Member>[] = [
    { key: "co", header: "Company", rowHeader: true, wrap: true, sortValue: (m) => m.name, csv: (m) => m.name, cell: (m) => (
      <><Link className="link" to={`/research/IN/${encodeURIComponent(m.symbol)}`}>{m.name}</Link>
        <span className="k-sub-line">{m.symbol}{m.ties.length ? ` · tied by ${m.ties.slice(0, 2).join(", ")}` : ""}</span></>) },
    { key: "sym", header: "Symbol", csvOnly: true, cell: (m) => m.symbol, csv: (m) => m.symbol },
    { key: "cap", header: "Market value", numeric: true, cell: (m) => cr(m.cap), sortValue: (m) => m.cap, csv: (m) => m.cap, csvHeader: "Market value (₹ crore)" },
    { key: "close", header: "Last close", numeric: true, cell: (m) => (m.close == null ? "–" : price(m.close, "INR", 2)), sortValue: (m) => m.close, csv: (m) => m.close, csvHeader: "Last close (₹)" },
    ...(v?.full && span ? [{ key: "own", header: name, numeric: true, cell: (m: Member) => move(m.change.own), sortValue: (m: Member) => m.change.own ?? null, csv: (m: Member) => m.change.own ?? null, csvHeader: `${name} (%)` }] : []),
    ...(v?.full ? [...PERIODS.map(change),
      { key: "prom", header: "Promoters hold", numeric: true, info: "The promoter group's holding in the company, from its latest shareholding filing. Where the filing was read before its total was kept, the members named above 1% added up (marked “named only”).",
        cell: (m: Member) => (held(m) === "–" ? "–" : <BarCell pct={m.promoter_pct ?? m.promoter_named_pct ?? null} tint="purple">{held(m)}</BarCell>), csv: (m: Member) => m.promoter_pct ?? m.promoter_named_pct, csvHeader: "Promoters hold (%)", sortValue: (m: Member) => m.promoter_pct ?? m.promoter_named_pct } as Column<Member>] : [change("1d")]),
    { key: "sec", header: "Sector", wrap: true, cell: (m) => m.sector ?? "–" },
    { key: "ties", header: "Tied by", wrap: true, cell: (m) => m.ties.join(", ") || "–" },
    { key: "quarter", header: "Filing for the quarter to", cell: (m) => (m.quarter ? fmtDate(m.quarter) : "–"), sortValue: (m) => Date.parse(m.quarter) || null },
  ];
  const blocks: Block[] = rows.map((m) => ({ id: m.symbol, name: m.name.replace(/ (Ltd|Limited)\.?$/, ""), short: m.symbol, href: `/research/IN/${encodeURIComponent(m.symbol)}`, size: f.size === "same" ? 1 : m.cap ?? 0, value: of(m), lines: [cr(m.cap), wait ? "Reading…" : said(of(m), p)], foot: held(m) === "–" ? undefined : `Promoters ${held(m).replace(" named only", "")}`,
    facts: [["Symbol", m.symbol], ["Market value", cr(m.cap)], ["Last close", m.close == null ? "–" : price(m.close, "INR", 2)], [name, of(m) == null ? "–" : pct(of(m)!, 1)], ["Promoters hold", held(m)], ...(m.sector ? [["Sector", m.sector] as [string, string]] : [])] }));
  const best = mostOf(every, of), worst = mostOf(every, (m) => (of(m) == null ? null : -of(m)!)), day = v?.change["1d"] ?? null, periods = groupPeriods(v?.full ? v.held : null);
  const table = () => <DataTable stack label={`${v!.name} group's listed companies`} columns={shownColumns(all, f.cols, MEMBER_EXTRA)} rows={rows} rowKey={(m) => m.symbol} rowAttrs={(m) => ({ "data-company": m.symbol })} />;
  const strip = v && <Figures label="The group's figures" cols={6} figures={[
    { label: "Worth together", value: cr(v.cap), note: co(every.length) }, ...(p === "1d" ? [] : [{ label: name, value: total == null ? "–" : pct(total, 1), tone: toneOf(total), icon: "line" as const, note: total == null && !wait ? NO_MOVE : "the companies together" }]), { label: "1 day", value: day == null ? "–" : pct(day, 2), tone: toneOf(day), icon: "line" as const, note: "the companies together" },
    ...(v.full && best && of(best)! > 0 ? [{ label: "Rose the most", value: pct(of(best)!, 0), tone: "up" as const, note: best.symbol }] : []), ...(v.full && worst && of(worst)! < 0 ? [{ label: "Fell the most", value: pct(of(worst)!, 0), tone: "down" as const, note: worst.symbol }] : []),
    { label: "How sure", value: CONFIDENCE[v.confidence], icon: "check", tint: v.confidence === "high" ? "green" : "orange", note: v.anchor ? `${v.anchor_count} of ${every.length} name the same promoter` : "tied by shared promoters" }]} />;
  const none = <EmptyState title="No company of the group matches that" action={{ label: "Show them all", onClick: () => set({ q: "" }) }}>Try another word, or its symbol.</EmptyState>;
  return (
    <div className="k-page hm-page">{/* hm-page: the heatmap's colour tokens, for the members' map */}
      <CalmHead eyebrow={eyebrowOf("/invest/groups")} title={v ? v.name : "Business group"} label="Business group" lede={v ? `${every.length} listed ${every.length === 1 ? "company" : "companies"}, worth ${cr(v.cap)} together` : <>&nbsp;</>} asOf={v?.as_of ?? null} asOfPending={!v}
        info="Grouped by the promoters the companies name in their own shareholding filings." infoLabel="What a group is"><Link className="btn quiet sm" to="/invest/groups">All business groups</Link></CalmHead>
      {!v ? <Card className="viz-card"><div className="viz-part"><PictureWait high={phone ? 620 : 560} label="Reading the group" /></div></Card> : (
        <>
          {!v.full && <div data-testid="group-locked"><PlanNote>The companies, their market value and the day's change are on every plan. Each company's longer changes, its promoter holding and the members' map are on the {v.plan_needed} plan.</PlanNote></div>}
          {why && <p className="k-note" role="status">{why}</p>}
          <FilterBar onReset={() => set({ q: "", p: "1y" })} chips={filterChips([{ label: "Company", value: f.q, onRemove: () => set({ q: "" }) }, !!v.full && { label: "Period", value: p, fallback: "1y", options: periods, onRemove: () => set({ p: "1y" }) }])}>
            <FindBox label="Company in the group" value={f.q} onChange={(q) => set({ q })} />
            <Pick label="Period" value={p} fallback={v.full ? "1y" : "1d"} disabled={!v.full} onChange={(x) => set({ p: x })} options={periods} custom={periodCustom(v.full ? v.held : null)} />
          </FilterBar>
          {strip}
          {v.full && v.tiles.length > 0 && (
            <Card className="viz-card inv-board" label="Members by market value" testId="group-map">
              <div className="viz-part">
                <div className="viz-headline">
                  <h2>Each company, {f.size === "cap" ? "by what it is worth" : "all alike"}</h2><span className="k-note">coloured by its change {p === "all" || !inWords(p) ? `from ${name}` : inWords(p)}</span>
                  <ViewControls><Pick label="Size by" value={f.size} fallback="cap" onChange={(x) => set({ size: x })} options={GROUP_SIZES.filter((o) => o.value !== "n")} /></ViewControls>
                </div>
                {rows.length ? <BlockMap blocks={blocks} over={over} high={[rows.length > 6 ? 420 : 300, rows.length > 6 ? 560 : 380]} label={`${v.name} group: each company by its market value, coloured by its change over ${name}`} /> : none}
                <TreemapLegend color="change" period={over} title={`Change, ${name}`} />
              </div>
            </Card>)}
          {/* without the plan there is no map, so the companies themselves are what the page shows */}
          {!v.full && <Card label="Companies" testId="group-table">{rows.length ? table() : none}</Card>}
          <Behind page="group" rows={[
            v.full && { id: "companies", testId: "group-table", name: "Every company of the group", count: rows.length, what: "market value, last close, the change over every period, promoter holding, what ties it", csv: { name: `${v.slug} group`, label: `${v.name} group`, columns: all, rows }, body: () => (
              <BehindPart label="Every company of the group" tools={<ColumnPick all={all} value={f.cols} extra={MEMBER_EXTRA} onChange={(x) => set({ cols: x })} />}>{rows.length ? table() : none}</BehindPart>) },
            v.full && { id: "line", icon: "pulse", name: "The group against the NIFTY 500", what: "every company together, day by day", body: () => <BehindPart label="The group against the NIFTY 500"><AgainstIndex slug={v.slug} name={v.name} p={p} span={span} /></BehindPart> },
            { id: "made", name: "How the group is made out", what: `confidence ${CONFIDENCE[v.confidence].toLowerCase()}, and the rule every group is made by`, body: () => (
              <Made rule={v.rule} note={v.note} days={v.full ? v.held : null}>
                <p className="k-note" data-testid="group-confidence">
                  How sure: <b>{CONFIDENCE[v.confidence]}</b>. {v.anchor ? `${v.anchor_count} of ${v.companies.length} companies name ${v.anchor} among their promoters` : "The companies are tied by shared promoters"}
                  {v.anchor_count < v.companies.length ? "; the others share at least one promoter company, trust or firm, or two promoter individuals, with a member." : "."}
                  {v.named_by === "company names" ? " The group is named after the word most of its companies' names share." : " It is shown under its largest companies' names."}
                </p></Made>) }]} />
        </>
      )}
    </div>
  );
}
