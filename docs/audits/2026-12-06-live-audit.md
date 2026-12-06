# Live audit, 6 Dec 2026

A read-only check of production (stratlab.studio and its API) on a Sunday, after Release 117. Production was read with GET requests only, signed in as StratLab's own test account (not admin). The fixes listed ship in Release 118 (prakul1982/stratlab#475).

## Summary

| Area | Result |
|---|---|
| Public pages (24) | All answer 200 in 0.3 to 0.7 s |
| Signed-in pages (59) | All load and none has a page error. Several were 4 to 10 s while the server was busy; each feature answers in under 1 s on its own |
| Phone speed (4G, slow CPU) | Main content in under 2.5 s, except /plans (2.9 s) and /themes (2.5 s, 2.3 s to first byte). /themes is fixed |
| Security headers | Strict HTTPS, a tight content policy, framing denied, nosniff, referrer and permissions policies |
| Access control | Every private API answers 401 with no sign-in and 403 to a non-admin account on admin routes. No secret files are exposed; the public config has only keys meant to be public |
| Cross-site requests | Requests from other sites are refused |
| Database (Supabase) | Row security is on for every flagged table, and nothing outside the server can read them. One warning (leaked-password check) does not apply: sign-in is Google or an emailed code |
| Dependencies | 4 open front-end alerts (react-router, dompurify) are fixed. One Python package (autobahn, pinned by Zerodha's kiteconnect) is left as is; see below |
| Background jobs | Kite auto-login OK. One SEC 504, which is outside our control. Indian page builds were refused by Screener.in for hours; fixed (see 3) |
| Data freshness | Pages show Friday's 4 Dec close, which is correct for Sunday. The latest blog post is 5 Dec |
| Email (Brevo) | No bounces or blocks in 7 days. Free plan: 300 a day |
| Payments | Plans page, Razorpay checkout script and webhook route are all in place. Not tested end to end (no real payments) |
| Analytics | Events are being recorded. 0 sign-ups in 7 days |

## Findings and what was done

1. **Signed-in pages slow (owner report: tax page about 20 s).** Logs at 08:19 UTC showed /tax and /money/calendar finishing together after 20 s, at the moment a background job let go of the server, with one CPU core full. Two causes:
   - Every 15 s each signed-in token was re-checked with the sign-in service before the request ran (4.8 s once, one 503).
     - **Fixed:** an accepted token is now served at once, and the re-check runs behind the request. A refused token is refused from the next request on.
   - Heavy background jobs (the screener index, page prices, the market audit) queue behind each other all day, waiting 5 to 22 s each.
     - **Added:** a stall watch logs every thread's stack when the process stands still for more than 4 s, so the remaining cause can be named and fixed.
2. **Theme pages at an earlier close** (LIVE23A-001, still live). NVIDIA showed $3.63 tn (3 Dec) on the Semiconductors page, against $3.35 tn on its own page.
   - **Fixed:** each company is compared with its own close in the stored dive.
3. **Indian page builds hammering a refusing source.** From 04:55 to 07:49 UTC, Screener.in answered "not answering" or "rate limiting us" about every 5 s. A failed build served the stored copy without the indexer seeing a failure, so the indexer's stop rule never counted and it kept asking at the weekend pace (30 a minute) inside the heavy job's slot.
   - **Fixed:** a refused build is "busy" to the indexer, which rests after three in a row.
4. **/themes slow to first byte.** The directory took 2.3 s whenever its ten-minute copy expired.
   - **Fixed:** the expired copy is served at once while the page is rebuilt behind it.
5. **Deck cover counts** (LIVE23A-002). The Defence deck showed "Companies 42" beside "With figures 45".
   - **Fixed:** the member count is never below the members or those with figures. Deck version 104.
6. **AI read written before a big move** (LIVE23A-017).
   - **Fixed:** a read now says when the price has moved 5% or more since it was written.
7. **Dependency alerts.**
   - **Fixed:** react-router is now 7.18.6 and dompurify 3.5.0 (pinned by an override).
   - **Left as is:** autobahn 19.11.2 has known advisories that affect WebSocket servers. StratLab uses it only as a client to Kite. It is pinned by kiteconnect, and changing it would change the Zerodha connection.
8. **Front-end errors in analytics.** Both kinds come from Facebook's in-app browser, not StratLab code:
   - "Java object is gone" (123) fires when the page is closed.
   - "t.closest is not a function" (35), every one with a Facebook referrer and no StratLab stack frame.

## Not ours, worth the owner's attention

- **stratlab.in** is a separate business, "IVR Wealth · StratLab" (Bengaluru), selling Indian market research under the same name. It ranks first for "reliance stratlab".
- **Trademark.** Two US "STRATLAB" filings by StratLab Inc. (Miami) are abandoned:
  - serial 98282568, class 36, abandoned 31 Oct 2024;
  - serial 98807511, class 42, abandoned 12 Oct 2025.

  The Indian registry search needs a CAPTCHA and was not checked. The owner should search ipindiaonline.gov.in/tmrpublicsearch (wordmark STRATLAB, classes 9, 36, 41, 42) and ask the lawyer about filing.
- **Brevo free plan (300 a day).** The founding-price email on 24 Dec, plus tax reminders, could exceed it once sign-ups grow.
- `/data-status` answers 404, but no page links to it (the footer's "Data status" goes to `/status`, which answers).

## Next

- After Release 118 is live, read the stall watch's stacks and fix the job that freezes the process.
- Re-run the reviews (decks first) on Release 118.
