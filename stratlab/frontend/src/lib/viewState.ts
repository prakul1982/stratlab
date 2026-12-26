import { useCallback, useMemo } from "react";
import { useSearchParams } from "react-router-dom";
import { usePersisted } from "./persist";
import { parseCustom } from "../components/viz/chips";

export type ViewChoices = Record<string, string>;

/** In a choice's list of allowed values: what is typed under its "Custom…" too (components/viz Pick `custom`). */
export const TYPED = "c:*";

/** What each choice stands at: the page's address first (a link shares a view as it was set), then what this device kept from the last visit, then the
 * page's own default. A value the page no longer offers falls back, never an empty control. */
export function resolveView<T extends ViewChoices>(defaults: T, url: URLSearchParams, kept: Partial<ViewChoices> | null, allowed?: { [K in keyof T]?: readonly string[] }): T {
  const out = { ...defaults };
  for (const k of Object.keys(defaults) as (keyof T & string)[]) {
    const ok = (v: unknown): v is string => typeof v === "string" && (!allowed?.[k] || (v !== TYPED && allowed[k]!.includes(v)) || (allowed[k]!.includes(TYPED) && parseCustom(v) != null));
    const u = url.get(k), s = kept?.[k];
    out[k] = (ok(u) ? u : ok(s) ? s : defaults[k]) as T[typeof k];
  }
  return out;
}

/** A page's filters and view choices (Release 241, the owner: "maximum level a person can personalize how he wants to see it"): one state for the whole
 * page, in its address and kept on this device under `key`, with one reset. The address holds only what differs from the default. */
export function useViewState<T extends ViewChoices>(key: string, defaults: T, allowed?: { [K in keyof T]?: readonly string[] },
  /** choices in the address only, never kept for the next visit (what was typed in a search box) */ passing: readonly (keyof T & string)[] = []) {
  const [params, setParams] = useSearchParams();
  const [kept, setKept] = usePersisted<Partial<ViewChoices> | null>(`stratlab.view.${key}`, null);
  const view = useMemo(() => resolveView(defaults, params, kept, allowed), [params, kept]); // eslint-disable-line react-hooks/exhaustive-deps
  const write = useCallback((next: T) => {
    setKept(Object.fromEntries(Object.entries(next).filter(([k, v]) => v !== defaults[k] && !passing.includes(k))));
    setParams((p) => { const q = new URLSearchParams(p); for (const [k, v] of Object.entries(next)) if (v === defaults[k]) q.delete(k); else q.set(k, v); return q; }, { replace: true, preventScrollReset: true });
  }, [setKept, setParams]); // eslint-disable-line react-hooks/exhaustive-deps
  const set = useCallback((patch: Partial<T>) => write({ ...view, ...patch } as T), [view, write]);
  /** `only`: these choices back to their defaults, the rest as they stand (a page's filters, not its list or its columns) */
  const reset = useCallback((only?: (keyof T)[] | object) => write(Array.isArray(only) ? { ...view, ...Object.fromEntries(only.map((k: keyof T) => [k, defaults[k]])) } as T : defaults), [view, write]); // eslint-disable-line react-hooks/exhaustive-deps
  const changed = Object.keys(defaults).filter((k) => view[k] !== defaults[k]).length;
  return { view, set, reset, changed };
}
