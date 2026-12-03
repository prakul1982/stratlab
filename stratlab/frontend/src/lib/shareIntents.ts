/* auto105 (loop 2): where a shared link goes. The link carries ?from=share, so a visit that came from it is counted (the server counts
 * /r/ and /v/ visits, people only) and a sign-up after it says so (lib/analyticsExtras keeps the word). No React here, so the unit tests
 * read it as it is. */

/** The link with ?from=share (once, before any #hash). */
export function withShareFrom(url: string): string {
  if (/[?&]from=/.test(url)) return url;
  const [base, hash] = url.split("#", 2);
  return `${base}${base.includes("?") ? "&" : "?"}from=share${hash !== undefined ? `#${hash}` : ""}`;
}

/** WhatsApp's own share address: the words and the link as one message. */
export const whatsappUrl = (url: string, text: string): string => `https://wa.me/?text=${encodeURIComponent(`${text} ${url}`)}`;

/** X's post box with the words and the link filled in. */
export const xUrl = (url: string, text: string): string => `https://x.com/intent/post?text=${encodeURIComponent(text)}&url=${encodeURIComponent(url)}`;
