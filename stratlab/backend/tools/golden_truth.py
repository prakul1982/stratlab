"""r1c (theme engine rebuild, release 1, builder C): draft each golden theme's truth.yaml (engine plan section 5).

    python -m tools.golden_truth [slug ...]

truth.yaml holds the adjudicated role and layer of (a) every company the v1 review (defects.md) or the plan names, from ADJUDICATED
below, each with its reason and a confidence, and (b) the 30 largest members by revenue in the captured dive, which take their v1
placement unless (a) covers them (confidence "low": the v1 placement, not reviewed one by one). An entry the owner has decided
(`decided_by: owner`) is kept as it is when the file is drafted again. Layers are named as the v1 deck names them where a v1 layer fits
(so the reviewer can check the v1 PDFs), else by the business; `also` lists other layer names that are as right. The golden set's
added themes (gold6), which no v1 review covers, take every entry from REVIEWED below instead: reviewed by symbol, top 30 and edge cases.

Roles (contracts.MembershipDecision.role): core | adjacent | supplier | customer | conglomerate_segment | excluded | unconfirmed."""
from __future__ import annotations

import sys

from tools import golden
from tools.golden_capture import dive_companies, map_companies, norm

# theme -> [(name as named, role, layer, also, confidence, why)]
ADJUDICATED: dict[str, list[tuple]] = {
    "hospitals": [
        ("Bandaram Pharma Packtech", "excluded", None, [], "high", "trades paper board and recycled wastepaper (its own description)"),
        ("Deccan Health Care", "excluded", None, [], "medium", "makes fast-moving consumer health products, not hospital care"),
        ("Fabtech Technologies", "supplier", None, [], "medium", "cleanroom and pharma engineering projects: a supplier to the industry"),
        ("Bilcare", "supplier", None, [], "medium", "pharma packaging: a supplier"),
        ("Health X Platform", "adjacent", "Distribution and trading", [], "low", "online pharmacy and health platform (formerly Sastasundar Ventures)"),
        ("Max Healthcare", "core", "Large multi-specialty hospital networks", [], "high", "multi-specialty hospital chain"),
        ("Dr Agarwal", "core", "Speciality hospitals", [], "high", "eye-care hospital chain"),
        ("Apollo Hospitals", "core", "Large multi-specialty hospital networks", [], "high", "multi-specialty hospital chain"),
    ],
    "indian-pharma": [
        ("Natural Capsules", "supplier", None, [], "high", "makes empty capsule shells: a supplier to formulation makers"),
        ("Aarti Pharmalabs", "core", "Active ingredient and intermediate makers", [], "high", "APIs and intermediates"),
        ("Innova Captab", "core", "Contract research and manufacturing services", [], "high", "contract manufacturer of formulations"),
        ("Jubilant Pharmova", "core", "Contract research and manufacturing services", ["Other pharma companies"], "low",
         "CDMO, radiopharma and generics: no single layer; CDMO is its largest"),
        ("Sun Pharma Advanced Research", "core", "Other pharma companies", [], "medium", "drug research company; its latest year is a one-off licence receipt"),
        ("Natco Pharma", "core", "Export-focused generic formulation makers", [], "medium", "generic formulations, mostly exported"),
        ("Emcure", "core", "Domestic branded formulation companies", ["Export-focused generic formulation makers"], "medium",
         "branded generics in India and exports"),
    ],
    "utilities": [
        ("GAIL", "core", "Gas transmission and marketing", ["City gas distribution"], "medium",
         "gas transmission and marketing: a gas utility, never power distribution"),
        ("CESC", "core", "Integrated power distribution", [], "high", "Kolkata's integrated power utility"),
        ("Reliance Infrastructure", "core", "Integrated power distribution", [], "low", "power distribution with EPC and defence"),
        ("Nava", "core", "Thermal and hydro generation", [], "medium", "power generation (with ferro-alloys); exchange industry Power Generation"),
        ("Jyoti Structures", "core", "Engineering and construction contracts", [], "high", "transmission-line EPC"),
        ("KP Green Engineering", "core", "Engineering and construction contracts", ["Power equipment and transformer makers"], "medium",
         "transmission tower and structure fabrication"),
        ("Siemens", "conglomerate_segment", "Power equipment and transformer makers", [], "high", "a diversified engineering company: its power segment only"),
        ("Indraprastha Gas", "core", "City gas distribution", [], "high", "city gas distribution"),
        ("Mahanagar Gas", "core", "City gas distribution", [], "high", "city gas distribution"),
        ("Power Grid", "core", "Power transmission and grid networks", [], "high", "the national transmission grid"),
        ("KPI Green", "core", "Renewable power producers", [], "high", "solar and hybrid power producer"),
        ("Adani Energy", "core", "Power transmission and grid networks", [], "high", "transmission and distribution"),
        ("Reliance Power", "core", "Thermal and hydro generation", [], "high", "thermal power producer"),
    ],
    "it-services": [
        ("Dynacons Systems", "core", "IT infrastructure, cloud and systems integration", [], "high", "systems integrator"),
        ("Vakrangee", "core", "Business process outsourcing", ["Other IT service companies"], "low", "rural service kiosks and banking-correspondent services"),
        ("Subex", "core", "Software product licences and platforms", [], "high", "telecom analytics software products"),
        ("Unified Data-Tech", "core", "IT infrastructure, cloud and systems integration", [], "high", "IT infrastructure and systems integration"),
        ("Ceinsys", "core", "IT infrastructure, cloud and systems integration", [], "medium", "geospatial services, the same business as Genesys"),
        ("Genesys", "core", "IT infrastructure, cloud and systems integration", [], "medium", "geospatial mapping services"),
        ("KS Smart", "unconfirmed", None, [], "low", "its description says nothing a layer can be read from"),
        ("Avio Smart", "core", "IT infrastructure, cloud and systems integration", ["Other IT service companies"], "low",
         "automatic identification and data capture solutions (formerly Bartronics India)"),
        ("ACS Technologies", "core", "IT infrastructure, cloud and systems integration", [], "medium", "IT infrastructure services"),
        ("Tera Software", "core", "IT infrastructure, cloud and systems integration", [], "medium", "e-governance systems integration"),
        ("Black Box", "core", "IT infrastructure, cloud and systems integration", [], "high", "network and data-centre integration"),
        ("Netweb", "core", "IT infrastructure, cloud and systems integration", [], "medium", "high-performance computing systems"),
        ("Ivalue", "core", "IT infrastructure, cloud and systems integration", [], "high", "enterprise IT solutions distribution and integration"),
        ("Orient Technologies", "core", "IT infrastructure, cloud and systems integration", [], "high", "IT infrastructure services"),
        ("BLS E-Services", "core", "Healthcare and digital business process services", ["Business process outsourcing"], "medium", "assisted digital services"),
        ("Protean", "core", "Healthcare and digital business process services", ["Business process outsourcing"], "medium", "e-governance process services"),
        ("Inventurus", "core", "Healthcare and digital business process services", [], "high", "healthcare revenue-cycle services"),
        ("Sagility", "core", "Healthcare and digital business process services", [], "high", "healthcare payer and provider services"),
        ("Persistent", "core", "Mid-tier digital engineering and cloud services", [], "high", "digital engineering services"),
        ("Xchanging", "core", "Mid-tier digital engineering and cloud services", ["Other IT service companies"], "low", "IT services (DXC subsidiary)"),
        ("Zensar", "core", "Mid-tier digital engineering and cloud services", [], "high", "digital services"),
        ("KPIT", "core", "Engineering R&D services", [], "high", "automotive software and engineering"),
        ("Tata Elxsi", "core", "Engineering R&D services", [], "high", "design and engineering services"),
    ],
    "fmcg": [
        ("Godavari Biorefineries", "excluded", None, [], "medium", "sugar, ethanol and chemicals"),
        ("AWL Agri", "core", "Oilseed crushing, edible oil and staples", [], "high", "India's largest edible-oil company (Adani Wilmar)"),
        ("Jyothy Labs", "core", "Branded home, personal care and FMCG", [], "high", "home and personal care brands"),
        ("Pee Cee Cosma", "core", "Branded home, personal care and FMCG", [], "high", "soaps and personal care"),
        ("Andrew Yule", "core", "Farming and plantations", [], "medium", "tea estates (with engineering)"),
        ("Goodricke", "core", "Farming and plantations", [], "high", "tea estates"),
        ("Jay Shree Tea", "core", "Farming and plantations", [], "high", "tea estates"),
        ("United Nilgiri", "core", "Farming and plantations", [], "high", "tea estates"),
        ("Gillanders Arbuthnot", "core", "Farming and plantations", [], "medium", "tea estates (with textiles and engineering)"),
        ("Rossell", "core", "Farming and plantations", [], "medium", "tea estates (with aerospace)"),
        ("Dhunseri Tea", "core", "Farming and plantations", [], "high", "tea estates"),
        ("B&A", "core", "Farming and plantations", [], "high", "tea estates"),
        ("Mcleod Russel", "core", "Farming and plantations", [], "high", "tea estates"),
        ("ITC", "conglomerate_segment", "Cigarette and tobacco manufacturers", [], "high", "cigarettes plus hotels, paper and agri: its FMCG segments only"),
        ("Bombay Burmah", "conglomerate_segment", "Farming and plantations", [], "high",
         "a holding company that consolidates Britannia (already a member): its plantations only, netted of Britannia"),
        ("Britannia", "core", "Branded packaged foods manufacturing", [], "high", "biscuits and packaged foods"),
        ("Nestle India", "core", "Branded packaged foods manufacturing", [], "high", "packaged foods"),
        ("Hindustan Unilever", "core", "Branded home, personal care and FMCG", [], "high", "home and personal care and foods"),
        ("Neelamalai Agro", "core", "Farming and plantations", [], "high", "tea estates"),
        ("Hindustan Foods", "core", "Contract manufacturing", [], "high", "contract manufacturer of FMCG products"),
    ],
    "textiles": [
        ("Vedant Fashions", "core", "Branded apparel companies", [], "high", "owner of the Manyavar brand"),
        ("Meenakshi", "core", "Garment contract manufacturers", [], "medium", "apparel maker and exporter"),
        ("Grasim", "conglomerate_segment", "Man-made fibre and yarn producers", [], "high", "VSF and chemicals plus UltraTech cement and financial services: its fibre segment only"),
        ("Bombay Dyeing", "conglomerate_segment", "Home textiles and fabric makers", [], "medium", "polyester, real estate and retail textiles"),
        ("United Polyfab", "core", "Home textiles and fabric makers", ["Spinning mills and yarn makers"], "low", "denim fabric"),
        ("Page Industries", "core", "Branded apparel companies", [], "high", "Jockey licensee"),
    ],
    "chemicals-india": [
        *[(n, "core", "Custom synthesis and agrochemicals", [], "high", "crop protection chemicals")
          for n in ("UPL", "Bayer CropScience", "Dhanuka Agritech", "Insecticides (India)", "India Pesticides", "GSP Crop Science", "Crystal Crop Protection")],
        ("Supreme Petrochem", "core", "Organic intermediates and petrochemical derivatives", [], "high", "styrenics: exchange industry Petrochemicals"),
        ("Innovassynth", "core", "Custom synthesis and agrochemicals", [], "high", "custom synthesis"),
        ("DCM Shriram", "conglomerate_segment", "Chlor-alkali and soda ash producers", [], "high", "chlor-vinyl plus sugar and fertilisers: its chemicals only"),
        ("Gujarat Fluorochemicals", "core", "Fluorochemicals and industrial gases", [], "high", "fluoropolymers and refrigerants"),
        ("Tanfac", "core", "Fluorochemicals and industrial gases", [], "high", "fluorine chemicals"),
    ],
    "private-banks": [
        ("IDBI Bank", "core", "Regional and mid-sized banks", [], "medium", "smaller than Federal Bank by revenue; not a large universal bank"),
        ("Federal Bank", "core", "Regional and mid-sized banks", [], "high", "regional bank"),
        ("Kotak Mahindra Bank", "core", "Large deposit-led universal banks", [], "high", "large universal bank"),
    ],
    "telecom": [
        ("Bondada Engineering", "core", "Telecom infrastructure services and EPC", [], "high", "telecom EPC"),
        ("Digital Fibre Infrastructure", "core", "Tower infrastructure", ["Telecom infrastructure services and EPC"], "medium", "fibre InvIT: passive network infrastructure"),
        ("Sterlite Technologies", "core", "Fibre and cable manufacturing", ["Telecom cable and equipment manufacturers"], "high", "optical fibre and cable"),
        ("HFCL", "core", "Fibre and cable manufacturing", ["Telecom cable and equipment manufacturers"], "high", "optical fibre cable and equipment"),
        ("Birla Cable", "core", "Fibre and cable manufacturing", ["Telecom cable and equipment manufacturers"], "high", "telecom cable"),
        ("Aksh Optifibre", "core", "Fibre and cable manufacturing", ["Telecom cable and equipment manufacturers"], "high", "optical fibre"),
        ("Orient Cables", "core", "Fibre and cable manufacturing", ["Telecom cable and equipment manufacturers"], "medium", "telecom cable"),
        ("Tata Communications", "core", "Enterprise connectivity and messaging", [], "high", "enterprise network services"),
        ("RailTel", "core", "Enterprise connectivity and messaging", [], "high", "enterprise broadband and network services"),
        ("Reliance Communications", "core", "Enterprise connectivity and messaging", ["Mobile and broadband operators"], "medium", "a former operator in insolvency"),
        ("GTL", "core", "Telecom infrastructure services and EPC", [], "medium", "network services"),
    ],
    "automotive": [
        ("Exide", "core", "Component and systems suppliers", [], "medium", "vehicle and industrial batteries"),
        ("Amara Raja", "core", "Component and systems suppliers", [], "medium", "vehicle and industrial batteries"),
        ("Escorts Kubota", "core", "Tractor and farm equipment makers", [], "medium", "tractors and construction equipment"),
        ("V.S.T Tillers", "core", "Tractor and farm equipment makers", [], "medium", "tractors and power tillers"),
        ("Mahindra & Mahindra", "conglomerate_segment", "Passenger and utility vehicle makers", [], "medium", "vehicles and tractors plus financial services: its automotive segment"),
        ("Tata Motors Passenger", "core", "Passenger and utility vehicle makers", [], "high", "passenger vehicles (and JLR)"),
        ("Shriram Finance", "adjacent", "Vehicle financiers", [], "high", "vehicle finance (formerly Shriram Transport Finance)"),
        ("Minda Corp", "core", "Component and systems suppliers", [], "high", "auto components"),
        ("Kross", "core", "Component and systems suppliers", [], "high", "axle and suspension parts"),
    ],
    "insurance": [
        ("Go Digit", "core", "General insurance underwriting", [], "high", "a general insurer, not a health insurer"),
        ("Niva Bupa", "core", "Health insurance underwriting", [], "high", "standalone health insurer"),
        ("Star Health", "core", "Health insurance underwriting", [], "high", "standalone health insurer"),
        ("SBI Life", "core", "Life insurance underwriting", [], "high", "life insurer"),
        ("Max Financial", "core", "Life insurance underwriting", [], "high", "holding company of Axis Max Life"),
        ("New India Assurance", "core", "General insurance underwriting", [], "high", "general insurer"),
        ("Medi Assist", "adjacent", "Distribution and aggregation", [], "medium", "third-party administrator of health claims"),
    ],
    "air-conditioners": [
        ("LG Electronics India", "core", "Room AC brands", ["Conditioning consumer AC sellers", "Branded AC makers and marketers"], "high", "sells room ACs (plan 8: must be core)"),
        ("Voltas", "core", "Room AC brands", ["Conditioning consumer AC sellers", "Branded AC makers and marketers"], "high", "India's largest room-AC brand"),
        ("Blue Star", "core", "Room AC brands", ["Conditioning consumer AC sellers", "Branded AC makers and marketers"], "high", "room and commercial ACs"),
        ("Amber Enterprises", "core", "Contract manufacturers and component makers", ["Contract manufacturers of complete AC units", "Contract manufacturing"], "high", "AC contract manufacturer"),
        ("EPACK", "core", "Contract manufacturers and component makers", ["Contract manufacturers of complete AC units", "Contract manufacturing"], "high", "AC contract manufacturer"),
        ("PG Electroplast", "core", "Contract manufacturers and component makers", ["Contract manufacturers of complete AC units", "Contract manufacturing"], "high", "AC contract manufacturer"),
        ("Whirlpool", "conglomerate_segment", "Room AC brands", ["Conditioning consumer AC sellers", "Branded AC makers and marketers"], "medium",
         "refrigerators and washing machines first; ACs a segment (or a reasoned recall gap)"),
        ("Johnson Controls", "core", "Room AC brands", ["Conditioning consumer AC sellers", "Branded AC makers and marketers"], "medium", "room ACs and VRF; its page 404 is a data gap (plan 8)"),
        ("Symphony", "adjacent", "Air coolers", [], "low", "air coolers, not ACs"),
        ("Hindalco", "supplier", None, [], "high", "aluminium supplier (plan 8)"),
        # the live map of 12 Dec 2026 picked the official industry "Auto Components" for this user-made theme, so its 30 largest are
        # mostly auto-parts makers placed in AC layers: each adjudicated here rather than taken from that placement
        *[(n, "excluded", None, [], "high", "an auto-components maker: no AC business")
          for n in ("Samvardhana Motherson", "Uno Minda", "Bharat Forge", "Endurance Technologies", "Schaeffler", "Belrise", "CIE Automotive",
                    "Varroc", "Sundram Fasteners", "Minda Corporation", "JBM Auto", "Wheels India", "Tenneco", "Steel Strips Wheels",
                    "Motherson Sumi Wiring", "Bosch", "Exide", "Amara Raja", "Tube Investments", "Craftsman Automation")],
        ("Polycab", "excluded", None, [], "high", "cables and wires"),
        ("Dixon", "supplier", None, [], "medium", "electronics manufacturing services; AC controls and components for brands"),
        ("Havells", "conglomerate_segment", "Room AC brands", ["Conditioning consumer AC sellers", "Branded AC makers and marketers"], "medium",
         "electricals and appliances; room ACs through Lloyd: its AC segment only"),
        ("Electronics Mart", "customer", None, [], "high", "an electronics retailer: sells ACs, makes none"),
        ("IFB Industries", "conglomerate_segment", "Room AC brands", ["Branded AC makers and marketers"], "low", "appliances, ACs among them; also fine-blanking auto parts"),
    ],
}

# gold6 (the golden set's 6 added themes): no v1 review names their companies, so every entry is reviewed here by symbol: the 30 largest by
# revenue in the captured dive (source "top30") and companies at the theme's edge picked from the dive or the engine's candidates (source
# "boundary"), each from its stored description, official industry and segments ("its own words" = the stored description).
# theme -> [(symbol, role, layer, also, confidence, source, why)]
_CP, _CI, _CB, _CR = ("Pan-India integrated producers", "Cement integrated producers", "Branded cement with specialty products",
                      "Cement and ready-mix concrete")
_DE, _DX, _DA, _DN, _DP, _DS, _DC, _DPC = ("Electronics and sub-systems", "Explosives and missile makers", "Aircraft and helicopter manufacturing",
                                           "Naval shipbuilding", "Precision aerospace components and drones", "Specialty alloys and forged components",
                                           "Contract manufacturing", "Project and consulting services")
_RD, _RT, _RM, _REC, _RPC, _RHL = ("Residential developers", "Rent-yielding commercial property trusts", "Mall owners and operators",
                                   "Engineering and construction contracts", "Project and consulting services", "Home loan lenders")
_MC, _MS, _MT, _MA, _MZ, _MF, _MR, _MAL, _MIN = ("Mining of coal and iron ore", "Primary steel and stainless producers",
                                                 "Steel and alloy pipe and tube makers", "Aluminium and copper mining and smelting",
                                                 "Zinc, lead and silver mining and smelting", "Ferro alloy producers", "Lead and metal scrap recyclers",
                                                 "Aluminium", "Industrial minerals mining")
_GEC, _GPT, _GCE, _GIM, _GD, _GRS, _GCM = ("Engineering and construction contracts", "Power and transmission project contractors",
                                           "Cables, transformers and electrical equipment makers", "Industrial machinery and engines makers",
                                           "Defence makers", "Rail wagon, solar and industrial equipment makers", "Contract manufacturing")
_SBP, _SDD, _SEA, _SSS, _SDE, _SIT, _SAF, _SPN = ("Broad software platforms and cloud applications", "Data and developer infrastructure software",
                                                  "Enterprise application subscriptions", "Security software subscriptions",
                                                  "Design and engineering software licences", "IT services and government contractors",
                                                  "Ad-funded consumer platforms and games", "Payment networks and processors")
REVIEWED: dict[str, list[tuple]] = {
    "cement": [
        ("JSWSTEEL", "supplier", None, [], "medium", "top30", "iron and steel maker (its own words; official industry Iron & Steel): no cement business, at most a slag supplier"),
        ("GRASIM", "conglomerate_segment", _CP, [_CI], "medium", "top30",
         "standalone VSF, caustic soda, chemicals and pulp (its own words); official industry Cement because it consolidates UltraTech, already a "
         "member: its cement segment only, netted of UltraTech"),
        ("COALINDIA", "supplier", None, [], "high", "top30", "coal miner (its own words): a kiln-fuel supplier to cement makers"),
        ("ULTRACEMCO", "core", _CP, [], "high", "top30", "makes and sells cement and cement products (its own words); the largest producer"),
        ("AMBUJACEM", "core", _CP, [], "high", "top30", "integrated cement plants and grinding units across India (its own words); parent of ACC, Sanghi, Penna and Orient"),
        ("ACC", "core", _CP, [_CR], "high", "top30", "cement and ready-mix concrete (its own words); an Ambuja subsidiary, so netted against it"),
        ("SHREECEM", "core", _CP, [], "high", "top30", "makes and sells cement, among the lowest-cost producers (its own words)"),
        ("DALBHARAT", "core", _CI, [_CP, _CB], "medium", "top30", "makes and sells cement (its own words): a large multi-region producer"),
        ("TATACHEM", "excluded", None, [], "high", "top30", "basic chemistry (soda ash, salt) and specialty products (its own words): no cement business"),
        ("JKCEMENT", "core", _CB, [_CI], "medium", "top30", "cement and cement-related products (its own words): grey cement with white cement and putty"),
        ("DCMSHRIRAM", "conglomerate_segment", _CI, [], "medium", "top30",
         "fertiliser, chloro-vinyl and chlor-alkali with cement at Kota (its own words; official industry Diversified): its cement segment only"),
        ("NUVOCO", "core", _CR, [_CI], "high", "top30", "cement and concrete, 25 mtpa (its own words)"),
        ("CEMPRO", "customer", None, [], "high", "top30", "EPC contractor for infrastructure projects (its own words; official industry Civil Construction): buys cement, makes none"),
        ("BIRLACORPN", "core", _CI, [], "high", "top30", "cement of many kinds with a small jute business (its own words)"),
        ("RAMCOCEM", "core", _CI, [_CR], "high", "top30", "cement, ready-mix concrete and dry mortar, mainly for India (its own words)"),
        ("PRSMJOHNSN", "core", _CR, [_CI], "medium", "top30",
         "cement, ready-mixed concrete, tiles and bath fittings (its own words): cement and concrete first, tiles a side business"),
        ("JKLAKSHMI", "core", _CI, [], "high", "top30", "cement with RMC and AAC blocks (its own words)"),
        ("JSWCEMENT", "core", _CP, [_CI], "high", "top30", "a top-10 cement maker by installed capacity (its own words)"),
        ("SGMART", "excluded", None, [], "medium", "top30", "official industry Trading - Metals: sells 27+ categories of products (its own words), makes no cement"),
        ("JPPOWER", "conglomerate_segment", _CI, [], "low", "top30",
         "coal and sand mining, thermal and hydro power with cement grinding (its own words): its cement segment only; no segment share stored"),
        ("INDIACEM", "core", _CI, [], "high", "top30", "a cement maker headquartered in Chennai (its own words)"),
        ("AIAENG", "supplier", None, [], "high", "top30", "high-chrome grinding media and mill liners (its own words): a supplier to cement and mining mills"),
        ("BEML", "excluded", None, [], "high", "top30", "earthmoving equipment, defence vehicles and metro coaches (its own words): no cement business"),
        ("STARCEMENT", "core", _CI, [], "high", "top30", "clinker and cement, the largest maker in north-east India (its own words)"),
        ("SKFINDIA", "excluded", None, [], "high", "top30", "bearings, seals and lubrication systems (its own words): a general industrial supplier"),
        ("ORIENTCEM", "core", _CI, [], "high", "top30", "cement plants in Telangana, Karnataka and Maharashtra (its own words); Ambuja's words name it a group company"),
        ("SAGCEM", "core", _CI, [], "high", "top30", "makes and sells cement of several kinds (its own words)"),
        ("KCP", "core", _CI, [], "medium", "top30", "cement with sugar, heavy engineering, captive power and hotels (its own words): cement its main business"),
        ("ALIVUS", "excluded", None, [], "high", "top30",
         "APIs (formerly Glenmark Life Sciences; official industry Pharmaceuticals): its words name cement only as a business of its parent Nirma"),
        ("HEIDELBERG", "core", _CI, [], "high", "top30", "sells cement under the MyCem brands (its own words; official industry Cement)"),
        ("TRITURBINE", "excluded", None, [], "high", "boundary", "power-generating equipment (its own words): no cement business"),
        ("KIRLPNU", "excluded", None, [], "high", "boundary", "compression and transmission equipment (its own words): no cement business"),
        ("ESABINDIA", "excluded", None, [], "high", "boundary", "welding and cutting products (its own words): no cement business"),
        ("VISAKAIND", "adjacent", "Cement products and building materials", [], "medium", "boundary",
         "fibre cement sheets and boards, solar panels and yarn (its own words): makes products of cement, not cement"),
        ("BIGBLOC", "adjacent", "Cement products and building materials", [], "high", "boundary", "AAC blocks (its own words): a building material, not cement"),
        ("KEIL", "adjacent", "Cement products and building materials", [], "medium", "boundary", "asbestos-cement pipes and sheets (its own words): not cement"),
        ("SKCIL", "core", _CI, [], "medium", "boundary", "makes and trades cement, with coal trading and solar power (its own words)"),
        ("KAKATCEM", "core", _CI, [], "medium", "boundary", "Portland cement with sugar and power (its own words)"),
        ("SCANPRO", "excluded", None, [], "high", "boundary", "engineering services (its own words): official industry Cement, but no cement in its words"),
        ("KESORAMIND", "unconfirmed", None, [], "low", "boundary",
         "its words still say cement and rayon, but its revenue (about 250 cr) fits rayon alone: cannot tell from stored data"),
        ("BURNPUR", "excluded", None, [], "high", "boundary", "a formerly operating cement maker, now completely non-operational (its own words)"),
    ],
    "defence": [
        ("LT", "conglomerate_segment", _DN, [_DP, _DX], "low", "top30",
         "EPC conglomerate, infrastructure projects 47% of revenue (its own words); defence (warships, artillery) is a small part not in its "
         "stored words: its defence segment only"),
        ("M&M", "conglomerate_segment", _DP, [], "low", "top30",
         "an automaker (official industry Passenger Cars & Utility Vehicles); aerospace and defence among many subsidiaries' businesses "
         "(its own words): its defence segment only"),
        ("ADANIENT", "conglomerate_segment", _DP, [_DX], "low", "top30",
         "mining, airports, roads, data centres, solar and defence among others (its own words): its defence segment only"),
        ("BHEL", "excluded", None, [], "medium", "top30", "power plant equipment, power sector 77% of revenue (its own words): defence is a minor line"),
        ("HAL", "core", _DA, [], "high", "top30", "aircraft, helicopters, aero-engines and avionics for India's armed forces (its own words)"),
        ("BEL", "core", _DE, [], "high", "top30", "electronic equipment and systems for the defence sector (its own words)"),
        ("BHARATFORG", "conglomerate_segment", _DS, [_DX], "medium", "top30",
         "forged and machined parts for auto and industry (its own words; official industry Auto Components): its defence segment only"),
        ("ZETWERK", "unconfirmed", None, [], "low", "top30", "a B2B manufacturing platform (its own words) across industries: its defence share is not stated"),
        ("MAZDOCK", "core", _DN, [], "high", "top30", "shipyard building warships and submarines (its own words)"),
        ("SOLARINDS", "core", _DX, [], "medium", "top30",
         "bulk and cartridge explosives and detonators (its own words); its defence ammunition and rockets are not in its stored words"),
        ("GRSE", "core", _DN, [], "high", "top30", "shipbuilder for the Indian Navy under the Ministry of Defence (its own words)"),
        ("COCHINSHIP", "core", _DN, [], "medium", "top30", "builds, repairs and refits all kinds of vessels (its own words), warships among them"),
        ("BEML", "conglomerate_segment", "Defence vehicles", [], "low", "top30",
         "earthmoving equipment, vehicles for defence forces and metro coaches (its own words): its defence segment only; no layer for vehicles"),
        ("HBLENGINE", "unconfirmed", None, [], "low", "top30", "its stored words speak only of electric-mobility motors and drivetrains: no defence business stated"),
        ("BDL", "core", _DX, [], "high", "top30", "guided missiles and allied defence equipment (its own words)"),
        ("NETWEB", "excluded", None, [], "medium", "top30", "high-end computing systems (its own words; official industry IT Enabled Services)"),
        ("JYOTICNC", "supplier", None, [], "medium", "top30", "5-axis CNC machines (its own words): a machine-tool supplier to defence makers"),
        ("LLOYDSENT", "excluded", None, [], "high", "top30", "trading in iron and steel and engineering products (its own words)"),
        ("DYNAMATECH", "unconfirmed", None, [], "low", "top30", "hydraulic gear pumps and turbochargers (its own words): its aerospace work is not in them"),
        ("CYIENTDLM", "core", _DC, [_DE, _DP], "medium", "top30", "electronics system design and manufacturing for OEMs (its own words; official industry Aerospace & Defense)"),
        ("AEQUS", "core", _DP, [], "low", "top30", "precision aerospace components and assemblies, especially for civil aviation (its own words)"),
        ("MIDHANI", "core", _DS, [], "high", "top30", "superalloys, titanium and special steels (its own words)"),
        ("ASTRAMICRO", "core", _DE, [], "high", "top30", "RF and microwave sub-systems for defence and space (its own words)"),
        ("AXISCADES", "core", _DE, [_DP, _DPC], "low", "top30",
         "engineering solutions and services (its own words; official industry Aerospace & Defense): its defence electronics are not in its stored words"),
        ("TEJASNET", "excluded", None, [], "medium", "top30", "wireline and wireless networking products for telecom providers (its own words)"),
        ("CENTUM", "core", _DC, [_DE], "medium", "top30", "electronics system design and manufacturing (its own words; official industry Aerospace & Defense)"),
        ("DATAPATTNS", "core", _DE, [], "high", "top30", "defence and aerospace electronics (its own words)"),
        ("APOLLO", "core", _DE, [], "medium", "top30", "electronic and electro-mechanical solutions (its own words; official industry Aerospace & Defense)"),
        ("MTARTECH", "core", _DS, [_DP], "low", "top30", "components for defence, aerospace, nuclear and clean energy (its own words): defence is one market of four"),
        ("DCXINDIA", "core", _DC, [_DE], "medium", "top30", "system integration and cable and wire harnesses (its own words; official industry Aerospace & Defense)"),
        ("ZENTEC", "core", _DE, [_DP], "medium", "boundary", "combat training and counter-drone systems for defence forces (its own words)"),
        ("KELENRG", "excluded", None, [], "medium", "boundary", "explosives and perlite products (its own words): no defence business stated"),
        ("BEEZAASAN", "excluded", None, [], "low", "boundary", "explosives and accessories (its own words): no defence business stated"),
        ("PREMEXPLN", "core", _DX, [], "low", "boundary", "industrial explosives and detonators (its own words); its defence propellants are not in them"),
        ("GOCLCORP", "excluded", None, [], "medium", "boundary", "energetics, mining and infrastructure services and realty (its own words)"),
        ("IDEAFORGE", "core", _DP, [], "high", "boundary", "unmanned aircraft systems (its own words)"),
        ("SWANDEF", "core", _DN, [], "high", "boundary", "builds, repairs and refits vessels and rigs (its own words)"),
        ("CFF", "core", _DN, [_DE], "medium", "boundary", "shipboard machinery and combat systems (its own words)"),
        ("TRIVENIPT", "excluded", None, [], "medium", "boundary", "high-speed gearboxes (its own words; official industry Power - Transmission)"),
        ("NIBE", "core", _DP, [], "medium", "boundary", "critical components for defence, e-vehicles and software (its own words)"),
    ],
    "real-estate": [
        ("JSWSTEEL", "supplier", None, [], "medium", "top30", "iron and steel maker (its own words): a building-material supplier"),
        ("TECHM", "excluded", None, [], "high", "top30", "IT services and consulting (its own words)"),
        ("LICHSGFIN", "adjacent", _RHL, [], "high", "top30", "housing finance company (its own words): a lender"),
        ("LODHA", "core", _RD, [], "high", "top30", "about 40 projects from luxury to affordable homes (its own words)"),
        ("NBCC", "core", _RPC, [_REC], "medium", "top30", "project management consultancy, EPC and real estate (its own words)"),
        ("PRESTIGE", "core", _RD, [_RT, _RM], "high", "top30", "residential, offices, retail, hotels and warehouses (its own words): homes first"),
        ("PIRAMALFIN", "adjacent", _RHL, [], "medium", "top30", "retail loans for homes and against property (its own words): a lender"),
        ("DEEPAKFERT", "excluded", None, [], "high", "top30", "fertilisers, bulk and mining chemicals (its own words): real estate only a mention"),
        ("NUVOCO", "supplier", None, [], "high", "top30", "cement and concrete maker (its own words): a building-material supplier"),
        ("PNBHOUSING", "adjacent", _RHL, [], "high", "top30", "home loans and loans against property (its own words): a lender"),
        ("DLF", "core", _RD, [_RT], "high", "top30", "real estate development from land to sale, with subsidiaries and JVs (its own words)"),
        ("IRB", "excluded", None, [], "medium", "top30", "roads and highways developer and builder (its own words): infrastructure, not real estate"),
        ("OBEROIRLTY", "core", _RD, [_RT, _RM], "high", "top30", "residential, offices, retail and hotels (its own words)"),
        ("BRIGADE", "core", _RD, [], "high", "top30", "real estate developer in South India (its own words)"),
        ("SOBHA", "core", _RD, [], "high", "top30", "townships, housing and commercial premises (its own words)"),
        ("GODREJPROP", "core", _RD, [], "high", "top30", "India's largest developer by homes sold (its own words)"),
        ("GALLANTT", "supplier", None, [], "medium", "top30", "iron and steel maker (its own words)"),
        ("PHOENIXLTD", "core", _RM, [], "high", "top30", "operates and manages malls, with offices, homes and hotels (its own words)"),
        ("PURVA", "core", _RD, [], "high", "top30", "develops and sells real estate (its own words)"),
        ("KALPATARU", "core", _RD, [], "high", "top30", "integrated real estate developer (its own words)"),
        ("NAUKRI", "excluded", None, [], "high", "top30", "online classifieds (its own words): a property portal among them, not property"),
        ("RAYMONDREL", "core", _RD, [], "high", "top30", "listed in July 2025 and focused solely on real estate (its own words)"),
        ("CHALET", "excluded", None, [], "medium", "top30", "hotels first, with commercial, retail and residential property (its own words)"),
        ("RUSTOMJEE", "core", _RD, [], "high", "top30", "real estate developer (its own words)"),
        ("SIGNATURE", "core", _RD, [], "high", "top30", "affordable and mid-income homes in Delhi NCR (its own words)"),
        ("ANANTRAJ", "core", _RD, [], "medium", "top30", "official industry Residential, Commercial Projects; its stored words give only its history"),
        ("RAYMOND", "excluded", None, [], "low", "top30",
         "its stored words describe a store network and its official industry is Industrial Products: its realty was demerged into Raymond Realty"),
        ("IFCI", "excluded", None, [], "high", "top30", "a development financial institution (its own words)"),
        ("ABSLAMC", "excluded", None, [], "high", "top30", "mutual funds and portfolio management (its own words)"),
        ("RUNWALENTR", "core", _RD, [], "high", "top30", "real estate developer focused on residential projects (its own words)"),
        ("EMBASSY-RR", "core", _RT, [], "high", "boundary", "owns and operates rent-generating real estate (its own words): a REIT"),
        ("MINDSPACE-RR", "core", _RT, [], "high", "boundary", "a real estate investment trust (its own words)"),
        ("BIRET-RR", "core", _RT, [], "high", "boundary", "a commercial real estate trust (its own words)"),
        ("NXST-RR", "core", _RM, [_RT], "high", "boundary", "owns consumption centres (its own words): a mall REIT"),
        ("PSPLATINA", "core", _RT, [], "high", "boundary", "a small and medium real estate investment trust (its own words)"),
        ("HORIZONIND", "core", "Industrial and logistics parks", [_RT], "medium", "boundary",
         "industrial and logistics parks developer, owner and operator (its own words): not homes"),
        ("COROENGG", "core", _REC, [_RD], "medium", "boundary", "civil construction and property development (its own words): not a trust"),
        ("EDELALTS", "excluded", None, [], "high", "boundary", "raises investment funds and invests them (its own words): a fund manager"),
        ("GOLDENTOBC", "excluded", None, [], "medium", "boundary", "tobacco processing, cigarettes and packaging (its own words): no mall business stated"),
        ("ALEMBICLTD", "conglomerate_segment", _RD, [], "low", "boundary", "pharmaceuticals, real estate and power assets (its own words): its real estate only"),
        ("ELPROINTL", "conglomerate_segment", _RD, [], "low", "boundary", "surge arresters, real estate and investments (its own words): its real estate only"),
        ("PRANAV", "unconfirmed", None, [], "low", "boundary", "its stored words are a filing notice: no business to read"),
        ("BARODARY", "core", _RD, [], "medium", "boundary", "currently engaged in real estate (its own words)"),
    ],
    "metals-mining": [
        ("HINDALCO", "core", _MA, [], "high", "top30", "aluminium and copper with its subsidiaries (its own words)"),
        ("TATASTEEL", "core", _MS, [], "high", "top30", "integrated steel company (its own words)"),
        ("JSWSTEEL", "core", _MS, [], "high", "top30", "iron and steel products (its own words): an integrated steelmaker, not a pipe maker"),
        ("COALINDIA", "core", _MC, [], "high", "top30", "coal mining and washeries (its own words)"),
        ("SAIL", "core", _MS, [], "high", "top30", "one of the largest steelmakers in India (its own words)"),
        ("VEDL", "core", _MZ, [_MA], "medium", "top30",
         "zinc, lead, silver, copper, aluminium, iron ore and oil and gas (its own words); consolidates Hindustan Zinc, also a member"),
        ("VAML", "core", _MA, [], "high", "top30", "the demerged aluminium undertaking of Vedanta (its own words)"),
        ("JINDALSTEL", "core", _MS, [], "high", "top30", "steel producer with mining (its own words)"),
        ("JSL", "core", _MS, [], "high", "top30", "stainless steel flat products (its own words)"),
        ("HINDZINC", "core", _MZ, [], "high", "top30", "integrated zinc-lead and silver producer (its own words)"),
        ("AMBUJACEM", "excluded", None, [], "high", "top30", "cement maker (its own words)"),
        ("NMDC", "core", _MC, [], "high", "top30", "iron ore with diamonds, sponge iron and wind power (its own words)"),
        ("MAHACOAL", "core", _MC, [], "high", "top30", "non-coking coal, India's largest producer (its own words); a Coal India subsidiary, so netted"),
        ("APLAPOLLO", "core", _MT, [], "high", "top30", "branded steel products (its own words): structural steel tubes"),
        ("NATIONALUM", "core", _MA, [], "high", "top30", "alumina and aluminium (its own words)"),
        ("LLOYDSME", "core", _MC, [], "medium", "top30", "sponge iron, power and mining (its own words)"),
        ("WELCORP", "core", _MT, [], "high", "top30", "large-diameter pipes (its own words)"),
        ("BHARATCOAL", "core", _MC, [], "high", "top30", "coking, non-coking and washed coal (its own words)"),
        ("ADANIGREEN", "excluded", None, [], "high", "top30", "renewable power generation (its own words)"),
        ("JAINREC", "core", _MR, [], "high", "top30", "recycles non-ferrous scrap into lead, copper and aluminium (its own words)"),
        ("ATGL", "excluded", None, [], "high", "top30", "city gas distribution (its own words)"),
        ("ASHAPURMIN", "core", _MIN, [], "medium", "top30", "mining, making and trading of minerals and derivatives (its own words): not coal or iron ore"),
        ("RATNAMANI", "core", _MT, [], "high", "top30", "stainless and carbon steel pipes and tubes (its own words)"),
        ("GRAVITA", "core", _MR, [], "high", "top30", "one of the largest lead producers in India (its own words)"),
        ("HINDCOPPER", "core", _MA, [], "high", "top30", "vertically integrated copper producer (its own words)"),
        ("POCL", "core", _MR, [], "medium", "top30", "lead metal, alloys and other non-ferrous metals (its own words)"),
        ("IMFA", "core", _MF, [], "high", "top30", "integrated ferro chrome producer (its own words)"),
        ("GMDCLTD", "core", _MC, [_MIN], "medium", "top30", "lignite and industrial minerals with a lignite power plant (its own words)"),
        ("BHAGYANGR", "core", _MA, [], "low", "top30", "copper and copper products and alloys (its own words): downstream of smelting; no copper-products layer"),
        ("MAITHANALL", "core", _MF, [], "high", "top30", "ferro manganese, silico manganese and ferro silicon (its own words)"),
        ("GOACARBON", "supplier", None, [], "high", "boundary", "calcined petroleum coke (its own words): an input to aluminium smelters"),
        ("ONIXSOLAR", "excluded", None, [], "high", "boundary", "renewable energy solutions (its own words)"),
        ("MSAFE", "excluded", None, [], "high", "boundary", "access and height-safety equipment (its own words)"),
        ("MAITRI", "excluded", None, [], "high", "boundary", "trading of pharmaceutical and medical goods (its own words)"),
        ("SIZEMASTER", "excluded", None, [], "high", "boundary", "gauges and tools (its own words)"),
        ("SINDHUTRAD", "excluded", None, [], "medium", "boundary", "transportation logistics and support services (its own words)"),
        ("SACHEMT", "excluded", None, [], "medium", "boundary", "houseware, kitchenware and utensils (its own words)"),
        ("NCML", "supplier", None, [], "medium", "boundary", "low-sulphur metallurgical coke (its own words): an input to metal makers"),
        ("MANAKALUCO", "core", _MAL, [], "high", "boundary", "secondary aluminium rolled sheets and coils (its own words)"),
    ],
    "capital-goods": [
        ("LT", "core", _GEC, [_GPT], "high", "top30", "EPC across buildings, transport, heavy civil, power T&D and renewables (its own words)"),
        ("ICICIBANK", "excluded", None, [], "high", "top30", "a bank (its own words): finance, not capital goods"),
        ("JSWSTEEL", "supplier", None, [], "medium", "top30", "iron and steel maker (its own words)"),
        ("ABCAPITAL", "excluded", None, [], "high", "top30", "financial services holding company (its own words)"),
        ("IDFCFIRSTB", "excluded", None, [], "high", "top30", "banking services (its own words)"),
        ("CENTRALBK", "excluded", None, [], "high", "top30", "a public sector bank (its own words)"),
        ("BHEL", "core", _GPT, [_GCE, _GIM], "high", "top30", "designs, makes, erects and services power plant equipment (its own words)"),
        ("HAL", "core", _GD, ["Defence makers and electronics manufacturers"], "high", "top30", "aircraft, helicopters and aero-engines (its own words)"),
        ("TATACAP", "excluded", None, [], "high", "top30", "financial services company (its own words)"),
        ("FEDERALBNK", "excluded", None, [], "high", "top30", "a bank (its own words)"),
        ("POLYCAB", "core", _GCE, [], "high", "top30", "cables and wires (its own words)"),
        ("BEL", "core", _GD, ["Defence makers and electronics manufacturers"], "high", "top30", "electronic equipment and systems for defence (its own words)"),
        ("IRFC", "excluded", None, [], "high", "top30", "finances railway assets (its own words): a lender"),
        ("KPIL", "core", _GPT, [_GEC], "high", "top30", "EPC for power transmission and distribution (its own words)"),
        ("WAAREEENER", "core", _GRS, [], "medium", "top30", "solar module maker (its own words)"),
        ("KEC", "core", _GPT, [_GEC], "high", "top30", "power T&D, railways, civil and urban infrastructure EPC (its own words)"),
        ("APARINDS", "core", _GCE, [], "high", "top30", "power transmission conductors and cables (its own words)"),
        ("SBICARD", "excluded", None, [], "high", "top30", "credit card NBFC (its own words)"),
        ("SIEMENS", "core", _GCE, [_GIM, _GRS], "high", "top30", "products and solutions for industry (its own words): all capital goods, so counted whole"),
        ("SUZLON", "core", _GPT, [_GRS, _GCE], "medium", "top30", "wind turbine technology, manufacturing and project execution (its own words)"),
        ("IGL", "excluded", None, [], "high", "top30", "city gas distribution (its own words)"),
        ("ZETWERK", "core", _GCM, [_GIM], "medium", "top30", "a B2B manufacturing platform (its own words)"),
        ("IIFL", "excluded", None, [], "high", "top30", "a diversified NBFC (its own words)"),
        ("ABB", "core", _GCE, [], "high", "top30", "power and automation equipment maker (its own words)"),
        ("MAZDOCK", "core", _GD, ["Defence makers and electronics manufacturers"], "high", "top30", "warships and submarines (its own words)"),
        ("CGPOWER", "core", _GCE, [], "high", "top30", "power and industrial equipment (its own words)"),
        ("CUMMINSIND", "core", _GIM, [], "high", "top30", "diesel and alternative-fuel engines (its own words)"),
        ("EDELWEISS", "excluded", None, [], "high", "top30", "investment banking and holding company (its own words)"),
        ("THERMAX", "core", _GIM, [_GRS], "medium", "top30", "energy, environment and chemical solutions (its own words)"),
        ("ENRIN", "core", _GCE, [_GPT], "medium", "top30", "energy technology for power generation and transmission (its own words)"),
        ("MOTILALOFS", "excluded", None, [], "high", "boundary", "diversified financial services (its own words)"),
        ("PAYTM", "excluded", None, [], "high", "boundary", "payments ecosystem (its own words): fintech"),
        ("KFINTECH", "excluded", None, [], "high", "boundary", "financial services technology (its own words)"),
        ("CDSL", "excluded", None, [], "high", "boundary", "a securities depository (its own words)"),
        ("SIGNATURE", "excluded", None, [], "high", "boundary", "a real estate developer (its own words)"),
        ("CPPLUS", "excluded", None, [], "low", "boundary", "video security and surveillance products (its own words): electronics, not industrial equipment"),
        ("ACE", "core", _GIM, [], "high", "boundary", "hydraulic mobile cranes, forklifts and road equipment (its own words): a maker, not a contractor"),
        ("GENUSPOWER", "core", _GCE, [], "medium", "boundary", "electricity meters and metering solutions (its own words)"),
        ("TRITURBINE", "core", _GIM, [_GCE], "high", "boundary", "power-generating equipment: steam turbines (its own words)"),
        ("RAYMOND", "unconfirmed", None, [], "low", "boundary", "its stored words describe a store network; its official industry is Industrial Products: cannot tell"),
    ],
    "us-software": [
        ("GOOGL", "adjacent", _SAF, [], "medium", "top30",
         "reports Google Services and Google Cloud (its own words): advertising is most of its revenue, its cloud a segment"),
        ("MSFT", "core", _SBP, [], "high", "top30", "software, cloud and AI (its own words)"),
        ("NVDA", "excluded", None, [], "high", "top30", "official industry Semiconductors: hardware platform with software (its own words)"),
        ("META", "adjacent", _SAF, [], "high", "top30", "social apps funded by advertising"),
        ("ORCL", "core", _SBP, [], "high", "top30", "database, applications and cloud (official industry Prepackaged Software)"),
        ("AVGO", "conglomerate_segment", _SDD, [_SBP], "medium", "top30",
         "semiconductors and infrastructure software (its own words): its software segment only"),
        ("CSCO", "conglomerate_segment", _SSS, [_SDD], "low", "top30",
         "hardware, software and AI infrastructure (its own words; official industry Computer Communications Equipment): its software only"),
        ("CRM", "core", _SEA, [], "high", "top30", "customer relationship management software (its own words)"),
        ("XYZ", "adjacent", _SPN, [], "high", "top30", "commerce and financial services ecosystems (its own words): payments first"),
        ("ADBE", "core", _SDE, [], "high", "top30", "creative and digital-experience software (its own words)"),
        ("ADP", "core", _SEA, [], "medium", "top30", "HCM and payroll services (its own words): software-delivered outsourcing"),
        ("INTU", "core", _SEA, [], "high", "top30", "financial technology platform (its own words): tax and accounting software"),
        ("CTSH", "adjacent", _SIT, [], "medium", "top30", "builds software for clients (its own words; official industry Computer Programming Services): IT services"),
        ("INFY", "adjacent", _SIT, [], "high", "top30", "IT services; based abroad (Form 20-F)"),
        ("LDOS", "adjacent", _SIT, [], "medium", "top30", "technology services for government and commercial customers (its own words)"),
        ("FLUT", "excluded", None, [], "high", "top30", "online sports betting and iGaming operator (its own words)"),
        ("ADI", "excluded", None, [], "high", "top30", "semiconductor maker (its own words)"),
        ("NOW", "core", _SEA, [], "high", "top30", "workflow and IT management software (its own words)"),
        ("SHOP", "core", _SEA, [_SBP], "medium", "top30", "commerce software for merchants (its own words), with payments"),
        ("PANW", "core", _SSS, [], "high", "top30", "cybersecurity provider (its own words)"),
        ("CACI", "adjacent", _SIT, [], "medium", "top30", "technology and expertise for government customers (its own words)"),
        ("WDAY", "core", _SEA, [], "high", "top30", "enterprise platform for people and money (its own words)"),
        ("ADSK", "core", _SDE, [], "high", "top30", "3D design and engineering software (its own words)"),
        ("SNPS", "core", _SDE, [], "high", "top30", "engineering solutions from silicon to systems (its own words): EDA software"),
        ("FTNT", "core", _SSS, [], "high", "top30", "security for people, devices and data (its own words)"),
        ("TTWO", "adjacent", _SAF, [], "medium", "top30", "develops and publishes interactive entertainment (its own words): games"),
        ("TEAM", "core", _SEA, [_SDD], "high", "top30", "apps and AI agents for software and IT teams (its own words)"),
        ("CIEN", "excluded", None, [], "high", "top30",
         "network hardware, software and services (its own words; official industry Telephone & Telegraph Apparatus): a hardware maker"),
        ("SSNC", "core", _SEA, [], "medium", "top30", "software and operations for financial services (its own words)"),
        ("TOST", "core", _SEA, [_SBP], "low", "top30", "restaurant SaaS with payment processing and hardware (its own words): payments a large part"),
        ("SNAP", "adjacent", _SAF, [], "high", "boundary", "Snapchat, a messaging app (its own words) funded by advertising"),
        ("PINS", "adjacent", _SAF, [], "high", "boundary", "a consumer internet property (its own words) funded by advertising"),
        ("APP", "adjacent", _SAF, [], "medium", "boundary", "AI-powered advertising solutions (its own words)"),
        ("RDDT", "adjacent", _SAF, [], "medium", "boundary", "online communities (its own words) funded by advertising"),
        ("IONQ", "excluded", None, [], "medium", "boundary", "a quantum computing platform (its own words): hardware"),
        ("MSTR", "excluded", None, [], "high", "boundary", "bitcoin-holding financial strategies (its own words; official industry Finance Services)"),
        ("ARM", "excluded", None, [], "medium", "boundary", "licenses CPU and GPU designs (its own words): semiconductor IP, not software"),
        ("SAP", "adjacent", _SEA, [], "high", "boundary", "enterprise software vendor based abroad (Form 20-F): listed, never counted"),
        ("CHKP", "adjacent", _SSS, [], "high", "boundary", "security software vendor based abroad (Form 20-F): listed, never counted"),
        ("NTRA", "excluded", None, [], "high", "boundary", "clinical genetic testing (its own words)"),
        ("RMD", "excluded", None, [], "high", "boundary", "medical equipment (its own words)"),
        ("IDXX", "excluded", None, [], "high", "boundary", "veterinary diagnostics products (its own words)"),
        ("ALAB", "excluded", None, [], "high", "boundary", "connectivity ICs and boards (its own words): semiconductors"),
        ("MCHP", "excluded", None, [], "high", "boundary", "embedded control chips (its own words): semiconductors"),
    ],
}


def rev_inr(c: dict) -> float:
    try:
        return float(c.get("revenue") or 0) * float(c.get("fx") or 1)
    except (TypeError, ValueError):
        return 0.0


def draft(slug: str) -> dict | None:
    data = golden.inputs(slug)
    if not data:
        return None
    rows = dive_companies(data.get("dive"))
    # a named company the dive doesn't hold (left out, dropped or never a candidate): its symbol from the map or the placement's lists
    pool = {s: {"name": c.get("name")} for s, c in map_companies(data.get("map")).items()}
    pl = (data.get("map") or {}).get("placements") or {}
    for k in ("dropped", "layer_no", "outsiders"):
        for x in pl.get(k) or []:
            if isinstance(x, dict) and x.get("ticker"):
                pool.setdefault(x["ticker"], {"name": x.get("name")})
    old = golden.truth(slug) or {}
    owner = {c["symbol"]: c for c in old.get("companies") or [] if c.get("decided_by") == "owner"}
    out: dict[str, dict] = {}
    for named, role, layer, also, conf, why in ADJUDICATED.get(slug, []):
        k = norm(named)
        hits = [s for s, c in rows.items() if norm(c.get("name")).startswith(k)] or [s for s, c in rows.items() if k in norm(c.get("name"))]
        hits = hits or [s for s, c in pool.items() if norm(c.get("name")).startswith(k)]
        sym = hits[0] if hits else ""
        c = rows.get(sym) or pool.get(sym) or {}
        out[sym or named] = {"symbol": sym or None, "name": c.get("name") or named, "match": named, "role": role, "layer": layer,
                             **({"also": also} if also else {}), "confidence": conf, "source": "review", "why": why,
                             "v1_layer": c.get("_layer"), "decided_by": "r1c"}
    facts = data.get("page_facts") or {}
    for sym, role, layer, also, conf, source, why in REVIEWED.get(slug, []):
        c = rows.get(sym) or pool.get(sym) or {}
        name = c.get("name") or (facts.get(sym) or {}).get("name") or sym
        out[sym] = {"symbol": sym, "name": name, "match": name, "role": role, "layer": layer, **({"also": also} if also else {}),
                    "confidence": conf, "source": source, "why": why, "v1_layer": c.get("_layer"), "decided_by": "r1c"}
    mem, _ = golden.membership_of(data)            # the v1 placement as the engine reads it (compat.membership_from_v1)
    names = {x.id: x.name for x in mem.layers}
    v1 = {d.symbol: (d.role, names.get(d.layer_id or "")) for d in mem.decisions}
    for s, c in sorted(rows.items(), key=lambda kv: -rev_inr(kv[1]))[:30]:
        if s in out:
            continue
        if slug in REVIEWED:
            print(f"{slug}: {s} is among the 30 largest but not reviewed: it takes the engine's placement (low)")
        role, lay = v1.get(s, ("unconfirmed", c.get("_layer")))
        lay = lay or c.get("_layer") or ""
        if role in ("excluded", "unconfirmed") or lay.startswith("Other"):
            role = "unconfirmed"
        out[s] = {"symbol": s, "name": c.get("name"), "match": c.get("name"), "role": role, "layer": lay or None, "confidence": "low",
                  "source": "top30", "why": "the v1 placement, not reviewed one by one", "v1_layer": lay or None, "decided_by": "r1c"}
    for s, c in owner.items():
        out[s] = c
    t = next(x for x in golden.themes() if x["slug"] == slug)
    comment = ("r1c truth: the adjudicated role and layer of every company the v1 review names (source: review) and of the 30\n"
               "largest by revenue in the captured dive (source: top30, the v1 placement, low confidence until reviewed).\n")
    if slug in REVIEWED:
        comment = ("gold6 truth: the adjudicated role and layer of the 30 largest by revenue in the captured dive (source: top30) and of\n"
                   "companies at the theme's edge (source: boundary), each reviewed by hand from its stored description, official\n"
                   "industry and segments (tools/golden_truth.py REVIEWED); low confidence where the stored data cannot tell.\n")
    order = {"review": 0, "top30": 1}
    return {"_comment": comment + "The owner overrides an entry by editing it and setting decided_by: owner (kept when it is drafted again).",
            "theme": data.get("theme"), "region": t["region"], "slug": slug, "captured_at": data.get("captured_at"),
            "companies": sorted(out.values(), key=lambda c: (order.get(c["source"], 2), -rev_inr(rows.get(c.get("symbol") or "", {}))))}


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    for t in golden.themes():
        if argv and t["slug"] not in argv:
            continue
        d = draft(t["slug"])
        if d is None:
            print(f"{t['slug']}: no inputs captured")
            continue
        (golden.GOLDEN / t["slug"] / "truth.yaml").write_text(golden.dump_truth(d))
        missing = [c["match"] for c in d["companies"] if c["source"] == "review" and not c["v1_layer"]]
        print(f"{t['slug']}: {len(d['companies'])} companies" + (f"; named but in no layer of the captured dive: {', '.join(missing)}" if missing else ""))


if __name__ == "__main__":
    main()
