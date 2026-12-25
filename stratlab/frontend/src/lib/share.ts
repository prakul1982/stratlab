/* Sharing a link: the phone's own share sheet where there is one, and the clipboard on a computer. */

/** A touch phone or tablet with a share sheet (a desktop browser may have navigator.share too, but copying is
 *  what people expect there). */
const canShareSheet = () => typeof navigator.share === "function" && matchMedia("(pointer: coarse)").matches;

export type Shared = "shared" | "copied" | "cancelled" | "shown";

/** Share a link (and, on a phone that takes them, an image with it). "shown" means neither the share sheet nor the
 *  clipboard was allowed, so the caller should show the link for the person to copy by hand. */
export async function shareLink(o: { url: string; title: string; text: string; file?: File | null }): Promise<Shared> {
  if (canShareSheet()) {
    const withFile = o.file && navigator.canShare?.({ files: [o.file] }) ? { files: [o.file] } : {};
    try { await navigator.share({ title: o.title, text: `${o.text} ${o.url}`, url: o.url, ...withFile }); return "shared"; }
    catch (x) { if ((x as Error).name === "AbortError") return "cancelled"; }
  }
  try { await navigator.clipboard.writeText(o.url); return "copied"; } catch { return "shown"; }
}

/** Save a file (a picture, a PDF, a workbook) to the device. MONEY-3: the link is in the page while it's clicked and its
 * address is kept for a minute, so a save that waits on a "Save as" box or a slow first download still finds the file (a
 * detached link whose address went after 3–5 s gave no file on the first PDF pack click, and no error); an empty file is
 * an error the caller says, never a silent nothing. */
export function download(blob: Blob, name: string) {
  if (!blob.size) throw new Error("The file came back empty. Try again.");
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob); a.download = name; a.rel = "noopener"; a.style.display = "none";
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(a.href), 60_000);
}

/** The site's address for links people share (the local app in development and tests). */
export const siteUrl = () => (location.hostname === "localhost" || location.hostname === "127.0.0.1" ? location.origin : "https://stratlab.studio");

/* Invite links: a code from /?ref=CODE is kept until the person has signed in, then sent once. */
const REF_KEY = "stratlab.ref";
const REF = /^[A-Za-z0-9_-]{12}$/;

/** On any page load: remember an invite code from the address, and take it out of the address bar. */
export function captureRef() {
  try {
    const u = new URL(location.href);
    const code = u.searchParams.get("ref");
    if (!code) return;
    if (REF.test(code)) localStorage.setItem(REF_KEY, code);
    u.searchParams.delete("ref");
    history.replaceState(history.state, "", u.pathname + (u.search === "?" ? "" : u.search) + u.hash);
  } catch { /* storage off: the invite just isn't counted */ }
}

/** The kept invite code, once: it's forgotten as it's read. */
export function takeRef(): string | null {
  try {
    const code = localStorage.getItem(REF_KEY);
    localStorage.removeItem(REF_KEY);
    return code && REF.test(code) ? code : null;
  } catch { return null; }
}

/* Private Pro links: a code from any address with ?pass=CODE is kept until the person has signed in, then sent (backend pro_pass.py). */
const PASS_KEY = "stratlab.pass";
const PASS = /^[a-z0-9][a-z0-9-]{14,60}$/;

/** On any page load: remember a Pro link's code from the address, and take it out of the address bar. */
export function capturePass() {
  try {
    const u = new URL(location.href);
    const code = u.searchParams.get("pass");
    if (!code) return;
    if (PASS.test(code)) localStorage.setItem(PASS_KEY, code);
    u.searchParams.delete("pass");
    history.replaceState(history.state, "", u.pathname + (u.search === "?" ? "" : u.search) + u.hash);
  } catch { /* storage off: the link can be opened again once signed in */ }
}

/** The kept Pro code, or null; it stays until the server has answered (dropPass), so a lost connection doesn't lose it. */
export function keptPass(): string | null {
  try {
    const code = localStorage.getItem(PASS_KEY);
    return code && PASS.test(code) ? code : null;
  } catch { return null; }
}

export function dropPass() {
  try { localStorage.removeItem(PASS_KEY); } catch { /* storage off */ }
}

export type PassAnswer = { status: "given" | "already" | "paying" | "full" | "ended" | "bad_code"; until?: string; label?: string };

/** What the person is told once the server has answered; `day` writes a date as the app does. */
export function passLine(a: PassAnswer, day: (iso: string) => string): string {
  if ((a.status === "given" || a.status === "already") && a.until) return `Welcome${a.label ? `, ${a.label}` : ""}. Pro is on for this account until ${day(a.until)}.`;
  if (a.status === "paying") return "This account already has Pro.";
  if (a.status === "full") return "This Pro link has been used by as many people as it allows.";
  if (a.status === "ended") return "This Pro link has ended.";
  return "This Pro link isn't valid. Check that the whole link was copied.";
}
