import { useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../lib/api";
import { useApp } from "../lib/app";
import { usePricing } from "../lib/currency";
import { aboutUsd, usdRate } from "../lib/usdAbout";
import { track } from "../lib/analytics";
import { fmtDate } from "../lib/format";
import { openCheckout, type OneTimeOrder } from "../lib/checkout";
import { deckPassLines, deckPassPrice, heldDeck, type DeckPassOffer, type HeldDeck } from "../lib/deckPass";
import { DECK_REFUND } from "../lib/refundWords";
import { inAndroidApp } from "../lib/androidApp";
import { refusedAsPaused, usePaused } from "../lib/payPause";
import { PayPausedButton, PaymentsPausedNotice } from "./PaymentsPaused";
import { Card, Dialog, Working } from "./kit";
import { goodPhone, phoneTyped } from "../lib/payPhone";
import { PayPhone } from "./PayPhone";

/* follow211 (owner, 23 Dec: "can do for 99"): one company's deck for one payment, for someone whose plan doesn't make it. Shown only where the
 * company deck is locked or the month's decks are used up, beside the plans, never instead of them; hidden while payments are off, while the
 * owner views as another plan, and in the Android app. Before anything is paid the server makes the four files from a version that passes
 * its checks; when it can't, it says why and no order is made. After paying, the page hands Checkout's answer to the server, which checks it
 * with Razorpay and opens the deck; the webhook does the same, whichever is first. While neither has, the page asks the server to look the
 * order up, and a tab closed after paying is made good on the next visit (DeckPassRecovery). */

type Step = "idle" | "checking" | "paying" | "waiting" | "late";
const ASK_EVERY = 6000, ASK_FOR = 90_000, CHECK_FOR = 4 * 60_000;
const pause = (ms: number) => new Promise<void>((r) => setTimeout(r, ms));

/** The offer for this person here, or null when there is nothing to buy. */
export function useDeckPass(region: string, symbol: string): DeckPassOffer | null {
  const { me, viewAs } = useApp();
  const { pricing } = usePricing();
  if (!pricing?.deck_pass || !me || viewAs || inAndroidApp() || heldDeck(me, region, symbol)) return null;
  return pricing.deck_pass;
}

function Offer({ region, symbol, name, source, onDone }: { region: "IN" | "US"; symbol: string; name: string; source: string; onDone?: () => void }) {
  const { notify, refreshMe } = useApp();
  const { pricing } = usePricing();
  const offer = useDeckPass(region, symbol);
  const [step, setStep] = useState<Step>("idle");
  const [note, setNote] = useState<string | null>(null);
  const paused = usePaused();
  const [noPhone, setNoPhone] = useState(false);
  const cashfree = pricing?.offer?.provider === "cashfree";
  const live = useRef(true);
  useEffect(() => { live.current = true; return () => { live.current = false; }; }, []);
  if (!offer) return null;
  const opened = async (h: HeldDeck) => {
    track("deck_pass_on", { region });
    await refreshMe();
    notify(`${name}'s deck is yours until ${fmtDate(h.until)}.`);
    onDone?.();
  };
  const lookUp = () => api<{ held: HeldDeck | null }>("/billing/deck-pass/check", { method: "POST", body: { region, symbol } });
  const settle = async (resp: unknown) => {
    setStep("waiting");
    try {
      const got = await api<{ held: HeldDeck }>("/billing/deck-pass/verify", { method: "POST", body: resp });
      if (got.held?.until) return await opened(got.held);
    } catch { /* not confirmed yet: looked up below, and the webhook may come first */ }
    const start = Date.now();
    while (live.current && Date.now() - start < ASK_FOR) {
      await pause(ASK_EVERY);
      try { const got = await lookUp(); if (got.held) return await opened(got.held); } catch { /* asked again */ }
    }
    if (live.current) setStep("late");
  };
  const again = async () => {
    setNote(null);
    try { const got = await lookUp(); if (got.held) await opened(got.held); else setNote("It isn't confirmed yet."); } catch (e) { setNote((e as Error).message); }
  };
  const buy = async () => {
    if (cashfree && !goodPhone(phoneTyped())) { setNoPhone(true); return; }
    track("deck_pass_clicked", { source, region });
    setStep("checking"); setNote(null);
    try {
      const start = Date.now();
      let r = await api<Response>("/billing/deck-pass/order", { method: "POST", body: { region, symbol, ...(cashfree ? { phone: goodPhone(phoneTyped()) } : {}) }, raw: true });
      while (r.status === 202) {
        const wait = Math.min(30, Math.max(3, Number((await r.json().catch(() => null))?.retry_after) || 10)) * 1000;
        if (!live.current) return;
        if (Date.now() - start + wait > CHECK_FOR) throw new Error(`${name}'s deck is still being made. Nothing was charged; try again in a few minutes.`);
        await pause(wait);
        r = await api<Response>("/billing/deck-pass/order", { method: "POST", body: { region, symbol, ...(cashfree ? { phone: goodPhone(phoneTyped()) } : {}) }, raw: true });
      }
      const order = await r.json() as OneTimeOrder;
      if (!live.current) return;
      setStep("paying");
      await openCheckout(order, "Company deck", {
        onPaid: (resp) => settle(resp),
        onClosed: () => { if (live.current) setStep((s) => (s === "paying" ? "idle" : s)); },
        onFailed: (why) => { if (live.current) { setStep("idle"); setNote(`Payment failed: ${why}`); } },
      });
    } catch (e) { if (live.current) { setStep("idle"); if (!refusedAsPaused(e)) setNote((e as Error).message); } }
  };
  const busy = step === "checking" || step === "paying";
  return (
    <div className="k-stack deck-pass" data-testid="deck-pass">
      <h3 className="k-sub">Or only this company, for one payment</h3>
      <p className="deck-pass-price" data-testid="deck-pass-price">{deckPassPrice(offer, aboutUsd(offer.price, usdRate(pricing)), !!pricing?.invoice?.gst)}</p>
      <ul className="k-list">{deckPassLines(name, offer.days).map((x) => <li key={x}>{x}</li>)}</ul>
      <p className="k-small k-muted">One payment; nothing renews. {DECK_REFUND} See <Link className="link" to="/refunds">refunds</Link>. We make the files first, so you only pay for a deck that is ready.</p>
      {step === "waiting" ? <Working small label="Confirming your payment and turning the deck on" />
        : step === "late" ? <>
          <p className="k-small" role="status">Your payment went through and the deck opens as soon as the payment is confirmed, here or the next time you open this page. Its receipt comes by email.</p>
          <div className="k-row"><button type="button" className="btn outline" onClick={() => void again()}>Check again</button></div></>
        : step === "checking" ? <Working small label={`Checking that ${name}'s deck is ready, before anything is paid`} />
        : paused ? <><PaymentsPausedNotice /><div className="k-row"><PayPausedButton /></div></>
        : <>{cashfree && <PayPhone missing={noPhone} />}<div className="k-row"><button type="button" className="btn outline" disabled={busy} onClick={() => void buy()} data-testid="deck-pass-buy">{step === "paying" ? "Opening…" : `Buy this deck for ₹${offer.price}`}</button></div></>}
      {note && <p className="k-small" role="status" data-testid="deck-pass-note">{note}</p>}
    </div>
  );
}

/** Under a page's own "limit reached" note: the offer in a card of its own. Nothing when there is nothing to buy. */
export function DeckPassCard(p: { region: "IN" | "US"; symbol: string; name: string; source: string; onDone?: () => void }) {
  return useDeckPass(p.region, p.symbol) ? <Card label="This company's deck" testId="deck-pass-card"><Offer {...p} /></Card> : null;
}

/** What a locked (or used up) company deck opens: why, the plans first, then this one company. */
export function DeckPassDialog({ why, onClose, ...p }: { region: "IN" | "US"; symbol: string; name: string; source: string; why: string; onClose: () => void }) {
  return (
    <Dialog title={`${p.name}: slide deck`} onClose={onClose}>
      <div className="k-stack" data-testid="deck-pass-dialog">
        <p className="k-small">{why}</p>
        <div className="k-row"><Link className="btn" to="/plans" data-autofocus>See plans</Link></div>
        <Offer {...p} onDone={onClose} />
      </div>
    </Dialog>
  );
}

/** Beside the downloads while a pass runs: until when. */
export function DeckPassHeld({ region, symbol }: { region: string; symbol: string }) {
  const { me } = useApp();
  const h = heldDeck(me, region, symbol);
  return h ? <span className="k-small k-muted" data-testid="deck-pass-held">Bought: yours until {fmtDate(h.until)}</span> : null;
}

/** On a company's pages: an order made lately and never settled (the tab was closed after paying) is looked up once, and the deck opens. */
export function DeckPassRecovery({ region, symbol, onDone }: { region: string; symbol: string; onDone?: () => void }) {
  const { me, notify, refreshMe } = useApp();
  const due = !!me?.deck_orders?.some((o) => o.region === region && o.symbol === symbol.toUpperCase()) && !heldDeck(me, region, symbol);
  const asked = useRef("");
  useEffect(() => {
    if (!due || asked.current === `${region}:${symbol}`) return;
    asked.current = `${region}:${symbol}`;
    api<{ held: HeldDeck | null }>("/billing/deck-pass/check", { method: "POST", body: { region, symbol } }).then(async (got) => {
      if (!got.held) return;
      await refreshMe();
      notify(`${got.held.name}'s deck is yours until ${fmtDate(got.held.until)}.`);
      onDone?.();
    }).catch(() => undefined);
  }, [due, region, symbol]);    // eslint-disable-line react-hooks/exhaustive-deps
  return null;
}
