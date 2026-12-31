import { useCallback, useEffect, useMemo, useState, type Dispatch, type SetStateAction } from "react";
import { useLocation, useNavigate, useSearchParams } from "react-router-dom";
import { usePersisted } from "./persist";
import { parseCustom } from "../components/viz/chips";

export type ViewChoices = Record<string, string>;

/** In a choice's list of allowed values: what is typed under its "Custom…" too (components/viz Pick `custom`). */
export const TYPED = "c:*";

/** A table's columns are the reader's own way to look, not what is shown: a link that says nothing of them leaves the reader's. */
const OWN_LOOK = /cols$/;

/** Whether the address says anything of this view: then it says all of it, as it leaves out only what stands at its default. */
export const namedIn = (defaults: ViewChoices, url: URLSearchParams): boolean => Object.keys(defaults).some((k) => url.has(k));

/** What each choice stands at. An address that names any of them is a view as it was set, so the rest stand at their defaults (31 Dec 2026: a shared link opened
 * under the reader's own kept filters too, and showed fewer rows than its sender saw); one that names none opens what this device kept from the last visit,
 * then the page's own defaults. A value the page no longer offers falls back, never an empty control. */
export function resolveView<T extends ViewChoices>(defaults: T, url: URLSearchParams, kept: Partial<ViewChoices> | null, allowed?: { [K in keyof T]?: readonly string[] }): T {
  const out = { ...defaults }, named = namedIn(defaults, url);
  for (const k of Object.keys(defaults) as (keyof T & string)[]) {
    const ok = (v: unknown): v is string => typeof v === "string" && (!allowed?.[k] || (v !== TYPED && allowed[k]!.includes(v)) || (allowed[k]!.includes(TYPED) && parseCustom(v) != null));
    const u = url.get(k), s = named && !OWN_LOOK.test(k) ? undefined : kept?.[k];
    out[k] = (ok(u) ? u : ok(s) ? s : defaults[k]) as T[typeof k];
  }
  return out;
}

/** Put choices in the address without a new step back. Read from the window, not from what was drawn: several of a page's hooks fill theirs in the same moment, and
 * a page being left must not write itself back over the one being opened. */
function usePut() {
  const nav = useNavigate(), { pathname } = useLocation();
  return (change: (q: URLSearchParams) => boolean) => {
    const { pathname: here, search, hash } = window.location, q = new URLSearchParams(search);
    if (here !== pathname || !change(q)) return;
    nav({ search: q.size ? `?${q}` : "", hash }, { replace: true, preventScrollReset: true, state: (window.history.state as { usr?: unknown } | null)?.usr });
  };
}

/** A page's filters and view choices (Release 241, the owner: "maximum level a person can personalize how he wants to see it"): one state for the whole
 * page, in its address and kept on this device under `key`, with one reset. The address holds only what differs from the default, a view that came from
 * the last visit too, so copying it shares what is on the screen. */
export function useViewState<T extends ViewChoices>(key: string, defaults: T, allowed?: { [K in keyof T]?: readonly string[] },
  /** choices in the address only, never kept for the next visit (what was typed in a search box) */ passing: readonly (keyof T & string)[] = []) {
  const [params, setParams] = useSearchParams();
  const [kept, setKept] = usePersisted<Partial<ViewChoices> | null>(`stratlab.view.${key}`, null);
  const view = useMemo(() => resolveView(defaults, params, kept, allowed), [params, kept]); // eslint-disable-line react-hooks/exhaustive-deps
  const put = usePut(), said = namedIn(defaults, params) ? "" : Object.keys(defaults).filter((k) => view[k] !== defaults[k]).map((k) => `${encodeURIComponent(k)}=${encodeURIComponent(view[k])}`).join("&");
  useEffect(() => {
    if (said) put((q) => { if (namedIn(defaults, q)) return false; for (const [k, v] of new URLSearchParams(said)) q.set(k, v); return true; });
  }, [said, params]); // eslint-disable-line react-hooks/exhaustive-deps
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

/* The figures a reader types into a sum (31 Dec 2026: a reload lost all of them, and a shared address opened the sum at its first figures). They stand in the
 * address, only the ones that differ from where the sum opens, as `name~figure` one after another: never kept on the device, as they are of one company. */
export type SumInputs = Record<string, number | string>;
/** The figures a sum's boxes take, by name: [least, most]. */
export type InputLimits = Readonly<Record<string, readonly [number, number]>>;
/** Where the address leaves a sum: its opening figures with the address's own over them. A name the sum hasn't, a figure that is none, or a word it doesn't offer is left out;
 * with `limits`, so is a figure no box of the page would take. */
export function readInputs<T extends object>(open: T, said: string | null, words: { [K in keyof T]?: readonly string[] } = {}, limits?: InputLimits): T {
  const out = { ...open } as SumInputs, first = open as SumInputs;
  for (const part of (said ?? "").split("_")) {
    const [k, v] = [part.slice(0, part.indexOf("~")), part.slice(part.indexOf("~") + 1)];
    if (!Object.keys(first).includes(k) || v === "") continue;
    if (typeof first[k] === "string") { if ((words as Record<string, readonly string[] | undefined>)[k]?.includes(v)) out[k] = v; }
    else if (Number.isFinite(Number(v)) && (!limits || (limits[k] && Number(v) >= limits[k][0] && Number(v) <= limits[k][1]))) out[k] = Number(v);
  }
  return out as T;
}
export const writeInputs = <T extends object>(open: T, now: T): string => Object.keys(open).filter((k) => (now as SumInputs)[k] !== (open as SumInputs)[k])
  .map((k) => `${k}~${typeof (now as SumInputs)[k] === "number" ? Number(((now as SumInputs)[k] as number).toPrecision(12)) : (now as SumInputs)[k]}`).join("_");

/** A sum's figures as state, in the address under `name` a moment after the last change (a slider moves many times a second). */
export function useInputs<T extends object>(name: string, open: T, words?: { [K in keyof T]?: readonly string[] }, limits?: InputLimits): [T, Dispatch<SetStateAction<T>>] {
  const put = usePut();
  const [x, setX] = useState<T>(() => readInputs(open, new URLSearchParams(window.location.search).get(name), words, limits));
  const said = writeInputs(open, x);
  useEffect(() => {
    const at = window.setTimeout(() => put((q) => { if ((q.get(name) ?? "") === said) return false; if (said) q.set(name, said); else q.delete(name); return true; }), 300);
    return () => window.clearTimeout(at);
  }, [name, said]); // eslint-disable-line react-hooks/exhaustive-deps
  return [x, setX];
}
