import { useState, type ReactNode } from "react";
import { PartTabs, partProps, Pick } from "../components/viz";
import { Seg } from "../components/kit";
import {
  Box, KeptBox, BoxRow, DateList, DividendBlock, EmptyBox, FactBoxes, FallBars, FigureLine, FigureTiles, FilingRow, GainBars, IndexBars, OpenBoxes, RangeBar, Rows, ShareBoxes, SlimRow, SplitBar, SumRow, Swap, Tag,
  type DatedRow, type SharePart,
} from "../components/kit/blocks";

/* The boxes of the overhaul on the kit page (/dev/kit), each in its states. The figures are examples. */
const Spec = ({ name, rule, children }: { name: string; rule: string; children: ReactNode }) => <section className="k-section" id={`kit-${name.split(/[ ,]/)[0].toLowerCase()}`} data-testid={`kit-${name.split(/[ ,]/)[0].toLowerCase()}`}><h2 className="k-h2">{name}</h2><p className="k-note">{rule}</p>{children}</section>;
const PARTS: SharePart[] = [
  { id: "sh", name: "Indian shares", value: 1849300, text: "₹18,49,300", tint: "blue", icon: "line" }, { id: "fu", name: "Mutual funds", value: 940000, text: "₹9,40,000", tint: "purple", icon: "pie" },
  { id: "de", name: "Deposits", value: 620000, text: "₹6,20,000", tint: "gold", icon: "bank" }, { id: "us", name: "US shares", value: 210000, text: "₹2,10,000", tint: "teal", icon: "globe" }, { id: "go", name: "Gold", value: 90000, text: "₹90,000", tint: "gold", icon: "coins" }];
const DATES: DatedRow[] = [
  { id: "1", date: "2026-10-28", kind: "result", title: "Tata Motors", line: "Results for July to September", tags: <Tag tint="blue">You hold it</Tag> }, { id: "2", date: "2026-10-30", kind: "dividend", title: "ITC", line: "Last day to buy for the dividend", amount: "₹6.50 a share" },
  { id: "3", date: "2026-11-04", kind: "ipo", title: "An IPO closes", line: "₹210 to ₹221 a share" }, { id: "4", date: "2026-12-15", kind: "tax", title: "Third advance tax instalment", line: "75% of the year's tax, paid by 15 December", amount: "₹1,24,500" }, { id: "5", date: "2027-02-01", kind: "market", title: "Union Budget" }];
const MONTHS = Array.from({ length: 12 }, (_, i) => { const m = (i + 10) % 12, y = i < 2 ? 2025 : 2026, v = [0, 1200, 0, 3400, 900, 0, 5200, 2100, 0, 0, 1800, 4100][i]; return { month: `${y}-${String(m + 1).padStart(2, "0")}`, value: v, text: `₹${v.toLocaleString("en-IN")}` }; });

export function DevBlocks() {
  const [tab, setTab] = useState("a"), [seg, setSeg] = useState("w"), [pick, setPick] = useState("3m"), [row, setRow] = useState(false);
  const order = ["a", "b", "c"];
  return (
    <>
      <Spec name="OpenBoxes" rule="A row of boxes that open. One at a time, under its row at the full width; the second line says what is inside. Never for what the page is for.">
        <OpenBoxes label="An example" testId="kit-open" boxes={[
          { id: "k-steps", icon: "list", tint: "blue", name: "Step by step", what: "How the figure is built, line by line", body: () => <FigureTiles label="Steps" tiles={[{ label: "Income tax", value: "₹1,52,000" }, { label: "Cess, 4%", value: "₹6,080" }, { label: "Tax", value: "₹1,58,080", on: true }]} /> },
          { id: "k-rate", icon: "percent", tint: "green", name: "By rate", what: "Each rate, what it applies to", count: 4, body: () => <FigureLine label="A rate" figures={[{ label: "Gains", value: "₹4,20,000" }, { label: "Exempt", value: "₹1,25,000" }, { label: "Taxable", value: "₹2,95,000" }, { label: "Tax", value: "₹36,875" }]} /> },
          { id: "k-check", icon: "warn", tint: "orange", name: "To check", due: "2 sales have no purchase", body: () => <Rows label="To check"><BoxRow icon="warn" tint="orange" name="Tata Steel" value="50 shares">Sold on 3 Sep 2026, no purchase found</BoxRow><BoxRow icon="warn" tint="orange" name="Wipro" value="12 shares">Sold on 9 Sep 2026, no purchase found</BoxRow></Rows> },
          { id: "k-old", icon: "calendar", tint: "grey", name: "Past losses", what: "Carried from earlier years", body: () => <EmptyBox name="No losses carried forward">Add them from a filed return.</EmptyBox> },
          { id: "k-rules", icon: "book", tint: "purple", name: "The rules", what: "What each figure rests on", body: () => <FactBoxes label="Rules" facts={[{ icon: "clock", tint: "blue", name: "Long-term", text: "Held for more than 12 months: 12.5% above ₹1,25,000 a year." }, { icon: "bolt", tint: "orange", name: "Short-term", text: "Held for 12 months or less: 20%." }, { icon: "shield", tint: "teal", text: "An estimate. Check with your chartered accountant." }]} /> },
        ]} />
      </Spec>
      <Spec name="Tabs, Seg and menus" rule="The marker slides to the next choice; what is under them crosses over and the height follows.">
        <PartTabs id="kit" label="Parts" value={tab} onChange={setTab} items={[{ value: "a", label: "Overview" }, { value: "b", label: "Figures" }, { value: "c", label: "Notes" }]} />
        <Swap at={tab} order={order}><div {...partProps("kit", tab)}>{tab === "a" ? <FigureTiles label="Overview" tiles={[{ label: "Price", value: "₹1,849", note: "today" }, { label: "Since bought", value: "+12.4%", tone: "up", note: "₹2,04,000" }]} /> : tab === "b" ? <GainBars label="Gain" rows={[{ id: "1", name: "One", value: 10, text: "₹10" }, { id: "2", name: "Two", value: 4, text: "₹4" }, { id: "3", name: "Three", value: -3, text: "−₹3" }]} /> : <p>A line of words.</p>}</div></Swap>
        <div className="k-row"><Seg label="Period" value={seg} onChange={setSeg} options={[{ value: "d", label: "Day" }, { value: "w", label: "Week" }, { value: "m", label: "Month" }]} />
          <Pick label="Period" value={pick} fallback="3m" testId="kit-pick" onChange={setPick} options={[{ value: "1m", label: "1 month" }, { value: "3m", label: "3 months" }, { value: "1y", label: "1 year" }]} custom={{ kind: "days" } as never} /></div>
      </Spec>
      <Spec name="SumRow" rule="A sum in boxes, the answer first and in blue. Where the sum doesn't hold, no signs and a line that says why."><SumRow label="Net worth" parts={[{ label: "Net worth", value: "₹34,59,300", note: "up ₹42,000 since 1 Oct" }, { op: "=", label: "What you own", value: "₹37,09,300", note: "in 5 places" }, { op: "−", label: "What you owe", value: "₹2,50,000", note: "1 loan" }]} note="Fund values are as of 27 Oct." /></Spec>
      <Spec name="FigureTiles" rule="A few figures side by side: two to five on a line, two on a phone."><FigureTiles label="Figures" tiles={[{ label: "Worth now", value: "₹18,49,300", icon: "wallet", tint: "blue" }, { label: "Gain", value: "+₹2,04,000", tone: "up", note: "12.4% on what you put in", icon: "line", tint: "green" }, { label: "Today", value: "−₹8,120", tone: "down", note: "0.4%", icon: "pulse", tint: "red" }, { label: "Stocks", value: "24", note: "in 11 sectors", icon: "building", tint: "grey" }]} /></Spec>
      <Spec name="Share, SplitBar and ShareBoxes" rule="A whole and its parts. Every part is named in a box under the bar; the shares add up to 100."><Box title="What you own" note="in 5 places"><SplitBar label="What you own" parts={PARTS} /><ShareBoxes label="What you own" parts={PARTS} /></Box></Spec>
      <Spec name="GainBars, IndexBars, FallBars, RangeBar" rule="One scale on both sides of one line.">
        <div className="grid2">
          <Box title="What made your gain"><GainBars label="Gain by stock" rows={[{ id: "a", name: "Tata Motors", sub: "120 shares", value: 84000, text: "+₹84,000", pct: "+31.2%" }, { id: "b", name: "Infosys", value: 41000, text: "+₹41,000", pct: "+9.8%" }, { id: "c", name: "ITC", value: -12500, text: "−₹12,500", pct: "−4.1%" }, { id: "d", name: "A demerged share", value: null, text: "", why: "no buy price" }]} total={{ text: "+₹1,12,500", pct: "+8.9%", value: 112500 }} /></Box>
          <Box title="Your return beside each index"><IndexBars label="A year" rows={[{ id: "y", name: "You", own: true, value: 14.2, text: "14.2%" }, { id: "n", name: "NIFTY 50", value: 11.1, text: "11.1%", tag: <Tag tint="green">+3.1 points</Tag> }, { id: "s", name: "NIFTY Smallcap 250", value: -2.4, text: "−2.4%" }]} />
            <RangeBar label="24 times earnings; its usual range is 18 to 30" low={18} high={30} min={8} max={44} value={36} /></Box>
        </div>
        <Box title="Past falls"><FallBars label="Falls" falls={[{ id: "1", name: "1", depth: 23.4, text: "−23.4%", from: "Oct 2024 to Mar 2025", back: "made up in 7 months" }, { id: "2", name: "2", depth: 11, text: "−11.0%", from: "Jun 2025", back: "made up in 2 months" }, { id: "3", name: "3", depth: 6.2, text: "−6.2%", from: "Jan 2026", back: "not made up yet" }]} /></Box>
      </Spec>
      <Spec name="Rows, BoxRow, FilingRow, SlimRow, EmptyBox" rule="An outlined row for a thing: its icon or its day, a name, one line, a figure and its own buttons.">
        <Rows label="Rows">
          <BoxRow icon="bank" tint="gold" name="State Bank deposit" value="₹3,20,000" under="matures 14 Feb 2027" actions={<button type="button" className="btn quiet sm">Edit</button>}>7.1% a year, paid at the end</BoxRow>
          <BoxRow icon="pie" tint="purple" name="A flexi cap fund" tags={<Tag tint="green">Direct</Tag>} value="₹4,20,000" under="+18.2% a year" onOpen={() => setRow(!row)} open={row} below={<FigureLine label="The fund" figures={[{ label: "Put in", value: "₹3,10,000" }, { label: "Gain", value: "+₹1,10,000", tone: "up" }, { label: "Cost a year", value: "0.6%" }]} />}>Equity, folio 1234</BoxRow>
          <FilingRow f={{ id: "f", date: "2026-10-21", who: "Infosys", kind: "Results", tint: "blue", title: "Unaudited results for the quarter ended 30 September 2026", href: "#" }} />
          <SlimRow name="Your holdings file" actions={<><button type="button" className="btn quiet sm">Import again</button><button type="button" className="btn quiet sm">Delete</button></>}>24 stocks, imported on 12 Oct 2026</SlimRow>
          <EmptyBox name="No insurance yet" action={<button type="button" className="btn quiet sm">Add a policy</button>}>Its cover and its next premium will stand here.</EmptyBox>
        </Rows>
      </Spec>
      <Spec name="KeptBox" rule="A Box the reader can close and move among the boxes beside it, kept for them: a page whose boxes always stand open."><KeptBox id="kept-one" name="Your companies" note="5 names"><SlimRow name="TCS">Up 0.4% on the day</SlimRow></KeptBox></Spec>
      <Spec name="DateList" rule="Every list of coming dates, under its week or its month."><Box title="Coming up" note="5 dates"><DateList label="Coming up" rows={DATES} today="2026-10-28" /></Box></Spec>
      <Spec name="DividendBlock" rule="Dividends wherever they are shown."><DividendBlock tiles={[{ label: "Last 12 months", value: "₹18,700", note: "from 9 stocks" }, { label: "Announced", value: "₹2,340", note: "2 to come" }]} months={MONTHS} today="2026-10-28" coming={DATES.slice(1, 2)} paid={[{ id: "p1", date: "2026-08-12", kind: "dividend", title: "Infosys", amount: "₹4,100" }, { id: "p2", date: "2026-07-03", kind: "dividend", title: "Tata Motors", amount: "₹1,800" }]} /></Spec>
    </>);
}
