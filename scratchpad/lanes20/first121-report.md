# first121: the first visit converts (lane-first121, from 3031f68d)

## What changed
- **Signed-out `/new`** (`Gate.tsx`, new `GuestNewFirst`): the no-sign-in try-out is first. Heading "Test a trading rule on a real stock", one line, then 4 rules in plain words (chips), an NSE stock (default RELIANCE; list also has the other guest-try stocks), one **Run** button. Result: return after costs vs buy and hold, and the "Skill or luck?" verdict (the four checks sit in a fold). Under it, the next step: "Next: save it, try your own rule, get alerts" with Google and email sign-up. Signed-in `/new` is untouched; a visitor who was signed out mid-visit (or whose sign-in failed) still gets the old gate.
- **Reused** `GuestTry` (new `compact` prop) and backend `guest_try.py`. Backend change: options carry a `plain` label per rule. Rate limit (3 fresh tries per address per day, 120 runs a day) and the bounded in-memory cache (64 results, cleared daily) are the existing ones, unchanged.
- **Ad landing support**: `lib/entry.ts` `wantsTryOut` (any `utm_source`, `fbclid`, `?from=ad`). On `/new` the try-out is already the first block (no scroll that would hide the heading; scrolls only if it were below the fold). On `/` the landing opens the try-out and scrolls to `#try`. Meta visits to `/` still get the one-screen ad landing (`AdLanding`), whose first button is now "Try it now: free, no sign-up" → `/new?<same params>#try` (Google sign-in kept as the second button).
- **Analytics** (PostHog, existing events): `guest try run` and `guest try signup` now carry `channel` (utm_source word, `fbclid`, `ad` or `direct`); new `ad_try_click` on the ad landing. An ad visit that signs up keeps `from=ad` as the sign-up's source (otherwise `guest-try`). `channel` was already on the analytics allowlist.
- **Landing hero**: main button is "Try it free, no sign-up" (→ `#try`, opens the try-out); Google and email are second. First line now says what StratLab is: "StratLab tests a trading idea on years of real prices after every charge, then checks whether the result was skill or luck." Small line: "Free to try · No sign-up needed · No card · No coding". Prerendered start-up frame (`scripts/seoPages.mjs`) kept equal (no layout shift: fix17 passes).
- **Budget**: the try-out stays a lazy chunk (GuestTry), hero change is a few hundred bytes; `review-r5` "landing page is lighter" (450 KB) passes.
- Wording: facts about the past; no "beat the market", "returns you will get", "buy" as advice (checked in unit and e2e).

## Screenshots (first screen, signed-out `/new`)
- Desktop 1440x1000: `scratchpad/lanes20/shots/new-signed-out-desktop.png` (rules, stock, Run all above the fold)
- Phone (Pixel 7): `scratchpad/lanes20/shots/new-signed-out-phone.png` (heading, 4 rules, stock + Run in the first screen)
- With a result: `new-signed-out-result-desktop.png`, `new-signed-out-result-phone.png`

## Checks
- Unit: `npm run test:unit` 2312 pass (new `unit/first121.test.mjs`; fix17, auto105 updated on purpose).
- Backend: guest-try tests + new `tests/test_first121.py` pass.
- e2e (desktop + phone), new `e2e/first121.spec.ts` (try-out in first screen, Run → result with verdict, ad URLs, hero button, ad landing → try-out): pass. Also run and passing: review-r5 (incl. landing JS budget), landing, r61-email-way, r15-ad, fix16/17/14, site79/80, live7b-u1, conv101, auto105, gate, sip-test and the other specs mentioning the hero/guest. Updated on purpose: conv101 (/new heading, stock list), auto105 (compact picker), landing (hero lede), fix17 (4 hero links).
- **Pre-existing failure, not from this lane**: `review-r5.spec.ts:77` "a page's code fails to download: reload once, then say so" (loads of Login chunk 8 > 4) fails identically on the untouched 3031f68d.
- Not run: the full e2e suite and the `screens`/`ui-lint` projects.

## Notes
- Phone stock list shows a truncated "RELIANCE · Re…" in the closed select; the choice is clear when opened. Easy to shorten if wanted.
- Only the prerendered `/` frame changed; `boot.js` is untouched.

## Commits
See `git log lane-first121` (one commit on top of 3031f68d).
