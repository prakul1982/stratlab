import { useEffect, useState, type ReactNode } from "react";
import { api } from "../lib/api";
import { useApp } from "../lib/app";
import { dateOnly, inr } from "../lib/format";
import { track } from "../lib/analytics";
import { rupees } from "../lib/rupees";
import { fyText, lossesToKeep, mergeRead, total, type PaidRow, type PaidYear, type ReadLoss, type TdsLine } from "../lib/advanceTax";
import { Card, CardHead, CheckField, ConfirmDialog, DataTable, DateField, FactTable, Field, FormActions, FormGrid, Notes, Notice, Select, UploadButton, UploadProblem, useUploadProblem, type Column } from "./kit";

/* tax106: last year's filed return. Its JSON (ITR-2 or ITR-3) is read in memory and dropped; the page shows what was read
 * (the losses carried forward by year and kind, the filing, the taxes paid) to confirm or edit, and only what the person
 * confirms is kept. The confirmed losses take the place of the ones the trade files would carry from that year and before. */

export type FiledLoss = { fy: number; kind: string; amt: number; label: string; name: string; used_in_report: boolean; until_fy: number | null };
export type FiledReturn = { fy: number; form: string; filed_on: string | null; due: string | null; late: boolean; src: "itr" | "manual";
  losses: FiledLoss[]; label: string; ay_label: string; confirmed_at?: string | null };
export type FiledView = { returns: FiledReturn[]; kinds: Record<string, string>; portal: string };
type Read = {
  form: string; ay: number; fy: number; label: string; filed_on: string | null; filed_source: string | null; due: string; due_source: string;
  section: string | null; late: boolean; late_reason: string | null; losses: ReadLoss[];
  taxes: { paid: PaidRow[]; lines: TdsLine[]; totals: Record<string, number> }; notes: string[]; kinds: Record<string, string>; check: string; can_save_paid: boolean;
};
type Row = ReadLoss & { use: boolean; amount: string; i: number };

const KINDS: Record<string, string> = {
  st: "Short-term capital loss", lt: "Long-term capital loss", speculative: "Speculative business loss (intraday)",
  business: "Non-speculative business loss (F&O, commodity, currency)", house: "House property loss",
  specified: "Specified business loss (section 35AD)", horse: "Loss from owning race horses",
};
const LIMIT: Record<string, number | null> = { st: 8, lt: 8, business: 8, house: 8, speculative: 4, horse: 4, specified: null };
const OUTSIDE = new Set(["house", "specified", "horse"]);
const HOW = "incometax.gov.in → e-File → Income Tax Returns → View Filed Returns → pick the year → Download JSON. An ITR-2 or ITR-3 has the losses carried forward in Schedule CFL.";

function blankRow(fy: number, i: number): Row {
  return { fy, ay: fy + 1, kind: "st", brought: 0, used: 0, left: 0, until_fy: fy + 8, expired: false, current: false, allowed: true, filed_on: null, keep: 0, use: true, amount: "", i };
}

/** The card: the returns kept, an upload, and the check of what was read before anything is kept. */
export function FiledReturnCard({ filed, years, onChanged }: { filed?: FiledView; years: number[]; onChanged: () => void }) {
  const { fail, notify } = useApp();
  const { problem, clear, refused, reject } = useUploadProblem();
  const [busy, setBusy] = useState(false);
  const [read, setRead] = useState<Read | null>(null);
  const [manual, setManual] = useState<{ fy: number } | null>(null);
  const [rows, setRows] = useState<Row[]>([]);
  const [filedOn, setFiledOn] = useState("");
  const [late, setLate] = useState(false);
  const [usePaid, setUsePaid] = useState(true);
  const [saving, setSaving] = useState(false);
  const [removing, setRemoving] = useState<FiledReturn | null>(null);

  const startRead = (r: Read) => {
    setManual(null);
    setRead(r);
    setRows(r.losses.map((x, i) => ({ ...x, i, use: x.keep > 0, amount: String(x.keep || x.left) })));
    setFiledOn(r.filed_on ?? "");
    setLate(r.late);
    setUsePaid(r.can_save_paid && (r.taxes.paid.length > 0 || r.taxes.lines.length > 0));
  };
  const startManual = (fy: number, have?: FiledReturn) => {
    setRead(null);
    setManual({ fy });
    setRows((have?.losses ?? []).map((x, i) => ({ ...blankRow(x.fy, i), kind: x.kind, amount: String(x.amt), until_fy: x.until_fy })));
    setFiledOn(have?.filed_on ?? "");
    setLate(false);
  };
  const pick = async (files: FileList | null, reset: () => void) => {
    const f = files?.[0];
    reset();
    if (!f) return;
    clear();
    if (f.size > 5 * 1024 * 1024) { reject("That file is larger than 5 MB. A return's JSON is much smaller; check it's the right file."); return; }
    setBusy(true);
    try { startRead(await api<Read>("/tax/filed/read", { method: "POST", file: f })); track("filed return read", {}); }
    catch (e) { if (!refused(e)) fail(e); } finally { setBusy(false); }
  };
  const fy = read?.fy ?? manual?.fy ?? null;
  const keep = lossesToKeep(rows.map((r) => ({ ...r, amount: String(rupees(String(r.amount)) ?? "") })));
  const bad = rows.some((r) => r.use && !r.expired && !((rupees(String(r.amount)) ?? 0) >= 0));
  const confirm = async () => {
    if (fy == null) return;
    setSaving(true);
    try {
      await api("/tax/filed", { method: "PUT", body: { fy, form: read?.form ?? "", filed_on: filedOn || null, due: read?.due ?? null, late, src: read ? "itr" : "manual", losses: keep } });
      if (read && usePaid && read.can_save_paid) {
        // the return's taxes paid become the year's, in place of any read from a file before; what was typed in stays
        const have = await api<{ inputs?: PaidYear }>(`/money/advance-tax?fy=${fy}`);
        const y = have.inputs ?? { tds: 0, lines: [], paid: [] };
        const lines = [...(y.tds > 0 ? [{ kind: "TDS" as const, section: "", who: "TDS for the year (one figure, entered earlier)", amount: y.tds }] : []), ...(y.lines ?? [])];
        await api("/money/advance-tax", { method: "PUT", body: { fy, tds: 0, lines: mergeRead(lines, read.taxes.lines.map((x) => ({ ...x, src: "itr" as const }))),
          paid: mergeRead(y.paid, read.taxes.paid.map((p) => ({ ...p, src: "itr" as const }))) } });
      }
      notify(`Saved. The losses carried forward from ${fyText(fy)} are in the report${read && usePaid && read.can_save_paid ? ", and its taxes paid are in Taxes paid" : ""}.`);
      track("filed return confirmed", { losses: keep.length, manual: !read });
      setRead(null);
      setManual(null);
      onChanged();
    } catch (e) { fail(e); } finally { setSaving(false); }
  };
  const remove = async (r: FiledReturn) => {
    try { await api(`/tax/filed?fy=${r.fy}`, { method: "DELETE" }); notify(`Removed the return for ${r.label}.`); onChanged(); }
    catch (e) { fail(e); } finally { setRemoving(null); }
  };

  const kept = filed?.returns ?? [];
  const keptCols: Column<FiledReturn>[] = [
    { key: "fy", header: "Return for", rowHeader: true, sortValue: (r) => r.fy, cell: (r) => <><b>{r.label}</b><span className="k-sub-line">{r.ay_label}{r.form ? ` · ${r.form}` : ""}</span></> },
    { key: "filed", header: "Filed on", sortValue: (r) => r.filed_on ?? "", cell: (r) => (r.filed_on ? dateOnly(r.filed_on) : "–") },
    { key: "src", header: "From", sortValue: (r) => r.src, cell: (r) => (r.src === "itr" ? "ITR JSON" : "Typed in") },
    { key: "n", header: "Losses carried", numeric: true, sortValue: (r) => total(r.losses.map((x) => ({ amount: x.amt }))), cell: (r) => inr(total(r.losses.map((x) => ({ amount: x.amt })))) },
    { key: "act", header: "", action: true, sortable: false, cell: (r) => (
      <span className="k-btn-pair">
        <button type="button" className="btn quiet sm" onClick={() => startManual(r.fy, r)} aria-label={`Edit the losses of ${r.label}`}>Edit</button>
        <button type="button" className="btn quiet sm" onClick={() => setRemoving(r)} aria-label={`Remove the return for ${r.label}`}>Remove</button>
      </span>
    ) },
  ];
  const lossRows = kept.flatMap((r) => r.losses.map((x, i) => ({ ...x, ret: r.label, i: `${r.fy}-${i}` })));

  return (
    <Card id="tax-filed" label="Last year's return">
      <CardHead title="Losses brought forward from your filed return" infoLabel="How to download your return's JSON"
        info={<>Upload the JSON of a return you filed (ITR-2 or ITR-3): {HOW} We read Schedule CFL (losses carried forward by year and kind), the filing date and the taxes paid, show you what we read to check, and keep only what you confirm. The file itself is never kept.</>} />
      <div className="k-row">
        <UploadButton label="Upload your filed ITR (JSON)" busy={busy} accept=".json,application/json" ariaLabel="Filed ITR JSON file" onFiles={pick} />
        <button type="button" className="btn quiet" onClick={() => startManual(years[0] ?? new Date().getFullYear() - 1)}>Enter by hand</button>
      </div>
      <UploadProblem problem={problem} />
      {!read && !manual && kept.length === 0 && <p className="k-note">Without a return, losses come only from the earlier years in your trade files, as if each return was filed in time.</p>}
      {kept.length > 0 && !read && !manual && (
        <>
          <DataTable label="Returns kept" rows={kept} rowKey={(r) => String(r.fy)} columns={keptCols} />
          {lossRows.length > 0 && <DataTable label="Losses carried forward, as confirmed" rows={lossRows} rowKey={(r) => r.i} columns={[
            { key: "fy", header: "Year it arose", rowHeader: true, sortValue: (r) => r.fy, cell: (r) => r.label },
            { key: "kind", header: "Kind", wrap: true, sortValue: (r) => r.name, cell: (r) => <>{r.name}{!r.used_in_report && <span className="k-sub-line">Kept, outside this report</span>}</> },
            { key: "amt", header: "Carried forward", numeric: true, sortValue: (r) => r.amt, cell: (r) => inr(r.amt) },
            { key: "until", header: "Usable until", sortValue: (r) => r.until_fy ?? 9999, cell: (r) => (r.until_fy == null ? "No limit" : fyText(r.until_fy)) },
            { key: "ret", header: "From the return for", sortValue: (r) => r.ret, cell: (r) => r.ret },
          ]} />}
          <p className="k-note">From the year after each return, these take the place of the losses your trade files would carry from that year and before, so none is counted twice.</p>
        </>
      )}
      {(read || manual) && fy != null && (
        <ReadCheck read={read} fy={fy} years={years} rows={rows} setRows={setRows} filedOn={filedOn} setFiledOn={setFiledOn} late={late} setLate={setLate}
          usePaid={usePaid} setUsePaid={setUsePaid} onFy={(n) => setManual({ fy: n })}>
          <FormActions>
            <button type="button" className="btn" disabled={saving || bad} onClick={() => void confirm()}>{saving ? "Saving…" : `Confirm and use for ${fyText(fy + 1)} onwards`}</button>
            <button type="button" className="btn quiet" onClick={() => { setRead(null); setManual(null); }}>Cancel</button>
          </FormActions>
        </ReadCheck>
      )}
      {removing && <ConfirmDialog title={`Remove the return for ${removing.label}?`} confirmLabel="Remove" onClose={() => setRemoving(null)} onConfirm={() => void remove(removing)}>
        Its losses stop being brought forward; the report goes back to the losses in your trade files. Taxes paid stay as they are.
      </ConfirmDialog>}
    </Card>
  );
}

/** "What we read": the filing facts, each loss row to keep or leave out with its amount, and the taxes paid read. */
function ReadCheck({ read, fy, years, rows, setRows, filedOn, setFiledOn, late, setLate, usePaid, setUsePaid, onFy, children }: {
  read: Read | null; fy: number; years: number[]; rows: Row[]; setRows: (f: (r: Row[]) => Row[]) => void; filedOn: string; setFiledOn: (s: string) => void;
  late: boolean; setLate: (b: boolean) => void; usePaid: boolean; setUsePaid: (b: boolean) => void; onFy: (fy: number) => void; children: ReactNode;
}) {
  const set = (i: number, x: Partial<Row>) => setRows((rs) => rs.map((r) => (r.i === i ? { ...r, ...x } : r)));
  const cols: Column<Row>[] = [
    { key: "use", header: "Use", sortable: false, cell: (r) => (r.expired ? <span className="k-muted">Expired</span>
      : <input type="checkbox" checked={r.use} onChange={(e) => set(r.i, { use: e.target.checked })} aria-label={`Use the ${KINDS[r.kind]?.toLowerCase()} of ${fyText(r.fy)}`} />) },
    { key: "fy", header: "Year it arose", rowHeader: true, sortValue: (r) => r.fy, cell: (r) => (read ? <>{fyText(r.fy)}<span className="k-sub-line">AY {r.ay}-{String(r.ay + 1).slice(2)}{r.current ? " · this return's own" : ""}</span></>
      : <Select small label={`Year of loss ${r.i + 1}`} value={r.fy} onChange={(x) => set(r.i, { fy: Number(x), ay: Number(x) + 1, until_fy: LIMIT[r.kind] == null ? null : Number(x) + (LIMIT[r.kind] ?? 8) })}
          options={Array.from({ length: 9 }, (_, k) => fy - k).map((y) => ({ value: y, label: fyText(y) }))} />) },
    { key: "kind", header: "Kind", wrap: true, sortValue: (r) => r.kind, cell: (r) => (read ? <>{KINDS[r.kind] ?? r.kind}{OUTSIDE.has(r.kind) && <span className="k-sub-line">Kept, outside this report</span>}</>
      : <Select small label={`Kind of loss ${r.i + 1}`} value={r.kind} onChange={(k) => set(r.i, { kind: k, until_fy: LIMIT[k] == null ? null : r.fy + (LIMIT[k] ?? 8) })}
          options={Object.entries(KINDS).map(([value, label]) => ({ value, label }))} />) },
    ...(read ? [
      { key: "brought", header: "Brought into the return", numeric: true, sortValue: (r: Row) => r.brought, cell: (r: Row) => (r.current ? "–" : inr(r.brought)) },
      { key: "used", header: "Set off in it", numeric: true, sortValue: (r: Row) => r.used, cell: (r: Row) => (r.current ? "–" : inr(r.used)) },
    ] : []),
    { key: "amount", header: "To carry forward", numeric: true, sortValue: (r) => Number(r.amount) || 0, cell: (r) => (r.expired ? inr(0)
      : <input className="k-input tp-amount" inputMode="decimal" value={r.amount} onChange={(e) => set(r.i, { amount: e.target.value })} aria-label={`Amount to carry forward, ${KINDS[r.kind]?.toLowerCase()} of ${fyText(r.fy)}`} />) },
    { key: "until", header: "Usable until", sortValue: (r) => r.until_fy ?? 9999, cell: (r) => (r.until_fy == null ? "No limit" : fyText(r.until_fy)) },
  ];
  const t = read?.taxes;
  return (
    <div className="k-stack" data-testid="filed-read">
      <h3 className="k-sub">{read ? `What we read: ${read.form}, ${read.label}` : `Losses carried forward after ${fyText(fy)}, typed in`}</h3>
      {!read && <FormGrid label="The return's year">
        <Field label="Return for">{(id) => (
          <Select id={id} value={fy} onChange={(x) => onFy(Number(x))} options={Array.from(new Set([...years, ...Array.from({ length: 8 }, (_, k) => (years[0] ?? fy) - k)]))
            .sort((a, b) => b - a).map((y) => ({ value: y, label: `${fyText(y)} (AY ${y + 1}-${String(y + 2).slice(2)})` }))} />
        )}</Field>
      </FormGrid>}
      {read && <FactTable label="The filing" itemHead="Fact" figureHead="As the return has it" noteHead="Where from" rows={[
        { id: "filed", k: "Filed on", v: read.filed_on ? dateOnly(read.filed_on) : "Not in the file", n: read.filed_source ?? undefined },
        { id: "due", k: "Due date", v: dateOnly(read.due), n: read.due_source },
        ...(read.section ? [{ id: "sec", k: "Filed under section", v: read.section }] : []),
      ]} />}
      {read && <FormGrid label="Check the filing">
        <DateField label="Filed on" value={filedOn} onChange={setFiledOn} ariaLabel="Date the return was filed" />
        <div className="k-field"><CheckField label="Filed after its due date" checked={late} onChange={(on) => {
          setLate(on);
          setRows((rs) => rs.map((r) => (r.current && r.kind !== "house" ? { ...r, use: !on } : r)));
        }} /></div>
      </FormGrid>}
      {read && late && <Notice tone="warn" label="Filed late">{read.late_reason ?? "The return was filed after its due date."} A loss of the return's own year carries forward only when the return was filed by its due date (section 80), except house property loss, so those rows are left unticked. Tick them only if the delay was condoned.</Notice>}
      <DataTable label="Losses carried forward" rows={rows} rowKey={(r) => String(r.i)} columns={cols} empty="No losses carried forward." />
      {!read && <FormActions><button type="button" className="btn quiet" onClick={() => setRows((rs) => [...rs, blankRow(fy, rs.length ? Math.max(...rs.map((r) => r.i)) + 1 : 0)])}>Add a loss</button></FormActions>}
      {t && (t.paid.length > 0 || t.lines.length > 0) && (
        <>
          <h3 className="k-sub">Taxes paid in the return</h3>
          <DataTable label="Taxes paid read" rows={[...t.paid.map((p, i) => ({ k: `p${i}`, what: p.kind === "self" ? "Self-assessment tax" : "Advance tax", when: p.d, detail: p.bsr ? `BSR ${p.bsr}${p.challan ? `, challan ${p.challan}` : ""}` : "", amount: p.amount })),
            ...t.lines.map((l, i) => ({ k: `l${i}`, what: `${l.kind}${l.section ? ` u/s ${l.section}` : ""}`, when: "", detail: [l.who, l.tan ? `TAN ${l.tan}` : ""].filter(Boolean).join(" · "), amount: l.amount }))]}
            rowKey={(r) => r.k} columns={[
              { key: "what", header: "Tax", rowHeader: true, sortValue: (r) => r.what, cell: (r) => r.what },
              { key: "when", header: "Date paid", sortValue: (r) => r.when, cell: (r) => (r.when ? dateOnly(r.when) : "–") },
              { key: "detail", header: "Details", wrap: true, sortValue: (r) => r.detail, cell: (r) => r.detail || "–" },
              { key: "amount", header: "Amount", numeric: true, sortValue: (r) => r.amount, cell: (r) => inr(r.amount) },
            ]} />
          {read.can_save_paid ? <CheckField label={`Use these as the taxes paid for ${fyText(fy)}`} checked={usePaid} onChange={setUsePaid} />
            : <p className="k-note">Keeping the taxes paid, and the tax still to pay, is on the Pro plan.</p>}
        </>
      )}
      <Notes label="About what was read" items={[...(read?.notes ?? []), read ? read.check : "Typed in by you. Not tax advice; check with a CA.",
        "Capital and business losses carry forward 8 years, intraday (speculative) losses 4 years. A row whose last year has passed isn't used."]} />
      {children}
    </div>
  );
}

/** Tax tools' copy of the card: it reads the returns kept itself. */
export function FiledReturnLoader({ years, onChanged }: { years: number[]; onChanged?: () => void }) {
  const { fail } = useApp();
  const [filed, setFiled] = useState<FiledView | undefined>(undefined);
  const [n, setN] = useState(0);
  useEffect(() => {
    let live = true;
    api<FiledView>("/tax/filed").then((f) => { if (live) setFiled(f); }).catch((e) => { if (live) fail(e); });
    return () => { live = false; };
  }, [fail, n]);
  return <FiledReturnCard filed={filed} years={years} onChanged={() => { setN((x) => x + 1); onChanged?.(); }} />;
}
