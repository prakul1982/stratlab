import { useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { api, ApiError } from "../lib/api";
import { eyebrowOf } from "../lib/eyebrow";
import { ChangeText, isQuarterEnd, quarterEnd, shares, type HolderChange } from "../components/NamedHolders";
import { useRegion, type Region } from "../lib/research";
import { RegionSwitch } from "../components/Research";
import { asOf, ET, fmtDate, safeHref, dateOnceIn } from "../lib/format";
import { LockedPreview } from "../components/LockedPreview";
import { useAutoPages } from "../lib/autoPages";
import { useApp } from "../lib/app";
import { Badge, Card, CardHead, DataTable, Disclosure, EmptyState, ErrorState, Field, FieldGroup, FormActions, FormGrid, PageHeader, PlanNote, Seg, Skeleton, StockPicker, Suggest, type SuggestItem } from "../components/kit";

/* Named holders across companies: search a name in every company's latest shareholding pattern (holders above 1%),
 * pick the spellings that are the same holder, see each company alphabetically with the change since the quarter
 * before, and follow the holder for a message when a new quarter's filing changes their list. Facts as filed: nobody
 * is ranked or called anything. Names are suggested as you type, from the same search the Search button runs. */

interface NameGroup { label: string; companies: number; names: { key: string; name: string; companies: number }[] }
interface Follow { id: string; label: string; names: string[]; created_at: string }
interface Coverage { companies: number; latest_quarter: string | null; queued: number }
interface SearchAnswer { q: string; groups: NameGroup[]; coverage: Coverage; follows: Follow[]; note: string; popular?: { label: string; companies: number }[] }
interface HoldingRow {
  symbol: string; company: string; quarter: string; prev_quarter: string | null; filed: string | null; url: string | null; names: string[];
  kind: string; group: string; shares: number | null; pct: number | null; prev_shares: number | null; prev_pct: number | null;
  change: HolderChange; pct_change: number | null;
  /** filed under another name than the quarter before (LIC as "LICI ULIP-GROWTH FUND"): the same holder, not gone (DF-016) */
  renamed?: boolean; prev_names?: string[];
}
interface Holdings { rows: HoldingRow[]; count: number; dropped: number; new: number; renamed?: number; keys: string[]; coverage: Coverage; note: string }

const SHOW = [{ value: "held", label: "Held now" }, { value: "all", label: "With dropped" }];
const companies = (n: number) => `${n} compan${n === 1 ? "y" : "ies"}`;

/** Names that match what is typed: each group of spellings that look like one holder, with how many companies name it. */
async function holderNames(q: string): Promise<SuggestItem[]> {
  const a = await api<SearchAnswer>(`/invest/holders?q=${encodeURIComponent(q)}`);
  return a.groups.map((g) => ({ key: g.label, label: g.label, note: `${companies(g.companies)}${g.names.length > 1 ? ` · ${g.names.length} spellings` : ""}` }));
}

/** Named holders: India's (every company's shareholding pattern) or the US's (13D and 13G filings above 5%). */
export function HoldersPage() {
  const [region, setRegion] = useRegion();
  const toolbar = <div className="k-toolbar"><RegionSwitch region={region} setRegion={setRegion} /></div>;
  return region === "US" ? <UsHolders toolbar={toolbar} /> : <IndiaHolders toolbar={toolbar} />;
}

function IndiaHolders({ toolbar }: { toolbar: React.ReactNode }) {
  const [params, setParams] = useSearchParams();
  const q = params.get("q") ?? "";
  const [text, setText] = useState(q);
  const [ans, setAns] = useState<SearchAnswer | null>(null);
  const [error, setError] = useState<string | null>(null);
  // the search's own first read failed (not a later action): Try again reads it, where Dismiss would leave a page with nothing on it (RC6-006)
  const [readFailed, setReadFailed] = useState(false);
  const [tries, setTries] = useState(0);
  const [locked, setLocked] = useState(false);
  const [busy, setBusy] = useState(false);
  const [group, setGroup] = useState<NameGroup | null>(null);
  const [picked, setPicked] = useState<string[]>([]);
  const [hold, setHold] = useState<Holdings | null>(null);
  const [show, setShow] = useState("all");
  const [follows, setFollows] = useState<Follow[]>([]);
  // feat108: opened from a public investor page (/investors/in/<slug>): that person's spellings, and following asks for every new filing
  const investor = params.get("investor") ?? "";
  const [fromPage, setFromPage] = useState<string | null>(null);
  // the plan says it's locked: nothing is asked that the server would refuse (DP1-019)
  const { me } = useApp();
  const off = me?.plan_info.features?.holders === false;

  useEffect(() => {
    if (!investor || off || !me || !/^[a-z0-9-]{1,80}$/.test(investor)) return;
    let live = true;
    api<{ slug: string; label: string; names: string[]; companies: number; page: string }>(`/invest/investors/${investor}`)
      .then((p) => {
        if (!live) return;
        setFromPage(p.page);
        setGroup({ label: p.label, companies: p.companies, names: p.names.map((k) => ({ key: k, name: k, companies: 0 })) });
        setPicked(p.names);
      })
      .catch((e) => live && setError((e as Error).message));
    return () => { live = false; };
  }, [investor, off, !!me]);   // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    if (off) { setLocked(true); return; }
    // not before the plan is known: a Free account's first read went out ahead of it and was refused, a 402 in the console (LIVE1A-043)
    if (!me) return;
    let live = true;
    setBusy(true); setError(null); setReadFailed(false); setGroup(null); setHold(null);
    api<SearchAnswer>(`/invest/holders${q ? `?q=${encodeURIComponent(q)}` : ""}`)
      .then((a) => {
        if (!live) return;
        setAns(a); setFollows(a.follows);
        const exact = a.groups.find((g) => g.label.toLowerCase() === q.toLowerCase());     // a name picked from the suggestions
        if (a.groups.length === 1) choose(a.groups[0]); else if (exact) choose(exact);
      })
      .catch((e) => { if (!live) return; if ((e as ApiError).status === 402) setLocked(true); else { setError((e as Error).message); setReadFailed(true); } })
      .finally(() => live && setBusy(false));
    return () => { live = false; };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [q, off, tries, !!me]);

  useEffect(() => {
    if (!picked.length) { setHold(null); return; }
    let live = true;
    api<Holdings>("/invest/holders/holdings", { method: "POST", body: { names: picked } })
      .then((h) => live && setHold(h)).catch((e) => live && setError((e as Error).message));
    return () => { live = false; };
  }, [picked]);

  function choose(g: NameGroup) { setGroup(g); setPicked(g.names.map((n) => n.key)); }
  const go = (value: string) => {
    const v = value.trim();
    if (v.length < 3) { setError("Type at least three letters of the holder's name."); return; }
    const p = new URLSearchParams(params); p.set("q", v); setParams(p);
  };
  const search = (e: React.FormEvent) => { e.preventDefault(); go(text); };
  const toggle = (k: string) => setPicked((p) => (p.includes(k) ? p.filter((x) => x !== k) : [...p, k]));
  const following = follows.find((f) => picked.length && f.names.length === picked.length && f.names.every((n) => picked.includes(n)));
  const follow = async () => {
    if (!group) return;
    try {
      const r = await api<{ follows: Follow[] }>("/invest/holders/follow", { method: "PUT", body: { label: group.label, names: picked, every: !!fromPage } });
      setFollows(r.follows);
    } catch (e) { setError((e as Error).message); }
  };
  const unfollow = async (id: string) => {
    try { setFollows((await api<{ follows: Follow[] }>(`/invest/holders/follow/${id}`, { method: "DELETE" })).follows); } catch (e) { setError((e as Error).message); }
  };
  const openFollow = (f: Follow) => { setGroup({ label: f.label, companies: 0, names: f.names.map((k) => ({ key: k, name: k, companies: 0 })) }); setPicked(f.names); };
  const rows = (hold?.rows ?? []).filter((r) => show === "all" || r.pct != null);

  return (
    <div className="k-page holders-page">
      <PageHeader eyebrow={eyebrowOf("/invest/holders")} title="Named holders across companies"
        lede="Every quarter, each listed company names its promoter group and every public holder above 1% in its shareholding pattern. Search a name to see the companies it appears in, and what changed since the quarter before. Facts as filed, not advice."
        asOf={dateOnceIn(ans ?? error, ans?.coverage.latest_quarter)} asOfLabel="Filings up to the quarter to"
        info={ans ? <>{ans.coverage.companies.toLocaleString("en-IN")} companies read{ans.coverage.queued > 0 && <>; {ans.coverage.queued.toLocaleString("en-IN")} more filings being read</>}. {ans.note}</> : undefined}
        infoLabel="Where the names come from" />
      {toolbar}

      {locked ? (
        <>
          <PlanNote>Searching a holder across companies and following one is on the Basic plan. Each company page shows its own named holders for everyone.</PlanNote>
          <LockedPreview title="Named holders" actions={false} points={[
            "Search a fund, a promoter group or a person and see every company that names them above 1%.",
            "What changed since the quarter before in each of those companies: bought, sold, new or gone.",
            "Follow a holder for a message when a new shareholding pattern changes their stake.",
            "For US companies, the latest 13D and 13G filings across every company.",
          ]} />
        </>
      ) : (
        <>
          <Card>
            <CardHead title="Search a holder" />
            {/* the button beside the box, so the open list of names never covers it (DF-019) */}
            <form className="holder-search" aria-label="Search a holder" onSubmit={search}>
              <Field label="Holder's name">
                {(id) => <Suggest id={id} value={q} placeholder="A fund or a person" load={holderNames}
                  onText={setText} onPick={(s) => { setText(s.label); go(s.label); }} />}
              </Field>
              <button className="btn" type="submit" disabled={busy}>Search</button>
            </form>
            <span className="k-small k-muted">Names appear as you type, three letters in: pick one, or press Search.</span>
            {!q && !!ans?.popular?.length && (
              <div className="k-row holder-popular">
                <span className="k-small k-muted">Named in the most companies:</span>
                {ans.popular.map((p) => <button key={p.label} type="button" className="chip" title={p.label} onClick={() => { setText(p.label); go(p.label); }}><span className="chip-name">{p.label}</span><span className="k-muted"> · {p.companies}</span></button>)}
              </div>
            )}
          </Card>
          {error && (readFailed
            ? <ErrorState title="Named holders couldn't be read" action={{ label: "Try again", onClick: () => setTries((n) => n + 1) }}>{error}</ErrorState>
            : <ErrorState title="That didn't work" action={{ label: "Dismiss", onClick: () => setError(null) }}>{error}</ErrorState>)}

          {follows.length > 0 && (
            <Card label="Holders you follow">
              <CardHead title="Holders you follow" />
              <div className="k-row">
                {follows.map((f) => (
                  <span key={f.id} className="saved-screen">
                    <button className="btn quiet sm" onClick={() => openFollow(f)}>{f.label}</button>
                    <button className="btn quiet sm icon-only" aria-label={`Stop following ${f.label}`} onClick={() => unfollow(f.id)}>×</button>
                  </span>))}
              </div>
              <p className="k-note">You get a message when a company's new shareholding filing changes a followed holder's line: new above 1%, more or fewer shares, or no longer listed.</p>
            </Card>
          )}

          {busy && !ans ? <Card><Skeleton label="Searching the shareholding filings" lines={3} /></Card> : ans && q && (
            ans.groups.length === 0 ? <Card><EmptyState title="No holder found">No holder above 1% by that name in the filings read so far.</EmptyState></Card> : (
              <Card label="Names found">
                <CardHead title="Names found" />
                <DataTable csv="holders found" stack label="Holders found" rows={ans.groups} rowKey={(g) => g.label} rowAttrs={(g) => ({ "data-holder-group": g.label })} columns={[
                  { key: "h", header: "Holder", rowHeader: true, wrap: true, cell: (g) => <button className={`link-btn${group?.label === g.label ? " on" : ""}`} onClick={() => choose(g)}>{g.label}</button> },
                  { key: "n", header: "Companies", numeric: true, cell: (g) => g.companies.toLocaleString("en-IN") },
                  { key: "s", header: "Spellings", numeric: true, cell: (g) => g.names.length.toLocaleString("en-IN") },
                ]} />
              </Card>
            )
          )}

          {group && (
            <Card id="holder" label={`${group.label}'s holdings`}>
              <CardHead title={group.label}
                // following says so, and the way to stop is its own plain button (DF-019: "Following · stop")
                actions={following ? <span className="k-row tight"><Badge tone="plain">Following</Badge><button className="btn quiet sm" onClick={() => unfollow(following.id)}>Stop following</button></span>
                  : <button className="btn quiet sm" onClick={follow} disabled={!picked.length}>Follow this holder</button>} />
              {fromPage && <p className="k-note" data-testid="holder-from-page">From the public page of this holder: following sends a message on each new shareholding filing that lists them above 1%, with the stake and its change. <a className="link" href={fromPage}>The public page</a></p>}
              {group.names.length > 1 && (() => {
                // site88 (owner: "what is this UI": one tick box a row and "N companies" wrapping in a narrow column): one line folded, "N spellings
                // counted as this holder · Review", opening a compact table: a tick box column, the spelling on one line (cut with …, the whole of it
                // on hover) and its companies at the right; a block no taller than the screen, its header kept in view (SCROLL BY SCREEN)
                const n = group.names.length, on = group.names.filter((x) => picked.includes(x.key)).length;
                return (
                  <Disclosure className="holder-spellings" testId="holder-spellings"
                    summary={<span>{on === n ? `${n} spellings counted as this holder` : `${on} of ${n} spellings counted as this holder`} · <span className="holder-spellings-review">Review</span></span>}>
                    <p className="k-note">Untick any spelling that's someone else.</p>
                    <DataTable label="Spellings counted as this holder" stack={false} rows={group.names} rowKey={(x) => x.key} rowAttrs={(x) => ({ "data-spelling": x.key })}
                      selectAll={{ on: on === n ? true : on === 0 ? false : "mixed", set: (all) => setPicked(all ? group.names.map((x) => x.key) : []), label: "Count every spelling" }}
                      columns={[
                        { key: "Counted", header: "", sortable: false, csv: null, cell: (x) => (
                          <label className="k-tap holder-tick"><input type="checkbox" checked={picked.includes(x.key)} onChange={() => toggle(x.key)} aria-label={`Count ${x.name}`} /></label>) },
                        { key: "s", header: "Spelling", rowHeader: true, cell: (x) => <span className="holder-spelling" title={x.name}>{x.name}</span> },
                        { key: "c", header: "Companies", numeric: true, cell: (x) => (x.companies > 0 ? x.companies.toLocaleString("en-IN") : "–") },
                      ]} />
                  </Disclosure>
                );
              })()}
              {!hold ? (picked.length ? <Skeleton label="Reading their holdings" lines={3} /> : <p className="k-small k-muted">Tick at least one spelling.</p>) : (
                <>
                  <div className="k-row">
                    <span className="k-small">Listed in <b>{hold.count}</b> compan{hold.count === 1 ? "y" : "ies"}
                      {hold.new > 0 && <> · new in {hold.new}</>}{hold.dropped > 0 && <> · no longer listed in {hold.dropped}</>}
                      {!!hold.renamed && <> · filed under another name in {hold.renamed}</>}</span>
                    {hold.dropped > 0 && <Seg label="Which companies" value={show} onChange={setShow} options={SHOW} />}
                  </div>
                  <DataTable csv="companies where the holder is named" stack label="Companies where the holder is named" rows={rows} rowKey={(r) => r.symbol} rowAttrs={(r) => ({ "data-company": r.symbol })}
                    columns={[
                      { key: "c", header: "Company", rowHeader: true, wrap: true, cell: (r) => (
                        <><Link className="link" to={`/research/IN/${encodeURIComponent(r.symbol)}`}><b>{r.symbol}</b></Link>
                          <span className="k-sub-line holder-name">{r.company}</span>
                          <span className="k-sub-line">{r.group === "promoter" ? "Promoter group · " : ""}{r.kind}</span>
                          {r.renamed && <span className="k-sub-line">filed as {r.names.join(", ")}; last quarter as {(r.prev_names ?? []).join(", ")}</span>}</>) },
                      { key: "s", header: "Shares", numeric: true, cell: (r) => (r.shares == null ? "–" : shares(r.shares)) },
                      { key: "p", header: "Stake", numeric: true, cell: (r) => (r.pct == null ? "–" : `${r.pct.toFixed(2)}%`) },
                      { key: "ch", header: "Since last quarter", numeric: true, cell: (r) => <><ChangeText c={r.change} d={r.pct_change} />{r.prev_pct != null && r.change !== "same" && <span className="k-sub-line">was {r.prev_pct.toFixed(2)}%</span>}</> },
                      { key: "q", header: "Quarter", cell: (r) => <>{isQuarterEnd(r.quarter) ? quarterEnd(r.quarter) : `As of ${quarterEnd(r.quarter)}`}{r.url && <span className="k-sub-line"><a className="link" href={safeHref(r.url)} target="_blank" rel="noopener noreferrer">Filing ↗</a></span>}</> },
                    ]} />
                  <p className="k-note">Companies in alphabetical order. Holdings above 1% only, at each quarter's end, as the company filed them; a holder below 1% isn't named.</p>
                </>
              )}
            </Card>
          )}
        </>
      )}
    </div>
  );
}

interface UsItem {
  id: string; symbol: string; company: string | null; at: string; form: string; kind: "13D" | "13G"; amendment: boolean; label: string; url: string;
  holder: string | null; pct: number | null; shares: number | null; read: boolean; others?: number;
}
interface UsOut { region: Region; symbol: string; items: UsItem[]; total: number; page: number; pages: number; form: string; as_of: string | null; updated_at: string | null; unread: number; note: string; holder?: string; newest?: string | null }
const FORMS = [{ value: "", label: "All" }, { value: "13D", label: "13D · active" }, { value: "13G", label: "13G · passive" }];

/** US holders above 5%: the Schedule 13D and 13G filings of one company (any plan) or of every S&P 500 company (Basic and
 * up), newest first. Facts as the filer's cover page states them. */
function UsHolders({ toolbar }: { toolbar: React.ReactNode }) {
  const [params, setParams] = useSearchParams();
  const symbol = (params.get("symbol") ?? "").toUpperCase();
  const form = params.get("form") ?? "";
  const page = 1;                 // site87: the next pages load on their own as the reader nears the block's end (useAutoPages)
  const holder = params.get("holder") ?? "";
  const [holderText, setHolderText] = useState(holder);
  const [holderErr, setHolderErr] = useState<string | null>(null);
  const [data, setData] = useState<UsOut | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [locked, setLocked] = useState(false);
  const [tries, setTries] = useState(0);
  const setParam = (changes: Record<string, string | null>, keepPage = false) => {
    const p = new URLSearchParams(params);
    for (const [k, v] of Object.entries(changes)) { if (v) p.set(k, v); else p.delete(k); }
    if (!keepPage) p.delete("page");
    setParams(p, { replace: true });
  };

  useEffect(() => {
    let live = true;
    setError(null); setLocked(false);
    const qs = new URLSearchParams({ symbol, form, page: String(page), size: "25", ...(holder ? { holder } : {}) });
    api<UsOut>(`/research/holders-us?${qs}`).then((x) => live && setData(x))
      .catch((e) => { if (!live) return; if ((e as ApiError).status === 402) { setLocked(true); setData(null); } else setError((e as Error).message); });
    return () => { live = false; };
  }, [symbol, form, page, holder, tries]);
  const pages = useAutoPages(data, (n) => api<UsOut>(`/research/holders-us?${new URLSearchParams({ symbol, form, page: String(n), size: "25", ...(holder ? { holder } : {}) })}`));
  const findHolder = (e: React.FormEvent) => {
    e.preventDefault();
    const v = holderText.trim();
    if (v && v.length < 3) { setHolderErr("Type at least three letters of the holder's name."); return; }
    setHolderErr(null); setParam({ holder: v || null });
  };

  return (
    <div className="k-page holders-page">
      {/* what this tab really is: the 13D and 13G filings about S&P 500 companies, not India's 1% lists (DF-018) */}
      <PageHeader eyebrow={eyebrowOf("/invest/holders")} title="US holders above 5%: S&P 500 companies"
        lede="Who reported holding more than 5% of an S&P 500 company, from their Schedule 13D and 13G filings with the SEC. Look up a company, or a holder across companies. Facts as filed, not advice."
        asOf={dateOnceIn(data ?? error, data?.as_of)} asOfLabel="Filings read through" asOfTz={ET} info={data ? <>Anyone who holds more than 5% of a US company's shares files a Schedule 13D (an active stake) or 13G (a passive one), and an amendment when it changes. US holders below 5% aren't named in any filing, so there is no 1% list as for India. {data.note} Names and percentages are read from each filing's cover page{data.unread > 0 ? `; ${data.unread} of these filings are still waiting to be read` : ""}.</> : undefined}
        infoLabel="Where the names come from" />
      {toolbar}
      {/* the holder first, as on the India tab: the box at the top of a "holders" page searches a holder, not a company (RC2B, DF-018) */}
      <Card>
        <CardHead title="Search a holder" />
        <form className="holder-search" aria-label="Find a holder" onSubmit={findHolder}>
          <Field label="Holder's name" placeholder="A fund or a person, like Vanguard" value={holderText} error={holderErr}
            onChange={(e) => { setHolderText(e.target.value); setHolderErr(null); }} />
          <button className="btn" type="submit">Find</button>
          {holder && <button className="btn quiet" type="button" onClick={() => { setHolderText(""); setParam({ holder: null }); }}>Every holder</button>}
        </form>
        <h3 className="k-sub">Or one company's filings</h3>
        <FormGrid label="Which filings" onSubmit={(e) => e.preventDefault()}>
          <Field label="Company" optional>
            {(id) => <StockPicker id={id} market="US" value={symbol} placeholder="Like AAPL or Apple" onPick={(s) => setParam({ symbol: s })} />   /* VR3-019: the longer hint ran past the box */}
          </Field>
          <FieldGroup label="Kind of filing" info="A 13D is filed by an investor who may want to influence the company; a 13G by one that holds a stake without that aim. An amendment updates an earlier filing; one at or below 5% reports that the stake has fallen under the level that needs these filings.">
            <Seg label="Kind of filing" value={form} onChange={(v) => setParam({ form: v || null })} options={FORMS} />
          </FieldGroup>
          <FormActions>
            {symbol && <button className="btn quiet" type="button" onClick={() => setParam({ symbol: null })}>Show every company</button>}
          </FormActions>
        </FormGrid>
      </Card>
      {locked && <PlanNote>The latest 13D and 13G filings across every company are on the Basic plan. Pick a company above to see its own, on every plan.</PlanNote>}
      {error && <ErrorState title="The filings couldn't be read" action={{ label: "Try again", onClick: () => setTries((n) => n + 1) }}>{error}</ErrorState>}
      {!data && !error && !locked && <Card><Skeleton label="Opening the stored filings" lines={4} /></Card>}
      {data && (
        <Card>
          <CardHead title={`${data.total.toLocaleString("en-IN")} filing${data.total === 1 ? "" : "s"}${symbol ? ` for ${symbol}` : " across companies"}${holder ? ` by holders named like “${holder}”` : ""}`}
            actions={data.updated_at ? <span className="k-small k-muted">Read {asOf(data.updated_at, { tz: ET })}{data.newest ? ` · newest filed ${fmtDate(data.newest)}` : ""}</span> : undefined} />
          {holder && data.unread > 0 && <p className="k-small k-muted">Only filings whose cover page has been read can be found by holder: {data.unread.toLocaleString("en-IN")} {data.unread === 1 ? "is" : "are"} still waiting to be read.</p>}
          <DataTable stack label="13D and 13G filings, newest first" rows={pages.rows} rowKey={(r) => r.id}
            more={{ total: pages.done ? pages.rows.length : Math.max(data.total, pages.rows.length + 1), load: pages.load, busy: pages.busy, noun: "filings" }} empty={symbol ? `No 13D or 13G filing found for ${symbol} in the last 13 months.` : "No filings stored yet."}
            columns={[
              { key: "d", header: "Filed", cell: (r) => asOf(r.at, { tz: ET }) ?? "–" },
              { key: "c", header: "Company", rowHeader: true, wrap: true, cell: (r) => (
                <><Link className="link" to={`/research/US/${encodeURIComponent(r.symbol)}`}><b>{r.symbol}</b></Link>
                  {r.company && <span className="k-sub-line">{r.company}</span>}</>) },
              { key: "h", header: "Holder", wrap: true, cell: (r) => (
                r.holder ? <>{r.holder}{!!r.others && <span className="k-sub-line">and {r.others} other reporting person{r.others === 1 ? "" : "s"} on the cover</span>}</>
                  : <span className="k-muted">{r.read ? "Name not in the cover page" : "Not read yet: open the filing"}</span>) },
              // an amendment can report a stake that has fallen to 5% or below: that is the holder saying it is out (or nearly),
              // not a wrong figure on a page about 5% holders (R50-005)
              { key: "p", header: "Share of the class", numeric: true, cell: (r) => (r.pct == null ? "–"
                : <>{`${r.pct.toFixed(2)}%`}{r.pct <= 5 && r.amendment && <span className="k-sub-line">at or below 5%: the stake has fallen under the filing level</span>}</>) },
              { key: "f", header: "Filing", wrap: true, cell: (r) => <>{r.label}<span className="k-sub-line"><a className="link" href={safeHref(r.url)} target="_blank" rel="noopener noreferrer">Open the filing ↗</a></span></> },
            ]} />
        </Card>
      )}
    </div>
  );
}
