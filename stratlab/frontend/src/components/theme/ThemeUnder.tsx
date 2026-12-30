import type { ReactNode } from "react";
import { Link } from "react-router-dom";
import { fmtDate } from "../../lib/format";
import type { SectorAI } from "../../lib/research";
import type { Business, Dive, Listing, NewsRow, Prices } from "../../lib/theme";
import { fundName, themeFunds } from "../../lib/themeFormat";
import { byThemeBox, THEME_BOXES, THEME_HOW } from "../../lib/themePage";
import { heldLine } from "../../lib/fullBoxes";
import { shortCo } from "../../lib/viz";
import { Card, DataTable } from "../kit";
import { ChainCard, ClaimsCard, ListingsCard, MembersCard, NewsCard, NumbersCards, SubThemesCard, V2LiveCards } from "../ThemeDive";
import { ThemeLinksCard } from "../ThemeLinks";
import { Behind, BehindPart, HowMade, type BehindRow } from "../viz";
import { DocSpecView, omittedLine } from "./DocSpecView";
import type { DocSection } from "./docspec";
import { usePartByPart } from "./PartByPart";

/* What stands under a theme's parts (the owner's approved page, 30 Dec 2026): its companies part by part, always open, then a row of boxes, each with the deck's sections on one thing and
 * what this page reads itself (news, today's prices, new listings, funds), and how the figures are made at the foot. A theme with no deck keeps the page's own cards, in the same boxes. */

interface Own { body: ReactNode; count?: number | null; what?: string }
export function ThemeUnder({ page, r, dive, web, parts, prices, pricesBusy, news, newsBusy, ipos, biz, theme, region, more, made }: { page: string; r: SectorAI; dive: Dive | null; /** the deck's page, when there is one */ web: (Dive & { docspec_web: NonNullable<Dive["docspec_web"]> }) | null;
  parts: Map<string, DocSection | null>; prices: Prices | null; pricesBusy: boolean; news: NewsRow[] | null; newsBusy: boolean; ipos: { items: Listing[]; checked: boolean; pending?: boolean } | null; biz: Business | null; theme: string; region: "IN" | "US";
  /** the other themes, for the last box */ more: ReactNode; /** how the page is made, in the page's words */ made: ReactNode }) {
  const pbp = usePartByPart({ r, dive, prices, region, theme });
  const by = byThemeBox<DocSection>(web?.docspec_web.sections ?? [], parts), drawn = (id: string) => by.get(id) ?? [];
  const deck = (id: string): ReactNode => (web && drawn(id).length ? <DocSpecView key={id} spec={web.docspec_web} scenes={web.scenes} region={web.region} only={drawn(id).map((s) => s.id)} /> : null);
  /** A box: the deck's sections first, then what the page reads itself. More than one keep their titles. */
  const box = (id: string, own: (Own | null | false | undefined)[] = [], over: Partial<BehindRow> = {}): BehindRow | null => {
    const mine = own.filter((x): x is Own => !!x), of = THEME_BOXES.find((b) => b.id === id), many = mine.length + drawn(id).length;
    if (!many) return null;
    const name = over.name ?? of?.name ?? drawn(id)[0]?.title ?? "More on this theme";
    return { id, name, icon: of?.icon, tint: of?.tint, count: mine.find((x) => x.count != null)?.count ?? null, what: mine.find((x) => x.what)?.what ?? of?.what ?? heldLine(drawn(id).map((s) => s.title), 2), ...over,
      body: () => <BehindPart label={name} titled={many > 1}>{deck(id)}{mine.map((x, i) => <div key={i} className="co-own">{x.body}</div>)}</BehindPart> };
  };
  const funds = themeFunds(r.etfs), ev = dive?.sections?.events, dates = (ev?.results_due.length ?? 0) + (ev?.actions.length ?? 0), heads = news?.filter((x) => x.headline && x.source).length, held = !!dive && dive.members > 0;
  const latest = [heads != null ? `${heads} ${heads === 1 ? "headline" : "headlines"}` : null, dates ? `${dates} ${dates === 1 ? "date" : "dates"}` : null].filter(Boolean).join(", ");
  const largest = drawn("theme-largest").map((s) => (s.title ? shortCo(s.title) : null)), left = web && omittedLine(web.docspec_web, "theme"), known = new Set<string>([...THEME_BOXES.map((b) => b.id)]);
  return (
    <Behind page={page} title="The theme, part by part and box by box" rows={[
      pbp?.row,
      box("theme-found"),
      box("theme-years"),
      box("theme-earn"),
      box("theme-measures"),
      box("theme-value"),
      box("theme-quarters"),
      box("theme-growth"),
      box("theme-largest", [], largest.length ? { what: heldLine(largest, 4) } : {}),
      box("theme-money", [!web && held && { body: <ChainCard dive={dive!} />, what: "Every part side by side" }, dive && { body: <ThemeLinksCard region={dive.region} theme={theme} /> }]),
      !web && box("theme-who", [{ body: <MembersCard r={r} region={region} dive={dive} />, what: "Who is in it, and why" }], { name: "Every company in it", icon: "building", tint: "blue" }),
      !web && dive && dive.subs.length > 0 && box("theme-kinds", [{ body: <SubThemesCard dive={dive} business={biz} />, count: dive.subs.length, what: "And the companies that do them" }], { name: "Sub-themes", icon: "layers", tint: "green" }),
      !web && held && box("theme-numbers", [{ what: "Size, growth, valuation, quarters, owners and events",
        body: <><p className="k-note">Reported figures from each company's stored page{dive!.as_of ? `, prices to the ${fmtDate(dive!.as_of)} close${dive!.as_of_older ? ` (${dive!.as_of_older.toLocaleString("en-IN")} ${dive!.as_of_older === 1 ? "company" : "companies"} at an earlier close)` : ""}` : ""}; the sections below say what each is on.</p>
          <div className="theme-section"><NumbersCards dive={dive!} prices={prices} pricesBusy={pricesBusy} /></div></> }], { name: "The theme in numbers", icon: "bars", tint: "green" }),
      box("theme-risks", [!web && r.tailwinds.length + r.risks.length > 0 && { body: <ClaimsCard tailwinds={r.tailwinds} risks={r.risks} /> }]),
      dive && box("theme-latest", [{ body: <NewsCard items={news} loading={newsBusy} />, what: latest || (newsBusy ? "Reading the latest headlines" : undefined) },
        (!!web || held) && { body: <ListingsCard items={ipos && ipos.checked ? ipos.items : null} checked={(ipos?.checked || ipos?.pending) ?? true} region={dive.region} /> }]),
      (funds.funds.length > 0 || funds.broad > 0) && box("theme-funds", [{ what: funds.funds.length ? `${funds.funds[0].ticker}${funds.funds.length > 1 ? ` and ${funds.funds.length - 1} more` : ""}` : "None that follows this theme alone",
        body: <Card testId="theme-funds">
          {funds.funds.length > 0 && <DataTable label="Funds that track the theme" columns={[
            { key: "t", header: "Fund", rowHeader: true, cell: (e: (typeof r.etfs)[number]) => <Link className="link" to={`/research/${region}/${encodeURIComponent(e.ticker)}`}><b>{e.ticker}</b></Link> },
            { key: "n", header: "Name", wrap: true, cell: (e) => fundName(e.name) }]} rows={funds.funds} rowKey={(e) => e.ticker} />}
          {/* LIVE11A-011: a whole-market index fund is not offered as a theme's fund; said once */}
          {funds.broad > 0 && <p className="k-note" data-testid="theme-funds-broad">{funds.broad === 1 ? "A fund that tracks the whole market is left out: it holds far more than this theme." : `${funds.broad} funds that track the whole market are left out: they hold far more than this theme.`}</p>}
        </Card> }]),
      box("theme-prices", [web && dive?.sections?.price && { body: <V2LiveCards dive={web} prices={prices} pricesBusy={pricesBusy} />, what: prices?.near_high.n ? `${prices.near_high.count} of ${prices.near_high.n} within 5% of a yearly high` : undefined }]),
      box("theme-owners"),
      ...[...by.keys()].filter((id) => !known.has(id)).map((id) => box(id)),
      box("theme-left"),
      { id: "theme-more", name: "More themes", icon: "compass", tint: "blue", what: "Ready to open, your own and new ideas", body: () => <BehindPart label="More themes" titled>{more}</BehindPart> },
      { id: THEME_HOW, name: "How these figures are made", body: () => <HowMade>{pbp?.made}{left && <p className="k-note" data-testid="theme-v2-omitted">{left}</p>}{made}</HowMade> },
    ]} />);
}
