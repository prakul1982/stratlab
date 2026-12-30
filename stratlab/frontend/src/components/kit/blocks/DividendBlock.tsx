import type { ReactNode } from "react";
import { DateList, type DatedRow } from "./DateList";
import { Box, FigureTiles, type FigureTile } from "./parts";

export interface MonthPaid { /** 2026-10 */ month: string; value: number; text: string }
const M = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
/** Twelve months of dividends as small bars, each saying its amount when a pointer rests on it and to a screen reader. */
export function MonthBars({ months, label }: { months: MonthPaid[]; label: string }) {
  const most = Math.max(...months.map((m) => m.value), 0);
  if (!most) return null;
  return (
    <ul className="kb-months" aria-label={label}>{months.map((m, i) => (
      <li key={m.month} title={`${M[+m.month.slice(5) - 1]} ${m.month.slice(0, 4)}: ${m.text}`}><span className="kb-col"><u style={{ height: `${(m.value / most) * 100}%`, ["--i" as string]: i }} /></span><span aria-hidden="true">{M[+m.month.slice(5) - 1]}</span><span className="sr-only">{`${M[+m.month.slice(5) - 1]} ${m.month.slice(0, 4)}: ${m.text}`}</span></li>))}</ul>);
}
/** Dividends wherever they are shown (Holdings, a company's page, Money home): what came and what is announced, a bar a month, then Coming and Paid with date tiles. */
export function DividendBlock({ tiles, months, coming, paid, today, tools, note, title = "Dividends" }: { tiles: (FigureTile | null | false | undefined)[]; months: MonthPaid[]; coming: DatedRow[]; paid: DatedRow[]; today?: string; tools?: ReactNode; note?: ReactNode; title?: string }) {
  return (
    <Box title={title} tools={tools} testId="dividend-block">
      <FigureTiles label={title} tiles={tiles} />
      <MonthBars months={months} label="Dividends by month" />
      <div className="kb-two">
        <section aria-label="Coming"><h3 className="kb-h">Coming</h3><DateList label="Dividends coming" rows={coming} today={today} flat scroll={330} empty={<p className="kb-fine">None announced yet.</p>} /></section>
        <section aria-label="Paid"><h3 className="kb-h">Paid</h3><DateList label="Dividends paid" rows={paid} today={today} flat newest scroll={330} empty={<p className="kb-fine">None in the last 12 months.</p>} /></section>
      </div>
      {note && <p className="kb-fine">{note}</p>}
    </Box>);
}
