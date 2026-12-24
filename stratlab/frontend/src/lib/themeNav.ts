/* A theme page's sections, for the bar at its top (kit/PageNav.tsx): which group each is in. No imports, so the unit tests run it as it is. */

/** The groups in the page's own order (theme_engine/docs/analysis.py SECTIONS), and what the ids of each start with. */
const GROUPS: [string, RegExp][] = [
  ["Overview", /^(cover|value_chain|money|about|summary)/],
  ["The parts", /^layer/],
  ["Revenue and margins", /^(trend_|scorecard|economics|bridge|growth_margin|costs)/],
  ["Measures and valuation", /^(sector_lens|lens_|family_|size_|balance|quarter|events|price|ownership|industry_)/],
  ["Companies", /^(profile|carriers|member_)/],
  ["News and notes", /^(claims|appendix)/],
];

/** Each section once, by its name, with its group. A group is one unbroken run of the page: a section whose id is new here, or belongs to a
 *  group the page has already left, stays with the sections it stands among, so the bar never sends the reader back up. */
export function themeNav(sections: { id: string; title?: string | null }[]): { id: string; label: string; group: string }[] {
  let at = 0;
  return sections.filter((s, i, all) => s.title && all.findIndex((x) => x.title === s.title) === i).map((s) => {
    at = Math.max(at, GROUPS.findIndex(([, rx]) => rx.test(s.id)));
    return { id: `te-${s.id}`, label: s.id === "cover" ? "At a glance" : s.title as string, group: GROUPS[at][0] };
  });
}
