Synthetic files for tax106's tests (tests/test_tax_filed.py). None is a real person's return or statement: names, PANs,
TANs, BSR codes and amounts are made up. They are shaped after the Income Tax Department's published JSON schemas and
utilities (ITR-2 and ITR-3: Form_ITR2/Form_ITR3 with AssessmentYear, PartA_GEN1.FilingStatus, ScheduleCFL with
LossCFFromPrev<n>YearFromAY / LossCFFromPrevYrToAY rows of CarryFwdLossDetail and the AdjTotBFLossInBFLA, CurrentAYloss
and TotalLossCFSummary rows, ScheduleIT.TaxPayment (BSRCode, DateDep, SrlNoOfChaln, Amt), ScheduleTDS1/TDS2/TCS,
PartB_TTI.TaxPaid.TaxesPaid; the older AY 2019-20 shape with TaxPayments and TDSonOthThanSals), the AIS's TDS/TCS
information codes and "Payment of taxes" entries, and TRACES' caret-separated Form 26AS text (old layout with Part C, and
the 2023 layout with Parts I to X). Field names follow the schemas; values are invented.
