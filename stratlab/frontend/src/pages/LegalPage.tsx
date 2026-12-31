import { useEffect, useState, lazy, Suspense } from "react";
import { Link, useLocation } from "react-router-dom";
import { CFG } from "../lib/config";
import { publicGet } from "../lib/http";
import { LEGAL_PAGES } from "../components/LegalLinks";
import { PublicFrame } from "../components/PublicFrame";
import { ChoiceControl } from "../components/Tracking";
import { heldStartup } from "../lib/held";
import { DEFAULT_BUSINESS, inline, legalCards, legalRow, LEGAL_BLOCKS, LEGAL_UPDATED, type Block, type Business, type Tok } from "../content/legal";

/** The drawings of the rows that have one, in their own file: their coloured square is there from the first frame, and a policy page with none downloads nothing. */
const RowIcon = lazy(() => import("../components/pub/RowIcon").then((m) => ({ default: m.RowIcon })));
const MakerBlock = lazy(() => import("../components/MakerBlock"));

/** Who runs the site, from config.js, so the policies name the real business without a code change. */
const BUSINESS: Business = {
  name: CFG.BUSINESS_NAME || DEFAULT_BUSINESS.name,
  email: CFG.CONTACT_EMAIL || DEFAULT_BUSINESS.email,
  billing: CFG.BILLING_EMAIL || DEFAULT_BUSINESS.billing,
  privacy: CFG.PRIVACY_EMAIL || DEFAULT_BUSINESS.privacy,
  address: CFG.BUSINESS_ADDRESS || "",
  gstin: CFG.BUSINESS_GSTIN || "",
};

/** The pages the server draws (vercel.json sends them to the API): a plain link, a whole page load, not one of the app's routes. */
const SERVER_PAGE = /^\/(stocks|themes|blog|status)(\/|$)/;

/** One string of the policy text (content/legal.ts, also written into each page's HTML at build time) as React nodes. */
const Inline = ({ text }: { text: string }) => <Toks toks={inline(text, BUSINESS)} />;
const Toks = ({ toks }: { toks: Tok[] }) => (
  <>{toks.map((t, i) => t.t === "b" ? <b key={i}>{t.s}</b> : t.t === "code" ? <code key={i}>{t.s}</code>
    : t.t === "mail" ? <a key={i} className="link" href={`mailto:${t.to}`}>{t.s}</a>
    : t.t === "link" ? (SERVER_PAGE.test(t.to) ? <a key={i} className="link" href={t.to}>{t.s}</a> : <Link key={i} className="link" to={t.to}>{t.s}</Link>)
    : <span key={i}>{t.s}</span>)}</>
);

/** One line of a list: a page to open or a way to write in its own box with its drawing, or words with a check beside them on /about, under a thin line on a policy. */
function Line({ text, check }: { text: string; check: boolean }) {
  const r = legalRow(text, BUSINESS), icon = r.icon ?? (check && !/^\*\*[^*]+:\*\*/.test(text) ? "check" : null), tint = r.tint ?? "green";
  return <li data-kind={r.kind}>{icon && <i className="lg-ic" data-tint={tint} aria-hidden="true"><Suspense fallback={null}><RowIcon icon={icon} /></Suspense></i>}
    {r.head ? <div>{r.head.t === "b" ? <b>{r.head.s}</b> : <Toks toks={[r.head]} />}<span><Toks toks={r.rest} /></span></div> : <span><Toks toks={r.rest} /></span>}</li>;
}

const Blocks = ({ blocks, check }: { blocks: Block[]; check: boolean }) => (
  <>{blocks.map((b, i) => "h" in b ? null : "p" in b ? <p key={i} className={b.small ? "small muted" : undefined}><Inline text={b.p} /></p>
    : <ul key={i} className="lg-list">{b.ul.filter((li) => typeof li === "string" || BUSINESS[li.when]).map((li, j) => <Line key={j} text={typeof li === "string" ? li : li.text} check={check} />)}</ul>)}</>
);

function Policy({ blocks, check }: { blocks: Block[]; check: boolean }) {
  const { lead, cards } = legalCards(blocks);
  return (
    <>
      <Blocks blocks={lead} check={check} />
      <div className="lg-cards">{cards.map((c, i) => <section key={i} className="lg-card" data-half={c.half ? "" : undefined}>{c.h && <h2>{c.h}</h2>}<Blocks blocks={c.blocks} check={check} /></section>)}</div>
    </>
  );
}

/** The public policy pages. They open without signing in, as payment providers and app stores require. */
export function LegalPage() {
  const { pathname } = useLocation();
  // the seller's details set in Admin → Money → Invoices (legal name, address, business email), when the owner has set them
  const [, seen] = useState(0);
  const [loaded, setLoaded] = useState(false);      // the seller's details are shown once fetched (or the fetch failed), not the fallback first
  useEffect(() => {
    let live = true;
    publicGet<{ legal_name?: string; address?: string; email?: string }>("/public/business").then((b) => {
      if (!live) return;
      setLoaded(true);
      if (!b) return;
      if (b.legal_name) BUSINESS.name = b.legal_name;
      if (b.address && !CFG.BUSINESS_ADDRESS) BUSINESS.address = b.address;
      if (b.email) BUSINESS.email = b.email;
      seen((n) => n + 1);
    }).catch(() => { if (live) setLoaded(true); });
    const slow = window.setTimeout(() => { if (live) setLoaded(true); }, 3000);   // a slow answer never keeps the page empty
    return () => { live = false; window.clearTimeout(slow); };
  }, []);
  const page = LEGAL_PAGES.find((p) => p.path === pathname) ?? LEGAL_PAGES[0];
  // /about's text comes in its own file, so a policy page doesn't download it (the policy pages' JS budget, e2e/review-r5)
  const [about, setAbout] = useState<Block[] | null>(null);
  useEffect(() => {
    if (page.path !== "/about" || about) return;
    let live = true;
    import("../content/about").then((m) => { if (live) setAbout(m.ABOUT_BLOCKS); }).catch(() => { if (live) setAbout([]); });
    return () => { live = false; };
  }, [page.path, about]);
  const blocks = page.path === "/about" ? about : LEGAL_BLOCKS[page.path] ?? [];
  const ready = loaded && blocks != null;
  // ux124 (R-002: /about showed its prerendered words, then a near-empty "Loading…" page while its text file came, then the words again):
  // until the text is here the page keeps drawing the words the build wrote into its HTML, as the library and plans pages do
  const held = blocks == null ? heldStartup() : "";
  if (held) return <div className="held-words" data-held dangerouslySetInnerHTML={{ __html: held }} />;
  // the same frame as every other public page (header with the site's links and Sign in, the policies and the explore links at the
  // bottom), not a header of its own with four small links (PUB-1: the policies were the one public page with no way to the rest)
  return (
    <PublicFrame className="legal" foot={blocks != null}>
      <article className="legal-body stack">
        {/* not "Policies": the footer's row of the same links has that name, and two landmarks with one name can't be told apart (A11Y-2) */}
        <nav className="legal-tabs" aria-label="Policy pages">
          {LEGAL_PAGES.map((p) => <Link key={p.path} className="k-pagenav-a" to={p.path}
            aria-current={p.path === page.path ? "page" : undefined}>{p.title}</Link>)}
          <Link className="k-pagenav-a" to="/faq">Questions</Link>
        </nav>
        <h1 className="page-title">{page.title}</h1>
        <p className="small muted">Last updated {LEGAL_UPDATED[page.path]}</p>
        {/* laid out from the first frame and shown once the seller's details are in, so the page's height never changes when it
            appears (LIVE3-012: "Loading…" swapped for the whole policy moved the footer, CLS 0.14) */}
        <div className={ready ? "legal-text" : "legal-text legal-wait"} aria-hidden={ready ? undefined : true}><Policy blocks={blocks ?? []} check={page.path === "/about"} /></div>
        {ready && page.path === "/about" && <Suspense fallback={null}><MakerBlock /></Suspense>}{/* LIVE20B-010: who makes StratLab, once named in Admin */}
        {ready && page.path === "/privacy" && <ChoiceControl />}{/* ADS-1: the answer about ads and analytics, and a way to change it */}
      </article>
    </PublicFrame>
  );
}
