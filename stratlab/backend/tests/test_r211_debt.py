"""R211: a US filer's borrowings (sec._debt): the whole of them or nothing, never a line of a note or the part due within a year."""
from app.intel import sec


def _facts(**tags):
    return {"us-gaap": {k: {"units": {"USD": [{"end": e, "val": v, "form": "10-Q", "filed": "2026-11-01", "fy": 2026, "fp": "Q3"} for e, v in xs.items()]}}
                        for k, xs in tags.items()}}


D1, D2 = "2026-06-30", "2026-09-30"


def test_a_note_line_smaller_than_the_long_term_part_is_not_the_total():
    # Marriott: "LongTermDebt" $23 million beside $15.9 billion due after a year and $0.9 billion within one
    got = sec._debt(_facts(LongTermDebt={D2: 23e6}, LongTermDebtNoncurrent={D2: 15.9e9}, LongTermDebtCurrent={D2: 0.9e9}))
    assert got == {D2: 16.8e9}
    # a total that holds both halves stands as it is, with the commercial paper
    got = sec._debt(_facts(LongTermDebt={D2: 90e9}, LongTermDebtNoncurrent={D2: 80e9}, LongTermDebtCurrent={D2: 10e9}, CommercialPaper={D2: 5e9}))
    assert got == {D2: 95e9}


def test_the_part_due_within_a_year_alone_is_not_the_debt():
    # Chevron: each quarter tags its short-term part, and the long-term debt with leases
    f = dict(ShortTermBorrowings={D1: 0.6e9, D2: 0.7e9})
    got = sec._debt(_facts(**f, LongTermDebtAndCapitalLeaseObligationsIncludingCurrentMaturities={D2: 32.8e9}))
    assert got == {D2: 32.8e9}                                              # the date without it is left out
    assert sec._debt(_facts(**f)) == {D1: 0.6e9, D2: 0.7e9}                  # a filer with no long-term debt at all owes just that
