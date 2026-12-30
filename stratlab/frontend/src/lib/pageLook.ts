import { SPACE_TINT, type IconName, type Tint } from "../components/kit/blocks";
import type { SpaceId } from "./nav";

/* Each page's drawing in a list of pages (All features, Help's "Where things are"), one place, so a page looks the same in both. A page added to lib/nav.ts
 * without one here has its space's own drawing. */
export type Look = [IconName, Tint];
export const SPACE_LOOK: Record<"mine" | SpaceId, Look> = { mine: ["compass", SPACE_TINT.mine], trade: ["candles", SPACE_TINT.trade], invest: ["building", SPACE_TINT.invest], money: ["wallet", SPACE_TINT.money] };
const LOOK: Record<string, Look> = {
  "/mine": ["home", "blue"], "/news": ["news", "purple"], "/research/watchlist": ["eye", "blue"], "/calendar": ["calendar", "gold"], "/settings#accounts": ["link", "green"], "/settings": ["sliders", "grey"], "/account": ["person", "blue"],
  "/plans": ["card", "gold"], "/invite": ["gift", "purple"], "/app": ["download", "green"], "/assistant": ["chip", "purple"], "/help": ["question", "blue"], "/contact": ["mail", "orange"],
  "/notebooks": ["book", "gold"], "/library": ["layers", "blue"], "/import": ["upload", "green"], "/options/backtest": ["layers", "orange"], "/paper": ["pulse", "green"], "/options": ["swap", "blue"], "/trade/signals": ["bell", "orange"],
  "/trade/replay": ["play", "purple"], "/trade/journal": ["book", "purple"], "/trade/positioning": ["scale", "orange"], "/trade/fo-changes": ["calendar", "gold"], "/trade/closing-auction": ["clock", "blue"], "/trade/events": ["flag", "teal"],
  "/research/themes": ["globe", "purple"], "/research": ["search", "blue"], "/research/compare": ["scale", "purple"], "/research/filings": ["doc", "grey"], "/invest/business-updates": ["factory", "orange"], "/invest/groups": ["people", "gold"], "/invest/holders": ["person", "teal"],
  "/research/screens": ["sliders", "blue"], "/research/scan": ["line", "green"], "/research/search": ["search", "grey"], "/research/pulse": ["pulse", "blue"], "/invest/heatmap": ["grid", "green"], "/invest/movers": ["bars", "orange"], "/research/rotation": ["swap", "purple"],
  "/invest/breadth": ["split", "teal"], "/invest/flows": ["coins", "gold"], "/invest/etf-gaps": ["scale", "blue"], "/invest/funds": ["pie", "purple"], "/invest/margin-funding": ["bank", "orange"], "/invest/stock-lending": ["swap", "teal"],
  "/alerts": ["bell", "orange"], "/research/results": ["doc", "blue"], "/research/corporate-actions": ["coins", "green"], "/invest/ipos": ["flag", "purple"], "/research/earnings-calls": ["people", "grey"],
  "/holdings": ["list", "blue"], "/money/mutual-funds": ["pie", "purple"], "/money/net-worth": ["wallet", "green"], "/tax-report": ["receipt", "orange"], "/money/tax-tools": ["percent", "gold"], "/money/itr": ["doc", "blue"], "/money/us-tax": ["globe", "teal"],
  "/money/calendar": ["calendar", "gold"], "/money/sip-test": ["line", "green"], "/money/rates": ["percent", "teal"],
};
export const pageLook = (to: string, space: "mine" | SpaceId): Look => LOOK[to] ?? SPACE_LOOK[space];
