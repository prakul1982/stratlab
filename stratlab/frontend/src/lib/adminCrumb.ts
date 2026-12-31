import { useSyncExternalStore } from "react";
/** What the trail over an Admin page says after "Admin": its group and its name. Admin's own list of pages is read only there, so it tells the trail, and nobody else loads the list. */
export type AdminCrumb = { group: string; to: string; page: string } | null;
let now: AdminCrumb = null;
const ears = new Set<() => void>();
export function setAdminCrumb(next: AdminCrumb): void { if (next?.page === now?.page && next?.group === now?.group) return; now = next; ears.forEach((f) => f()); }
const listen = (f: () => void) => { ears.add(f); return () => { ears.delete(f); }; };
export const useAdminCrumb = (): AdminCrumb => useSyncExternalStore(listen, () => now, () => null);
