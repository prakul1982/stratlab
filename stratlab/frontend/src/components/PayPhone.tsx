import { useState } from "react";
import { goodPhone, PHONE_WORDS, phoneTyped, setPhone } from "../lib/payPhone";

/** The payer's mobile number, beside a pay button, while payments go through Cashfree (lib/payPhone). `missing`: the button was pressed without one. */
export function PayPhone({ missing }: { missing?: boolean }) {
  const [v, setV] = useState(phoneTyped);
  const bad = !!missing && !goodPhone(v);
  return (
    <label className="k-field pay-phone">
      <span className="k-small">Your mobile number, for the payment</span>
      <input className={`k-input${bad ? " bad" : ""}`} type="tel" inputMode="tel" autoComplete="tel" maxLength={20} value={v} aria-invalid={bad} data-testid="pay-phone"
        onChange={(e) => { setV(e.target.value); setPhone(e.target.value); }} />
      <span className={`k-field-msg${bad ? " bad" : ""}`} role={bad ? "alert" : undefined}>{bad ? PHONE_WORDS : "It goes to our payment partner; we don't keep it."}</span>
    </label>
  );
}
