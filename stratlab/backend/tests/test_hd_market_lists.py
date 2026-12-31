"""31 Dec: what the market-wide lists hold."""
from app import main  # noqa: F401, I001  (main first: it loads the modules in the order they need)
import httpx

from app.intel import filings as F


def test_a_rights_entitlement_is_not_a_company_whatever_its_number():
    """The exchange's list names a company's second issue of rights "CAMLIN-RE1" (31 Dec): it counted as a company, at 5 paise, in every
    list of all NSE stocks, "-RE" and "-PP" alone being left out."""
    rows = [*(f"CO{i},Company {i} Limited,EQ,01-Jan-2010,10,1,INE{i:09d},10" for i in range(150)), "CAMLIN-RE1,Camlin Fine Sciences Limited,BE,28-DEC-2026,1,1,INE052I20018,1",
            "OLD-RE,Old Limited,BE,28-DEC-2026,1,1,INE052I20019,1", "PART-PP1,Part Paid Limited,EQ,28-DEC-2026,1,1,INE052I20020,1", "M-REAL,M Real Limited,EQ,28-DEC-2026,1,1,INE052I20021,1"]
    text = "SYMBOL,NAME OF COMPANY, SERIES, DATE OF LISTING, PAID UP VALUE, MARKET LOT, ISIN NUMBER, FACE VALUE\n" + "\n".join(rows)
    got = [c["symbol"] for c in F.NSEFilings(transport=httpx.MockTransport(lambda r: httpx.Response(200, text=text))).all_equities()]
    assert len(got) == 151 and got[-1] == "M-REAL"
