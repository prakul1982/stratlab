"""us149 (LIVE25 A: "US industries are still SIC-coarse"): a US company's industry group for the screener, from the SEC's industry
description it files under (its Standard Industrial Classification, as the company page shows it: "Semiconductors & Related Devices",
"Services-Prepackaged Software"). The screener's US filter was the SIC division (Manufacturing, Services, Finance: about ten), which put
NVIDIA beside a sawmill. These groups sit between the division and the four-digit description: about ninety, each a kind of business a
reader knows (Semiconductors, Software, Banks, REITs), read off the description's words, first match wins. A description no rule names
falls back to its division, so no company loses its place in a filter."""
import re

# (the group, a pattern of the SEC's description words); specific before general ("Pharmaceutical" before "Chemicals", "Real Estate
# Investment Trusts" before "Real Estate", "Computer Communications Equipment" before "Computer")
RULES: tuple[tuple[str, str], ...] = (
    # finance
    ("REITs", r"real estate investment trust"),
    ("Blank-check companies (SPACs)", r"^blank checks?$"),
    ("Banks", r"\bbanks?\b|savings institution|commercial banks|banking"),
    ("Insurance brokers", r"insurance agents|insurance brokers"),
    ("Insurance", r"insurance|hospital & medical service plans|surety|title insurance"),
    ("Brokers, exchanges and asset managers", r"security brokers|commodity (?:contracts )?brokers|investment advice|exchanges"),
    ("Consumer and specialty finance", r"credit (?:institution|agencies)|finance (?:lessors|services)|mortgage bankers|loan brokers|finance$"),
    ("Royalty trusts", r"royalty traders"),
    ("Patent and royalty owners", r"patent owners"),
    ("Holding and investment companies", r"holding|investors, nec|investment offices|unit inv|face-amount|investment trusts"),
    ("Real estate", r"real estate|operators of (?:non)?residential|operators of apartment|lessors of real property|land subdividers|cemetery"),
    # shops and distributors first: their descriptions name what they sell ("Retail-Building Materials, Hardware")
    ("Drug and medical distribution", r"wholesale-drugs|wholesale-medical"),
    ("Restaurants", r"eating (?:&|and) drinking|eating places"),
    ("Grocery stores", r"grocery|food stores"),
    ("General merchandise and department stores", r"variety stores|department stores|general merchandise"),
    ("Online and catalog retail", r"catalog|mail-order|nonstore"),
    ("Drug stores", r"drug stores"),
    ("Home and electronics retail", r"lumber & other building|building materials, hardware|home furniture|consumer electronics stores"
                                    r"|radio tv"),
    ("Apparel retail", r"clothing|apparel & accessory|shoe stores|women's"),
    ("Auto dealers and parts retail", r"auto dealers|auto & home supply"),
    ("Specialty retail", r"^retail"),
    ("Wholesale distribution", r"^wholesale"),
    # health care
    ("Biotechnology", r"biological products"),
    ("Diagnostics", r"diagnostic substances"),
    ("Pharmaceuticals", r"pharmaceutical|medicinal chemicals"),
    ("Medical devices", r"surgical (?!hospitals)|medical instruments|electromedical|orthopedic|dental|ophthalmic|x-ray apparatus|medical, dental"
                        r"(?! & hospital)"),
    ("Hospitals", r"hospitals"),
    ("Medical labs", r"medical laboratories"),
    ("Healthcare services", r"health|nursing|clinics|doctors|outpatient|home health"),
    ("Contract research and testing", r"commercial physical & biological research|testing laboratories"),
    # technology and telecoms
    ("Semiconductors", r"semiconductor"),
    ("Communications equipment", r"computer communications equipment|broadcasting & communications equipment|telephone & telegraph"
                                 r"|communications equipment"),
    ("Computer hardware", r"electronic computers|computer storage|computer peripheral|computer terminals|office machines|calculating|computer & office equipment"),
    ("Electronic components", r"printed circuit|electronic components|electronic connectors|electronic coils|electron tubes|capacitors"
                              r"|resistors"),
    ("Software", r"prepackaged software"),
    ("Internet and data services", r"computer programming, data processing"),
    ("IT services", r"computer integrated systems|computer processing|computer programming services|computer rental|computer facilities"
                    r"|computer related services"),
    ("Telecom services", r"telephone communications|radiotelephone|communications services|telegraph"),
    ("Broadcasting and cable", r"broadcasting stations|cable & other pay television"),
    # energy, materials and utilities
    ("Oil and gas services and equipment", r"drilling oil|oil & gas field|oil and gas field"),
    ("Oil and gas producers", r"crude petroleum|natural gas liquids"),
    ("Oil refining", r"petroleum refining|petroleum & coal products"),
    ("Pipelines", r"pipe ?lines|natural gas transmission|transmisison"),
    ("Gas utilities", r"natural gas distribution|gas production|mixed, manufactured|gas & other services"),
    ("Electric utilities", r"electric services|electric & other services|cogeneration"),
    ("Water utilities", r"water supply"),
    ("Other utilities", r"steam & air-conditioning supply"),
    ("Waste management", r"refuse systems|hazardous waste|sanitary services"),
    ("Gold and silver mining", r"\bgold\b|silver ores"),
    ("Coal", r"\bcoal\b"),
    ("Metals mining", r"metal mining|\bores\b"),
    ("Mining", r"mining|quarrying"),
    ("Metals and steel", r"steel works|blast furnaces|smelting|aluminum|nonferrous|steel pipe|foundries|rolling, drawing|rolling drawing|primary metal"),
    ("Chemicals", r"chemical|plastic materials|synth resins|paints|adhesives|carbon black|fertilizers|industrial gases"),
    ("Household and personal products", r"perfumes|cosmetics|soap|detergents|specialty cleaning|toilet preparations"),
    ("Paper and packaging", r"paper|paperboard|metal cans|glass containers|containers|packaging|pulp|barrels, drums"),
    ("Building materials", r"cement|concrete|\bglass\b|stone|clay|abrasive|mineral wool|gypsum|asphalt|pottery"),
    ("Rubber and plastics", r"tires|rubber|plastics"),
    # industrials
    ("Aerospace and defense", r"aircraft|guided missiles|space vehicles|search, detection|ordnance|small arms|tanks"),
    ("Auto parts", r"motor vehicle parts"),
    ("Automakers", r"motor vehicles & passenger car"),
    ("Trucks and vehicles", r"truck(?!ing)|motor homes|motorcycles|bus bodies"),
    ("Transport equipment", r"ship & boat|railroad equipment|transportation equipment"),
    ("Industrial machinery", r"machinery|engines & turbines|pumps|ball & roller|fans|machine tools|elevators|conveyors|industrial trucks|lawn & garden|furnaces & ovens|air-cond|refrig"
                             r"|refrigeration"),
    ("Electrical equipment", r"electric lighting|electrical industrial|motors & generators|switchgear|electrical machinery"
                             r"|transformers|electrical equipment|wiring|batteries"),
    ("Household appliances and electronics", r"household appliances|household audio|phonograph"),
    ("Instruments and measurement", r"measuring|instruments|laboratory analytical|optical|process control|photographic|watches|auto controls|totalizing|meters"),
    ("Fabricated metal products", r"fabricated|cutlery|handtools|hardware|screw machine|metal forgings|metal stamping|heating equipment|metal doors|sheet metal|bolts, nuts|coating, engraving"
                                  r"|plumbing"),
    ("Homebuilders", r"operative builders|residential b(?:ui)?ldgs|mobile homes"),
    ("Construction and engineering", r"construction|contractors|water, sewer|electrical work|engineering services|heavy construction"),
    ("Railroads", r"railroads|railroad switching"),
    ("Airlines and air transport", r"air transportation|airports"),
    ("Trucking, freight and logistics", r"trucking|freight|air courier|warehousing|courier"),
    ("Shipping", r"water transportation|deep sea"),
    # consumer
    ("Beverages", r"beverages|soft drinks|malt|distilled|wines"),
    ("Tobacco", r"cigarettes|tobacco"),
    ("Food products", r"food|meat|poultry|canned|frozen|dairy|grain mill|bakery|sugar|candy|fats & oils|cereal|cookies|crackers"),
    ("Textiles and apparel", r"textile|apparel|knitting|broadwoven|furnishgs|misses'|men's|knit|carpets|rugs"),
    ("Footwear and leather", r"footwear|leather"),
    ("Furniture", r"furniture|partitions|shelvg|store fixtures"),
    ("Wood products", r"lumber|wood|sawmills|millwork"),
    ("Publishing and printing", r"newspapers|periodicals|books|printing|greeting|publishing|business forms"),
    ("Hotels and resorts", r"hotels|motels|lodging"),
    ("Casinos and leisure", r"amusement|recreation|racing|gaming|casino"),
    ("Film and entertainment", r"motion picture|video tape|theaters"),
    ("Advertising and marketing", r"advertising"),
    ("Staffing", r"help supply|employment agencies"),
    ("Education", r"educational"),
    ("Rental and leasing", r"rental & leasing|equipment rental|auto rental"),
    ("Engineering and consulting", r"management consulting|engineering, accounting|facilities support|management services"),
    ("Consumer products", r"jewelry|dolls|toys|sporting & athletic|musical|pens|signs|silverware|games|miscellaneous manufacturing"),
    ("Agriculture", r"agricultural|fishing|forestry|crops|livestock"),
    # us151: the SEC's own list read whole (444 titles): the rest of what fell to a division
    ("Transit and transport services", r"transit|transportation services|passenger trans"),
    ("Asset-backed securities", r"asset-backed"),
    ("Foreign issuers (ADRs)", r"american depositary receipts"),
    ("Foreign governments", r"foreign governments"),
    ("Non-operating companies", r"non-operating establishments"),
    ("Business services", r"business services|credit reporting|detective|guard|photocopying|services-"),
)
_COMPILED = tuple((name, re.compile(rx, re.I)) for name, rx in RULES)
GROUPS = tuple(dict.fromkeys(name for name, _ in RULES))


def group(description: str | None, division: str | None = None) -> str | None:
    """The industry group of a US company's SEC industry description, else its division (none: None)."""
    d = " ".join(str(description or "").split())            # R211: the SEC writes "Retail-Eating  Places" with two spaces (McDonald's was "Specialty retail")
    if d:
        for name, rx in _COMPILED:
            if rx.search(d):
                return name
    return str(division or "").strip() or None
