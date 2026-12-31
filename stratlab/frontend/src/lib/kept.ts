import { useEffect, useState } from "react";

/* What a person set on a page and the address doesn't hold (the order of a table, pressed on its header), by the step of the browser's history it was set on:
 * back from a company, the list stands as it was left (31 Dec 2026: every list was back in its first order). Gone with a reload. */
const kept = new Map<string, unknown>();
const step = (name: string) => (typeof window === "undefined" ? name : `${(window.history.state as { idx?: number } | null)?.idx ?? ""} ${window.location.pathname} ${name}`);

/** useState that is there again when Back or Forward opens this page. */
export function useKept<T>(name: string, first: T): [T, (v: T | ((was: T) => T)) => void] {
  const [v, set] = useState<T>(() => { const at = step(name); return kept.has(at) ? (kept.get(at) as T) : first; });
  useEffect(() => { kept.set(step(name), v); }, [name, v]);
  return [v, set];
}
