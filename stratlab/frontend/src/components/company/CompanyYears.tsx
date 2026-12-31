import { useEffect, useMemo, useState, type ReactNode } from "react";
import { api } from "../../lib/api";
import { unread, type Unread } from "../../lib/http";
import { cellText, wholeOnly, yearLabel, type Region, type Statements } from "../../lib/companyTables";
import { bigMoney, CRORE, currencySymbol } from "../../lib/format";
import { boxesOf, boxesTitle, firstNine, lineName, salesOf, SHOWN, shownAs, type Shown, type YearBox } from "../../lib/yearBoxes";
import { perWords, perYear } from "../../lib/halfYears";
import { TYPED, useViewState } from "../../lib/viewState";
import { PeersCard } from "../CompanyPeers";
import { StatementsCard } from "../CompanyStatements";
import { ShareholdingCard } from "../ShareholdingHistory";
import { Card, ReadFailed, PlanNote } from "../kit";
import { Behind, BehindPart, HowMade, type BehindRow, parseCustom, Pick, PickMany, PictureWait, SmallBars, ViewControls, type SmallBox } from "../viz";

/* The top of a company's full analysis (the owner's pick 43): every line of its stored statements as one small chart, a bar a year or a quarter, nine to begin with and any
 * of the others by choice; the statements themselves, its peers and its owners by quarter in closed rows under it. The analysis's own sections follow, as they were. */

const BASIS: Record<string, string> = { consolidated: "Consolidated", standalone: "Standalone" };
const VIEW = { yper: "years", ylast: "all", ybasis: "", yshow: "amount", ym: "" };
const ALLOWED = { yper: ["years", "quarters"], ylast: ["all", "3", "5", "10", "4", "8", TYPED], ybasis: ["", "consolidated", "standalone"], yshow: ["amount", "change", "share"] };

/** A figure in its box: money short with its unit once a box, everything else as its row writes it. */
function say(b: Pick<YearBox, "kind" | "values">, v: number | null, unit: "own" | "pct" | "points", region: Region, money: (v: number) => string, how: Shown, ccy: string): string {
  if (v == null) return "no figure";
  const plus = how === "change" && v > 0 ? "+" : "", minus = v < 0 ? "−" : "", x = Math.abs(v);
  if (unit === "pct") return `${plus}${minus}${x.toFixed(1)}%`;
  if (unit === "points") return `${plus}${minus}${x.toFixed(1)} points`;
  if (b.kind === "money") return money(v);
  if (b.kind === "per_share") return `${plus}${minus}${currencySymbol(ccy)}${x.toFixed(2)}`;
  return `${plus}${cellText(v, b.kind, region, b.kind === "pct" && wholeOnly(b.values)).replace("-", "−")}${b.kind === "days" ? " days" : b.kind === "ratio" ? "x" : ""}`;
}

export function CompanyYears({ region, symbol, delisted = false, more, made }: { region: Region; symbol: string; /** no longer trades: no companies beside it */ delisted?: boolean;
  /** the rest of a full analysis: what goes in the boxes beside these (FullAnalysis) and at the foot. `own`: the page's own tables, for the box that also holds a part of the deck */
  more?: (own: { peers: ReactNode; owners: (drawn: boolean) => ReactNode; dividends: ReactNode | null }) => (BehindRow | null | false | undefined)[]; made?: ReactNode }) {
  const { view, set, reset, changed } = useViewState("company-years", VIEW, ALLOWED);
  const [got, setGot] = useState<{ of: string; v: Statements } | null>(null), [error, setError] = useState<Unread | null>(null), [tries, setTries] = useState(0);
  const of = `${region}/${symbol}`, v = got?.of === of ? got.v : null;
  // the page's own basis is asked for first; another one only where this company keeps it
  const basis = view.ybasis && v?.full && v.bases.includes(view.ybasis) ? view.ybasis : "";
  useEffect(() => {
    let live = true;
    setError(null);
    api<Statements>(`/research/company/${region}/${encodeURIComponent(symbol)}/statements${basis ? `?basis=${basis}` : ""}`)
      .then((x) => { if (live) setGot({ of, v: x }); })
      .catch((e) => { if (live) setError(unread(e, "The statements couldn't be read.")); });
    return () => { live = false; };
  }, [region, symbol, basis, tries]); // eslint-disable-line react-hooks/exhaustive-deps

  const per = view.yper === "quarters" && v?.quarters ? "quarters" : "years", cols = v ? (per === "quarters" ? v.quarters!.cols : v.cols) : [];
  const boxes = useMemo(() => (v ? boxesOf(v, per) : []), [v, per]), nine = useMemo(() => firstNine(boxes), [boxes]);
  const how = view.yshow as Shown, sales = salesOf(boxes), picked = view.ym.split("|").filter((id) => boxes.some((b) => b.id === id)), on = picked.length ? picked : nine;
  const typed = parseCustom(view.ylast), want = typed?.kind === "number" ? typed.n : Number(view.ylast) || cols.length, from = Math.max(0, cols.length - Math.max(2, want));
  const ccy = v?.currency ?? "INR", india = region === "IN";
  const drawn: SmallBox[] = on.flatMap((id) => {
    const b = boxes.find((x) => x.id === id)!, s = shownAs(b, how, sales, cols);
    if (!s || s.values.slice(from).filter((x) => x != null).length < (how === "amount" ? 1 : 2)) return [];
    const values = s.values.slice(from), says = values.map((x) => say(b, x, s.unit, region, (n) => bigMoney(n * (india ? CRORE : 1e6), ccy).replace("-", "−"), how, ccy)), last = values.reduce<number>((m, x, i) => (x == null ? m : i), -1);
    return [{ id: b.id, name: b.name, tone: b.tone, tint: b.tint, values, says, now: says[last] ?? "" }];
  });
  // what it pays out, a line of its own statements each (none where it keeps none)
  const paid = more ? boxes.filter((b) => /dividend/i.test(b.name)) : [], ownersWhat = india ? "Each owner group's share and the number of shareholders, quarter by quarter" : "What a US company files about its owners, and where to find it";
  const dividends = paid.length ? <SmallBars label="Dividends" testId="co-dividend-bars" cols={cols} boxes={paid.map((b) => { const says = b.values.map((x) => say(b, x, "own", region, (n) => bigMoney(n * (india ? CRORE : 1e6), ccy).replace("-", "−"), "amount", ccy)), last = b.values.reduce<number>((m, x, i) => (x == null ? m : i), -1); return { id: b.id, name: b.name, tone: b.tone, tint: b.tint, values: b.values, says, now: says[last] ?? "" }; })} /> : null;
  // the lines worked out here and drawn, named in the note
  const worked = boxes.filter((b) => b.worked && drawn.some((d) => d.id === b.id)).map((b) => b.name);
  const spans = per === "years" ? per : perWords(v?.quarters).toLowerCase();
  const missing = on.length - drawn.length, steps = (per === "quarters" ? [perYear(v?.quarters), 2 * perYear(v?.quarters)] : [3, 5, 10]).filter((n) => n < cols.length), shownCols = cols.slice(from);
  const lines = v ? v.sections.reduce((n, s) => n + s.rows.length, 0) + (v.quarters?.rows.length ?? 0) : null;

  return (
    <>
      <Card className="viz-card" id="co-years" label="The years, one measure in each box">
        {error && !v ? <ReadFailed title="The statements couldn't be read" none="No statements are stored for this company" why={error} again={() => setTries((n) => n + 1)} /> : <div className="viz-part">
          <div className="viz-headline"><h2>{v && !boxes.length ? "The years" : boxesTitle(v ? shownCols.length : 12, spans)}</h2>
            <ViewControls>
              {boxes.length > 1 && <PickMany label="Measures" whole testId="year-measures" options={boxes.map((b) => ({ value: b.id, label: b.name }))} on={on} onChange={(ids) => set({ ym: ids.length === nine.length && nine.every((x) => ids.includes(x)) ? "" : ids.join("|") })} />}
              {v?.quarters && <Pick label="Period" value={per} fallback="years" onChange={(x) => set({ yper: x, ylast: "all" })} options={[{ value: "years", label: "Years" }, { value: "quarters", label: perWords(v.quarters) }]} />}
              {cols.length > 3 && <Pick label={per === "years" ? "How many years" : `How many ${perWords(v?.quarters).toLowerCase()}`} value={view.ylast} fallback="all" onChange={(x) => set({ ylast: x })} custom={{ kind: "number", min: 2, max: cols.length, step: 1 }}
                options={[{ value: "all", label: `All ${cols.length}` }, ...steps.map((n) => ({ value: String(n), label: String(n) }))]} />}
              {v?.full && v.bases.length > 1 && <Pick label="Basis" value={v.basis} onChange={(b) => set({ ybasis: b })} options={v.bases.map((b) => ({ value: b, label: BASIS[b] ?? b }))} />}
              {boxes.length > 0 && <Pick label="Show" value={how} fallback="amount" onChange={(x) => set({ yshow: x })} options={SHOWN} />}
              {changed > 0 && <button type="button" className="viz-reset" onClick={() => reset()}>Reset</button>}
            </ViewControls></div>
          {!v ? <PictureWait high={500} label="Reading the statements" lines={6} />
            : drawn.length ? <SmallBars boxes={drawn} cols={shownCols} label={boxesTitle(shownCols.length, spans)} testId="year-boxes" />
            : <p className="k-small k-muted" role="status">{boxes.length ? "None of these measures can be shown this way. Pick others, or show amounts." : "No statements with two years of figures are stored for this company yet."}</p>}
          {v && drawn.length > 0 && <p className="k-note">{BASIS[v.basis] ?? v.basis} figures{v.basis_note ? `. ${v.basis_note}` : "."}{worked.length ? ` ${worked.length > 1 ? `${worked.slice(0, -1).map((x, i) => (i ? x.toLowerCase() : x)).join(", ")} and ${worked[worked.length - 1]!.toLowerCase()} are` : `${worked[0]} is`} worked out from two figures of the same period.` : ""}{missing > 0 ? ` ${missing} of the measures picked can't be shown this way.` : ""}</p>}
          {v?.locked && <PlanNote plan={v.locked.plan}>{v.locked.message}</PlanNote>}
        </div>}
      </Card>
      <Behind page="company-years" rows={[
        // (what couldn't be read is said once, by the card above: its box said the same words again, with a second Try again, 31 Dec 2026)
        !(error && !v) && { id: "co-statements", open: "wide", name: "Financial statements", count: lines, what: `Profit and loss, balance sheet, cash flow and ratios, line by line${v ? `, ${yearLabel(v.cols[0] ?? "", region)} to ${yearLabel(v.cols[v.cols.length - 1] ?? "", region)}` : ""}`,
          body: () => <StatementsCard region={region} symbol={symbol} v={v} /> },
        ...(more ? more({ peers: <PeersCard region={region} symbol={symbol} />, owners: (drawn) => <ShareholdingCard region={region} symbol={symbol} drawn={drawn} />, dividends }) : [
          !delisted && { id: "co-peers", name: "Peers", what: "Companies in the same line of business nearest in size, side by side", body: () => <BehindPart label="Peers"><PeersCard region={region} symbol={symbol} /></BehindPart> },
          { id: "co-holding-history", tab: "Shareholding", name: "Shareholding history", what: ownersWhat, body: () => <BehindPart label="Shareholding history"><ShareholdingCard region={region} symbol={symbol} /></BehindPart> }]),
        { id: "co-years-made", name: "How these figures are made", what: "Where they come from and what the marks mean", body: () => (
          <HowMade>
            <p><b>Every box.</b> One line of the company's own reported statements, as filed, with the same periods in each box so they can be read across. A period with no stored figure is left empty.</p>
            <p><b>Colours.</b> Each kind of measure keeps its colour on every company's page: sales blue, what is earned green, margins orange, debts red, returns purple. The newest period is the strongest. A bar that hangs below the line is below nothing.</p>
            <p><b>Worked out.</b> A line can be worked out from two filed ones, and the note under the boxes names each that is: free cash flow is cash from operations less capital spending, a margin is a profit over sales.</p>
            <p><b>Change on the year before.</b> Against the same period a year earlier; a ratio by its points. After a loss there is no per cent, so that bar is left out.</p>
            {v?.profit_note && <p><b>{lineName("Net Profit")}.</b> {v.profit_note}</p>}
            {made}
          </HowMade>) },
      ]} />
    </>
  );
}
