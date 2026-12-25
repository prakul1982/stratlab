import { useLayoutEffect, useState } from "react";
import { createPortal } from "react-dom";
import { useLocation } from "react-router-dom";
import { CFG } from "../lib/api";
import { useApp } from "../lib/app";
import { BARE_PAGES, keepNotePlace, keptNotePlace, gateFor, gatePlan, lockWhat } from "../lib/gates";
import { unlockHint, EARLY_ACCESS_EMAIL } from "../lib/offer";
import { PLAN_NAME } from "../lib/plans";
import { lockWords } from "../lib/lockText";
import { useLockSlot } from "../lib/lockSlot";
import { usePlanPrice } from "../lib/currency";
import { Notice } from "./kit";
import { PlanActions } from "./PlanInterest";
import { Lock } from "./Icons";

/** A page's loading placeholders: the kit's Skeleton (aria-busy) and its Working bar (not one inside a table cell). */
export const LOADING = 'main [aria-busy="true"], main .k-working:not(.inline)';

/** At the top of a page holding a paid feature the person's plan doesn't include: which plan has it, and what to do,
 * honestly (no checkout while paid plans aren't on sale). The server refuses the feature either way (plans.allows).
 * A page that already says it in its own plan note (PlanNote) keeps that one: one note, not two. */
export function PageLock() {
  const { me } = useApp();
  const { pathname } = useLocation();
  const gate = gateFor(pathname);
  const locked = !!gate && !!me && me.plan_info?.features?.[gate.feature] === false;
  const unlocks = locked && gate ? gatePlan(gate) : null;
  const price = usePlanPrice(unlocks === "basic" || unlocks === "pro" ? unlocks : null);
  const [own, setOwn] = useState(false);
  // LIVE6-020: a page with part of it on a plan was drawn with this note while its own figures loaded, and the page's own plan note,
  // arriving with them, then took it away: everything under it jumped up about 200px (layout shift 0.40 on IPOs, 0.21 on Net worth on a
  // phone). For such a page the note waits until the page's loading placeholders are gone, then shows only if the page has no note
  // of its own. A whole page on a plan shows it at once, as before.
  const [loading, setLoading] = useState(false);
  const slot = useLockSlot();           // the page's title draws it: the note goes under the title, on every page (RC7-003)
  // R38.1 (CI, LIVE6-020 at 390px: IPOs moved 0.14 with the toolbar 235px up): when the plan arrived after the title was drawn, the note
  // was painted for a frame with "loading" still false before this look ran and hid it. Looked before the browser paints, not after.
  useLayoutEffect(() => {
    setOwn(false);
    setLoading(false);
    if (!locked) return;
    const path = pathname.split(/[?#]/)[0].replace(/(.)\/$/, "$1");
    // LIVE20B-009: a page with no note of its own has nothing to wait for; Release 236: nor has one whose note was at the top on the last visit
    const partial = !gate?.whole && (keptNotePlace(path) ?? (BARE_PAGES.has(path) ? "top" : "own")) === "own";
    // a page that words each of its locks where it applies (Tax tools: Basic's dividend detail, Pro's amounts) says so with
    // data-plan-notes, so its tabs don't get the page's note on one tab and their own on another (DP2-012)
    const look = () => {
      const has = !!document.querySelector("main .plan-note:not(.page-lock), main [data-plan-notes]"), busy = !!document.querySelector(LOADING);
      setOwn(has);
      setLoading(partial && busy);
      if (has || (slot && !busy)) keepNotePlace(path, has ? "own" : "top");
    };
    look();
    const mo = new MutationObserver(look);
    const main = document.querySelector("main");
    if (main) mo.observe(main, { childList: true, subtree: true });
    return () => mo.disconnect();
    // Release 69 (CI, LIVE6-020 at 390px again): with the app drawn once /me is in (the data status first, LIVE11B-004), the plan is
    // known before the page mounts, so this look ran while the page was still "Opening…" and the title's slot arriving later painted the
    // note for a frame before the observer hid it: looked again, before paint, whenever the title's slot appears
  }, [locked, pathname, slot]);
  if (!locked || own || loading || !gate || !me) return null;
  // the page itself still opening (its title not drawn yet). LIVE19B-009: a whole page too: drawn at the top over the app's "Opening…", the
  // note was then taken away by the page's own (the scan's), a different message lower down (Free CLS 0.085). Every gated page has a title,
  // so the note waits for it and is drawn once, under it, or not at all when the page words its own
  if (!(slot && slot.isConnected)) return null;
  const plan = PLAN_NAME[gatePlan(gate)];
  const yours = PLAN_NAME[(me.plan ?? "free") as "free" | "basic" | "pro"] ?? "Free";
  const what = lockWhat(pathname, gate.feature);
  const hint = unlockHint(me.offer, CFG.CONTACT_EMAIL || EARLY_ACCESS_EMAIL, price);
  const note = (
    <Notice className="page-lock plan-note" label={`${plan} feature`} actions={<PlanActions source="lock" />}>
      <b><Lock />{gate.whole ? `This page is on the ${plan} plan.` : `Part of this page is on the ${plan} plan.`}</b>{" "}
      {lockWords(what, plan, yours, gate.whole)}{" "}
      {hint}
    </Notice>
  );
  return createPortal(note, slot);
}
