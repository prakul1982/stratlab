/* The line drawings of the outlined boxes, one name each, in the menu icons' style (24 by 24, one weight). Only pages after sign-in or with boxes load them. */
const D = {
  pulse: "M3 12h4l3-8 4 16 3-8h4", compass: "M12 3a9 9 0 100 18 9 9 0 000-18zM15 9l-2 5-4 1 2-5z", wallet: "M4 7h15v12H4zM4 7l11-3v3M15 13h4", calendar: "M4 6h16v14H4zM4 10h16M8 3v4M16 3v4",
  list: "M9 6h11M9 12h11M9 18h11M4 6h1M4 12h1M4 18h1", warn: "M12 4l9 16H3zM12 10v4M12 17v.5", news: "M4 5h13v14H4zM17 9h3v10h-3M7 9h7M7 13h7", person: "M12 12a4 4 0 100-8 4 4 0 000 8zM5 20c1-4 4-5 7-5s6 1 7 5",
  people: "M9 11a3.5 3.5 0 100-7 3.5 3.5 0 000 7zM2.500 20c.7-3.800 3.300-5 6.500-5s5.800 1.200 6.500 5M16 4.500a3.500 3.500 0 010 6.500M18 15.300c2 .7 3.200 2.200 3.500 4.700", home: "M4 10l8-6 8 6v10H4zM10 20v-6h4v6",
  doc: "M6 3h9l4 4v14H6zM9 11h7M9 15h7", check: "M4 12l5 5L20 6", bars: "M5 20V10M12 20V4M19 20v-7", line: "M4 17l5-6 4 3 7-8M4 21h16", fall: "M4 5l5 6 4-3 7 8M4 21h16", candles: "M7 4v3M7 15v4M5 7h4v8H5zM16 3v4M16 16v5M14 7h4v9h-4z",
  building: "M5 21V4h9v17M14 9h5v12M8 8h3M8 12h3M8 16h3M3 21h18", factory: "M3 21V10l6 4v-4l6 4V4h6v17zM7 17h1M12 17h1M17 17h1", bank: "M3 10l9-6 9 6M5 10v8M10 10v8M14 10v8M19 10v8M3 21h18",
  coins: "M9 5c3.300 0 6 1.100 6 2.500S12.300 10 9 10 3 8.900 3 7.500 5.700 5 9 5zM3 7.500V12c0 1.400 2.700 2.500 6 2.500M15 10.500c3.300 0 6 1.100 6 2.500s-2.700 2.500-6 2.500S9 14.400 9 13s2.700-2.500 6-2.500zM9 13v4.500c0 1.400 2.700 2.500 6 2.500s6-1.100 6-2.500V13",
  percent: "M19 5L5 19M7.500 9.500a2 2 0 100-4 2 2 0 000 4zM16.500 18.500a2 2 0 100-4 2 2 0 000 4z", shield: "M12 3l7 3v5c0 5-3 8-7 10-4-2-7-5-7-10V6zM9 12l2 2 4-4", globe: "M12 3a9 9 0 100 18 9 9 0 000-18zM3 12h18M12 3c3 3 3 15 0 18M12 3c-3 3-3 15 0 18",
  scale: "M12 4v16M7 20h10M5 8h14M5 8l-3 6h6zM19 8l-3 6h6z", info: "M12 3a9 9 0 100 18 9 9 0 000-18zM12 11v5M12 8v.01", clock: "M12 3a9 9 0 100 18 9 9 0 000-18zM12 7v5l3 2", bag: "M5 8h14l1 13H4zM9 8V6a3 3 0 016 0v2", download: "M12 4v11M7 11l5 5 5-5M5 20h14", upload: "M12 16V5M7 9l5-5 5 5M5 20h14",
  trash: "M4 7h16M9 7V4h6v3M6 7l1 13h10l1-13", mail: "M3 6h18v12H3zM3 7l9 7 9-7", sliders: "M4 7h9M17 7h3M4 17h3M11 17h9M15 5v4M9 15v4", split: "M12 21v-8M12 13L6 4M12 13l6-9M6 8V4h4M14 4h4v4", star: "M12 3l2.700 5.600 6.100.8-4.500 4.200 1.100 6.100L12 16.800 6.600 19.700l1.100-6.100-4.500-4.200 6.100-.8z",
  bolt: "M13 3L5 14h6l-1 7 8-11h-6z", pie: "M12 3v9h9a9 9 0 11-9-9zM16 3.600A9 9 0 0120.400 8H16z", target: "M12 3a9 9 0 100 18 9 9 0 000-18zM12 7.500a4.500 4.500 0 100 9 4.500 4.500 0 000-9zM12 11.900v.2", gift: "M4 9h16v4H4zM6 13h12v8H6zM12 9v12M12 9c-2-5-6-4-5-1.500C7.500 9 12 9 12 9zM12 9c2-5 6-4 5-1.500C16.500 9 12 9 12 9z",
  key: "M8 16a4 4 0 100-8 4 4 0 000 8zM12 12h9M18 12v4", grid: "M4 4h7v7H4zM13 4h7v7h-7zM4 13h7v7H4zM13 13h7v7h-7z", receipt: "M6 3h12v18l-3-2-3 2-3-2-3 2zM9 8h6M9 12h6", bell: "M6 16v-5a6 6 0 0112 0v5l2 2H4zM10 21h4", eye: "M2 12c3-5 6-7 10-7s7 2 10 7c-3 5-6 7-10 7s-7-2-10-7zM12 9a3 3 0 100 6 3 3 0 000-6z",
  search: "M11 4a7 7 0 100 14 7 7 0 000-14zM16 16l5 5", book: "M5 4h11a3 3 0 013 3v13H8a3 3 0 01-3-3zM5 17a3 3 0 013-3h11", flag: "M6 21V4M6 5h12l-3 4 3 4H6", plus: "M12 5v14M5 12h14", swap: "M4 8h14l-4-4M20 16H6l4 4", layers: "M12 3l9 5-9 5-9-5zM3 13l9 5 9-5", oil: "M12 3c4 5 6 8 6 11a6 6 0 01-12 0c0-3 2-6 6-11z",
  chip: "M7 7h10v10H7zM10 3v4M14 3v4M10 17v4M14 17v4M3 10h4M3 14h4M17 10h4M17 14h4", heart: "M12 20C5 15 3 12 3 8.500A4.500 4.500 0 0112 7a4.500 4.500 0 019 1.500C21 12 19 15 12 20z", tag: "M4 4h8l8 8-8 8-8-8zM8 8v.1", link: "M10 14a4 4 0 005.700 0l3-3A4 4 0 0013 5.300l-1 1M14 10a4 4 0 00-5.700 0l-3 3a4 4 0 005.700 5.700l1-1",
  question: "M12 3a9 9 0 100 18 9 9 0 000-18zM9.500 9.500a2.500 2.500 0 113.500 2.300c-.6.3-1 .9-1 1.600M12 17v.1", lock: "M5 11h14v10H5zM8 11V7a4 4 0 018 0v4", play: "M7 4l12 8-12 8z", card: "M3 6h18v12H3zM3 10h18M7 15h4",
} as const;
export type IconName = keyof typeof D;
export type Tint = "blue" | "green" | "purple" | "gold" | "orange" | "red" | "teal" | "grey";

export function BoxIcon({ name, size = 20 }: { name: IconName; size?: number }) {
  return <svg viewBox="0 0 24 24" width={size} height={size} fill="none" stroke="currentColor" strokeWidth={1.8} strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d={D[name]} /></svg>;
}
/** A drawing on its own small square, in the colour of the thing it stands for (blocks/colours.ts). */
export function IconSquare({ icon, tint = "grey", size = 40 }: { icon: IconName; tint?: Tint; size?: number }) {
  return <span className="kb-ic" data-tint={tint} style={{ width: size, height: size }} aria-hidden="true"><BoxIcon name={icon} size={Math.round(size / 2)} /></span>;
}
export const Turn = () => <svg className="kb-turn" width="14" height="9" viewBox="0 0 14 9" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="M1.5 1.500L7 7l5.500-5.500" /></svg>;
