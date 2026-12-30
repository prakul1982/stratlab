/* The Connection check's wording. A person sees plain words about what works; the server's address and the hosting
 * steps (Railway, environment variables) are for admins only. */

export type CheckLine = { s: "pass" | "fail" | "warn"; d: string };

/** The "StratLab server" row: reachable or not. Only an admin sees the address and what to fix. */
export function serverRow(reachable: boolean, isAdmin: boolean, apiBase: string): CheckLine {
  if (reachable) return { s: "pass", d: isAdmin ? apiBase.replace(/^https?:\/\//, "") : "Online" };
  return { s: "fail", d: isAdmin
    ? "Can't reach the server. Check the Railway service is running and FRONTEND_ORIGIN lists this site."
    : "Can't reach StratLab right now. Check your connection and try again in a minute." };
}

/** The "AI strategy builder" row when the server has no AI key. A person is told what still works (and it is not a
 * "Problem": they can do nothing about it); an admin is told which variable to set. */
export function aiMissingRow(isAdmin: boolean): CheckLine {
  return isAdmin
    ? { s: "fail", d: "No AI key on the server, so the simple converter is used. Add a free GROQ_API_KEY (console.groq.com) in Railway → Variables, then redeploy." }
    : { s: "warn", d: "Using the simple converter right now. Describing ideas still works." };
}

/** The providers count, worded once for Settings' Connection check and Admin's Overview (R20-005: "5 of 10 providers working"
 * beside "4 working of 10"). `working` is the server's reading of each provider (a short rate limit still counts as working);
 * `set` the providers with a key, `known` all of them. */
export function aiCountText(working: number, set: number, known: number): string {
  return known > set ? `${working} working of ${set} set up (${known} known)` : `${working} of ${set} working`;
}

const NUMBER = ["None", "One", "Two", "Three", "Four", "Five", "Six", "Seven", "Eight", "Nine", "Ten"];
/** "Six of seven are working": the line that sums the check up, with what isn't. */
export function checkSum(rows: { t: string; s: "pass" | "warn" | "fail"; d: string }[]): { name: string; line: string; ok: boolean; bad: boolean } {
  const good = rows.filter((r) => r.s === "pass").length, word = (n: number) => NUMBER[n] ?? String(n), rest = rows.filter((r) => r.s !== "pass");
  if (!rest.length) return { name: "Everything is working", line: `${rows.length} checks, all fine.`, ok: true, bad: false };
  return { name: `${word(good)} of ${word(rows.length).toLowerCase()} are working`, line: rest.length > 3 ? `See ${rest.map((r) => r.t).slice(0, 3).join(", ")} and ${rest.length - 3} more below.` : rest.map((r) => `${r.t}: ${r.d.replace(/\.$/, "")}`).join(". ") + ".", ok: false, bad: rest.some((r) => r.s === "fail") };
}
