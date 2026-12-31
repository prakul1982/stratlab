import { useEffect, useRef } from "react";
import { keeper, type Keeper } from "./saves";

/** A page's settings object, saved whole on each change (lib/saves.ts): `value` as the page has it, `put` saves it, `show` puts it on the page. Returns how to change it;
 * a refused save is thrown once the page is back to what the server last took. */
export function useKept<T>(value: T | null | undefined, put: (v: T) => Promise<T | void>, show: (v: T) => void): Keeper<T>["set"] {
  const now = useRef({ put, show }); now.current = { put, show };
  const k = useRef<Keeper<T> | null>(null);
  k.current ??= keeper<T>({ put: (v) => now.current.put(v), show: (v) => { if (v !== null) now.current.show(v); } });
  useEffect(() => { if (value != null) k.current!.read(value); }, [value]);
  return k.current.set;
}
