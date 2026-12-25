import { useEffect, useMemo, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { api } from "../lib/api";
import { eyebrowOf } from "../lib/eyebrow";
import { bigMoney, fmtDate, pct } from "../lib/format";
import { homeRegion } from "../lib/homeMarket";
import { aboutUsdBig, fromCrore, type FundList, type FundRow } from "../lib/funds";
import { Card, CardHead, CardNote, DataTable, ErrorState, Field, FormGrid, PageHeader, Select, Signed, Skeleton, type Column } from "../components/kit";

/* Mutual funds (feat207mf): every open-ended fund in AMFI's fund performance table, by SEBI sub-category or by name, largest
 * first. Each line: the fund and its house, its size, and its direct plan's return over 1, 3 and 5 years with its benchmark's
 * beside it. A fund's own page has its plans, costs, returns against the category and the stocks it holds. Facts only. */

const ALL = "";

export function FundsPage() {
  const [params, setParams] = useSearchParams();
  // rel219 (the owner, 24 Dec: "all category not working"): every category is said in the address (?sub=all); with nothing there the page opens on
  // its first category, so taking the choice out of the address went straight back to it
  const asked = params.get("sub");
  const sub = asked == null ? "Flexi Cap" : asked === "all" ? ALL : asked;
  const [q, setQ] = useState(params.get("q") ?? "");
  const [typed, setTyped] = useState(q);
  const [data, setData] = useState<FundList | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [tries, setTries] = useState(0);

  // the words reach the server a moment after the last key, not on each one
  useEffect(() => { const t = setTimeout(() => setQ(typed.trim()), 300); return () => clearTimeout(t); }, [typed]);

  useEffect(() => {
    let live = true;
    setError(null);
    const qs = new URLSearchParams();
    if (q) qs.set("q", q); else if (sub) qs.set("sub", sub);
    api<FundList>(`/invest/funds?${qs.toString()}`)
      .then((x) => { if (live) setData(x); })
      .catch((e) => { if (live) setError(e instanceof Error ? e.message : "The funds list couldn't be read."); });
    return () => { live = false; };
  }, [q, sub, tries]);

  const rate = homeRegion() === "US" ? data?.usd_inr?.rate ?? null : null;       // Release 227: dollars under each size for a US reader only
  const pick = (v: string) => { const p = new URLSearchParams(params); p.set("sub", v || "all"); setParams(p, { replace: true }); };
  const options = useMemo(() => [{ value: ALL, label: "All categories" },
    ...(data?.subs ?? []).map((s) => ({ value: s.name, label: `${s.category}: ${s.name} (${s.funds})` }))], [data]);

  const ret = (v: number | null, bm: number | null) => (
    <><Signed value={v} fmt={(x) => pct(x, 1)} />{bm != null && <span className="k-sub-line">index {pct(bm, 1)}</span>}</>);
  const columns: Column<FundRow>[] = [
    { key: "fund", header: "Fund", rowHeader: true, wrap: true, sortValue: (r) => r.name,
      cell: (r) => <><Link className="link" to={`/invest/funds/${r.id}`}><b>{r.name}</b></Link><span className="k-sub-line">{r.amc || "–"}{r.sub ? ` · ${r.sub}` : ""}</span></> },
    { key: "aum", header: "Size (AUM)", numeric: true, sortValue: (r) => r.aum_cr, csv: (r) => r.aum_cr, csvHeader: "AUM (₹ crore)",
      cell: (r) => (r.aum_cr == null ? "–" : <>{bigMoney(fromCrore(r.aum_cr), "INR")}{rate ? <span className="k-sub-line">{aboutUsdBig(fromCrore(r.aum_cr), rate)}</span> : null}</>) },
    { key: "r1", header: "1 year, direct plan", cardLabel: "1 year, direct", numeric: true, sortValue: (r) => r.r1y, csv: (r) => r.r1y, csvHeader: "1-year return, direct plan (%)",
      info: "The direct plan's return over the year, and the benchmark's (index) under it.", cell: (r) => ret(r.r1y, r.r1y_bm) },
    { key: "r3", header: "3 years, direct plan", cardLabel: "3 years, direct", numeric: true, sortValue: (r) => r.r3y, csv: (r) => r.r3y, csvHeader: "3-year return a year, direct plan (%)",
      info: "A year, compounded over three years: the direct plan's, and the benchmark's under it.", cell: (r) => ret(r.r3y, r.r3y_bm) },
    { key: "r5", header: "5 years, direct plan", cardLabel: "5 years, direct", numeric: true, sortValue: (r) => r.r5y, csv: (r) => r.r5y, csvHeader: "5-year return a year, direct plan (%)",
      info: "A year, compounded over five years: the direct plan's, and the benchmark's under it.", cell: (r) => ret(r.r5y, r.r5y_bm) },
    { key: "risk", header: "Riskometer", wrap: true, cell: (r) => r.risk || "–" },
  ];

  return (
    <div className="k-page funds-page">
      <PageHeader eyebrow={eyebrowOf("/invest/funds")} title="Mutual funds" asOf={data?.report ?? null} asOfLabel="Returns as of"
        lede="Every open-ended fund's size, and its return against its benchmark, from the industry body's fund performance table. Open a fund for its costs, its plans and the stocks it holds."
        info={<>Returns over a year are a year's rate, compounded, as AMFI's fund performance table gives them; the 1-year figure is the year's change. Figures are each fund's direct plan; the fund's page has the regular plan's too. {data?.disclaimer}</>}
        infoLabel="What the figures are" />

      {!data && !error ? <Card><Skeleton label="Reading the funds list" lines={5} /></Card>
        : !data ? <ErrorState title="The funds list couldn't be read" action={{ label: "Try again", onClick: () => setTries((n) => n + 1) }}>{error}</ErrorState> : (
          <Card>
            <CardHead title={q ? `Funds matching “${q}”` : sub ? `${sub} funds, largest first` : "Every fund, largest first"}
              info="Largest by assets under management on the day of the table. Tap a column's name to order by it." />
            <FormGrid label="Find funds">
              <Field label="Category">{(id) => <Select id={id} value={q ? ALL : sub} onChange={(v) => { setTyped(""); pick(v); }} options={options} />}</Field>
              <Field label="Fund or fund house">{(id) => <input id={id} className="k-input" type="search" value={typed} placeholder="e.g. Parag Parikh, small cap"
                onChange={(e) => setTyped(e.target.value)} autoComplete="off" />}</Field>
            </FormGrid>
            {data.reading && !data.rows.length ? <Skeleton label="The fund lists are being read for the first time" lines={3} /> : (
              <DataTable csv={{ name: "Mutual funds", rows: data.rows }} label="Mutual funds" rows={data.rows} rowKey={(r) => r.id} stack
                empty={q ? "No fund matches those words." : "No fund in this category yet."} rowAttrs={(r) => ({ "data-fund": r.id })} columns={columns} />
            )}
            <CardNote><p>{data.shown < data.total ? `The largest ${data.shown} of ${data.total} funds. ` : `${data.total} fund${data.total === 1 ? "" : "s"}. `}
              Returns are the direct plan's; a regular plan returns less by about its distributor's commission, and each fund's page has both. {data.nav_read ? `NAVs read ${fmtDate(data.nav_read)}. ` : ""}Fund sizes are each fund's assets on the table's day, in rupees{rate ? " with the dollar figure at today's rate" : ""}.</p></CardNote>
          </Card>
        )}
    </div>
  );
}

export default FundsPage;
