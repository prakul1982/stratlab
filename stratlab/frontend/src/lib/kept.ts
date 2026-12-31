import { useCallback, useEffect, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";

/* The order of a table, pressed on its header. It stands in the page's address ("?order=every-stock~oi~d"), so a reload or a shared link opens the list in the same order
 * (31 Dec 2026: every list opened in its first order), and is kept by the step of the browser's history for a page that writes its whole address itself. */
export interface Sorted<K extends string = string> { key: K; desc: boolean }

const ORDER = "order";
const kept = new Map<string, unknown>();
const step = (name: string) => (typeof window === "undefined" ? name : `${(window.history.state as { idx?: number } | null)?.idx ?? ""} ${window.location.pathname} ${name}`);

/** A table's name as the address says it: "Every stock" is "every-stock". */
export const orderName = (label: string): string => label.toLowerCase().replace(/[^a-z0-9]+/g, "-").slice(0, 32).replace(/^-|-$/g, "");

/** The order the address gives this table, or null: none, another table's, or one written by hand that says nothing. */
export function readOrder(search: string, name: string): Sorted | null {
  for (const one of new URLSearchParams(search).getAll(ORDER)) {
    const m = /^([a-z0-9-]*)~(.+)~([ad])$/.exec(one);
    if (m && m[1] === name) return { key: m[2], desc: m[3] === "d" };
  }
  return null;
}

/** The address with this table's order in it (null takes it out); every other part of it, another table's order too, as it was. */
export function writeOrder(search: string, name: string, v: Sorted | null): string {
  const q = new URLSearchParams(search), others = q.getAll(ORDER).filter((x) => !x.startsWith(`${name}~`));
  q.delete(ORDER);
  for (const x of others) q.append(ORDER, x);
  if (v) q.append(ORDER, `${name}~${v.key}~${v.desc ? "d" : "a"}`);
  const out = q.toString();
  return out ? `?${out}` : "";
}

/** How a table is sorted: useState that a reload, a shared link and Back find again. `known` says which columns exist, for a page that would trip over another's. */
export function useOrder<T extends Sorted | null>(label: string, first: T, known?: (key: string) => boolean): [T, (v: T | ((was: T) => T)) => void] {
  const nav = useNavigate(), name = orderName(label);
  const [v, set] = useState<T>(() => {
    const said = typeof window === "undefined" ? null : readOrder(window.location.search, name), at = step(name);
    return said && (!known || known(said.key)) ? (said as T) : kept.has(at) ? (kept.get(at) as T) : first;
  });
  useEffect(() => { kept.set(step(name), v); }, [name, v]);
  const now = useRef({ v, first, nav }); now.current = { v, first, nav };
  const put = useCallback((x: T | ((was: T) => T)) => {
    const next = typeof x === "function" ? (x as (was: T) => T)(now.current.v) : x, f = now.current.first;
    now.current.v = next;
    set(next);
    const plain = next == null || (f != null && next.key === f.key && next.desc === f.desc), { search, hash } = window.location, to = writeOrder(search, name, plain ? null : next);
    if (to !== search) now.current.nav({ search: to, hash }, { replace: true, preventScrollReset: true, state: (window.history.state as { usr?: unknown } | null)?.usr });
  }, [name]);
  return [v, put];
}
