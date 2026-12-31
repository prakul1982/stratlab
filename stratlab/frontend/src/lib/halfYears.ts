/* A small Indian company files its results twice a year, and each column of its quarters' table is then six months (the server's half_years says so: `months` 6 on the
 * table). One place for the words, so a page never calls a half-year a quarter. */
type Table = { months?: number } | null | undefined;
/** "quarter", or "half-year" when the table's columns are six months each. */
export const perWord = (t: Table): "quarter" | "half-year" => (t?.months === 6 ? "half-year" : "quarter");
export const perWords = (t: Table): string => (t?.months === 6 ? "Half-years" : "Quarters");
/** How many of the table's columns make twelve months. */
export const perYear = (t: Table): number => (t?.months === 6 ? 2 : 4);
