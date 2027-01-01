/* Release 266: Cashfree takes no payment without the payer's mobile number. It is asked for beside the pay button, kept on this device only, and sent
 * with the order (backend app/cashfree.py phone: the same rule); StratLab's server passes it on and doesn't keep it. */
const KEY = "stratlab.pay.phone";

/** The number as the payment service takes it, or null: an Indian mobile's 10 digits, or one abroad with + and its country code. */
export function goodPhone(raw: string): string | null {
  const v = raw.replace(/[\s().-]/g, "");
  const india = /^(?:\+?91|0)?([6-9]\d{9})$/.exec(v);
  return india ? india[1] : /^\+(?!91)[1-9]\d{7,14}$/.test(v) ? v : null;
}
export const PHONE_WORDS = "Enter your mobile number: 10 digits, or with + and the country code outside India.";

let typed: string | null = null;
export function phoneTyped(): string {
  if (typed == null) { try { typed = localStorage.getItem(KEY) ?? ""; } catch { typed = ""; } }
  return typed;
}
export function setPhone(v: string): void {
  typed = v;
  const good = goodPhone(v);
  try { if (good) localStorage.setItem(KEY, good); } catch { /* asked again next time */ }
}
