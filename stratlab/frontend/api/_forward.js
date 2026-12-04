/* grow130: the site's own /ingest address, as a function instead of a plain rewrite.
 *
 * Why: a Vercel rewrite to another host reaches PostHog from Vercel's servers, so PostHog sees no visitor address and cannot work out the
 * visitor's country ($geoip_country_code was null from 28 Nov, when conv101 added the rewrite). This forwards the request and tells PostHog
 * the visitor's address in X-Forwarded-For (the header PostHog's capture reads), taken ONLY from the headers Vercel's own edge sets
 * (x-real-ip, x-forwarded-for: Vercel overwrites both, a client cannot send its own). PostHog looks the country up from it and, because the
 * project discards client IPs, drops the address itself afterwards ($ip stays empty in stored events). Nothing here stores or logs it.
 *
 * Kept narrow: one fixed upstream host, a plain path, only content-type and content-encoding go on from the browser (no cookies, no
 * Authorization, nothing else), redirects are never followed, 10 s at most, 1 MB at most, and any failure is an error status, never a hang. */
export const UPSTREAM = "https://us.i.posthog.com";
export const TIMEOUT_MS = 10_000;
export const MAX_BODY = 1_000_000;

const IPV4 = /^\d{1,3}(?:\.\d{1,3}){3}$/;
const IPV6 = /^[0-9a-f:.]{2,45}$/i;

/** The visitor's address from Vercel's own headers, or "" when there is none that looks like one. */
export function visitorIp(headers) {
  const real = (headers.get("x-real-ip") || "").trim();
  const fwd = (headers.get("x-forwarded-for") || "").split(",")[0].trim();
  for (const v of [real, fwd]) if (v && (IPV4.test(v) || (v.includes(":") && IPV6.test(v)))) return v;
  return "";
}

/** The path PostHog is asked for: plain segments only (no "..", no empty ones, nothing that could change the host), with a trailing
 *  slash only when the request had one (as the plain rewrite did: /array/<key>/config has none). Null when it is not that. */
export function upstreamPath(raw) {
  if (String(raw || "").includes("//")) return null;
  const segs = String(raw || "").split("/").filter((s) => s !== "");
  if (!segs.length || segs.length > 6 || !segs.every((s) => /^[\w-]{1,40}(?:\.[\w-]{1,10})?$/.test(s) && s !== "." && s !== "..")) return null;
  return segs.join("/") + (String(raw).endsWith("/") ? "/" : "");
}

const out = (status, text) => new Response(text, { status, headers: { "content-type": "text/plain; charset=utf-8", "cache-control": "no-store" } });

/** The whole job. `fetchImpl` is swapped in the tests. */
export async function forward(request, fetchImpl = fetch) {
  const method = request.method.toUpperCase();
  if (method !== "POST" && method !== "GET") return out(405, "Method not allowed");
  const url = new URL(request.url);
  const path = upstreamPath(url.searchParams.get("path") ?? url.pathname.replace(/^\/(?:api\/ingest|ingest)\/?/, ""));
  if (!path) return out(400, "Bad path");
  url.searchParams.delete("path");
  const qs = url.searchParams.toString();

  const headers = new Headers();
  for (const h of ["content-type", "content-encoding"]) { const v = request.headers.get(h); if (v) headers.set(h, v); }
  const ip = visitorIp(request.headers);
  if (ip) headers.set("x-forwarded-for", ip);

  let body;
  if (method === "POST") {
    const declared = Number(request.headers.get("content-length") || 0);
    if (declared > MAX_BODY) return out(413, "Too large");
    body = await request.arrayBuffer();
    if (body.byteLength > MAX_BODY) return out(413, "Too large");
  }

  const ctl = new AbortController();
  const timer = setTimeout(() => ctl.abort(), TIMEOUT_MS);
  try {
    const res = await fetchImpl(`${UPSTREAM}/${path}${qs ? "?" + qs : ""}`, { method, headers, body, redirect: "manual", signal: ctl.signal });
    if (res.status >= 300 && res.status < 400) return out(502, "Upstream redirected");
    const reply = new Headers({ "cache-control": "no-store" });
    const ct = res.headers.get("content-type");
    if (ct) reply.set("content-type", ct);
    return new Response(res.status === 204 ? null : await res.arrayBuffer(), { status: res.status, headers: reply });
  } catch (e) {
    return out(e && e.name === "AbortError" ? 504 : 502, "Analytics is not reachable");
  } finally {
    clearTimeout(timer);
  }
}
