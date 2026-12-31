import { useCallback, useRef } from "react";
import { useLocation, useSearchParams } from "react-router-dom";
import { askedFy } from "./fy";

const PICKED = "fy-picked";

/** The year a link asked this page to open on (`?fy=2025`), if any. It is this page's alone: a year asked for or picked here
 * no longer opens the other Money pages on it (RC2B-002). A year picked on the page itself (useTellFy) is already on screen, so it asks for nothing until the page is opened again. */
export function useAskedFy(): number | null {
  const [sp] = useSearchParams(), { state } = useLocation(), now = askedFy(sp.get("fy")), asked = useRef(now);
  if (now !== asked.current && !(state as Record<string, unknown> | null)?.[PICKED]) asked.current = now;
  return asked.current;
}

/** Puts the year picked in the page's address, so a refresh, Back and a shared link open on it (31 Dec 2026: every tax page went back to its own first year on a refresh).
 * `also`: what else the address must say for it to open the same page (tax tools: its tab). */
export function useTellFy(): (fy: number, also?: Record<string, string>) => void {
  const [, setParams] = useSearchParams();
  return useCallback((fy, also) => setParams((p) => { const n = new URLSearchParams(p); n.set("fy", String(fy)); for (const [k, v] of Object.entries(also ?? {})) n.set(k, v); return n; },
    { replace: true, preventScrollReset: true, state: { [PICKED]: true } }), [setParams]);
}
