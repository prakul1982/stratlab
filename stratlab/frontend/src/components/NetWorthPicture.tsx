import { useState, type CSSProperties, type ReactNode } from "react";
import { inr, inrCompact, pctPlain } from "../lib/format";
import { NW_VIEW, nwFacts, oweBlocks, ownBlocks, type Block, type NwRow } from "../lib/netWorthPicture";
import type { Figure } from "../lib/viz";
import { Card } from "./kit";
import { FigureStrip, useSize } from "./viz";
import "./moneypic.css";

const wide = (part: number): CSSProperties => ({ width: `${(part * 100).toFixed(3)}%` });
const share = (v: number, on: number) => (on > 0 ? pctPlain((v / on) * 100, v > 0 && v / on < 0.1 ? 1 : 0) : "–");

/** One bar of blocks. A block too narrow for its words is named in the key under the bar, with its amount. */
function Bar({ blocks, full, w, label, rest, of, onPick }: { /** a block was pressed: the id of its first entry */ onPick: (row: string) => void; blocks: Block[]; full: number; w: number; label: string; rest?: { value: number; text: string }; /** what each block's share is a share of */ of: { total: number; words: string } }) {
  const [on, setOn] = useState<{ b: Block; x: number } | null>(null);
  const fits = (b: Block) => (b.value / full) * w > Math.max(b.name.length, inrCompact(b.value).length) * 7.6 + 22;
  const small = blocks.filter((b) => !fits(b));
  const restFits = !!rest && (rest.value / full) * w > 150;
  let run = 0;
  return (
    <div className="nwp-bar-box">
      <div className={`nwp-bar${rest ? " owe" : ""}`} role="list" aria-label={label} onPointerLeave={() => setOn(null)}>
        {blocks.map((b) => { const x = (run / full) * w; run += b.value; return (
          <div role="listitem" key={b.id} className="nwp-slot" style={wide(b.value / full)}>
            <button type="button" className={`nwp-block ${b.tone}${b.faint ? " faint" : ""}`} aria-label={`${b.name}: ${inr(b.value)}, ${share(b.value, of.total)} ${of.words}`} data-id={b.id} onClick={() => onPick(b.rows[0])} onPointerEnter={() => setOn({ b, x })} onFocus={() => setOn({ b, x })} onBlur={() => setOn(null)}>
              {fits(b) && <><b>{b.name}</b><span>{inrCompact(b.value)}</span></>}</button>
          </div>); })}
        {rest && rest.value > 0 && <div role="listitem" className="nwp-slot" style={wide(rest.value / full)}><span className="nwp-block rest">{restFits && <><b>{rest.text}</b><span>{inrCompact(rest.value)}</span></>}</span></div>}
      </div>
      {on && <div className="viz-tip nwp-tip" style={on.x > w / 2 ? { right: Math.max(0, w - on.x - 8) } : { left: on.x + 8 }}><b>{on.b.name}</b><span><strong>{inr(on.b.value)}</strong></span><span>{share(on.b.value, of.total)} {of.words}</span>{on.b.rows.length > 1 && <span>{on.b.rows.length} entries</span>}</div>}
      {(small.length > 0 || (rest && rest.value > 0 && !restFits)) && <ul className="viz-keys">{small.map((b) => <li key={b.id}><i className={`nwp-dot ${b.tone}${b.faint ? " faint" : ""}`} />{b.name} {inrCompact(b.value)}</li>)}{rest && rest.value > 0 && !restFits && <li><i className="nwp-dot rest" />{rest.text} {inrCompact(rest.value)}</li>}</ul>}
    </div>
  );
}

/** Net worth's first card: what you own over what you owe, to one scale, so the empty end of the lower bar is what is yours. */
export function NetWorthPicture({ assets, loans, totals, view, controls, now, onPick }: { assets: NwRow[]; loans: NwRow[]; totals: { assets: number; liabilities: number; net: number }; view: typeof NW_VIEW; controls: ReactNode; /** the exact figure, and what it moved by */ now: ReactNode; onPick: (part: "assets" | "loans", row: string) => void }) {
  const [box, { w }] = useSize<HTMLDivElement>();
  const own = ownBlocks(assets, view), owe = oweBlocks(loans), sumOwn = own.reduce((s, b) => s + b.value, 0), sumOwe = owe.reduce((s, b) => s + b.value, 0), full = Math.max(sumOwn, sumOwe);
  if (!full) return null;
  const f = nwFacts(assets, view), cut = view.show !== "all" || view.valued !== "any" || view.least !== "0";
  const figures: Figure[] = [
    { label: "In shares and funds", value: share(f.shares, sumOwn), note: "of what you own" },
    { label: "Can be sold this week", value: inrCompact(f.week), note: "shares, funds, savings" },
    { label: "Locked away", value: inrCompact(f.locked), note: "provident funds and NPS" },
    { label: "Loans", value: sumOwn ? share(sumOwe, sumOwn) : inrCompact(sumOwe), note: "of what you own" },
    { label: "The largest part", value: share(Math.max(0, ...ownBlocks(assets, NW_VIEW).map((b) => b.value)), sumOwn), note: ownBlocks(assets, NW_VIEW)[0]?.name ?? "nothing owned yet" },
    { label: "Entries", value: String(assets.length), note: loans.length ? `and ${loans.length} loan${loans.length === 1 ? "" : "s"}` : "and no loan" },
  ];
  return (
    <Card label="What you own and what you owe" className="viz-hero" testId="nw-picture">
      <section className="mp-pic">
        <div className="mp-head"><h2 data-testid="nw-title">{totals.net >= 0 ? `You are worth ${inrCompact(totals.net)}` : `You owe ${inrCompact(-totals.net)} more than you own`}</h2><p>What you own minus what you owe. Only you can see this page.</p>{now}</div>
        <div className="viz-headline"><h3>What you own, and what you owe, to the same scale</h3>{controls}</div>
        <div className="nwp" ref={box}>
          <p className="nwp-says"><b>You own {inrCompact(sumOwn)}</b>{cut && <span data-testid="nw-picked">picked {inrCompact(f.picked)}, {share(f.picked, sumOwn)} of it</span>}</p>
          {w > 0 && own.length > 0 && <Bar blocks={own} full={full} w={w} label="What you own" onPick={(id) => onPick("assets", id)} of={{ total: sumOwn, words: "of what you own" }} />}
          {w > 0 && owe.length > 0 && <Bar blocks={owe} full={full} w={w} label="What you owe" onPick={(id) => onPick("loans", id)} rest={{ value: full - sumOwe, text: "Yours, free of loans" }} of={{ total: sumOwe, words: "of what you owe" }} />}
          <p className="nwp-says"><b>{owe.length ? `You owe ${inrCompact(sumOwe)}` : "Nothing owed"}</b></p>
        </div>
      </section>
      <FigureStrip figures={figures} label="What it is made of" />
    </Card>
  );
}
