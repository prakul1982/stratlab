"""ov252 (the engine's review: "Icici Bank", "Nike", "Eog Resources", "Ifci"): a company's name the way the company writes it, from one table, in the decks of both
engines and on the pages."""
import json

import pytest

from app import stock_pages as SP
from app.theme_engine.narrative.text import short_name


@pytest.mark.parametrize("raw,said", [("ICICI BANK LTD", "ICICI Bank"), ("Nike, Inc.", "NIKE"), ("NVIDIA CORP", "NVIDIA"), ("Eog Resources Inc", "EOG Resources"), ("NNN REIT, INC.", "NNN REIT"),
                                      ("Crisil Limited", "CRISIL"), ("Ifci Ltd", "IFCI"), ("Natco Pharma Ltd", "NATCO Pharma"), ("Samhi Hotels Ltd", "SAMHI Hotels"), ("QIAGEN N.V.", "QIAGEN"),
                                      # and the ones it has no word on stay as they were
                                      ("MICROSOFT CORP", "Microsoft"), ("HDFC Bank Ltd", "HDFC Bank"), ("Cupid Ltd", "Cupid"), ("Foxconn Interconnect Ltd", "Foxconn Interconnect")])
def test_the_decks_print_a_name_as_its_company_writes_it(raw, said):
    assert short_name(raw) == said


def test_the_pages_print_the_same_name_with_its_ending():
    assert SP.proper_name("ICICI BANK LTD") == "ICICI Bank Ltd" and SP.proper_name("Nike, Inc.") == "NIKE, Inc." and SP.proper_name("Nov Inc.") == "NOV Inc."
    assert SP.tidy_in_name("Crisil Limited") == "CRISIL Limited" and SP.tidy_in_name("TATA CONSUMER PRODUCTS LIMITED") == "Tata Consumer Products Limited"
    assert SP.as_written(None) is None and SP.as_written("Acme Foods Ltd") == "Acme Foods Ltd"


def test_the_table_holds_only_a_names_capitals():
    """Every entry is the name it is kept under with other capitals: no name is changed into another."""
    names = SP.own_names()
    assert len(names) > 40 and all(SP._squash(v) == k and v != v.lower() for k, v in names.items())


@pytest.mark.parametrize("name,text,said", [
    ("Heico Corp", "HEICO also believes it is a leader. HEICO sells parts.", "HEICO"), ("Cera Sanitaryware Limited", "Cera makes taps under CERA Luxe.", ""),
    ("Danaher Corp", "It is guided by the DANAHER BUSINESS SYSTEM.", ""), ("Dutch Bros Inc.", "It trades under the symbol “BROS”.", ""),
    ("Ambo Agritec Ltd", "Incorporated in 1994, AMBO Agritec Ltd is in the edible oil business.", ""), ("Machhar Industries Ltd", "MACHHAR INDUSTRIES LIMITED has considered it.", "")])
def test_a_companys_own_way_is_read_from_its_own_words_alone(name, text, said):
    from tools.own_names import own_name
    assert own_name(name, text) == said


def test_the_table_is_plain_words(tmp_path):
    from pathlib import Path
    body = json.loads((Path(SP.__file__).parent / "data" / "own_names.json").read_text(encoding="utf-8"))
    assert body == dict(sorted(body.items()))
