/* The landing page's questions, one list: the page draws it, and the search-engine markup (FAQPage) is built from the same
 * words at build time, so the two can't say different things. Plain data: no React, so the build and the tests read it
 * as it is. An answer is a list of short paragraphs. Facts only: nothing here says what to buy or sell. */

export type Faq = { q: string; a: string[] };

export const FAQ: Faq[] = [
  { q: "Does StratLab tell me what to buy?",
    a: ["No. It shows facts: reported numbers, filings, prices and how a set of rules would have done in the past. It never says buy, sell or hold, gives no price targets or ratings, and nothing on StratLab is investment advice."] },
  { q: "Does StratLab place real trades?",
    a: ["No. Testing is on past prices and paper trading uses fake money. StratLab never places a real order. Where you see a Place on Zerodha button, it opens Zerodha's own page with the order filled in: you check it and place it there yourself."] },
  { q: "Do I need to know how to code?",
    a: ["No. You describe the idea in plain words. If something is missing, like when to sell, StratLab asks. You can also tap any rule to change it."] },
  { q: "Why not just look at the backtest return?",
    a: ["Because almost any idea can be tuned to look great on past prices. The four checks ask whether it would have worked on data it never saw, with slightly different settings, and with worse luck. They can't prove a strategy will work, but a result that fails them was most likely luck."] },
  { q: "Who can see my money data?",
    a: ["Only you. Your holdings, funds, net worth, trades and tax figures are kept per account, never shown to anyone else, and each page deletes its data in one step; Account, Your data deletes all of it, or your whole account. A mutual fund statement you upload is read once and not stored. Its password is not stored either, unless you ask StratLab to remember it, and then it is kept encrypted."] },
  { q: "Does StratLab show ads or track me?",
    a: ["Only if you allow it. StratLab asks once, with Allow and No thanks. Public pages (the landing page, company pages, the strategy library) and Free accounts may show Google ads. StratLab may also use Meta's ad measurement and Microsoft Clarity, which records how pages are used with all text hidden. Choose No thanks and none of them loads. Basic and Pro have no ads.",
      "They may set cookies. The Privacy policy lists what each does and how to change your answer. None of them runs on Money, tax, holdings, net worth, Account or payment pages, and none is in emails."] },
  { q: "Does StratLab file my tax return?",
    a: ["No. The tax report is an estimate to check with a chartered accountant, and the ITR-ready export lays out your year the way the ITR-2 and ITR-3 schedules ask for it. You or your CA file the return."] },
  { q: "Can I backtest options?",
    a: ["Yes, on Pro, on the exchanges' end-of-day prices. Build a structure of up to eight legs in the Options builder and press Backtest this structure: strikes by distance from the money, premium or model delta, entered on a weekday, some days before expiry or on a notebook's signal, with the verdict's four checks and the real costs. It fills at each day's close, not intraday, and the daily files are read on demand for NSE index and stock options (BSE SENSEX from 2024).",
      "A notebook can also backtest a single listed futures or options contract on that contract's own past prices. Options can be paper traded too: live on NSE, BSE, MCX and NSE currency option prices, with fills at the real bid and ask, same-day only (every trade opens and closes on one market day). The Greeks and the payoff before expiry are model estimates, labelled with their inputs."] },
  { q: "How do invite rewards work?",
    a: ["You and a friend can each get a free month of Basic. Your invite link is on the Invite friends page, in the account menu (or at stratlab.studio/invite).",
      "Your friend: joins with your link and uses StratLab on 3 different days in their first 14 days. They then get a free month of Basic.",
      "You: a free month of Basic when such a friend becomes active, for your first 2 friends in any 12 months. Another free month when a friend you invited pays for a plan (their first payment, within 90 days of joining), again for your first 2 paying friends in 12 months. After that, each further paying friend gives you 8 days free, up to 8 times in 12 months.",
      "When your friend runs a first backtest, you both also get 5 more backtests that month (for up to 5 friends a month).",
      "If you already pay for a plan, your free time is saved and starts when your paid plan ends."] },
  { q: "What does it cost, and can I cancel?",
    a: ["The Free plan costs nothing, and a new account starts with 7 days of Pro, free and with no card. Basic and Pro are paid monthly or yearly; the Plans page (stratlab.studio/plans) shows each price and what each plan adds.",
      "The Plans page says, before you pay, whether a plan renews. One that renews can be cancelled any time from Account → Your plan; one sold as one payment ends by itself. A plan payment, monthly or yearly, is refunded in full if you ask within 7 days of it and haven't downloaded a deck or an Excel model since, once a person; after that the period isn't refunded, but a double charge, a charge after cancelling or a plan that didn't start always is. The Cancellation and refunds page (stratlab.studio/refunds) has the details."] },
];

/** An answer as one block of text, for the page's markup for search engines. */
export const faqText = (f: Faq) => f.a.join(" ");
