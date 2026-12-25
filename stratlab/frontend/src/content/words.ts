/* The first words a person new to shares meets, one or two plain sentences each (Release 225: a beginner found search's explanations by luck and
 * Help had nothing for them). Facts about what a word means, never what to do. Drawn on Help, signed in and signed out. */
export interface Word { word: string; text: string }
export const WORDS: Word[] = [
  { word: "Share", text: "A small part of a company. Whoever holds shares owns that part, and gets its share of any dividend." },
  { word: "Market value", text: "The price of one share times the number of shares: what the whole company is priced at today. Also called market cap." },
  { word: "Sales (revenue)", text: "What the company was paid for its goods and services, before any cost is taken off." },
  { word: "Net profit", text: "What is left of the sales after every cost, interest and tax." },
  { word: "EBITDA margin", text: "What is left of each ₹100 of sales after the running costs, before interest, tax and the yearly charge for wear on machines and buildings." },
  { word: "P/E", text: "The share price divided by one share's profit over the last four quarters. A P/E of 20 means the price is 20 years of that profit. A company with a loss has none." },
  { word: "ROE (return on equity)", text: "The year's profit as a percent of the money its owners have in the company. At 15%, every ₹100 of theirs earned ₹15." },
  { word: "Debt to equity", text: "What the company has borrowed for each rupee of its owners' money. 0.5 means 50 paise borrowed for each rupee." },
  { word: "Dividend", text: "A part of the profit paid out to shareholders in cash, so much for each share." },
  { word: "Index (NIFTY 50, SENSEX, S&P 500)", text: "A list of large companies followed as one number. When NIFTY 50 is up 1%, its 50 companies together are worth 1% more than the day before." },
  { word: "IPO", text: "The first time a company sells its shares to the public. People bid for them on set days, in whole lots." },
  { word: "Lot", text: "The smallest number of shares one bid or one contract can be for." },
  { word: "Mutual fund", text: "Many people's money put together and invested by a manager. Its NAV is what one unit of it is worth." },
  { word: "Market breadth", text: "How many companies went up and how many went down, which an index alone doesn't show." },
  { word: "Moving average (EMA, SMA)", text: "The average price of the last so many days, worked out again each day, so it draws a smoother line than the price. An EMA counts the latest days more; an SMA counts them all the same." },
  { word: "Golden cross", text: "The day the 50-day average rises above the 200-day one. The opposite is called a death cross." },
  { word: "RSI", text: "A number from 0 to 100 for how strongly a price has risen or fallen lately. Under 30 means it has mostly fallen, over 70 that it has mostly risen. The number after it is how many days it looks at." },
  { word: "Supertrend", text: "A line drawn below the price while it is rising and above it while it is falling, set further away when the price swings more. It flips sides when the price crosses it." },
  { word: "Stage 1 to 4", text: "Where a share is against its 30-week average: flat after a fall (1), rising (2, advancing), flat after a rise (3) or falling (4)." },
  { word: "Stop loss", text: "A price set in advance at which a holding is sold, so that one trade's loss is limited. In a fast fall the sale can be at a lower price than the one set." },
  { word: "Drawdown", text: "How far a value has fallen from its highest point so far. From 100 up to 150 and down to 120 is a drawdown of 20%." },
  { word: "Backtest", text: "A set of buying and selling rules run on past prices, with costs, to see what they would have done. The past doesn't promise the same again." },
];
