import { OWNED } from "../components/kit/blocks/colours";
import type { IconName, Tint } from "../components/kit/blocks/icons";
/* What a person owns, by the server's classes (money_networth.CLASSES): one colour and one drawing for each on every Money page (the owner, 29 Dec 2026: "keep everything
 * consistent"). Deposits gold, Indian shares blue, funds purple, US shares teal. */
export const CLASS_TINT: Record<string, Tint> = { stocks_in: OWNED.shares, stocks_us: OWNED.us, mf: OWNED.funds, epf: OWNED.retirement, ppf: OWNED.retirement, nps: OWNED.retirement, deposits: OWNED.deposits, fd: OWNED.deposits, rd: OWNED.deposits,
  cash: OWNED.deposits, gold: OWNED.gold, sgb: OWNED.gold, property: OWNED.property, crypto: OWNED.crypto, other: OWNED.other, loan: OWNED.owed, policy: OWNED.insurance };
export const CLASS_ICON: Record<string, IconName> = { stocks_in: "line", stocks_us: "globe", mf: "pie", epf: "shield", ppf: "shield", nps: "shield", deposits: "bank", fd: "bank", rd: "bank", cash: "wallet", gold: "coins", sgb: "coins", property: "home",
  crypto: "chip", other: "bag", loan: "card", policy: "shield" };
export const tintOfClass = (c: string | null | undefined): Tint => CLASS_TINT[c ?? ""] ?? "grey";
export const iconOfClass = (c: string | null | undefined): IconName => CLASS_ICON[c ?? ""] ?? "bag";

export interface OwnedPart { id: string; name: string; value: number; tint: Tint }
const FAMILY: Record<string, [string, string]> = { stocks_in: ["shares", "Indian shares"], stocks_us: ["us", "US shares"], mf: ["funds", "Funds"], epf: ["retirement", "Retirement"], ppf: ["retirement", "Retirement"], nps: ["retirement", "Retirement"],
  deposits: ["deposits", "Deposits, cash"], cash: ["deposits", "Deposits, cash"], gold: ["gold", "Gold"], sgb: ["gold", "Gold"], property: ["property", "Property"] };
/** The few kinds a small bar can name: classes of one colour that mean the same go together, the largest `keep` stay and the rest are Others. Nothing is lost: the parts add up to the whole. */
export function ownedParts(classes: readonly { class: string; value: number }[], keep = 3): OwnedPart[] {
  const by = new Map<string, OwnedPart>();
  for (const c of classes) { if (!(c.value > 0)) continue; const [id, name] = FAMILY[c.class] ?? ["others", "Others"], had = by.get(id); if (had) had.value += c.value; else by.set(id, { id, name, value: c.value, tint: id === "others" ? "grey" : tintOfClass(c.class) }); }
  const all = [...by.values()].sort((a, b) => Number(a.id === "others") - Number(b.id === "others") || b.value - a.value);
  if (all.length <= keep + 1) return all;
  const rest = all.slice(keep);
  return [...all.slice(0, keep), { id: "others", name: "Others", value: rest.reduce((a, p) => a + p.value, 0), tint: "grey" }];
}
