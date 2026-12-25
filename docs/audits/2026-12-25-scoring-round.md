# Scoring round, 25 Dec 2026: six test customers on the live site

Six customers were played on the live site after Release 228, on a phone and a computer, signed out and signed in (Pro). Nothing was bought, posted or changed.

| Customer | Score |
|---|---|
| Engineer (speed, errors, layout) | 7.5 |
| Trader (rules, tests, options, coming from Streak) | 7 |
| Beginner (first shares, on a phone) | 6.5 |
| Taxpayer (advance tax, return, US shares) | 6 |
| Analyst (themes, decks, DCF) | 6 |
| Long-term investor (company pages, analysis) | 6 |
| **Average** | **6.5** |

## What they found and the rule that fixes it (Release 236)

Each fix is one rule in one shared place, for India and the US, with a test that fails if a page stops using it.

**Figures**
- Two or three returns on equity for one company: one figure everywhere (`stock_pages.shown_roe`, `screener.return_on_equity`).
- US EBITDA left amortisation out for some filers: one definition for every filer.
- Free cash flow too low (TCS, Infosys): purchases as filed, or none, never worked out from the balance sheet; the DCF follows.
- Costco's yield counted a one-off dividend: regular dividends only, a special one apart (`app/dividends.py`). P/E and EPS on the last four quarters for whoever files quarters.
- A beat or a miss only when both figures count the same things (`intel/estimates.py`).
- Ten-year tables: every block under its own years. Lender growth under its own period.
- Demergers adjusted by one rule in every test (`app/demergers.py`); the one-year change by one rule (`own_year_change`).
- Promises settled by the measure they name; a count is never a percentage; "we haven't read it" in place of "not disclosed".

**Themes**
- The largest part and company are said from every part and every company. A company's main business decides whether it is counted. Part names say what the part makes. Headlines of an earlier day are read again.

**Words**
- An outside headline or name is never reworded. A server setting is named to the owner alone. A kept AI read never contradicts the page's results date.
- An added 2% stop is said in the builder with one tap to remove it. Paper options are said to be same-day wherever they are sold. The Streak page says only what is true.
- An empty tax year says what to add, never "nothing due"; the income form needs no trades; form names follow the year.
- The words list opens at the words, and every public company page links to it. Refund terms stand wherever a one-time purchase is sold.

**Pages**
- No plan-gated page moves as it loads; words are never split; badges wrap; the Tab key goes down the home page; tables have names of their own.
- A mistyped US ticker says so, as India's does. A failed rate is asked for again.
- Theme pages: a quarter less is sent, and the finished answer is kept while nothing about the theme has moved.

## Left for the owner to choose
- Phone lists that scroll inside the page: two customers disliked them. They follow an earlier decision, so they stay.
- Whether a new idea should start with the 2% stop at all.
- Alerts on a person's own saved rule: a new feature.
- Theme pages are long on a phone (about 55 screens for US Biotech): folding the parts would change the page's design.
