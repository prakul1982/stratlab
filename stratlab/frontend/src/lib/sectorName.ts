/** A company's sector in words: one we hold none for is "Other", in the sector filter, the picture's group and the table's cell alike (a filter's "Other" stood over rows
 * that said "–"). */
export const sectorName = (...told: (string | null | undefined)[]): string => told.find((s) => s) || "Other";
