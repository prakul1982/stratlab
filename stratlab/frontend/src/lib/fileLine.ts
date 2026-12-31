/** A line of a file that was left out, named so it can be found: "Line 9". A bare "9" said nothing on a phone, where the table is cards with no headings. */
export const fileLine = (n: number | null | undefined): string => (n == null ? "–" : `Line ${n}`);
