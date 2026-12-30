import type { Tint } from "./icons";
/* One colour for one thing across the site (the owner, 29 Dec: "keep everything consistent"). */
/** What a person owns. */
export const OWNED = { deposits: "gold", shares: "blue", funds: "purple", us: "teal", retirement: "green", gold: "gold", property: "orange", crypto: "grey", bonds: "teal", insurance: "teal", owed: "red", other: "grey" } as const satisfies Record<string, Tint>;
/** What a coming date is about. Orange is kept for a date inside a week, and for tax due. */
export const DATED = { result: "blue", tax: "blue", dividend: "green", split: "green", ipo: "purple", market: "teal", call: "grey", own: "gold", expiry: "teal", holiday: "grey" } as const satisfies Record<string, Tint>;
export type DatedKind = keyof typeof DATED;
export const SPACE_TINT = { mine: "blue", trade: "orange", invest: "green", money: "gold" } as const satisfies Record<string, Tint>;
/** The order the parts of one whole are drawn in when they have no colour of their own (sectors, themes): the largest first, "Others" always grey. */
export const PARTS: Tint[] = ["blue", "gold", "green", "purple", "teal", "orange", "red"];
