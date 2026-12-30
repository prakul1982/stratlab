import { base, type P } from "./IconsLite";
import { Bell, Book, Calendar, Compass, Layers, Lens, Library, Markets, News, Pin, Pulse, Receipt, Search, Upload, Wallet } from "./Icons";
import type { ReactNode } from "react";
import type { SpaceView } from "../lib/spaces";

/* The menu's own drawings ("Contents"), here and not in Icons.tsx: that file rides in what every visitor downloads, and only a signed-in page
 * has the menu (the landing page's budget, e2e/review-r5). */
export const Home = ({ size }: P) => <svg {...base(size)}><path d="m4 11 8-7 8 7v9h-5v-6H9v6H4z" /></svg>;
export const Building = ({ size }: P) => <svg {...base(size)}><path d="M4 20V8l8-4 8 4v12zM9 20v-5h6v5" /></svg>;
export const Rows = ({ size }: P) => <svg {...base(size)}><path d="M4 6h10M4 12h16M4 18h7" /></svg>;

/** Icons a menu entry can name (NavGroup.icon, NavPage.icon). */
export const ICONS: Record<string, (p: { size?: number }) => ReactNode> = { book: Book, receipt: Receipt, bell: Bell, lens: Lens, news: News, pin: Pin, pulse: Pulse, layers: Layers, library: Library,
  upload: Upload, search: Search, compass: Compass, wallet: Wallet, calendar: Calendar, markets: Markets, building: Building, rows: Rows };

/** Each space's icon and colour, the same in the switch, on a phone's bottom bar and in the icon squares of its entries. */
export const SPACE_LOOK: Record<SpaceView, { icon: (p: { size?: number }) => ReactNode; tint: Tint }> = {
  mine: { icon: Home, tint: "blue" }, trade: { icon: Markets, tint: "orange" }, invest: { icon: Pulse, tint: "green" }, money: { icon: Wallet, tint: "gold" },
};
export type Tint = "blue" | "orange" | "green" | "gold" | "purple" | "grey";

/** The icon square a menu row starts with, in its space's colour. */
export function Square({ icon: Icon, tint }: { icon: (p: { size?: number }) => ReactNode; tint: Tint }) {
  return <span className="side-sq" data-tint={tint} aria-hidden="true"><Icon size={16} /></span>;
}
