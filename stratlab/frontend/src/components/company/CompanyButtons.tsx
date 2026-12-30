import { useEffect, useRef, useState, type KeyboardEvent, type ReactNode } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { comparePage } from "../../lib/compareDeck";
import type { Company, Region } from "../../lib/research";
import { AlertButton } from "../AlertForm";
import { FollowButton } from "../FollowCompany";
import { BoxRow, type IconName, type Tint } from "../kit/blocks";
import { MoreMenu } from "../MoreMenu";
import { StarButton } from "../Research";
import { PopButton } from "../viz";

type Item = { label: string; run: () => void };
/** What a company's page offers beside its name: watch it, an alert, its filings by email, compare, test a strategy, ask its analysis, and the rest under More. On a phone one row of three: Watch, Set
 * alert and More, which names all the others. A company that no longer trades has only what still works. `ask`: the page's own question button. */
export function CompanyButtons({ c, region, phone, lead, ask, onTest, more }: { c: Company; region: Region; phone: boolean; /** this reader came to test: that button is the solid one */ lead: boolean; ask: ReactNode; onTest: () => void; more: Item[] }) {
  const [params] = useSearchParams(), at = useState(params.get("follow") === "1");       // the public page's link opens the sheet that stands in it
  const [, setMore] = at, stands = `${params.get("view")} ${params.get("open")}`, stood = useRef(stands);
  useEffect(() => { if (stood.current !== stands) { stood.current = stands; setMore(false); } }, [stands, setMore]);      // an answer's source was pressed: More is shut on the way there
  if (c.delisted) return <div className="k-row inv-actions"><MoreMenu items={more} /></div>;
  const watch = <><StarButton region={region} symbol={c.symbol} name={c.name} /><AlertButton region={region} symbol={c.symbol} showOn /></>;
  const rest = <>
    <FollowButton region={region === "US" ? "US" : "IN"} symbol={c.symbol} name={c.name} />
    <Link className="btn quiet sm" to={comparePage(region, [c.symbol])}>Compare</Link>
    {c.testable && <button type="button" className={`btn${lead ? "" : " quiet"} sm`} onClick={onTest}>Test a strategy</button>}
    {ask}</>;
  if (!phone) return <div className="k-row inv-actions">{watch}{rest}<MoreMenu items={more} align="right" /></div>;
  return (
    <div className="k-row inv-actions co-row">{watch}
      <PopButton label={`More for ${c.name}`} text="More" at={at} keep testId="company-more"><div className="co-more">{rest}{more.map((m) => <button key={m.label} type="button" className="btn quiet sm" onClick={() => { at[1](false); m.run(); }}>{m.label}</button>)}</div></PopButton>
    </div>);
}

export interface View { value: string; name: string; line: string; icon: IconName; tint: Tint }
/** The page's views as boxes, the open one outlined in blue: one of them is always open, so they are a set of choices and answer the arrow keys. */
export function ViewBoxes({ views, value, onChange, label }: { views: View[]; value: string; onChange: (v: string) => void; label: string }) {
  const key = (e: KeyboardEvent<HTMLDivElement>) => {
    const i = views.findIndex((v) => v.value === value), to = ["ArrowRight", "ArrowDown"].includes(e.key) ? i + 1 : ["ArrowLeft", "ArrowUp"].includes(e.key) ? i - 1 : null;
    if (to == null) return;
    e.preventDefault();
    const n = (to + views.length) % views.length;
    onChange(views[n].value); (e.currentTarget.children[n] as HTMLElement | undefined)?.focus();
  };
  return (
    <div className="co-views" role="radiogroup" aria-label={label} onKeyDown={key} data-testid="company-views">
      {views.map((v) => (
        <div key={v.value} className="co-view" role="radio" aria-checked={v.value === value} aria-label={v.name} tabIndex={v.value === value ? 0 : -1} onClick={() => onChange(v.value)} onKeyDown={(e) => { if (e.key === " " || e.key === "Enter") { e.preventDefault(); onChange(v.value); } }}>
          <BoxRow icon={v.icon} tint={v.tint} name={v.name} on={v.value === value}>{v.line}</BoxRow></div>))}
    </div>);
}
