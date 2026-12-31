import { useState } from "react";
import { Link } from "react-router-dom";
import { safeHref } from "../lib/format";
import { CardHead, Seg } from "./kit";
import { FactBoxes, FilingRow, Rows } from "./kit/blocks";
import { Pick } from "./viz";

export interface HeldFiling { symbol: string; at: string; label: string; severity: string; subject: string; url: string | null }
const TINT = { red: "red", amber: "orange" } as const;
/** The recent filings of what is held, newest first: a row each with its day, its stock, its kind and its own words; the kinds with their counts to pick from. */
export function HoldingsFilings({ filings, flags }: { filings: HeldFiling[]; flags: { symbol: string; flags: string[] }[] }) {
  const [kind, setKind] = useState("");
  const by = new Map<string, number>(); for (const f of filings) by.set(f.label, (by.get(f.label) ?? 0) + 1);
  const red = filings.filter((f) => f.severity === "red").length, kinds = [{ value: "", label: `All ${filings.length}` }, ...(red ? [{ value: "red", label: `Red flags ${red}` }] : []), ...[...by].sort((a, b) => b[1] - a[1]).map(([k, n]) => ({ value: k, label: `${k} ${n}` }))];
  const at = kinds.some((k) => k.value === kind) ? kind : "", left = filings.filter((f) => !at || (at === "red" ? f.severity === "red" : f.label === at));
  return (
    <>
      <CardHead title="Recent filings" info={<>From the companies' own exchange filings, sorted by fixed rules you can read on the <Link className="link" to="/research/filings">Red flags</Link> page.</>}
        actions={kinds.length <= 5 && kinds.map((k) => k.label).join("").length <= 48 ? /* longer, the row pushed the box's download to a line of its own */ <Seg label="Kind of filing" value={at} options={kinds} onChange={setKind} /> : <Pick label="Kind" value={at} fallback="" options={kinds} onChange={setKind} />} />
      {flags.length > 0 && <FactBoxes label="What the filings flag" cols={flags.length > 1 ? 2 : 1} facts={flags.map((f) => ({ icon: "flag" as const, tint: "red" as const, name: f.symbol, text: `Last 3 months: ${f.flags.join(" · ")}` }))} />}
      <Rows label="Filings" scroll={left.length > 8 ? 560 : undefined} testId="h-filing-rows">{left.map((f, i) => (
        <FilingRow key={`${f.symbol}${f.at}${i}`} f={{ id: `${f.symbol}${f.at}`, date: f.at, who: f.symbol, to: `/research/IN/${encodeURIComponent(f.symbol)}`, kind: f.label, tint: TINT[f.severity as "red"] ?? (/result/i.test(f.label) ? "blue" : "grey"), title: f.subject || "Filing", href: safeHref(f.url) || undefined }} />))}</Rows>
    </>);
}
