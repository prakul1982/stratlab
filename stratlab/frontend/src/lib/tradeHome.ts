/* The Trade home's ideas to start from (Release 241). */
/** Ideas to start from, said short; a press writes the whole of it in the box. `basic`: it needs an indicator Free doesn't have, tagged so there (DP1-003). */
export const IDEA_STARTS: { say: string; text: string; basic?: boolean }[] = [
  { say: "A stock breaks its 52-week high", text: "Buy RELIANCE when the price closes above the highest high of the last 252 days, with a 10% trailing stop", basic: true },
  { say: "Golden cross on NIFTY 50", text: "Buy NIFTY 50 when the 50-day average crosses above the 200-day average, sell when it crosses back below" },
  { say: "RELIANCE falls too fast", text: "Buy RELIANCE when RSI drops below 30, sell when it goes back above 55" },
];
