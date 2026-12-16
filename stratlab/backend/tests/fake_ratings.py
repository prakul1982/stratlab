"""Rating and resignation filings for the tests (cdeck3a), as the exchange's announcements list them (filings.normalise's shape: day,
category by the app's rules, subject, the exchange's summary, the link) and as the market's red-flag store keeps them.

The summaries follow the exchange's own forms: some state the agency's action ("CARE Ratings has revised the rating ... from CARE
BBB-; Stable to CARE D"), many only "has informed the Exchange about Credit Rating" (the action is in the agency's letter, not read).
`gensol_like()` is modelled on the sequence reported before Gensol Engineering's fall in 2025 (two agencies cutting it to default, an
"issuer not cooperating" status, then a withdrawal); names other than the agencies are made up."""


def item(i: int, at: str, category: str, subject: str, text: str, severity: str = "info", label: str = "") -> dict:
    return {"id": f"r{i}", "at": at, "category": category, "label": label or subject, "severity": severity, "subject": subject,
            "text": text, "url": f"https://nsearchives.nseindia.com/corporate/r{i}.pdf"}


def gensol_like() -> list[dict]:
    return [
        item(1, "2024-06-12T18:00", "rating", "Credit Rating",
             "Sunlit Engineering Limited has informed the Exchange regarding Credit Rating. CARE Ratings has reaffirmed the rating of "
             "long term bank facilities at CARE BBB-; Stable."),
        item(2, "2025-03-03T19:10", "rating_down", "Credit Rating- Revision",
             "CARE Ratings has revised the rating of long term bank facilities from CARE BBB-; Stable to CARE D.", "red"),
        item(3, "2025-03-04T09:30", "rating_down", "Credit Rating- Revision",
             "ICRA has downgraded the long-term rating of the Company to [ICRA]D from [ICRA]BB+ (Negative) and placed it under the "
             "Issuer Not Cooperating category.", "red"),
        item(4, "2025-05-20T17:45", "rating", "Credit Rating", "Sunlit Engineering Limited has informed the Exchange about Credit Rating"),
        item(5, "2025-11-14T16:20", "rating", "Credit Rating- Withdrawal",
             "CARE Ratings has withdrawn the rating of CARE D assigned to the bank facilities of the Company at its request."),
    ]


def steady() -> list[dict]:
    return [item(11, "2024-09-10T18:00", "rating", "Credit Rating",
                 "CRISIL Ratings has reaffirmed its rating of CRISIL AA+/Stable on the long term bank facilities and CRISIL A1+ on "
                 "commercial paper."),
            item(12, "2025-09-15T18:00", "rating", "Credit Rating",
                 "India Ratings has upgraded the company's Long-Term Issuer Rating to IND AAA from IND AA+; Outlook Stable."),
            item(13, "2026-07-01T18:00", "rating", "Credit Rating",
                 "ICRA has assigned [ICRA]AA+ (Stable) to the proposed non-convertible debentures.")]


def exits() -> list[dict]:
    """Officers' exits: a CFO with a reason in the summary, an independent director with "Reason for resignation:", a company secretary
    whose summary gives none, and an auditor's term that ended."""
    return [item(21, "2025-03-25T20:00", "kmp_resign", "Resignation of Chief Financial Officer",
                 "Mr. Rahul Verma, Chief Financial Officer of the Company, has resigned with effect from March 31, 2025 due to personal "
                 "reasons.", "amber"),
            item(22, "2025-04-02T21:00", "kmp_resign", "Resignation of Independent Director",
                 "Ms. Asha Rao, Independent Director, has tendered her resignation. Reason for resignation: pre-occupation with other "
                 "assignments and inability to devote time.", "amber"),
            item(23, "2025-08-11T19:00", "kmp_resign", "Resignation of Company Secretary and Compliance Officer",
                 "Sunlit Engineering Limited has informed the Exchange about Resignation of Company Secretary and Compliance Officer",
                 "amber"),
            item(24, "2026-08-20T18:00", "officer_change", "Change in Statutory Auditor",
                 "Completion of the term of the statutory auditor M/s A B C & Co at the conclusion of the AGM; appointment of new auditors.")]


# ---------- follow-up: the letters behind filings whose summary names no action, and the AI's replies ----------
LETTERS = {
    # gensol_like() r4 (2025-05-20, "has informed the Exchange about Credit Rating")
    "https://nsearchives.nseindia.com/corporate/r4.pdf": (
        "Sub: Intimation of Credit Rating under Regulation 30. Dear Sir/Madam, We wish to inform you that India Ratings and Research has "
        "downgraded the Company's long-term bank facilities to IND D from IND BB. The rating action follows delays in debt servicing. "
        "This is for your information and records."),
}


def reply(action="downgrade", agency="India Ratings and Research", rating="IND D", previous="IND BB", outlook="", instrument="long-term bank facilities",
          quote="India Ratings and Research has downgraded the Company's long-term bank facilities to IND D from IND BB.") -> str:
    import json
    return json.dumps({"action": action, "agency": agency, "rating": rating, "previous": previous, "outlook": outlook,
                       "instrument": instrument, "quote": quote})


class Letters:
    """The document reader's stand-in: a letter's text by its link (an unknown link raises, as a dead link does)."""

    def __init__(self, letters=None):
        self.letters, self.asked = dict(LETTERS if letters is None else letters), []

    def text(self, url):
        self.asked.append(url)
        if url not in self.letters:
            raise ValueError("not found")
        return self.letters[url]
