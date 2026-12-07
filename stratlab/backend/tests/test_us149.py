"""us149 (LIVE25 A: "US industries are still SIC-coarse"): the screener's US industry groups from the SEC's industry descriptions, about
ninety kinds of business in place of the ten SIC divisions; a saved screen of a division still matches its companies."""
import pytest

from app import screens
from app.us_industry import GROUPS, group

CASES = {
    "Semiconductors & Related Devices": "Semiconductors", "Services-Prepackaged Software": "Software",
    "Services-Computer Programming, Data Processing, Etc.": "Internet and data services", "Pharmaceutical Preparations": "Pharmaceuticals",
    "Biological Products, (No Diagnostic Substances)": "Biotechnology", "In Vitro & In Vivo Diagnostic Substances": "Diagnostics",
    "Real Estate Investment Trusts": "REITs", "National Commercial Banks": "Banks", "State Commercial Banks": "Banks",
    "Savings Institution, Federally Chartered": "Banks", "Fire, Marine & Casualty Insurance": "Insurance", "Life Insurance": "Insurance",
    "Hospital & Medical Service Plans": "Insurance", "Insurance Agents, Brokers & Service": "Insurance brokers",
    "Security Brokers, Dealers & Flotation Companies": "Brokers, exchanges and asset managers",
    "Personal Credit Institutions": "Consumer and specialty finance", "Finance Services": "Consumer and specialty finance",
    "Blank Checks": "Blank-check companies (SPACs)", "Patent Owners & Lessors": "Patent and royalty owners",
    "Investors, NEC": "Holding and investment companies", "Lessors of Real Property, NEC": "Real estate",
    "Crude Petroleum & Natural Gas": "Oil and gas producers", "Oil & Gas Field Services, NEC": "Oil and gas services and equipment",
    "Petroleum Refining": "Oil refining", "Natural Gas Transmission": "Pipelines", "Natural Gas Distribution": "Gas utilities",
    "Electric Services": "Electric utilities", "Water Supply": "Water utilities", "Gold And Silver Ores": "Gold and silver mining",
    "Bituminous Coal & Lignite Mining": "Coal", "Metal Mining": "Metals mining", "Mining & Quarrying of Nonmetallic Minerals (No Fuels)": "Mining",
    "Steel Works, Blast Furnaces & Rolling Mills (Coke Ovens)": "Metals and steel", "Industrial Organic Chemicals": "Chemicals",
    "Perfumes, Cosmetics & Other Toilet Preparations": "Household and personal products", "Plastics Products, NEC": "Rubber and plastics",
    "Converted Paper & Paperboard Prods (No Contaners/Boxes)": "Paper and packaging",
    "Electronic Computers": "Computer hardware", "Computer Communications Equipment": "Communications equipment",
    "Radio & Tv Broadcasting & Communications Equipment": "Communications equipment", "Electronic Components, NEC": "Electronic components",
    "Printed Circuit Boards": "Electronic components", "Services-Computer Integrated Systems Design": "IT services",
    "Radiotelephone Communications": "Telecom services", "Telephone Communications (No Radiotelephone)": "Telecom services",
    "Cable & Other Pay Television Services": "Broadcasting and cable",
    "Surgical & Medical Instruments & Apparatus": "Medical devices", "Electromedical & Electrotherapeutic Apparatus": "Medical devices",
    "Orthopedic, Prosthetic & Surgical Appliances & Supplies": "Medical devices", "Dental Equipment & Supplies": "Medical devices",
    "Services-Medical Laboratories": "Medical labs", "Services-Hospitals": "Hospitals",
    "Services-Commercial Physical & Biological Research": "Contract research and testing",
    "Wholesale-Drugs Proprietaries & Druggists' Sundries": "Drug and medical distribution",
    "Wholesale-Medical, Dental & Hospital Equipment & Supplies": "Drug and medical distribution",
    "Aircraft Engines & Engine Parts": "Aerospace and defense", "Search, Detection, Navigation, Guidance, Aeronautical Sys": "Aerospace and defense",
    "Motor Vehicles & Passenger Car Bodies": "Automakers", "Motor Vehicle Parts & Accessories": "Auto parts",
    "Ship & Boat Building & Repairing": "Transport equipment", "Construction Machinery & Equip": "Industrial machinery",
    "Miscellaneous Industrial & Commercial Machinery & Equipment": "Industrial machinery", "Household Appliances": "Household appliances and electronics",
    "Laboratory Analytical Instruments": "Instruments and measurement", "Operative Builders": "Homebuilders",
    "Heavy Construction Other Than Bldg Const - Contractors": "Construction and engineering",
    "Railroads, Line-Haul Operating": "Railroads", "Air Transportation, Scheduled": "Airlines and air transport",
    "Trucking (No Local)": "Trucking, freight and logistics",
    "Retail-Catalog & Mail-Order Houses": "Online and catalog retail", "Retail-Eating Places": "Restaurants",
    "Retail-Variety Stores": "General merchandise and department stores", "Retail-Grocery Stores": "Grocery stores",
    "Retail-Drug Stores And Proprietary Stores": "Drug stores", "Retail-Family Clothing Stores": "Apparel retail",
    "Retail-Building Materials, Hardware, Garden Supply": "Home and electronics retail",
    "Wholesale-Computers & Peripheral Equipment & Software": "Wholesale distribution",
    "Bottled & Canned Soft Drinks & Carbonated Waters": "Beverages", "Cigarettes": "Tobacco", "Food And Kindred Products": "Food products",
    "Hotels & Motels": "Hotels and resorts", "Services-Amusement & Recreation Services": "Casinos and leisure",
    "Services-Motion Picture & Video Tape Production": "Film and entertainment", "Services-Advertising Agencies": "Advertising and marketing",
    "Services-Help Supply Services": "Staffing", "Services-Educational Services": "Education",
    "Services-Management Consulting Services": "Engineering and consulting", "Services-Business Services, NEC": "Business services",
}


@pytest.mark.parametrize("desc,want", sorted(CASES.items()))
def test_each_description_reads_as_the_business_it_names(desc, want):
    assert group(desc, "Manufacturing") == want


def test_a_description_no_rule_names_keeps_its_division():
    assert group("Something Nobody Files Under", "Manufacturing") == "Manufacturing"
    assert group(None, None) is None
    assert 60 <= len(GROUPS) <= 110


def test_the_screener_row_carries_the_group_and_its_division():
    f = {"industry": ["Manufacturing", "Semiconductors & Related Devices"], "name": "NVIDIA"}
    assert screens._sector("US", "NVDA", f) == "Semiconductors" and screens._division("US", f) == "Manufacturing"
    assert screens._sector("IN", "TCS", {"industry": ["Information Technology", "IT - Software"]}) == "Information Technology"


def test_a_saved_screen_of_a_division_still_finds_its_companies():
    f = screens.clean("US", {"sector": ["Manufacturing"]})
    row = {"symbol": "NVDA", "sector": "Semiconductors", "division": "Manufacturing"}
    assert screens.matches("US", row, f)
    assert not screens.matches("US", {**row, "division": "Services", "sector": "Software"}, f)
    assert screens.matches("US", row, {**f, "sector": ["Semiconductors"]})


# us151: the SEC's own list of titles read whole: those that fell to their division now name their business
US151 = {
    "Cookies & Crackers": "Food products", "Knit Outerwear Mills": "Textiles and apparel", "Carpets & Rugs": "Textiles and apparel",
    "Partitions, Shelvg, Lockers, & Office & Store Fixtures": "Furniture", "Pulp Mills": "Paper and packaging",
    "Manifold Business Forms": "Publishing and printing", "Pottery & Related Products": "Building materials",
    "Miscellaneous Primary Metal Products": "Metals and steel", "Metal Shipping Barrels, Drums, Kegs & Pails": "Paper and packaging",
    "Metal Doors, Sash, Frames, Moldings & Trim": "Fabricated metal products", "Sheet Metal Work": "Fabricated metal products",
    "Bolts, Nuts, Screws, Rivets & Washers": "Fabricated metal products", "Coating, Engraving & Allied Services": "Fabricated metal products",
    "Lawn & Garden Tractors & Home Lawn & Gardens Equip": "Industrial machinery", "Industrial Process Furnaces & Ovens": "Industrial machinery",
    "Computer & Office Equipment": "Computer hardware",
    "Air-Cond & Warm Air Heatg Equip & Comm & Indl Refrig Equip": "Industrial machinery",
    "Auto Controls For Regulating Residential & Comml Environments": "Instruments and measurement",
    "Totalizing Fluid Meters & Counting Devices": "Instruments and measurement", "Miscellaneous Manufacturing Industries": "Consumer products",
    "Railroad Switching & Terminal Establishments": "Railroads", "Railroad Equipment": "Transport equipment",
    "Local & Suburban Transit & Interurban Hwy Passenger Trans": "Transit and transport services",
    "Transportation Services": "Transit and transport services", "Natural Gas Transmisison & Distribution": "Pipelines",
    "Gas & Other Services Combined": "Gas utilities", "Steam & Air-Conditioning Supply": "Other utilities",
    "Asset-Backed Securities": "Asset-backed securities", "American Depositary Receipts": "Foreign issuers (ADRs)",
    "Foreign Governments": "Foreign governments", "Non-Operating Establishments": "Non-operating companies",
}


@pytest.mark.parametrize("desc,want", sorted(US151.items()))
def test_us151_the_rest_of_the_secs_titles_name_their_business(desc, want):
    assert group(desc, "Manufacturing") == want
