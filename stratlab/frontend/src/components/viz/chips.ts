/** What stands under a page's row of filters (the calm rule, Release 241): a chip for each filter that is set, wherever it was set, and the words on the
 * button that opens the rest of them. */

export interface FilterChip { /** the filter's own name: "Sectors" */ label: string; /** what it stands at: "Banks, Oil and 2 more" */ value: string; onRemove: () => void }

export interface FilterSpec { label: string; /** its value, or its values when several can be picked */ value: string | string[]; /** what it stands at when nothing is set */ fallback?: string;
  /** the names of its values; one with no name here says its value (what was typed in a box) */ options?: { value: string; label: string }[]; onRemove: () => void }

/** A chip for each filter that isn't at its default, in the order given. */
export function filterChips(specs: (FilterSpec | null | false | undefined)[]): FilterChip[] {
  return specs.flatMap((s): FilterChip[] => {
    if (!s) return [];
    const name = (v: string) => s.options?.find((o) => o.value === v)?.label ?? v;
    if (Array.isArray(s.value)) {
      if (!s.value.length) return [];
      const first = s.value.slice(0, 2).map(name), rest = s.value.length - first.length;
      return [{ label: s.label, value: rest ? `${first.join(", ")} and ${rest} more` : first.join(" and "), onRemove: s.onRemove }];
    }
    const v = s.value.trim();
    return !v || v === (s.fallback ?? "") ? [] : [{ label: s.label, value: name(v), onRemove: s.onRemove }];
  });
}

/** The button's words: how many of the filters behind it are set. */
export const moreFiltersLabel = (set = 0): string => (set > 0 ? `More filters, ${set} set` : "More filters");
