"""r1c: writes tests/golden/defects_key.json from the v1 review (scratchpad rand3/review/defects.md, 11 Dec 2026), one item per instance."""
import json
K=[]
def k(rc, where, codes, what, mention=None):
    K.append({"id": f"{rc}.{sum(1 for x in K if x['rc']==rc)+1}", "rc": rc, "where": where, "codes": codes, "what": what, **({"mention": mention} if mention else {})})
M="M11"
# RC1
k("RC1",[["hospital_deck",[13]]],[M],"Bandaram Pharma Packtech (paper-board trader) in Hospitals' Distribution and trading","Bandaram")
k("RC1",[["hospital_guide",[8]]],[M],"Bandaram named 'Largest' distributor in the guide","Bandaram")
k("RC1",[["hospital_deck",[13]]],[M],"Deccan Health Care (FMCG health products) in Other hospital companies","Deccan")
k("RC1",[["hospital_deck",[12]]],["M1",M],"Fabtech and Bilcare in Contract research, read at low confidence but counted")
k("RC1",[["pharmaceutical_deck",[11,29]]],[M],"Natural Capsules in Biosimilar developers","Natural Capsules")
k("RC1",[["pharmaceutical_guide",[8]]],[M],"Natural Capsules a 'Largest' biosimilar developer","Natural Capsules")
k("RC1",[["power_deck",[10,18]]],[M],"GAIL in Integrated power distribution","GAIL")
k("RC1",[["power_guide",[8]]],[M],"GAIL 'Largest' distributor in the guide","GAIL")
k("RC1",[["power_deck",[11]]],[M],"Nava Ltd in Power equipment and transformer makers","Nava")
k("RC1",[["it_service_deck",[13]]],[M],"Dynacons and Vakrangee in Healthcare and digital BPS")
k("RC1",[["fmcg_deck",[8]]],[M],"Godavari Biorefineries in Branded home and personal care","Godavari")
k("RC1",[["fmcg_deck",[7]]],[M],"AWL Agri Business in Branded packaged foods, not edible oil","AWL")
k("RC1",[["textile_deck",[12]]],[M],"Vedant Fashions in Resale and distribution","Vedant")
k("RC1",[["textile_guide",[8]]],[M],"Vedant Fashions 'Largest' reseller in the guide","Vedant")
k("RC1",[["pharmaceutical_deck",[9,26]]],[M],"Aarti Pharmalabs in Export-focused generic formulation makers","Aarti")
k("RC1",[["chemical_deck",[11,25,26,27,28,29,30,31]]],[M],"agrochemical makers (UPL, Bayer CropScience, Dhanuka...) in Specialty")
k("RC1",[["chemical_guide",[8]]],[M],"UPL a Specialty 'Largest' in the guide","UPL")
k("RC1",[["chemical_deck",[11]]],[M],"Supreme Petrochem in Specialty","Supreme Petrochem")
k("RC1",[["chemical_deck",[4,5,11]]],["M6"],"Specialty is a catch-all: 64 companies, 64% of revenue")
k("RC1",[["private_bank_deck",[7]]],[M],"IDBI Bank in Large while the larger Federal Bank is in Regional","IDBI")
k("RC1",[["fmcg_deck",[13]]],[M],"Other FMCG holds Jyothy Labs, Pee Cee Cosma and eight tea estates")
k("RC1",[["chemical_deck",[12]]],[M],"Crystal Crop Protection and Innovassynth in Other chemical companies")
k("RC1",[["power_deck",[13]]],[M],"Jyoti Structures and KP Green Engineering in Other utility companies")
k("RC1",[["telecom_deck",[12]]],[M],"Bondada Engineering and Digital Fibre Infrastructure Trust in Other")
k("RC1",[["it_service_deck",[16]]],[M],"Subex, Unified Data-Tech and Ceinsys in Other")
k("RC1",[["pharmaceutical_deck",[12]]],[M],"Innova Captab in Other pharma","Innova")
k("RC1",[["textile_deck",[13]]],[M],"Meenakshi (India) apparel exporter in Other textile companies","Meenakshi")
k("RC1",[["telecom_deck",[5,11,13]]],["M4"],"two cable-making layers for one business")
k("RC1",[["automobile_deck",[11]]],["M10"],"grab-bag layer 'Battery, tractor and engine-part makers'")
k("RC1",[["it_service_deck",[7,17,19]]],["M10"],"'Makers of their own products' as a layer in an IT theme")
# RC2
k("RC2",[["textile_deck",[5,6,7]]],["F5"],"Grasim whole company is 92% of Man-made fibre")
k("RC2",[["textile_guide",[1,6]]],["F5",M],"guide cover 'largest part 55.9% Man-made fibre' is Grasim's whole company")
k("RC2",[["fmcg_deck",[10]]],["F5"],"ITC whole company in Cigarette and tobacco")
k("RC2",[["automobile_deck",[3,4,8]]],["F5"],"M&M whole company in Passenger and utility vehicle makers")
k("RC2",[["fmcg_deck",[11]]],["F5","F6",M],"Bombay Burmah consolidates Britannia: counted twice","Bombay Burmah")
k("RC2",[["power_deck",[11]]],["F5"],"Siemens whole company in a layer")
k("RC2",[["chemical_deck",[7]]],["F5"],"DCM Shriram whole company in a layer")
# RC3
k("RC3",[["fmcg_deck",[34]]],["F2"],"Nestle India has no market value: missing from totals and shares")
k("RC3",[["fmcg_deck",[26]]],["F2"],"Hindustan Unilever shows growth and P/E '–'")
k("RC3",[["insurance_deck",[19]]],["F2"],"SBI Life and Max Financial have no market value")
k("RC3",[["telecom_deck",[27]]],["F2"],"Digital Fibre Infrastructure Trust has no market value")
k("RC3",[["fmcg_deck",[19]]],["F2","F5"],"ITC left out of market value, said in small print")
k("RC3",[["automobile_deck",[18]]],["F2","F5"],"M&M left out of market value, said in small print")
# RC4
k("RC4",[["it_service_deck",[12]]],["C5"],"chart shows 2 of 7 companies")
k("RC4",[["it_service_deck",[13]]],["C5"],"chart drops BLS and Protean but draws Inventurus and Sagility")
k("RC4",[["pharmaceutical_deck",[12]]],["C5"],"chart leaves out Jubilant Pharmova, SPARC and Innova Captab")
k("RC4",[["automobile_deck",[8]]],["C5"],"chart leaves out M&M")
k("RC4",[["telecom_deck",[7]]],["C5"],"EBITDA margin chart with 2 of 4 rows")
# RC5
k("RC5",[["hospital_deck",[1,25]]],["C4"],"cover core 52 vs appendix 50")
k("RC5",[["fmcg_deck",[1,26]]],["C4"],"cover core 90 vs appendix 89")
k("RC5",[["power_deck",[1,27]]],["C4"],"cover core 39 vs appendix 35")
k("RC5",[["it_service_deck",[13]]],["C4"],"6 companies (5 in calculations) vs 3 of 6 left out")
k("RC5",[["it_service_guide",[2,8,9]]],["C4"],"9 parts vs 8 parts")
k("RC5",[["hospital_deck",[23]]],["C4"],"headline 3 tailwinds and 2 risks, page shows 2 tailwinds")
k("RC5",[["hospital_deck",[23]],["hospital_guide",[14]]],["C4"],"map names 3/4 in the deck, 3/3 in the guide")
k("RC5",[["chemical_deck",[23]],["chemical_guide",[14]]],["C4"],"map names 3/4 in the deck, 2/2 in the guide")
k("RC5",[["fmcg_deck",[24]],["fmcg_guide",[15]]],["C4"],"4/3 in the deck, 3/3 in the guide")
k("RC5",[["private_bank_deck",[21]],["private_bank_guide",[12]]],["C4"],"3/4 in the deck, 2/3 in the guide")
k("RC5",[["telecom_deck",[19]]],["C3"],"headline P/E 38.2x vs chart's last point 37.6x")
k("RC5",[["insurance_deck",[14]]],["C3"],"headline P/E 32.8x vs chart 32.6x")
k("RC5",[["insurance_deck",[10]]],[],"sector operating figures: Go Digit typed Health, mislabelled median rows")
k("RC5",[["insurance_guide",[10]]],["P1","C"],"guide's combined-ratio median contradicts the deck")
k("RC5",[["fmcg_deck",[11]]],["F3"],"Neelamalai 116.0% on the layer page, n.m. in the appendix")
k("RC5",[["telecom_deck",[10]]],["F3"],"GTL 260.3% on the layer page, n.m. in the appendix")
k("RC5",[["power_guide",[12]]],["C6"],"numbers that matter use manufacturers' ratios for utilities")
k("RC5",[["telecom_guide",[12]]],["C6"],"numbers that matter use manufacturers' ratios for operators")
# RC6
k("RC6",[["it_service_deck",[17]]],["N3"],"KS Smart placeholder text")
k("RC6",[["it_service_deck",[17]]],["N2"],"Avio's description starts with its old name Bartronics")
k("RC6",[["hospital_deck",[13]]],["N2"],"Health X description starts 'Sastasundar Ventures Ltd'")
k("RC6",[["automobile_deck",[12]]],["N2"],"Shriram Finance description starts 'STFC is engaged'")
k("RC6",[["telecom_deck",[13]]],["N3"],"STL 'In July 2006…', HFCL '; among its work: manufacture'")
k("RC6",[["textile_deck",[13]]],["N3"],"Bombay Dyeing 'business of Real; among its work: Textiles'")
k("RC6",[["power_deck",[14]]],["N3"],"IGL 'Incorporated in the year 1998'")
k("RC6",[["fmcg_deck",[14]]],["N3"],"Hindustan Foods 'is an India-based company'")
k("RC6",[["insurance_deck",[9]]],["N3"],"Medi Assist 'Incorporated in June 2000'")
k("RC6",[["it_service_deck",[13]]],["N-in-common"],"'In common: margin on goods' for BPO firms")
k("RC6",[["private_bank_guide",[2]]],["N4"],"'Private banks has 20 listed companies'")
k("RC6",[["hospital_guide",[2]]],["N4"],"'Hospitals has 78'")
k("RC6",[["textile_guide",[2]]],["N4"],"'Textiles has 96'")
k("RC6",[["telecom_deck",[14]]],["N4"],"'8 layers: its median company's margins'")
# RC7
for f,pg in (("it_service_deck",28),("pharmaceutical_deck",23),("hospital_deck",24),("automobile_deck",24),("textile_deck",24),("power_deck",26)):
    k("RC7",[[f,[pg]]],["F8"],"shareholding 'quarter to <filing month>'")
# RC8
for f,pg in (("it_service_deck",[7,19]),("hospital_deck",[6]),("pharmaceutical_deck",[6]),("power_deck",[6]),("telecom_deck",[5,14]),("insurance_deck",[6,11])):
    k("RC8",[[f,pg]],["M5"],"layers of 1-2 companies shown as all-dash rows")
# RC9
for f,pg in (("it_service_deck",[8,9,12,13]),("pharmaceutical_deck",[10]),("hospital_deck",[7,10]),("automobile_deck",[11]),("chemical_deck",[9]),("textile_deck",[11]),("power_deck",[7,9]),("telecom_deck",[8,13])):
    k("RC9",[[f,pg]],["L7"],"trailing .0 stripped in a column of one-decimal values")
for f,pg in (("hospital_deck",[4]),("insurance_deck",[4,12]),("fmcg_guide",[12]),("insurance_guide",[11]),("power_deck",[21]),("chemical_deck",[20]),("private_bank_deck",[15])):
    k("RC9",[[f,pg]],["L7"],"headline tiles with no decimal")
k("RC9",[["private_bank_deck",[11]]],["L7"],"'₹33,27,500 crore' format")
for f,pg in (("telecom_deck",19),("automobile_deck",19),("insurance_deck",14),("private_bank_deck",18)):
    k("RC9",[[f,[pg]]],["L7"],"ISO date in prose")
# RC10
for f,pg in (("automobile_deck",[10,11]),("chemical_deck",[7,9]),("fmcg_deck",[10]),("telecom_deck",[6])):
    k("RC10",[[f,pg]],["L3"],"range cells wrap to two lines")
k("RC10",[["it_service_deck",[12,13]]],["L3"],"bracket tags wrap company names")
k("RC10",[["telecom_guide",[13]]],["L5"],"net-margin labels overprint the x-axis labels")
k("RC10",[["telecom_deck",[19]]],["L5"],"P/E labels struck through by the line; y-axis from 33x")
k("RC10",[["insurance_deck",[15]]],["L3","L5"],"company names wrap to 2-3 lines and crowd the bars")
k("RC10",[["fmcg_deck",[17]]],["L6"],"no headline line")
k("RC10",[["chemical_deck",[21]]],["L6"],"no headline line")
k("RC10",[["automobile_deck",[0]]],["L8"],"no 'How to read this deck' page")
k("RC10",[["fmcg_deck",[0]]],["L8"],"no 'How to read this deck' page")
# RC11
k("RC11",[["it_service_guide",[13]]],["L4","L8"],"revenue and margins page with no charts")
for f,pg in (("it_service_deck",18),("power_deck",15),("it_service_deck",28),("chemical_deck",24),("telecom_deck",24),("insurance_deck",18),("fmcg_deck",34)):
    k("RC11",[[f,[pg]]],["L4"],"page mostly blank")
for f in ("automobile_guide","pharmaceutical_guide","fmcg_guide","chemical_guide"):
    k("RC11",[[f,[12,13]]],["L8"],"'every year' revenue chart draws only 2 bars")
# RC12
k("RC12",[["pharmaceutical_deck",[12,27]]],["F3","F4"],"SPARC EBITDA 85.1%, ROCE 164.0% unflagged")
k("RC12",[["automobile_deck",[8,25]]],["F4"],"Tata Motors PV net margin 24.6% above EBITDA 5.6% (demerger gain) unflagged")
k("RC12",[["power_deck",[18]]],["F4"],"Power Grid EBITDA margin 84.7% -> 70.3% in a year")
k("RC12",[["hospital_deck",[14]],["hospital_guide",[10]]],["F7"],"Max Healthcare ARPOB 29,000 a day")
k("RC12",[["insurance_deck",[10]]],["F3","F4","F7"],"New India claims ratio 118.5%, combined 138.5%")
k("RC12",[["private_bank_deck",[11]]],["F4","F7"],"Kotak deposits +13.7% quarter on quarter")
# RC13
k("RC13",[["hospital_deck",[23]]],["N7"],"2 of 4 risks shown against all tailwinds")
k("RC13",[["private_bank_deck",[21]]],["N7"],"all 3 tailwinds, 2 of 4 risks")
k("RC13",[["insurance_deck",[17]],["insurance_guide",[14]]],["N5"],"LinkedIn post as the dated source")
k("RC13",[["it_service_deck",[27]]],[],"SDV tailwind tagged to the outsourcing layer")
k("RC13",[["telecom_deck",[1]]],["C2"],"cover uses the revenue-weighted margin")
# RC14
for f in ("pharmaceutical_guide","automobile_guide","fmcg_guide","hospital_guide"):
    k("RC14",[[f,[3]]],["L8"],"money-flow diagram leaves the final payer unconnected")
k("RC14",[["automobile_guide",[16]]],["N6"],"FAME scheme described as current")
k("RC14",[["textile_guide",[1]],["power_guide",[8]],["hospital_guide",[8]]],[M,"F5"],"guides carry over the RC1 and RC2 errors")
json.dump({"source": "scratchpad rand3/review/defects.md (v1 decks and guides of 11 Dec 2026); one item per instance the review lists, by file stem and page (0: the whole file); codes: the finding code prefixes that count as reproducing it ([] any); mention: a word the finding must name", "items": K}, open(__import__("pathlib").Path(__file__).with_name("defects_key.json"),"w"), indent=1, ensure_ascii=False)
print(len(K))
