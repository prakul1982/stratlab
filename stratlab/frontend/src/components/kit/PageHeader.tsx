import { useLayoutEffect, useRef, useState, type ReactNode } from "react";
import { splitLede } from "../../lib/lede";
import { lockSlotRef } from "../../lib/lockSlot";
import { asOf as asOfText } from "../../lib/format";
import { Info } from "../ui";
import { Badge } from "./Badge";

/** The line over a title only repeats the trail above it ("Invest · Market today" under "Invest › Market today › Breadth"): the approved pages of 29 Dec
 * have the trail alone. One that says more (a date, a count, a greeting, whose it is) stays. */
export const onlyPlace = (eyebrow: string) => /^(Invest|Trade|Money|My space|Account|Admin)( · [A-Z][A-Za-z&' -]*)?$/.test(eyebrow.trim());

/** The top of every page: where you are ("Invest · Research"), the title, one line on what the page is for, and when its
 * data is from (a "Data up to 30 Sep 2026" badge, with an (i) for where the numbers come from). `asOf` is an ISO date or
 * time; leave it out for a page without dated data. A time is written in the market's zone with the zone's name
 * ("7 Oct 2026, 13:26 IST"): India's, unless `asOfTz` names another (`marketTz("US")` on a US page). */
/** Keeps how far a title's last line stops short of the title's own right edge: a title of two lines had its (i) at the far right of the first, "Earnings calls / and meets"
 * on a phone with the (i) nowhere near a word (31 Dec 2026). calm.css draws the (i) after the last word from it; a title of one line needs nothing. */
function titleEnd(h: HTMLElement | null) {
  if (!h || typeof ResizeObserver === "undefined") return;
  const see = () => {
    const words = document.createRange(); words.selectNodeContents(h);
    const lines = [...words.getClientRects()], last = lines[lines.length - 1], two = !!last && last.top > lines[0].top + 2;
    h.parentElement?.toggleAttribute("data-two-lines", two);
    if (two) h.parentElement?.style.setProperty("--title-spare", `${Math.round(h.getBoundingClientRect().right - last.right)}px`);
  };
  const watch = new ResizeObserver(see);
  watch.observe(h);
  return () => watch.disconnect();
}

export function PageHeader(props: {
  /** Left out where it would only repeat the title ("SETTINGS / Settings", DI-019): the breadcrumb gives the place. */
  eyebrow?: string; title: string; lede?: ReactNode; asOf?: string | null; asOfLabel?: string; asOfTz?: string; info?: ReactNode; infoLabel?: string; actions?: ReactNode;
  /** The page's figures (and so its as-of time) are still loading: the badge's place is kept, so the page doesn't move down when
   * it arrives (LIVE3-012: Pulse and Screens moved 33px on a phone). */
  asOfPending?: boolean;                  // left out: a page that gives `asOf` and has no value for it yet (undefined; null = there is none) holds the place itself (Release 236)
  /** The (i) sits on the badge's row whether or not a badge comes, so a page whose badge may or may not come once its figures are in keeps
   *  one header either way (LIVE19B-008: the journal's "Trades up to" row was inserted under the lede on a phone, moving the page 46px). */
  infoRow?: boolean;
  /** The (i) ends the title's line from the first frame, on a page that has a day to its figures: while the day was read it stood in the line under the title, and the page moved when it came (Margin funding, a phone, 30 Dec 2026). */
  infoAtTitle?: boolean | "always";   // "always": also beside a lede of its own lines (a company: what it does, then a link)
}) {
  const { eyebrow, title, lede, asOf, asOfLabel = "Data up to", asOfTz, info, infoLabel = "About this data", actions, infoRow = false, infoAtTitle = false } = props;
  const asOfPending = props.asOfPending ?? ("asOf" in props && asOf === undefined);
  const when = asOfText(asOf, { tz: asOfTz });
  // an (i) with no as-of badge to sit beside ends the lede's line, instead of standing alone on a row of its own or in front of the
  // page's buttons (LIVE4-012: Net worth's (i) floated left of "Add an entry")
  // LIVE20B-013: also while the date is still coming or never comes (a journal with no trades, a screen that couldn't load): the (i) was
  // alone on a row of its own under the lede; with no date to sit beside it ends the lede's last line, as when the page has none
  const inline = !!info && !!lede && !when && !actions && !(infoAtTitle && asOfPending);
  const inLede = inline && infoAtTitle !== "always";
  void infoRow;
  const slot = useRef<HTMLDivElement | null>(null), h1 = useRef<HTMLHeadingElement>(null);
  useLayoutEffect(() => titleEnd(h1.current), [title]);
  return (
    <>
    <header className="k-page-head">
      {eyebrow && !onlyPlace(eyebrow) && <span className="k-eyebrow">{eyebrow}</span>}
      <h1 className="k-h1" ref={h1}>{title}</h1>
      {lede && (inLede ? <div className="k-lede"><Lede lede={lede} /> <Info label={infoLabel}>{info}</Info></div> : <p className="k-lede"><Lede lede={lede} /></p>)}
      {(when || (info && !inLede) || actions || asOfPending) && (
        <div className="k-meta">
          {when ? <Badge>{asOfLabel} {when}</Badge> : asOfPending && <span className="k-meta-wait" aria-hidden="true"><Badge>{asOfLabel}</Badge></span>}
          {info && !inLede && <Info label={infoLabel}>{info}</Info>}
          {actions}
        </div>
      )}
    </header>
    {/* where the page's plan-lock note goes, straight under the title on every page (RC7-003; lib/lockSlot.ts) */}
    <div className="page-lock-slot" ref={(el) => { if (el) { slot.current = el; lockSlotRef(el); } else { lockSlotRef(null, slot.current); slot.current = null; } }} />
    </>
  );
}

/** One short sentence of a long intro, the rest behind "More" (owner, 18 Nov). The rest stays in the page, hidden, so find-in-page and a
 *  screen reader's "More" reach it. */
function Lede({ lede }: { lede: ReactNode }) {
  const [more, setMore] = useState(false);
  const cut = typeof lede === "string" ? splitLede(lede) : null;
  if (!cut) return <>{lede}</>;
  return (
    <>
      {cut.first}{cut.joint && !more && <span aria-hidden="true">…</span>}
      <span hidden={!more} data-testid="lede-rest">{cut.joint}{" "}{cut.rest}</span>{" "}
      <button type="button" className="k-lede-more" aria-expanded={more} onClick={() => setMore((x) => !x)}>{more ? "Less" : "More"}</button>
    </>
  );
}
