# Every review StratLab has had, and what is used again

Found on 29 Dec 2026 from the change log, the commits, the code's own notes and the test files.

| When | Review | What it looked at |
|---|---|---|
| Oct 2026 | Rounds R3 to R14, r16, round 22, R26 | Every page before and after a change: visual (V), whole-app order (O), money (M), trade (T), phone (P), signed out |
| Late Oct to Dec | LIVE1 to LIVE25, about 45 reports on the live site | A: figures, decks, company pages, screener, tests. B: product and ease of use, phone and computer, signed in and out. C: features against competitors, emails, Admin, plans |
| Nov | The owner's own reviews of the theme engine (R65, R66) and page clean-ups | Wrong companies, wrong claims, clutter |
| 6 Dec | Live audit ([report](2026-12-06-live-audit.md)) | Speed, security, access, jobs, data, email, payments |
| Dec | Deck reviewer (`stratlab/backend/tools/review_deck.py`) | A finished deck: companies, figures, consistency, words, layout, page against deck; score and grade |
| Dec | Theme and guide reviews with a hand-checked truth set (`tests/golden`) | Is each company in the right part |
| 25 Dec | Six test customers ([report](2026-12-25-scoring-round.md)) | Engineer 7.5, trader 7, beginner 6.5, taxpayer 6, analyst 6, investor 6; average 6.5 |
| 28 to 29 Dec | Design review by a researcher (RESUME.md 0f, item 20) | Menu, every space, public pages, phone, Admin |

Scores from before 25 Dec were not kept. Their findings live on as notes in the code (`LIVE12B-034`) and as tests: 38 `review-*` and 8 `live*` browser files.

## Used again in the overhaul
1. All of the browser tests above, plus `ui-lint`, `busy-lint` and `deep206-shots` (every address at 1440, 1280 and 390, dark and light).
2. The deck reviewer on every kind of deck, with the truth set.
3. The A, B and C reviews on each space before it goes live.
4. The six customers on the finished site, same questions and same scale, so the scores can be compared with 25 Dec: getting started, clarity, trust in the numbers,
   speed, phone, would you pay; the five worst problems with page, picture and size. A tenth-of-a-point rise is not a success: each must be 8 or more, or the problem list goes round again.
5. The live audit's list (speed, security, access, jobs, data, email) after the last release.
Every score is saved in this folder.
