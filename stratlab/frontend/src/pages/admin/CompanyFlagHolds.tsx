import { useCallback, useEffect, useState } from "react";
import { api } from "../../lib/api";
import { useApp } from "../../lib/app";
import { fmtDateTime, IST } from "../../lib/format";
import { DataTable, Field, FormActions, FormGrid, Select, Skeleton, type Column } from "../../components/kit";

/* cdeck3b (company plan 5.3 and 9.2, app/company_engine/flags/holds.py): the checks of the filings ("What most investors miss") the
 * owner holds, and the ones the gate held on each company's latest build. A held check is never printed. Holding one needs a reason
 * (at least ten characters), and every hold and lift is logged with who and why. */

export type FlagHold = { key: string; region: string; symbol: string; flag_id: string; reason: string; by: string; at: string };
export type GateHeld = { company: string; at: string; model_key: string; held: { id: string; why: string }[] };
export type FlagLog = { what: string; key: string; reason: string; by: string; at: string };
export type FlagHolds = { holds: FlagHold[]; gate_held: GateHeld[]; log: FlagLog[]; checks: { id: string; name: string; kind: string }[] };

export const REASON_MIN = 10;

/** Whether a hold may be sent: a company, a check and a reason of REASON_MIN characters or more. */
export function holdReady(symbol: string, flagId: string, reason: string): boolean {
  return symbol.trim().length > 0 && flagId.length > 0 && reason.trim().length >= REASON_MIN;
}

/** The gate's held checks of one company in one line, each by its name when `names` has it: "Promoter pledge (no title); ...". */
export function gateHeldLine(g: GateHeld, names: Record<string, string> = {}): string {
  return g.held.map((h) => `${names[h.id] ?? h.id} (${h.why || "held"})`).join("; ");
}

export function CompanyFlagHolds() {
  const { fail, notify } = useApp();
  const [d, setD] = useState<FlagHolds | null>(null);
  const [busy, setBusy] = useState(false);
  const [region, setRegion] = useState("IN");
  const [sym, setSym] = useState("");
  const [flagId, setFlagId] = useState("");
  const [reason, setReason] = useState("");
  const load = useCallback(async () => {
    try { setD(await api<FlagHolds>("/admin/company-engine/flags")); } catch (e) { fail(e); }
  }, [fail]);
  useEffect(() => { void load(); }, [load]);
  const hold = async () => {
    setBusy(true);
    try {
      await api("/admin/company-engine/flags/hold", { method: "POST", body: { region, symbol: sym.trim(), flag_id: flagId, reason: reason.trim() } });
      notify(`${d?.checks.find((c) => c.id === flagId)?.name ?? flagId} held for ${sym.trim()}.`);
      setSym(""); setReason("");
      await load();
    } catch (e) { fail(e); } finally { setBusy(false); }
  };
  const lift = async (h: FlagHold) => {
    setBusy(true);
    try {
      const q = `region=${encodeURIComponent(h.region)}&symbol=${encodeURIComponent(h.symbol)}&flag_id=${encodeURIComponent(h.flag_id)}&reason=lifted`;
      await api(`/admin/company-engine/flags/hold?${q}`, { method: "DELETE" });
      notify(`${d?.checks.find((c) => c.id === h.flag_id)?.name ?? h.flag_id} lifted for ${h.symbol}.`);
      await load();
    } catch (e) { fail(e); } finally { setBusy(false); }
  };
  // admin209: a check by its name, never its code, and times in India as the rest of Admin
  const names = Object.fromEntries((d?.checks ?? []).map((c) => [c.id, c.name]));
  const at = (iso: string) => fmtDateTime(iso, { tz: IST, zone: true });
  const holdCols: Column<FlagHold>[] = [
    { key: "c", header: "Company", rowHeader: true, cell: (h) => `${h.symbol} (${h.region})` },
    { key: "f", header: "Check", wrap: true, cell: (h) => names[h.flag_id] ?? h.flag_id },
    { key: "r", header: "Reason", wrap: true, cell: (h) => h.reason },
    { key: "b", header: "Held by", wrap: true, cell: (h) => `${h.by || "the owner"}, ${at(h.at)}` },
    { key: "x", header: "", action: true, cell: (h) => <button type="button" className="btn quiet sm" disabled={busy} onClick={() => void lift(h)}>Lift</button> },
  ];
  const gateCols: Column<GateHeld>[] = [
    { key: "c", header: "Company", rowHeader: true, cell: (g) => g.company },
    { key: "h", header: "Held, and why", wrap: true, cell: (g) => gateHeldLine(g, names) },
    { key: "a", header: "Build", cell: (g) => at(g.at) },
  ];
  return (
    <div className="k-stack" data-testid="company-flag-holds">
      <h3 className="k-sub">Checks of the filings: holds</h3>
      <p className="k-small">A held check is never printed. A check whose figures can't be sourced or worked out again is held by itself; you can hold any other, with a reason.</p>
      {!d ? <Skeleton label="Reading the holds" lines={2} /> : (
        <>
          <FormGrid quad label="Hold a check" onSubmit={(e) => { e.preventDefault(); void hold(); }}>
            <Field label="Market">{(id) => <Select id={id} label="Market" value={region} onChange={setRegion} options={[{ value: "IN", label: "India" }, { value: "US", label: "US" }]} />}</Field>
            <Field label="Symbol" value={sym} onChange={(e) => setSym(e.target.value.toUpperCase())} placeholder="e.g. TCS" />
            <Field label="Check">{(id) => <Select id={id} label="Check" value={flagId} onChange={setFlagId} options={[{ value: "", label: "Choose a check" }, ...d.checks.map((c) => ({ value: c.id, label: c.name }))]} />}</Field>
            <Field label="Reason (required)" value={reason} onChange={(e) => setReason(e.target.value)} placeholder="Why it is held" />
            <FormActions><button type="submit" className="btn outline sm" disabled={busy || !holdReady(sym, flagId, reason)}>Hold</button></FormActions>
          </FormGrid>
          {d.holds.length > 0 && <DataTable label="Held by the owner" columns={holdCols} rows={d.holds} rowKey={(h) => h.key} stack />}
          {d.gate_held.length > 0 && <DataTable label="Held by itself on the latest build" columns={gateCols} rows={d.gate_held.slice(0, 20)} rowKey={(g) => g.company} stack />}
          {d.holds.length === 0 && d.gate_held.length === 0 && <p className="k-small">No check is held.</p>}
        </>
      )}
    </div>
  );
}
