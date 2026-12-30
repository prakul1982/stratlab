import { useEffect, type ReactNode } from "react";
import { boxOfLink, bySection, FOUND, FULL_BOXES, HOW, heldLine } from "../../lib/fullBoxes";
import { seekTo } from "../../lib/seekTo";
import { useDeep, type DeepBit } from "../../pages/DeepDive";
import { asOfLine, DocSpecView, omittedLine } from "../theme/DocSpecView";
import type { DocSection } from "../theme/docspec";
import { BehindPart, useOpenRow, type BehindRow } from "../viz";
import { CompanyYears } from "./CompanyYears";
import type { WebPage } from "./CompanyWebPage";

/* A company's full analysis (the owner's approved page, 30 Dec 2026): its years, one measure in a box; its statements; what the filings show; and everything else in one row
 * of boxes, by what it is about (lib/fullBoxes). A box holds the deck's own sections on it and what this page reads or keeps itself, so nothing is said in two places. */

const PAGE = "company-years";

export function FullAnalysis({ region, symbol, web, part }: { region: "IN" | "US"; symbol: string; web: WebPage; /** the part a link names */ part: string }) {
  const page = web.state === "page" && !!web.web?.docspec_web, spec = page ? web.web!.docspec_web! : null, sections = bySection<DocSection>(spec?.sections ?? []);
  const deep = useDeep({ region, symbol, figures: !page && web.state !== "wait" && web.state !== "preparing" });
  const openRow = useOpenRow(PAGE), linked = boxOfLink(part);
  useEffect(() => {
    if (!linked || (part.startsWith("te-") && !page)) return;
    if (linked !== FOUND && linked !== "co-statements" && linked !== "co-years") openRow(linked);
    if (part.startsWith("te-")) return seekTo(part);
  }, [part, linked, page]); // eslint-disable-line react-hooks/exhaustive-deps

  const drawn = (id: string) => sections.get(id) ?? [];
  const deck = (id: string): ReactNode => (drawn(id).length ? <DocSpecView key={id} spec={spec!} scenes={web.web!.scenes} region={region} subject="company" only={drawn(id).map((s) => s.id)} after={web.after} /> : null);
  /** A box: the page's own parts first, then the deck's sections on the same thing. More than one keep their titles. */
  const box = (id: string, own: (DeepBit | null | undefined)[], what: string | null, over: Partial<BehindRow> = {}): BehindRow | null => {
    const mine = own.filter((x): x is DeepBit => !!x), of = FULL_BOXES.find((b) => b.id === id), many = mine.length + drawn(id).length;
    if (!many) return null;
    return { id, name: of?.name ?? drawn(id)[0]?.title ?? id, icon: of?.icon, tint: of?.tint, count: mine[0]?.count ?? null, what: what ?? mine[0]?.what ?? heldLine(drawn(id).map((s) => s.title), 2), ...over,
      body: () => <BehindPart label={over.name ?? of?.name ?? id} titled={many > 1}>{mine.map((x, i) => <div key={i} className="co-own">{x.body}</div>)}{deck(id)}</BehindPart> };
  };
  const news = [...sections.keys()].filter((id) => id !== FOUND && id !== HOW && !FULL_BOXES.some((b) => b.id === id));
  const asOf = spec && asOfLine(spec, "Figures from the company's filings"), left = spec && omittedLine(spec, "company");

  return (
    <div className="co-full" data-testid={page ? "company-web" : undefined}>
      <CompanyYears region={region} symbol={symbol}
        made={<>{deep.made}{left && <p data-testid="company-v2-omitted">{left}</p>}{deck(HOW)}</>}
        more={({ peers, owners, dividends }) => [
          { id: FOUND, open: "wide", name: page ? "What the filings show" : "The whole analysis", what: "The company's figures and what stands out in its filings",
            body: () => (
              <BehindPart label="What the filings show" titled={!page || !!web.said || deep.stopped} tools={deep.v ? deep.tools : undefined}>
                <div className="co-notes">{asOf && <p className="k-note" data-testid="company-v2-asof">{asOf}</p>}{deep.notes}</div>
                {deep.stopped && deep.wait}{web.wait}{web.top}{deck(FOUND)}
              </BehindPart>) },
          box("co-checks", [deep.checks], null),
          box("co-growth", [deep.growth], null),
          box("co-worth", [], null),
          box("co-peers", [{ body: peers }], "The nearest in size, side by side"),
          box("co-holding-history", [{ body: owners(drawn("co-holding-history").some((s) => s.blocks?.some((b) => b.kind === "ownership_bars"))) }], region === "IN" ? "Each group's share, quarter by quarter" : "What it files about its owners"),
          box("co-promises", [deep.promises], null),
          box("co-risks", [], null),
          box("co-business", [deep.business ?? (deep.v ? deep.read : null)], null),
          box("co-dividends", [dividends ? { body: dividends } : null], "What it pays out, year by year"),
          box("co-cash", [deep.cash], null),
          box("co-measures", [deep.measures], null, deep.measures ? { name: deep.measures.name } : {}),
          box("co-plans", [deep.plans], null),
          ...news.map((id) => box(id, [], null)),
          box("co-documents", [deep.business || !deep.v ? deep.read : null, deep.documents], deep.v ? `${deep.v.documents.length ? "Reports, calls and slides" : "What it files"}, read for you` : "Reports, calls and slides"),
        ]} />
    </div>
  );
}
