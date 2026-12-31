import { useState } from "react";
import { rupees } from "../lib/rupees";
import { Field, FieldGroup, FormActions, FormGrid, Seg } from "./kit";

/* What a tax year is worked out on besides the trades: the regime, the other income, the age band and residency. One form for the tax report and Tax tools
 * (Release 246: it stood on the report only), saved per year by PUT /tax/inputs. */
export type Age = "below60" | "60to79" | "80plus";
export type TaxInputs = { regime: "new" | "old"; other: number; salary: number | null; deductions: number; age: Age; resident: boolean; saved: boolean };
const AGES: [Age, string][] = [["below60", "Below 60"], ["60to79", "60–79"], ["80plus", "80+"]];

const amount = (s: string) => { const n = rupees(s); return n == null || n >= 0 ? n : NaN; };
/** A saved amount as the page writes rupees everywhere, 20,00,000, not 2000000 (RC2B-018). */
const grouped = (n: number | null | undefined) => (n ? n.toLocaleString("en-IN", { maximumFractionDigits: 2 }) : "");
/** The box's text in that grouping once it is left, when it is a number; anything else is left to be fixed. */
const regroup = (s: string) => { const n = amount(s); return n == null || Number.isNaN(n) ? s : grouped(n) || s; };

/** Regime, other income (and how much of it is salary), the old regime's deductions, age band and residency, saved per year. */
export function InputsPanel({ y, onSave }: { y: { fy: number; label: string; inputs: TaxInputs }; onSave: (fy: number, v: Omit<TaxInputs, "saved">) => Promise<void> }) {
  const v = y.inputs;
  const [regime, setRegime] = useState<"new" | "old">(v.regime);
  const [other, setOther] = useState(v.saved && v.other ? grouped(v.other) : "");
  const [salary, setSalary] = useState(v.salary != null ? grouped(v.salary) || "0" : "");
  const [ded, setDed] = useState(v.deductions ? grouped(v.deductions) : "");
  const [age, setAge] = useState<Age>(v.age ?? "below60");
  const [resident, setResident] = useState(v.resident ?? true);
  const [saving, setSaving] = useState(false);
  const o = amount(other), s = amount(salary), d = amount(ded);
  const bad = Number.isNaN(o) || Number.isNaN(s) || Number.isNaN(d) || (s != null && o != null && s > o);
  const save = async () => {
    setSaving(true);
    try { await onSave(y.fy, { regime, other: o ?? 0, salary: s, deductions: regime === "old" ? d ?? 0 : 0, age, resident }); } finally { setSaving(false); }
  };
  return (
    <div className="k-inset" id="tax-inputs">
      <h2 className="k-sub">Your inputs for {y.label}</h2>
      {/* MO-3a: three columns: the three switches in the first row, the boxes (other income and its salary part, then the
          deductions under the old regime) in the second, the button under them at the left edge */}
      <FormGrid trio onSubmit={(e) => { e.preventDefault(); if (!bad && !saving) void save(); }}>
        <FieldGroup label="Tax regime" infoLabel="About the tax regime" info="The new regime is the default from FY 2023-24: lower slab rates, a higher standard deduction and almost no deductions. The old regime keeps deductions such as 80C and 80D. Each year's return says which one applies.">
          <Seg label="Tax regime" options={[{ value: "new", label: "New (default)" }, { value: "old", label: "Old" }]} value={regime} onChange={(r) => setRegime(r as typeof regime)} />
        </FieldGroup>
        <FieldGroup label="Age" infoLabel="About age" info="Your age during the year. Under the old regime, the income not taxed is ₹2.5 lakh below 60, ₹3 lakh from 60 to 79 and ₹5 lakh from 80, for residents. The new regime's slabs are the same at every age.">
          <Seg label="Age band" options={AGES.map(([value, label]) => ({ value, label }))} value={age} onChange={(a) => setAge(a as Age)} />
        </FieldGroup>
        <FieldGroup label="Resident in India?" infoLabel="About residency" info="Residency for tax depends mainly on the days spent in India in the year. A non-resident gets no section 87A rebate, can't set the unused basic exemption against share gains (sections 111A and 112A), and has the ₹2.5 lakh old-regime limit at any age. Surcharge and cess apply as usual. TDS on NRI sales is deducted by the broker; this estimate does not reconcile TDS.">
          <Seg label="Resident in India" options={[{ value: "yes", label: "Yes" }, { value: "no", label: "No" }]} value={resident ? "yes" : "no"} onChange={(r) => setResident(r === "yes")} />
        </FieldGroup>
        <Field label="Salary and other income" unit="₹" inputMode="decimal" placeholder="e.g. 1200000" value={other} onChange={(e) => setOther(e.target.value)} onBlur={() => setOther(regroup)} aria-label="Salary and other income"
          info="Salary, pension, interest, rent and the like for the year, before deductions, as one number. Not the trades in your files: those are added from the files." />
        <Field label="How much of it is salary" optional unit="₹" inputMode="decimal" placeholder="all of it" value={salary} onChange={(e) => setSalary(e.target.value)} onBlur={() => setSalary(regroup)} aria-label="How much of it is salary"
          info="Used for the standard deduction, which is only for salary and pension, and because business losses can't be set off against salary. Leave it blank if all of it is salary." />
        {regime === "old" && (
          <Field label="Deductions" unit="₹" inputMode="decimal" placeholder="e.g. 150000" value={ded} onChange={(e) => setDed(e.target.value)} onBlur={() => setDed(regroup)} aria-label="Deductions"
            info="80C, 80D, home-loan interest and the like, as one total. They reduce income taxed at slab rates, not share gains taxed at special rates." />
        )}
        <FormActions>
          <button type="submit" className="btn" disabled={bad || saving}>{saving ? "Saving…" : "Save and update"}</button>
          {bad && <span className="k-small k-down">Enter amounts in rupees, 0 or more, like 2500000 or 25 lakh; the salary can't be more than the whole.</span>}
        </FormActions>
      </FormGrid>
    </div>
  );
}
