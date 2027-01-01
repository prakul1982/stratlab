import { useEffect, useState } from "react";
import { CANCEL_NOTE as RENEWS_NOTE, DATA_LINE, ONE_PAYMENT_NOTE, TRUST_LINE } from "../content/trust";
import { PayPhone } from "../components/PayPhone";
import { openCheckout, type OneTimeOrder } from "../lib/checkout";
import { ONE_TIME_LINE, oneTimePlans } from "../lib/offerCore";
import { goodPhone, phoneTyped } from "../lib/payPhone";
import { useSettleOrder } from "../lib/settleOrder";
import { changeDay, graceLine } from "../lib/freeChange";
import { AccountWait } from "../components/AccountWait";
import { Badge, Card, CardHead, ConfirmDialog, Disclosure, FieldGroup, FormGrid, Notice, PageHeader, Seg } from "../components/kit";
import { Link } from "react-router-dom";
import { CalmHead } from "../components/viz/Calm";
import { LegalLinks } from "../components/LegalLinks";
import { api, loadRazorpay } from "../lib/api";
import { useApp } from "../lib/app";
import { usePlansLeave } from "../lib/exitSurvey";
import { dateOnly } from "../lib/format";
import { aboutUsd, usdCheckoutOn, usdNote, usePriceCur, usePricing } from "../lib/currency";
import { cardPrice, checkoutCur, dollarText, freePrice, usdPricesNote, usdRowOf } from "../lib/priceCurrency";
import { CurrencySwitch } from "../components/CurrencySwitch";
import { PromoCountdown } from "../components/PromoCountdown";
import { PlanCompare } from "../components/PlanCompare";
import { SampleDeckLink, SampleDeckPageLink } from "../components/SampleDeck";
import { PlanInterestButton } from "../components/PlanInterest";
import { StudentApply } from "../components/StudentApply";
import { TaxPassCard } from "../components/TaxPass";
import { PayPausedButton, PaymentsPausedNotice } from "../components/PaymentsPaused";
import { usePaused } from "../lib/payPause";
import { foundingOf, foundingPrice } from "../lib/founding";
import { SeparateTools } from "../components/SeparateTools";
import { SetBox, SetBoxes } from "../components/SetBox";
import { IconSquare, Tag, type IconName, type Tint } from "../components/kit/blocks";
import { User } from "../components/Icons";
import "./plans.css";
import { track } from "../lib/analytics";
import { inAndroidApp, MANAGE_LINE } from "../lib/androidApp";
import { PRO_WHO } from "../lib/planCore";
import { LIMITS, PRICE, WHO, type Limits, type PlanId } from "../lib/plans";
import { KEY } from "../lib/planKeys";
import { readViewAs } from "../lib/viewAs";
import { canBuy, checkoutDescription, finePrint, paymentWindowLine, pricingIntro, rupeeCharge, switchEndsNote, viewingPlansNote, YEARLY_LABEL, YEARLY_LABEL_USD, YEARLY_SHORT, yearlySaving } from "../lib/offer";

const LOOK: Record<PlanId, [IconName, Tint]> = { free: ["compass", "green"], basic: ["list", "gold"], pro: ["star", "blue"] };
const planName = (p: PlanId) => ({ free: "Free", basic: "Basic", pro: "Pro" }[p]);

export function PlansPage() {
  const { me, session, ready, fail, notify, refreshMe, viewAs: viewAsMe } = useApp();
  // "View as" from /me once it has answered, and from this device's own choice before then: the page draws the buy
  // buttons from the public prices while /me is still on its way, and they must already be off (R7M-010, again in R8)
  const viewAs = me ? viewAsMe : readViewAs();
  // feat207cal: a signed-in Free account that looks at the plans for a while and leaves without starting a checkout is asked, once in 30 days
  // on this device, what stopped them (lib/exitSurvey.ts; the card is the app frame's, after the next page opens)
  // (not while payments are paused: what stopped them is known)
  const paused = usePaused();
  const buying = usePlansLeave(paused ? null : me);
  const [busy, setBusy] = useState<string | null>(null);
  // rupees with "about $" beside each price (item 34), or US dollars on the "Prices in" switch (owner, 16 Nov): dollars for the US
  // region until the visitor picks, and a dollar price that checkout still charges in rupees says the rupee amount beside it
  const { pricing, rate, status: pricingStatus } = usePricing();
  const pc = usePriceCur();
  const usd = usdRowOf(pricing), cur = usd ? pc.cur : "INR", usdOn = usdCheckoutOn();
  // one answer for what's on sale today (plans.offer_state): /me's, else the public one the landing page reads
  const offer = me?.offer ?? pricing?.offer ?? null;
  // Release 266: with Cashfree a plan is one payment for a month or a year, and the payer's mobile number is asked for
  const oneTime = oneTimePlans(offer), CANCEL_NOTE = oneTime ? ONE_PAYMENT_NOTE : RENEWS_NOTE;
  const [noPhone, setNoPhone] = useState(false);
  useSettleOrder();
  const billing = offer ? canBuy(offer) : me?.billing_enabled !== false;
  const yearlyOk = offer ? offer.yearly : !!me?.yearly_enabled;
  const intro = pricingIntro(offer, LIMITS.pro, "app");
  // LIVE20B-003 (auto105): Yearly first while the founding-member prices run, until the person picks
  const [yearPick, setYearly] = useState<boolean | null>(null);
  const yearly = yearPick ?? !!foundingOf(offer);
  const period = yearly && yearlyOk ? "year" : "month";
  const paid = me?.paid_plan ?? me?.plan;   // me.plan is Pro for everyone during the launch offer
  // LIVE10A-003: a Free account in its grace still has its earlier decks: the line under the cards says so ("1 a month until 27 Nov")
  const deckRow = me?.free_change?.rows.find((r) => r.key === "decks_per_month" && (r.before ?? 0) > 0 && r.before !== r.after);
  const deckGrace = deckRow && me?.free_change ? `${deckRow.before} a month until ${changeDay(me.free_change.on).replace(/ \d{4}$/, "")}` : null;
  // GST is spoken of only while the invoices carry it (the seller's GSTIN is set in Admin → Money): an invoice with no GSTIN
  // says the supplier isn't registered and charges none, so "incl. GST" and "a GST invoice" would contradict it (R7M-001)
  const gst = pricing?.invoice?.gst === true;
  const rupees = (p: PlanId, per: string) => {
    const sp = me?.plans?.[p];
    return sp ? (per === "year" ? sp.price_year : sp.price) : PRICE[p][per === "year" ? 1 : 0];
  };
  // price102 (owner, 28 Nov, GTM P1/P3): the founding-member yearly prices while the server says they run, and an approved student's Basic
  // yearly price. Both are yearly and charged in rupees only, as checkout charges them (backend offers.checkout_plan)
  const founding = foundingOf(offer);
  const studentPrice = me?.student?.price ?? null;
  const offerFor = (p: PlanId, per: string): "founding" | "student" | null => {
    if (p === "free" || per !== "year" || checkoutCur(cur, usd, "year", usdOn) !== "INR") return null;
    if (p === "basic" && studentPrice) return "student";
    return foundingPrice(founding, p) != null ? "founding" : null;
  };
  /** What the card is charged in rupees: the offer's price when one applies, else the plan's. */
  const charge = (p: PlanId, per: string) => {
    const o = offerFor(p, per);
    return o === "student" && studentPrice ? studentPrice : o === "founding" ? foundingPrice(founding, p) ?? rupees(p, per) : rupees(p, per);
  };
  /** A paid card's price in the currency shown (lib/priceCurrency): the main price, the line beside it, and what the card is charged. */
  const paidPrice = (p: "basic" | "pro", per: string) =>
    cardPrice({ plan: p, period: per === "year" ? "year" : "month", cur, inr: charge(p, per), usd, checkoutOn: usdOn, aboutUsd: (v) => aboutUsd(v, rate) });
  /** A card's price: Free is "₹0" (or "$0"), with nothing beside it. */
  const priceOf = (p: PlanId, per: string) => {
    if (p === "free") return { shown: freePrice(cur, usd), inr: false, about: null };
    const c = paidPrice(p, per);
    // the switch over the cards shows StratLab's own dollar prices, so with rupees chosen a card says rupees alone (30 Dec 2026)
    // price102: beside an offer's rupee price, its own dollar figure ("about $57"), not the standard plan's US price
    return { shown: c.shown, inr: c.chargedCur === "INR", about: offerFor(p, per) && !c.usdShown ? aboutUsd(charge(p, per), rate) : usd && !c.usdShown ? null : c.about };
  };
  /** What a year saves against twelve months, in the currency shown (rupees with their dollar figure). */
  const savingOf = (p: "basic" | "pro") => {
    if (paidPrice(p, "year").usdShown && usd) { const s = yearlySaving(usd[p], usd[`${p}_year`]); return s == null ? null : dollarText(s); }
    const save = yearlySaving(rupees(p, "month"), charge(p, "year"));
    return save == null ? null : `₹${save.toLocaleString("en-IN")} (${aboutUsd(save, rate)})`;
  };

  const subscribe = async (plan: "basic" | "pro") => {
    track("upgrade clicked", { plan, period, source: "plans" });
    buying();
    setBusy(plan);
    try {
      // the rupee plan, as before, unless dollar checkout is switched on and the server has the USD plans for this period (lib/priceCurrency)
      const currency = checkoutCur(cur, usd, period, usdOn);
      // price102: the offer this page showed (null: the standard price); the server refuses with 409 when checkout would charge another
      const d = await api<{ subscription_id: string; key_id: string; email: string; currency: string } & Partial<OneTimeOrder>>("/billing/subscribe", { method: "POST",
        ...(oneTime ? { body: { plan, period, currency, offer: offerFor(plan, period), phone: goodPhone(phoneTyped()) } } : { body: { plan, period, currency, offer: offerFor(plan, period) } }) });
      // the server charges another currency than the one this page confirmed (its USD plans changed meanwhile): no payment window
      // with an amount the page didn't show
      if (d.currency && d.currency !== currency) { notify("The prices changed just now. Check the amount on the plan again, then subscribe."); setBusy(null); return; }
      // "checkout started" is the server's now (POST /billing/subscribe, conv101 T3); closing the window or a failed payment is told to it here
      const told = (event: "dismissed" | "failed") => { void api("/billing/checkout-event", { method: "POST", body: { event, plan, period } }).catch(() => undefined); };
      if (d.provider === "cashfree") {
        await openCheckout(d as OneTimeOrder, planName(plan), {
          onPaid: async () => {
            try {
              const r = await api<{ paid: boolean }>("/billing/order/settle", { method: "POST", body: { order_id: d.order_id } });
              await refreshMe();
              notify(r.paid ? `You're on ${planName(plan)} now.` : "Nothing was paid yet. If money left your account, the plan turns on within a few minutes.");
            } catch (e) { fail(e); } finally { setBusy(null); }
          },
          onClosed: () => { told("dismissed"); setBusy(null); },
          onFailed: (why) => { told("failed"); notify(`Payment failed: ${why}`); setBusy(null); },
        });
        return;
      }
      await loadRazorpay();
      const rz = new window.Razorpay({
        // the payment window's name carries the plan and the period (R6V-009)
        key: d.key_id, subscription_id: d.subscription_id, name: `StratLab · ${planName(plan)}, ${period === "year" ? "yearly" : "monthly"}`,
        notes: { plan, period },
        description: checkoutDescription(plan === "pro" ? "Pro" : "Basic", period),
        prefill: { email: d.email || "" }, theme: { color: "#1D1B17" },
        handler: async (resp: unknown) => {
          try { await api("/billing/verify", { method: "POST", body: resp }); await refreshMe(); notify(`You're on ${plan === "pro" ? "Pro" : "Basic"} now.`); }
          catch (e) { fail(e); }
          finally { setBusy(null); }
        },
        modal: { ondismiss: () => { told("dismissed"); setBusy(null); } },
      });
      rz.on("payment.failed", (r: { error: { description: string } }) => { told("failed"); notify(`Payment failed: ${r.error.description}`); setBusy(null); });
      rz.open();
    } catch (e) {
      // price102: the founding price ended (or another price applies now) between this page and the checkout: say so, and show the new price
      if ((e as { status?: number })?.status === 409) { notify((e as Error).message); void refreshMe(); setBusy(null); return; }
      fail(e); setBusy(null);
    }
  };

  const [switching, setSwitching] = useState<"basic" | "pro" | null>(null);
  // LIVE16B-001: the plan picked on a plan card before signing in (/plans?plan=basic, kept through Google or the email code): its card is
  // marked and brought into view once the account has answered
  const picked = new URLSearchParams(location.search).get("plan");
  useEffect(() => {
    if (me && (picked === "basic" || picked === "pro")) document.querySelector(`[data-testid="plan-card-${picked}"]`)?.scrollIntoView({ block: "center" });
  }, [!!me, picked]);     // eslint-disable-line react-hooks/exhaustive-deps
  // every purchase is confirmed on this page first, with the plan, the period, the amount charged and the renewal (R6V-009)
  const ask = (plan: "basic" | "pro") => setSwitching(plan);
  const given = !!me?.billing?.given_by_owner;
  const RANK: Record<PlanId, number> = { free: 0, basic: 1, pro: 2 };
  /** What the card is charged, in words: "₹699 incl. 18% GST (about $8), every month"; with dollars shown and rupees charged,
   * "₹699 (shown as $8; charged in rupees), every month"; with dollars charged, "$8, every month". */
  const chargeWords = (p: "basic" | "pro") => {
    const c = paidPrice(p, period);
    if (c.chargedCur === "USD") return `${c.charged}, every ${period}`;
    const o = offerFor(p, period);
    return `${rupeeCharge(charge(p, period), gst)} (${c.usdShown ? `shown as ${c.shown}; charged in rupees` : aboutUsd(charge(p, period), rate)}), every ${period}`
      + (o === "founding" ? ", at the founding-member price for as long as you renew" : o === "student" ? ", at the student price" : "");
  };

  /** The amount charged, alone, for the dialog's button (LIVE1B-079: "Continue to payment" did not say what it would charge). */
  const chargeAmount = (p: "basic" | "pro") => { const c = paidPrice(p, period); return c.chargedCur === "USD" ? c.charged : rupeeCharge(charge(p, period), gst); };

  /** A card's one button. A plan you have, or one a higher plan you have includes, says so on a quiet button that can't be pressed;
   * the others buy it. */
  const action = (p: PlanId, cur: boolean) => {
    const has = paid && RANK[p] <= RANK[paid as PlanId];
    if (cur && me?.billing?.pay_again && billing && !paused && !viewAs) return <button className="btn k-plan-btn" disabled={!!busy} onClick={() => ask(p as "basic" | "pro")} data-testid="plan-again">{busy === p ? "Opening checkout…" : "Add more time"}</button>;
    if (cur) return <Link className="btn outline k-plan-btn" to="/account">Manage in Account</Link>;
    // the current plan isn't known until /me answers: no "Upgrade to Pro" for a Pro reader meanwhile
    if (!me) return <button className="btn outline k-plan-btn" disabled>Checking your plan…</button>;
    // Free is in every plan; a plan the owner gave already includes everything below it: nothing to buy there (R6V-009)
    if (p === "free" || (given && has)) return <button className="btn outline k-plan-btn" disabled data-testid="plan-included">Included in your {planName((paid ?? "free") as PlanId)} plan</button>;
    if (!billing) return <button className="btn outline k-plan-btn" disabled>Opens soon</button>;
    if (paused) return <PayPausedButton className="k-plan-btn" />;
    return (
      <button className={`btn k-plan-btn ${p === "pro" ? "" : "outline"}`} disabled={!!busy || !!viewAs} onClick={() => ask(p as "basic" | "pro")}
        title={viewAs ? viewingPlansNote(planName(viewAs)) : undefined} aria-describedby={viewAs ? "plans-viewas" : undefined}>
        {busy === p ? "Opening checkout…" : paid === "pro" && p === "basic" ? "Switch to Basic" : `Upgrade to ${planName(p)}`}
        {viewAs && <span className="k-small"> (off while viewing as {planName(viewAs)})</span>}</button>
    );
  };

  // feat112: in the Android app nothing is sold (Google Play's payments policy): no prices, no buttons, no link to the payment page
  if (inAndroidApp()) return (
    <div className="k-page" data-testid="plans-android">
      <PageHeader eyebrow="Account · Plan" title="Your plan" actions={<Link to="/account" className="btn quiet sm">← Account</Link>} />
      <Notice label="Plans">{MANAGE_LINE}. {me ? `You are on the ${planName((paid ?? "free") as PlanId)} plan.` : ""}</Notice>
    </div>
  );
  // signed in: hold until the account has answered, so the signed-out page is never drawn for someone who is signed in
  if (!ready || (session && !me)) return <div className="k-page"><PageHeader eyebrow="Account · Plans" title="Plans" /><Card label="Loading plans"><AccountWait label="Loading plans" /></Card></div>;
  return (
    <div className="k-page">
      <CalmHead eyebrow="Account · Plans" title="Plans" lede={intro.lede}><Link to="/account" className="btn outline"><User size={16} />Account</Link></CalmHead>
      <PromoCountdown plansLink={false} />
      <PaymentsPausedNotice />
      {!billing && me && (
        // the line above already says Basic and Pro aren't on sale yet: this box only offers the way to hear when they are (VR3-012)
        <Notice label="Paid plans aren't on sale yet" actions={<PlanInterestButton source="plans" />}>
          Press the button and we'll tell you the day they open.
        </Notice>
      )}
      {/* LIVE15B-012 / LIVE16B: the "Prices in" switch holds its place while the public prices are on their way, so the plan cards under it
          never move down when they come (phone CLS 0.045-0.050) */}
      {((billing && yearlyOk) || usd || pricingStatus === "loading") && (
        <div className="k-plan-opts"><FormGrid label="Price options">
          {billing && yearlyOk && <FieldGroup label="Billed">
            <Seg label="Billing period" value={yearly ? "year" : "month"} onChange={(v) => setYearly(v === "year")}
              options={[{ value: "month", label: "Monthly" }, { value: "year", label: cur === "USD" ? YEARLY_LABEL_USD : YEARLY_LABEL, short: YEARLY_SHORT }]} />
            {founding?.badge && <span data-testid="founding-badge"><Badge tone="ok" dot={false}>{founding.badge}</Badge></span>}
          </FieldGroup>}
          {(usd || pricingStatus === "loading") && <FieldGroup label="Prices in"><CurrencySwitch cur={cur} auto={pc.auto} onChange={pc.choose} /></FieldGroup>}
        </FormGrid>
          {/* the terms stand beside each button that buys; where no card has one (a Pro reader), they are said here */}
          {me && paid === "pro" && billing && <p className="pl-terms">{CANCEL_NOTE}</p>}</div>
      )}
      {/* price102 (GTM P1): the founding-member prices, said once above the cards with the deadline and the seats; the yearly cards show them */}
      {founding && billing && (
        <div data-testid="founding-banner"><Notice label="Founding-member price" top={false} actions={!yearly && yearlyOk ? <button type="button" className="btn sm" onClick={() => setYearly(true)}>See yearly prices</button> : undefined}>
          {founding.line}{founding.places ? ` ${founding.places}.` : ""}
          {cur === "USD" && founding.inr_only ? ` ${founding.inr_only} In US dollars that is ${aboutUsd(founding.prices.pro, rate)}.` : ""}
        </Notice></div>
      )}
      {viewAs && billing && <div id="plans-viewas" data-testid="plans-viewas"><Notice tone="warn" role="status">{viewingPlansNote(planName(viewAs))}</Notice></div>}
      <div className="k-plans">
        {(["free", "basic", "pro"] as const).map((p) => {
          const cur = paid === p;
          const price = priceOf(p, period);
          return (
            <Card key={p} className={`k-plan${p === "pro" ? " pro" : ""}${cur ? " own" : ""}${picked === p ? " picked" : ""}`} testId={`plan-card-${p}`}>
              <div className="pl-head">
                <IconSquare icon={LOOK[p][0]} tint={LOOK[p][1]} />
                <div className="k-stack tight"><h2 className="k-card-title">{planName(p)}</h2>
                  <span className="k-small k-muted">{WHO[p]}</span></div>
                {cur && <Tag tint="blue">Your plan</Tag>}
              </div>
              <div className="k-stack tight">
                <div className="k-plan-price">{price.shown}<span>{p === "free" ? " always" : ` / ${period}`}</span>
                  {/* price102: the yearly price it replaces, struck through, beside an offer's price shown in rupees */}
                  {offerFor(p, period) && !paidPrice(p as "basic" | "pro", period).usdShown && <s className="k-plan-was" data-testid={`was-${p}`} aria-label={`was ₹${rupees(p, period).toLocaleString("en-IN")}`}>₹{rupees(p, period).toLocaleString("en-IN")}</s>}</div>
                {price.about && <span className="k-note" data-testid={`about-${p}`}>{price.about}</span>}
                {offerFor(p, period) === "founding" && founding && p !== "free" && <span className="k-note k-plan-offer" data-testid={`founding-${p}`}>{founding.card?.[p] ?? founding.note[p]}</span>}
                {offerFor(p, period) === "student" && <span className="k-note k-plan-offer" data-testid={`student-${p}`}>Your approved student price, yearly.</span>}
                {price.inr && gst && <span className="k-note">incl. GST</span>}
                {period === "year" && p !== "free" && savingOf(p) && <span className="k-note">Saves {savingOf(p)} a year against paying monthly</span>}
              </div>
              {/* R11 (owner, 5 Nov: "bad UI"): five short lines, the plan's main points, and one button at the foot; the cards are level (styles.css
                  .k-plans), and every limit and feature is in the comparison table under them, so nothing is folded inside a card */}
              <div className="k-plan-body">
                <ul className="k-plan-list">{KEY[p].map((f) => <li key={f}><span aria-hidden="true">✓</span>{f}</li>)}</ul>
                {p === "free" && cur && me?.free_change && <p className="k-note" data-testid="plan-grace">{graceLine(me.free_change)} <Link className="link" to="/account#free-change">See what changes</Link></p>}
                {picked === p && p !== "free" && !cur && <p className="k-note" data-testid="plan-picked">The plan you picked before signing in.</p>}
                {/* conv101 (P7): the Cancellation page's terms beside the button that buys, above it, so the three buttons stand level */}
                {p !== "free" && !cur && billing && !paused && me && <p className="k-note" data-testid={`cancel-note-${p}`}>{CANCEL_NOTE}</p>}
                {action(p, cur)}
              </div>
            </Card>
          );
        })}
      </div>
      {/* pass146: the tax tools for one payment, for someone who doesn't want a plan */}
      {billing && <TaxPassCard source="plans" />}
      {me && paid !== "free" && me.billing.renews_or_ends && (
        <p className="k-small k-muted">{me.billing.cancel_at_period_end ? "Ends" : "Renews"} on {dateOnly(me.billing.renews_or_ends)}.</p>
      )}
      <PlanCompare plans={me?.plans as Record<string, Partial<Limits>> | undefined} grace={me?.free_change} own={me ? (paid as PlanId | undefined) : undefined} />
      {/* auto105: what the same coverage costs from separate tools (public list prices with sources), beside Pro's yearly price */}
      {(founding?.prices.pro ?? rupees("pro", "year")) > 0 && <SeparateTools proYear={founding?.prices.pro ?? rupees("pro", "year")} founding={!!founding} />}
      <Card label="Good to know">
        <CardHead title="Good to know" />
        <SetBoxes n={billing ? 3 : 2} label="Good to know">
          {billing && <SetBox icon="person" tint="purple" name="Students" line="Basic at a student price"><StudentApply /></SetBox>}
          {/* FREE-TIER: one real theme deck to download, so a Free reader or a visitor sees what one holds.
              price102 (GTM P2): Free makes one theme deck a month as a marked PDF; the sample deck shows what one holds */}
          <SetBox icon="doc" tint="blue" name="See a deck first" line="A real one, as it was made">
            <p data-testid="sample-deck-line">Free makes one theme deck a month as a PDF, marked "Made with StratLab"; Basic and Pro make more, of a company or a theme, as PDF or PowerPoint{deckGrace ? ` (your Free account keeps ${deckGrace})` : ""}. <SampleDeckLink label="Download a sample deck" /><SampleDeckPageLink /></p>
          </SetBox>
          <SetBox icon="wallet" tint="green" name="Who Pro is for" line="F&O, tax and daily testing"><p data-testid="pro-who">For {PRO_WHO}</p></SetBox>
        </SetBoxes>
      {/* the small print, short and in one place (R11, owner 5 Nov: a wall of small print under the table) */}
      <Disclosure summary="How pricing works: GST, renewal, refunds, India pricing" testId="pricing-notes">
      <ul className="k-fineprint" aria-label="The small print">
        {billing ? (
          <>
            <li>{gst ? "Rupee prices include 18% GST, and every payment gets a GST invoice in Account." : "The price shown is all you pay: no GST is added. Every payment gets an invoice in Account."}</li>
            {/* LIVE20B-004 (auto105): the standard yearly prices are the regular ones after the founding offer */}
            {founding?.regular && <li data-testid="regular-yearly">{founding.regular}{cur === "USD" && founding.inr_only ? ` ${founding.inr_only}` : ""}</li>}
            <li>{oneTime ? ONE_TIME_LINE : "Paid plans renew each month or year until you cancel, any time from Account."} By subscribing you agree to the <Link className="link" to="/terms">terms</Link> and the <Link className="link" to="/refunds">cancellation and refund policy</Link>.</li>
          </>
        ) : finePrint(offer, { currency: "INR", inRupees: false, inRupeesYear: false,
          charged: { basic: `₹${rupees("basic", "month").toLocaleString("en-IN")}`, pro: `₹${rupees("pro", "month").toLocaleString("en-IN")}` }, gst }).map((t) => <li key={t}>{t}</li>)}
        <li data-testid="usd-note">{cur === "USD" && usd ? usdPricesNote(usd, period, usdOn) : usdNote(rate, pricing?.usd_inr?.fallback, usd)}</li>
      </ul>
      </Disclosure>
        <p className="k-small k-muted" data-testid="plans-trust">{TRUST_LINE} {DATA_LINE}</p>
        <p className="k-small k-muted" data-testid="sebi-line">StratLab is a research and paper trading tool: it never places a real order and gives no investment advice, and past results don't predict future returns.</p>
      </Card>
      <LegalLinks blog />
      {switching && !paused && (
        <ConfirmDialog title={paid === switching ? `Add more time on ${planName(switching)}?` : paid !== "free" && me ? `Switch to ${planName(switching)}?` : `Subscribe to ${planName(switching)}?`}
          confirmLabel={`Continue to payment · ${chargeAmount(switching)}`} danger={false}
          onClose={() => setSwitching(null)} onConfirm={() => { if (oneTime && !goodPhone(phoneTyped())) { setNoPhone(true); return; } const p = switching; setSwitching(null); void subscribe(p); }}>
          <span data-testid="plan-confirm">
            {oneTime ? <>{planName(switching)} plan for one {period}: {chargeWords(switching).replace(`, every ${period}`, "")}. It is one payment: nothing renews, and {paid === switching ? `the ${period} is added to the time you have left` : "the plan ends by itself on its date"}.</>
              : <>{planName(switching)} plan, billed {period === "year" ? "yearly" : "monthly"}: {chargeWords(switching)}. It renews automatically
            each {period} until you cancel, any time from Account. {paymentWindowLine(planName(switching), period, checkoutCur(cur, usd, period, usdOn))}</>}
            {oneTime && paid === switching ? "" : paid !== "free" && me && !given ? ` ${switchEndsNote(planName(paid as PlanId))}` : ""}
          </span>
          {oneTime && <PayPhone missing={noPhone} />}
        </ConfirmDialog>
      )}
    </div>
  );
}
