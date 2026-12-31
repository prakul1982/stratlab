/* The first words a person new to shares meets, one or two plain sentences each (Release 225: a beginner found search's explanations by luck and
 * Help had nothing for them). Facts about what a word means, never what to do. Drawn on Help, signed in and signed out. */
import { EVERY_WORD, type ShortGroup } from "../lib/words";

export type WordGroup = ShortGroup;
export interface Word { word: string; group: WordGroup; text: string }
/** The first ones, told at more length: all that a visitor who isn't signed in is shown at once. */
export const FIRST_WORDS: Word[] = [
  { word: "Share", group: "company", text: "A small part of a company. Whoever holds shares owns that part, and gets its share of any dividend." },
  { word: "Market value", group: "prices", text: "The price of one share times the number of shares: what the whole company is priced at today. Also called market cap." },
  { word: "Sales (revenue)", group: "company", text: "What the company was paid for its goods and services, before any cost is taken off." },
  { word: "Net profit", group: "company", text: "What is left of the sales after every cost, interest and tax." },
  { word: "EBITDA margin", group: "company", text: "What is left of each ₹100 of sales after the running costs, before interest, tax and the yearly charge for wear on machines and buildings." },
  { word: "P/E", group: "prices", text: "The share price divided by one share's profit over the last four quarters. A P/E of 20 means the price is 20 years of that profit. A company with a loss has none." },
  { word: "ROE (return on equity)", group: "company", text: "The year's profit as a percent of the money its owners have in the company. At 15%, ₹1,000 of theirs earned ₹150 in the year." },
  { word: "Debt to equity", group: "company", text: "What the company has borrowed for each rupee of its owners' money. 0.5 means 50 paise borrowed for each rupee." },
  { word: "Dividend", group: "prices", text: "A part of the profit paid out to shareholders in cash, so much for each share." },
  { word: "Index (NIFTY 50, SENSEX, S&P 500)", group: "prices", text: "A list of large companies followed as one number. When NIFTY 50 is up 1%, its 50 companies together are worth 1% more than the day before." },
  { word: "IPO", group: "prices", text: "The first time a company sells its shares to the public. People bid for them on set days, in whole lots." },
  { word: "Lot", group: "prices", text: "The smallest number of shares one bid or one contract can be for." },
  { word: "Mutual fund", group: "prices", text: "Many people's money put together and invested by a manager. Its NAV is what one unit of it is worth." },
  { word: "Market breadth", group: "prices", text: "How many companies went up and how many went down, which an index alone doesn't show." },
  { word: "Moving average (EMA, SMA)", group: "chart", text: "The average price of the last so many days, worked out again each day, so it draws a smoother line than the price. An EMA counts the latest days more; an SMA counts them all the same." },
  { word: "Golden cross", group: "chart", text: "The day the 50-day average rises above the 200-day one. The opposite is called a death cross." },
  { word: "RSI", group: "chart", text: "A number from 0 to 100 for how strongly a price has risen or fallen lately. Under 30 means it has mostly fallen, over 70 that it has mostly risen. The number after it is how many days it looks at." },
  { word: "Supertrend", group: "chart", text: "A line drawn below the price while it is rising and above it while it is falling, set further away when the price swings more. It flips sides when the price crosses it." },
  { word: "Stage 1 to 4", group: "chart", text: "Where a share is against its 30-week average: flat after a fall (1), rising (2, advancing), flat after a rise (3) or falling (4)." },
  { word: "Stop loss", group: "test", text: "A price set in advance at which a holding is sold, so that one trade's loss is limited. In a fast fall the sale can be at a lower price than the one set." },
  { word: "Drawdown", group: "test", text: "How far a value has fallen from its highest point so far. From 100 up to 150 and down to 120 is a drawdown of 20%." },
  { word: "Backtest", group: "test", text: "A set of buying and selling rules run on past prices, with costs, to see what they would have done. The past doesn't promise the same again." },
];
/** The other names each of the first ones goes by, so none is told twice. */
const TOLD = ["EBITDA", "P/E", "ROE", "Debt to equity", "Lot", "Breadth", "EMA", "Golden cross", "RSI", "Supertrend", "Stage 2", "Stop loss", "Drawdown", "Backtest"];
/** Every word on Help: the first ones, then each short name a page's (i) tells (lib/words.ts), so a name told there can be looked up here. */
export const WORDS: Word[] = [...FIRST_WORDS, ...EVERY_WORD.filter((w) => !TOLD.includes(w.name)).map((w) => ({ word: w.name, group: w.group, text: w.means[0].toUpperCase() + w.means.slice(1) }))];

const plain = (s: string) => s.toLowerCase().replace(/[^a-z0-9&/+ ]+/g, " ").replace(/\s+/g, " ").trim();
/** The word a search or a question names and nothing else ("TDS", "what is max pain?", "what does NAV mean"): that word, else none. */
export function wordAsked(q: string): Word | null {
  const t = plain(q).replace(/^(?:what (?:is|are|does|do)|what s|whats|meaning of|explain|define) (?:an? |the )?/, "").replace(/ (?:mean|means|meaning|stand for)$/, "");
  return t.length < 2 ? null : WORDS.find((w) => [w.word, ...w.word.split(/[(),]| and | or /)].map(plain).some((n) => n && (n === t || `${n}s` === t || n === `${t}s`))) ?? null;
}
/** The other names a figure's label uses for a word of the list. */
const ALSO: [RegExp, string][] = [[/^Return on equity$/, "ROE (return on equity)"], [/^Return on assets$/, "ROA"], [/^Operating margin$/, "OPM"], [/^Revenue growth$/, "Sales growth"], [/^Gross bad loans$/, "Bad loans (NPA)"],
  [/^Long-term debt to equity$/, "Debt to equity"], [/^Price range$/, "Price band"]];
/** What a figure's label means, when it is one of the site's explained words ("P/E", "Lot"): the one list Help shows, never a second wording. */
export const meaningOf = (label: string): string | undefined => { const name = ALSO.find(([re]) => re.test(label))?.[1] ?? label; return WORDS.find((w) => w.word === name)?.text; };
/** Figures with their labels' meanings: the label is then pressed for it where it stands (31 Dec 2026: a reader new to shares met "P/E 24.1x" and
 * "Debt to equity" at the top of a company, and the words that explain themselves were in a table further down). */
export const withMeanings = <T extends { label: string }>(figures: T[]): (T & { means?: string })[] => figures.map((f) => ({ ...f, means: meaningOf(f.label) }));
/** An explanation of the same name ("Supertrend", "P/E ratio (price to earnings)") already tells the word, and more. */
export const toldBy = (w: Word, title?: string): boolean => !!title && ` ${plain(title)} `.startsWith(` ${plain(w.word.split(/[(,]/)[0])} `);
