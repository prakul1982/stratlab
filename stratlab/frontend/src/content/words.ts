/* The first words a person new to shares meets, one or two plain sentences each (Release 225: a beginner found search's explanations by luck and
 * Help had nothing for them). Facts about what a word means, never what to do. Drawn on Help, signed in and signed out. */
export interface Word { word: string; text: string }
export const WORDS: Word[] = [
  { word: "Share", text: "A small part of a company. Whoever holds shares owns that part, and gets its share of any dividend." },
  { word: "Market value", text: "The price of one share times the number of shares: what the whole company is priced at today. Also called market cap." },
  { word: "Sales (revenue)", text: "What the company was paid for its goods and services, before any cost is taken off." },
  { word: "Net profit", text: "What is left of the sales after every cost, interest and tax." },
  { word: "P/E", text: "The share price divided by one share's profit over the last four quarters. A P/E of 20 means the price is 20 years of that profit. A company with a loss has none." },
  { word: "ROE (return on equity)", text: "The year's profit as a percent of the money its owners have in the company. At 15%, every ₹100 of theirs earned ₹15." },
  { word: "Debt to equity", text: "What the company has borrowed for each rupee of its owners' money. 0.5 means 50 paise borrowed for each rupee." },
  { word: "Dividend", text: "A part of the profit paid out to shareholders in cash, so much for each share." },
  { word: "Index (NIFTY 50, SENSEX, S&P 500)", text: "A list of large companies followed as one number. When NIFTY 50 is up 1%, its 50 companies together are worth 1% more than the day before." },
  { word: "IPO", text: "The first time a company sells its shares to the public. People bid for them on set days, in whole lots." },
  { word: "Lot", text: "The smallest number of shares one bid or one contract can be for." },
  { word: "Mutual fund", text: "Many people's money put together and invested by a manager. Its NAV is what one unit of it is worth." },
  { word: "Market breadth", text: "How many companies went up and how many went down, which an index alone doesn't show." },
  { word: "Backtest", text: "A set of buying and selling rules run on past prices, with costs, to see what they would have done. The past doesn't promise the same again." },
];
