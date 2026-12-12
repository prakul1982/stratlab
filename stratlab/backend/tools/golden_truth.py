"""r1c (theme engine rebuild, release 1, builder C): draft each golden theme's truth.yaml (engine plan section 5).

    python -m tools.golden_truth [slug ...]

truth.yaml holds the adjudicated role and layer of (a) every company the v1 review (defects.md) or the plan names, from ADJUDICATED
below, each with its reason and a confidence, and (b) the 30 largest members by revenue in the captured dive, which take their v1
placement unless (a) covers them (confidence "low": the v1 placement, not reviewed one by one). An entry the owner has decided
(`decided_by: owner`) is kept as it is when the file is drafted again. Layers are named as the v1 deck names them where a v1 layer fits
(so the reviewer can check the v1 PDFs), else by the business; `also` lists other layer names that are as right.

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
    mem, _ = golden.membership_of(data)            # the v1 placement as the engine reads it (compat.membership_from_v1)
    names = {x.id: x.name for x in mem.layers}
    v1 = {d.symbol: (d.role, names.get(d.layer_id or "")) for d in mem.decisions}
    for s, c in sorted(rows.items(), key=lambda kv: -rev_inr(kv[1]))[:30]:
        if s in out:
            continue
        role, lay = v1.get(s, ("unconfirmed", c.get("_layer")))
        lay = lay or c.get("_layer") or ""
        if role in ("excluded", "unconfirmed") or lay.startswith("Other"):
            role = "unconfirmed"
        out[s] = {"symbol": s, "name": c.get("name"), "match": c.get("name"), "role": role, "layer": lay or None, "confidence": "low",
                  "source": "top30", "why": "the v1 placement, not reviewed one by one", "v1_layer": lay or None, "decided_by": "r1c"}
    for s, c in owner.items():
        out[s] = c
    t = next(x for x in golden.themes() if x["slug"] == slug)
    return {"_comment": "r1c truth: the adjudicated role and layer of every company the v1 review names (source: review) and of the 30\n"
                        "largest by revenue in the captured dive (source: top30, the v1 placement, low confidence until reviewed).\n"
                        "The owner overrides an entry by editing it and setting decided_by: owner (kept when it is drafted again).",
            "theme": data.get("theme"), "region": t["region"], "slug": slug, "captured_at": data.get("captured_at"),
            "companies": sorted(out.values(), key=lambda c: (c["source"] != "review", -rev_inr(rows.get(c.get("symbol") or "", {}))))}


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
