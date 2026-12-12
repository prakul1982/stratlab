# Golden set: v1 baseline grades

r1c (release 1, builder C). The deterministic pass of `tools/review_deck.py` run on the latest live v1 PDFs already downloaded
(scratchpad rand3/ of 11 Dec 2026, rand2/, rand5/, ac/; not committed), with each golden theme's truth.yaml where there is one.
Grade (plan section 5): score = 100 - 3 x P1 - P2; A >= 95, B >= 85, C >= 70, D below; any P0 is an F.
Regenerate: `python -m tools.golden baseline --pdfs <folder holding rand3/ rand2/ rand5/ ac/>`.

Reviewer recall against the v1 review (rand3/review/defects.md, 153 instances in tests/golden/defects_key.json): **145 of 153 (95%)**; without the truth files (generic checks only: no M11, no truth-aware F5) 118 of 153 (77%).
The truth files were written from the same review (the named companies), so the M11 part of the recall shows the check works,
not that it finds misplacements nobody named; the generic checks' number is the fair measure for themes without truth.
Precision is not measured against a key (the review lists defects, not clean pages); sampled findings outside the key are
mostly real (more of the same root causes on other pages and files), with known noise in L7 precision on chart labels.

| Root cause | Reproduced |
|---|---|
| RC1 | 30 of 30 |
| RC2 | 6 of 7 |
| RC3 | 6 of 6 |
| RC4 | 5 of 5 |
| RC5 | 17 of 18 |
| RC6 | 14 of 14 |
| RC7 | 6 of 6 |
| RC8 | 6 of 6 |
| RC9 | 20 of 20 |
| RC10 | 10 of 12 |
| RC11 | 12 of 12 |
| RC12 | 3 of 6 |
| RC13 | 4 of 5 |
| RC14 | 6 of 6 |

Not reproduced:

- RC2.2 textile_guide p1,6: guide cover 'largest part 55.9% Man-made fibre' is Grasim's whole company
- RC5.14 insurance_guide p10: guide's combined-ratio median contradicts the deck
- RC10.7 telecom_deck p19: P/E labels struck through by the line; y-axis from 33x
- RC10.8 insurance_deck p15: company names wrap to 2-3 lines and crowd the bars
- RC12.3 power_deck p18: Power Grid EBITDA margin 84.7% -> 70.3% in a year
- RC12.4 hospital_deck p14, hospital_guide p10: Max Healthcare ARPOB 29,000 a day
- RC12.6 private_bank_deck p11: Kotak deposits +13.7% quarter on quarter
- RC13.4 it_service_deck p27: SDV tailwind tagged to the outsourcing layer

## Grades by file

| Folder | File | Golden theme | Pages | Grade | Score | P0 | P1 | Codes (count) |
|---|---|---|---|---|---|---|---|---|
| rand3 | automobile_deck | automotive | 33 | F | 55 | 16 | 15 | C4 1, C5 1, F2 1, F4 1, F5 3, F8 2, L3 2, L4 1, L7 8, L8 1, M10 1, M11 6, M5 2, N2 1 |
| rand3 | automobile_guide | automotive | 19 | F | 88 | 4 | 4 | L4 1, L8 2, M11 4, N6 1 |
| rand3 | chemical_deck | chemicals-india | 33 | F | 40 | 14 | 20 | C4 1, C5 2, F2 1, F4 1, F5 2, L3 3, L4 2, L6 1, L7 10, M1 1, M11 5, M5 2, M6 1, N3 1, N7 1 |
| rand3 | chemical_guide | chemicals-india | 18 | F | 94 | 3 | 2 | C4 1, L8 2, M11 1, N3 1 |
| rand3 | fmcg_deck | fmcg | 36 | F | 43 | 25 | 19 | C4 4, C5 1, F2 3, F3 3, F4 2, F5 3, L3 1, L4 1, L6 1, L7 10, L8 1, M11 11, M5 2, N3 1 |
| rand3 | fmcg_guide | fmcg | 19 | F | 91 | 1 | 3 | C4 1, L7 1, L8 2 |
| rand3 | hospital_deck | hospitals | 32 | F | 49 | 13 | 17 | C4 4, F8 1, L3 1, L7 11, M1 1, M11 5, M5 3, M6 1, N2 2, N7 1 |
| rand3 | hospital_guide | hospitals | 18 | F | 88 | 2 | 4 | C4 1, L7 1, L8 2, M11 1, N4 1 |
| rand3 | insurance_deck | insurance | 21 | F | 49 | 11 | 17 | C3 1, C4 1, C5 1, F2 2, F3 3, L4 1, L7 3, M11 2, M5 10, M6 1, N3 1, N4 1, N5 1 |
| rand3 | insurance_guide | insurance | 18 | F | 85 | 2 | 5 | F3 1, L4 1, L7 2, L8 1, M11 1, N5 1 |
| rand3 | it_service_deck | it-services | 38 | F | 31 | 16 | 23 | C4 1, C5 3, F3 1, F4 1, F8 1, L3 1, L4 2, L7 13, M10 1, M11 8, M5 3, M6 1, N-in-common-mismatch 1, N2 1, N3 1 |
| rand3 | it_service_guide | it-services | 19 | F | 91 | 3 | 3 | C4 3, L4 1, L8 1, N4 1 |
| rand3 | pharmaceutical_deck | indian-pharma | 31 | F | 52 | 6 | 16 | C5 1, F3 1, F4 2, F8 1, L3 1, L4 1, L7 9, M11 3, M5 2, M6 1 |
| rand3 | pharmaceutical_guide | indian-pharma | 18 | F | 94 | 1 | 2 | L8 2, M11 1 |
| rand3 | power_deck | utilities | 35 | F | 31 | 13 | 23 | C4 3, C5 1, F3 1, F4 1, F5 2, F8 1, L3 1, L4 2, L7 11, L8 1, M11 4, M5 6, N3 1, N4 1 |
| rand3 | power_guide | utilities | 19 | F | 91 | 1 | 3 | C6 1, L8 2, M11 1 |
| rand3 | private_bank_deck | private-banks | 25 | F | 76 | 2 | 8 | C4 1, L4 2, L7 4, M11 1, M6 1, N7 1 |
| rand3 | private_bank_guide | private-banks | 16 | F | 88 | 1 | 4 | C4 1, L7 1, L8 2, N4 1 |
| rand3 | telecom_deck | telecom | 29 | F | 22 | 14 | 26 | C2 1, C3 1, C5 4, F2 1, F3 1, F4 2, L3 3, L4 1, L7 7, L8 1, M1 1, M11 3, M4 2, M5 9, M6 1, N3 1, N4 1 |
| rand3 | telecom_guide | telecom | 19 | F | 88 | 2 | 4 | C6 1, L4 1, L5 1, L7 1, L8 1, M11 1 |
| rand3 | textile_deck | textiles | 33 | F | 43 | 8 | 19 | F2 2, F4 1, F5 2, F8 1, L3 1, L4 1, L7 11, M11 3, M5 2, M6 1, N3 2 |
| rand3 | textile_guide | textiles | 18 | F | 94 | 1 | 2 | L8 1, M11 1, N4 1 |
| rand2 | alco_deck |  | 25 | D | 43 | 0 | 19 | F4 3, L3 1, L4 1, L7 6, M5 6, M6 1, N4 1 |
| rand2 | alco_guide |  | 18 | B | 85 | 0 | 5 | L4 1, L7 1, L8 2, N4 1 |
| rand2 | cement_deck |  | 28 | F | 64 | 2 | 12 | C2 1, C4 1, F5 1, L3 2, L4 1, L7 5, M5 2, N4 1 |
| rand2 | cement_guide |  | 16 | B | 88 | 0 | 4 | L7 2, L8 2 |
| rand2 | defence_deck |  | 31 | F | 52 | 10 | 16 | C4 1, C5 4, F2 2, F8 2, L3 3, L4 1, L7 5, L8 1, M5 7 |
| rand2 | defence_guide |  | 19 | B | 94 | 0 | 2 | L7 1, L8 1 |
| rand2 | nbfc_deck |  | 33 | F | 73 | 3 | 9 | C5 1, F8 2, L3 1, L4 2, L7 2, L8 1, M5 3 |
| rand2 | nbfc_guide |  | 19 | B | 91 | 0 | 3 | L4 1, L8 2 |
| rand2 | psb_deck |  | 22 | C | 76 | 0 | 8 | F2 1, L7 3, M5 2, M6 1, N4 1 |
| rand2 | psb_guide |  | 17 | B | 94 | 0 | 2 | L8 1, N4 1 |
| rand2 | realty_deck |  | 31 | F | 10 | 6 | 30 | C4 1, C5 1, F2 1, F3 2, F8 2, L3 1, L4 3, L7 11, L8 1, M5 11, M6 1, N4 1 |
| rand2 | realty_guide |  | 18 | C | 82 | 0 | 6 | L4 2, L7 2, L8 2 |
| rand5 | chem_deck |  | 33 | F | 40 | 8 | 20 | C4 1, C5 2, F2 1, F4 1, F5 1, L3 3, L4 2, L6 1, L7 10, M1 1, M5 2, M6 1, N3 1, N7 1 |
| rand5 | chem_guide |  | 18 | F | 94 | 2 | 2 | C4 1, L8 2, N3 1 |
| rand5 | nbfc_deck | nbfcs | 33 | F | 73 | 3 | 9 | C5 1, F8 2, L3 1, L4 2, L7 2, L8 1, M5 3 |
| rand5 | nbfc_guide | nbfcs | 19 | B | 91 | 0 | 3 | L4 1, L8 2 |
| rand5 | psb_deck |  | 22 | C | 79 | 0 | 7 | L7 3, M5 2, M6 1, N4 1 |
| rand5 | psb_guide |  | 17 | B | 94 | 0 | 2 | L8 1, N4 1 |
| ac | deck | air-conditioners | 19 | F | 85 | 5 | 5 | C5 1, L3 2, L4 2, L7 2, M11 2, M6 1 |
| ac | guide | air-conditioners | 16 | B | 91 | 0 | 3 | L4 1, L8 2 |
