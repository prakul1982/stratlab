"""What one printed sentence on a company's work must prove (the last word for `what_it_does`, and through it for every deck, guide, workbook,
comparison and page).

The rule is turned round (31 Dec 2026): sixteen rounds of reading dropped bad wordings one by one, and each new company brought another. A sentence is
now printed only when it proves itself:

- it is one whole sentence as it stands in its text: it starts where a sentence starts, ends with its own stop, has no words run together, no open
  bracket or quote, no figure, and a sensible length;
- its subject is this company: its name or a short form of it, "It", "The company" or a filing's own "We"; never a parent, a subsidiary, a peer or a
  promoter;
- its verb is in the present and says what the company makes, sells or runs: no history, award, shareholding, address, plan or claim of the future.

A sentence that fails is never repaired; the next one is read. Only this is done to one that passes: the filing's own "(the "Company")" is left out, a
founding clause before the name too ("Incorporated in 1992, X Ltd makes ..."), and the subject is said by the company's name ("We make" -> "X makes").
A filing's "We ..." that proves itself but whose later verbs can't be said of one company with certainty is printed as the quote it is, whole and
unchanged, under its own mark (`QUOTED`: In its own words: “We are a leading producer of commercial aircraft and offer ...”)."""
from __future__ import annotations

import re
import unicodedata

LEAST, MOST = 28, 360                # characters
SAYS = "In its own words: "          # the mark of a filing's own sentence printed as a quote
QUOTED = re.compile(rf"^{SAYS}“([^“”]+)”$")

LEGAL = {"limited", "ltd", "inc", "incorporated", "corp", "corporation", "co", "company", "companies", "plc", "llc", "lp", "llp", "nv", "sa", "se", "ag", "ab", "asa", "oyj", "spa", "as",
         "holdings", "holding", "group", "the", "adr", "ads", "trust", "bhd", "pvt", "private", "de", "sab", "cv", "kk", "pte", "nl", "maryland", "delaware", "new", "class", "a", "b", "l", "p", "i"}
_LINK = {"and", "&", "of", "the", "de"}
# words a name may open with that name no company alone ("United ..." may be anyone's)
_GENERIC = {"united", "first", "national", "american", "indian", "india", "general", "global", "international", "new", "royal", "great", "north", "south", "east", "west", "northern",
            "southern", "eastern", "western", "standard", "premier", "capital", "city", "bank", "advanced", "universal", "central", "state", "public", "power", "gold", "silver", "energy",
            "financial", "health", "life", "home", "bright", "green", "blue", "red", "golden", "super", "star", "sun", "smart", "digital", "modern", "applied", "pacific", "atlantic"}

# --- a present verb of the work: base form -> as said of one company
_BASES = ("make manufacture produce process sell provide supply take offer operate run own design develop distribute build construct mine explore extract refine generate transmit lend insure market deliver "
 "trade publish lease rent invest specialize specialise engage originate underwrite manage license export import assemble brew grow print finance arrange deal fabricate weave spin mill "
 "retail wholesale engineer install maintain repair service cultivate breed farm harvest acquire undertake execute host broadcast stream franchise formulate package pack recycle store ship "
 "transport charter discover commercialize commercialise research test create facilitate focus concentrate administer advise sponsor fund deploy integrate bottle distil distill "
 "forge cast smelt crush gin dye knit tan polish cut roll coat convert blend roast bake cook raise collect haul drill operationalize purchase procure buy source prepare conduct "
 "serve connect help enable support carry protect automate render machine write give buyback organize organise ").split()
_ODD = {"process": "processes", "carry": "carries", "crush": "crushes", "publish": "publishes", "polish": "polishes", "finance": "finances", "research": "researches", "supply": "supplies"}


def _third(b: str) -> str:
    return _ODD.get(b) or (b[:-1] + "ies" if b.endswith("y") and b[-2] not in "aeiou" else b + "es" if re.search(r"(?:s|x|z|ch|sh)$", b) else b + "s")


BASE = {b: _third(b) for b in _BASES}
THIRD = {v: k for k, v in BASE.items()}
_ADV = r"(?:(?:primarily|mainly|principally|currently|presently|predominantly|chiefly|largely|now|also|exclusively|independently|directly|actively|together|collectively|wholly) )*"
_VERB = rf"(?:{'|'.join(sorted(map(re.escape, THIRD), key=len, reverse=True))})"
_BASE_V = rf"(?:{'|'.join(sorted(map(re.escape, BASE), key=len, reverse=True))})"

# after "is" / "are": what a company may be said to be
_IS_DOING = re.compile(rf"^{_ADV}(?:making|manufacturing|developing|building|producing|providing|supplying|operating|running|selling|distributing|exploring|mining|generating|designing|marketing|"
                       r"trading|lending|advancing|constructing|offering|commercializing|creating|exporting|importing|processing|refining|leasing)\b(?! (?:in|its|their|on|a new)\b)", re.I)
_IS_IN = re.compile(rf"^{_ADV}(?:engaged|involved|active|present|specialized|specialised|focused|concentrated) (?:{_ADV})?(?:in|on)\b|^{_ADV}(?:in(?:to)?) (?:the )?(?:(?:[\w&/-]+[ ,]+){{0,8}}?business|(?:[\w&/-]+ ){{0,3}}(?:manufactur|trading|production|field|sector|industry|trade))", re.I)
_KIND = (r"(?:leaders? (?:in|that)|(?:health ?care|hospital|banking|financial services|insurance|media|retail|hotel|engineering|steel|energy|telecom(?:munications)?) group|group (?:providing|engaged|that|which|offering|with|focused)|players? in (?!the industry\b)|(?:entertainment|streaming|media|information) services|manufacturers?|makers?|producers?|providers?|suppliers?|operators?|developers?|distributors?|retailers?|sellers?|traders?|dealers?|lenders?|insurers?|reinsurers?|bank|banks|builders?|"
         r"explorers?|miners?|refiners?|processors?|exporters?|importers?|designers?|owners?|contractors?|brewers?|carriers?|airlines?|brokers?|brokerage|exchanges?|utility|utilities|publishers?|"
         r"platforms?|chains?|marketers?|assemblers?|growers?|converters?|fabricators?|lessors?|hoteliers?|foundry|shipyard|refinery|REITs?|real estate investment trusts?|NBFC|financier|"
         r"compan(?:y|ies)|corporation|firm|firms|business|businesses|enterprise|organi[sz]ation|conglomerate|institution|undertaking|trust|fund|partnership|studio|network|manager|service|vendor|enabler|merchant|agency|consultancy|bottler|cultivator|franchisor|franchisee|integrator|lessee|roaster|spinner|weaver|restaurants?|hospitals?|hotels?)")
_IS_A = re.compile(rf"^{_ADV}(?:(?:an?|the) |one of (?:the |India['’]s |its )?|among (?:the |India['’]s )?|amongst (?:the |India['’]s )?|India['’]s |America['’]s |the world['’]s )(?:[^;:()]|\([A-Za-z&/ -]+\)){{0,140}}?\b{_KIND}\b", re.I)
# a kind of company with no trade in it ("a global company", "a Delaware corporation") says nothing: some word of a trade has to stand in the sentence
_TRADE = re.compile(r"\b(?:\w*(?:manufactur|stent|fuel|software park|IT park|industrial park|produc|process|pharma|biotech|biolog|chemic|steel|metal|alumin|iron|copper|gold|silver|lithium|uranium|min(?:ing|eral)|coal|oil|gas|petro|energy|power|electri|utilit|cryptocurr|communicat|entertain|timber|solar|wind|"
                    r"water|cement|concrete|brick|tile|glass|ceramic|paper|packag|plastic|polymer|rubber|tyre|tire|textile|yarn|fabric|garment|apparel|cloth|footwear|leather|jewel|diamond|furnitur|"
                    r"food|beverage|dairy|milk|sugar|tea|coffee|rice|grain|seed|agri|farm|fertili|crop|meat|poultry|fish|seafood|edible|wine|spirit|liquor|beer|brew|tobacco|cigar|bank|lend|loan|"
                    r"financ|insur|invest|broker|asset|wealth|payment|credit|mortgage|leas|rent|real estate|realty|reit|propert|housing|homes?|hous(?:es|ing)|construct|infrastruct|engineer|contract|road|bridge|rail|"
                    r"truck|freight|logistic|shipping|vessel|port|airport|airline|aircraft|aviation|aerospace|defen[cs]e|space|satellite|rocket|drone|hotel|resort|casino|gaming|restaurant|travel|tour|cruise|"
                    r"hospital|clinic|health|medic|diagnos|dental|drug|therap|vaccin|treat|patient|vitamin|nutrition|cosmetic|beauty|skin|hygien|soap|deterg|software|cloud|data|internet|online|digital|web|"
                    r"platform|app|telecom|wireless|broadband|network|cable|fiber|fibre|semiconductor|chip|circuit|electronic|sensor|laser|optic|display|batter|motor|engine|automo|vehicle|car|scooter|"
                    r"tractor|bus|parts?|component|bearing|gear|valve|pump|pipe|tube|wire|weld|cast|forg|machin|tool|equipment|instrument|device|robot|automat|retail|store|shop|supermarket|e-?commerce|"
                    r"wholesale|distribut|trad(?:e|ing)|export|import|media|television|film|movie|music|radio|news|publish|print|book|advert|market(?:ing|place)|game|sport|toy|education|school|college|"
                    r"train|staff|recruit|consult|outsourc|security|surveill|waste|recycl|environment|chlor|acid|dye|pigment|paint|coating|ink|adhesive|resin|foam|wood|timber|plywood|laminate|tissue|hygiene|"
                    r"explosiv|gelatin|graphite|carbon|silicon|magnet|appliance|air condition|cool|refriger|heat|boiler|furnace|elevator|crane|storage|warehouse|terminal|pet|animal|veterinary|funeral|"
                    r"advanc|sourc|supply|supplie|service|solution|product|good|material))\w*", re.I)

# what a printed sentence may not hold
_OUT = [
    # ov266 (State Bank of India: "is an Indian Multinational, Public Sector banking and financial services statutory body"): what the law calls it is no business, and no English after a trade
    ("a legal form, not a business", re.compile(r"\bstatutory (?:body|corporation)\b|\bbody corporate\b", re.I)),
    ("a figure", re.compile(r"\d|\b(?:two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|thirteen|fourteen|fifteen|twenty|thirty|forty|fifty|(?:hundred|thousand)s?|lakhs?|crores?|millions?|billions?|trillions?|dozens?)\b"
                            r"(?!(?:[- ]*(?:&|and|or|,|three|four)?)*[- ]?(?:wheel|star))", re.I)),
    ("history", re.compile(r"\b(?:was|were|had|founded|incorporated|(?<!\ban )(?<!well-)established|(?<!metal )(?<!roll )(?<!cold )formed|formerly|previously|earlier|initially|originally|since|began|begun|started|commenced|became|(?:is|are) now an?|"
                           r"acquired|merged|merger|amalgamat\w+|demerg\w+|renamed|changed its name|spun|history|legacy|decades?|years?|century|recently|has been|have been|former|recent entrant|repositioning|earliest|progressing towards|transitioning|has (?:also )?(?:constructed|forayed|ventured|built up|set up)|has (?:\w+ly )?(?:made|won|set|built|grown|expanded|"
                           r"completed|received|launched|entered|signed|diversified|developed|transformed|evolved|undertaken|emerged|executed|delivered|established))\b", re.I)),
    ("an award or a rank", re.compile(r"\b(?:award\w*|rank\w*|certifi\w+|accredit\w+|ISO|fortune|forbes|recogni[sz]\w+|recognition|renowned|reputed|reputation|well[- ]known|trusted|best[- ]in|world[- ]class|prestigious|"
                                      r"market capitali[sz]ation|largest compan\w+)\b|\b(?:the|India['’]s|America['’]s|nation['’]s|world['’]s|its|Canada['’]s|country['’]s) (?:[\w-]+ )?(?:only|sole|first|oldest|fastest)\b"
                                      r"|(?<!one of )(?<!some of )(?<!among )(?<!amongst )\b(?:the|India['’]s|America['’]s|the nation['’]s|the world['’]s|the country['’]s) (?:[\w-]+[ -])?(?:leading|premier|foremost|largest|biggest|top)\b", re.I)),
    ("whose it is", re.compile(r"\b(?:promot(?:ed|ers?)|shareholders?|shareholding|stake|equity interest|(?:its|ultimate|immediate) parent|parent['’]s|subsidiary of|division of|unit of|arm of|affiliates?|part of (?:the )?[A-Z]\w+|member of|partner organi[sz]ation|belongs|"
                               r"joint venture|owned by|controlled by|(?:ultimate|intermediate) holding compan\w+|flagship (?:company|entity|firm|of)|group compan\w+|(?<!publicly )(?<!non-)listed (?:on|in|at|under|as|with)|stock exchange|nasdaq|nyse|publicly (?:listed on|owned|traded on)|common stock|(?:equity|its) securities|headed by|led by|chairman|operating subsidiar(?:y|ies)|public sector (?:enterprise|undertaking)|(?:under|of) the (?:administrative |ministry|department)|all of the (?:outstanding )?(?:stock|shares)|wholly owns|(?:business|arm|part) of (?:the )?[A-Z]\w+ Group)\b", re.I)),
    ("where it sits", re.compile(r"\b(?:subject to (?:\w+ )?(?:and )?(?:\w+ )?(?:regulation|supervision)|income tax purposes|headquarters|(?<!is )(?<!are )headquartered at|registered office|offices? (?:is|are|in|at)|(?:offices|(?:^| )(?:is|are)) located (?:in|at)|(?:is|are) situated|domiciled|principal place|laws? of|(?:^| )is an? (?:Delaware|Maryland|[A-Z]\w+|(?:New|North|South|West) [A-Z]\w+) corporation(?:\.$|(?=[^.]*\bholding company\b(?! for| that| which| of)))|regulated by|corporation (?:organi[sz]ed|incorporated)|"
                                 r"(?:registered|chartered) under|BHC Act|Holding Company Act|exempted)\b", re.I)),
    ("a plan or a promise", re.compile(r"\b(?:anticipates?|intentions?|will|would|shall|may|might|could|intends?|plans? to|planned|expects?|expected|hopes?|strategy|strive\w*|"
                                       r"believes?|believed|proposes?|proposed|aspir\w+|philosophy|passion\w*|future(?! (?:\w+ )?sales\b)|tomorrow|upcoming|pursu\w+|adding activities|focus(?:es)? to|intended to push|work(?:s|ing) to|"
                                       r"poised|positioned|in the process of|actively exploring|exploring opportunit\w+|(?:also )?advancing opportunit\w+|continues? to explore|strategic plan|expanding its|about to|yet to|soon)\b", re.I)),
    ("a claim of its own", re.compile(r"\b(?:unparalleled|unprecedented|mission[- ]driven|paradigm-shifting|practice-changing|curative|radically|happier|superior|excellen\w+|premium quality|highest quality|exceptional|outstanding|revolutioni\w+|"
                                      r"reimagin\w+|world['’]s (?:most|best)|(?<!one of the )(?<!among the )world['’]s leading|most trusted|unmatched|unrivall?ed|strong(?:er|est)|vibrant|proud\w*|"
                                      r"benefits? from|advantage\w*|success\w*|disrupt\w*|revolution|breakthrough|visionary|better lives|premier|prominent|respected|rapidly|fast(?:est)?[- ]growing|tough\w*|amazing|beloved|(?:market|world) leader|leader(?!s? in\b|s? that\b)|forward-thinking|thinks? differently|smarter|meaningful\w*|curiosity|dedication|honesty|(?<!signal )(?<!data )(?<!structural )(?<!asset )integrity|breakthroughs|push the limits|redefin\w+|reinvent\w+|vanguard|(?:stock|share)holder value|risk-adjusted|life-changing|trendy|truly|unlock\w*|the most|leadership|highly competitive|rather than|value proposition|value creation|full value|balanced planet|forefront|cornerstone|compelling|(?:capital|value|returns) to (?:its )?(?:stock|share)holders|synerg\w+|makes (?:\w+ )?decisions|more connected world|clinically proven|validated technology platform|virtual company|rewarding|customer-first|customer challenges|industry[- ]leading(?! (?:tenants|customers|clients|suppliers|brands))|broadest|widest|best(?!-in-class)|significant investments|the intellectual property of|makes (?:it|tests)|significant difference|(?:of|among) the few|of larger|star products)\b", re.I)),
    # round 38 (Ternium: "also supports the development of its communities, especially through educational programs"): what it gives, not what it sells
    ("its good works", re.compile(r"\b(?:supports?|invests? in|gives? back to|contributes? to|strengthens?|improves?) (?:the (?:\w+ )?(?:development|growth|well-?being|welfare|lives|future) of )?"
                                  r"(?:its|their|our|the|local) (?:local )?communit(?:y|ies)\b(?! (?:banks?|hospitals?|health|centers?|centres?|colleges?))|\bphilanthrop\w+|\bcharitable (?:giving|causes|foundation)\b", re.I)),
    ("the report, not the work", re.compile(r"\b(?:fiscal|(?:reportable|reporting|operating|geographic(?:al)?|our|these|business) segments?|segments? (?:as|of our|reporting)|this (?:report|form|annual)|annual report|registrant|financial statements|consolidated|table of contents|item|see note|refer\w*|herein|aforesaid|"
                                            r"collectively|monetary intermediation|unless|context|hereinafter|employees|employs|the following|as follows|respectively|among others|described (?:below|above)|the (?:first|second|third|latter|former) (?:sector|segment|business|category)|e\.g|i\.e|viz|inter alia|per cent|percent|revenues?(?! cycle| management| operations)|turnover|"
                                            r"operating results|cash (?:flows?(?!-)|and cash|equivalents|used|dividends?|balances?)|in cash|net loss|(?<!for-)(?<!non-)profit\w*|dividends?|risk factors?|business operations? (?:is|are)|going concern|shell compan\w+|blank check|business combination|liquidat\w+|"
                                            r"do(?:es)? not|no (?:(?:significant|substantive|material) )?(?:operations?|business|revenue)|OpCo|not (?:have|own|sell|make|engage|operate|yet|utili[sz]e))\b", re.I)),
]
_RUN = [
    re.compile(r"\bcompany the\b|\ban (?:U\.S|US\b|Uni[tv])|\b(?:its|the|existing|an?) of\b|\b(\w{3,} \w+) (?:the |in |in the )*\1\b|\b(\w{3,}) \2\b"),
    re.compile(r"\b(?:the headquartered|infra structure|auto mobiles?|soft ware|hard ware|pharma ceuticals?|self driven)\b", re.I),
    re.compile(r"[a-z]{2,}[.;:!?][A-Za-z]"), re.compile(r",(?=[A-Za-z])"), re.compile(r"\s[,.;:!?)]"), re.compile(r"\(\s"), re.compile(r"[A-Za-z]{3,}\((?!e?s\))"), re.compile(r"\w\s+-(?=\w)|\w-\s+(?!and\b|or\b|to\b)\w"), re.compile(r"[{}<>|*#_~=\\@•▪●·…]|https?:|www\."),
    re.compile(r"\b(\w+) \1\b", re.I), re.compile(r"[a-z)] (?:The|It|We|Our|This|These|Its|They|In|Through|Overview)\b"), re.compile(r"\.\s+\S"), re.compile(r";|:"),
    re.compile(r"\b(?:business|products|services|solutions|company|industry|manufacturing|development)(?:for|of|in|and|with|to)\b", re.I),
    re.compile(r"\b(?:and|or|of|the|a|an|in|to|for|with|by|its|as|that|which|including|such as|from|on|at)(?<!investing in)(?<!invests in)(?<!specializing in)(?<!specializes in)[.,]"), re.compile(r"\b(?:and|or|of|the|an?|in|to|for|with|by) (?:and|or|of|with|by)\b(?! large| \w+ing\b| manages\b| finances\b| operates\b| sells\b| owns\b| produces\b| develops\b)"),
    re.compile(r"\ban? (?:and|the|its|our)\b|\bthe (?:an?|its|our)\b"), re.compile(r"\betc\b(?!\.$)|&\s*$|,\s*and\s*[.]"), re.compile(r"[‘’'\"]\s+s\b"), re.compile(r"\b(?:is|are) (?:provides?|offers?|makes?|manufactures?|operates?|engages?)\b"),
    re.compile(r"\b(?:[Ii]n the business|[Ee]ngaged in (?:an?|the))\b.*\b(?:Company|[Pp]roviders?)\.$|\b[Ee]ngaged in an? (?:[\w-]+ )*[Cc]ompany\b|\bin the (?:providing|manufacturing|selling|producing|offering) (?!of\b|and\b|or\b|&|industry\b|sector\b|business\b|segment\b|space\b|field\b)[a-z]|, (?:it|they|its \w+|the company) (?:is|are|has|have|includes?)\b|\bengaged in (?:engaged|one of)\b|\bin (?:he|the in)\b|\band as well as\b"),
    re.compile(r"^is an? (?:leading )?(?:manufacturer|producer|supplier|provider|trader|exporter)\b[^,]*\b(?:manufacturing|trading) company\b"),
    re.compile(r"\bin (?:the )?business (?!of\b|as\b|to\b|and\b|that\b|where\b|activit)\w|\bsale (?!of\b|and\b|in\b|or\b|to\b|through\b|&)[a-z]|\b(?:is|are) also \w+s in\b|\boffers an? .*\bproviders?\b|\b(?:business|services) finance\b"),
    re.compile(r"\ba (?:NBFC|[AEIO][A-Z]+\b|(?:A|E(?!u)|I|O(?!ne\b|nce\b))[a-z]{2}|[aeio](?!ne\b|nce\b)[a-z])|\ban (?:[bcdfgjklmnpqrstvwxyz][a-z]|[B-DGJKPQTVWYZ][a-z])"),
    re.compile(r"\b(?:Ayurvedic|Herbal|Financial|Electrical|Medical|Pharmaceutical|Chemical|Industrial|Commercial|Residential|Enabled|Related|Allied|related|allied|Agricultural|Genomic|based|Based|Other|other|Various)\.$|\bFinancial and [Ii]nsurance\.$"),
    re.compile(r"\ban? (?:(?!of\b|and\b)[\w-]+ ){0,2}(?:services|products|solutions) (?:for|to|in|across|through)\b|\ba [\w-]+ (?:hospitals|hotels|banks)\b|\bboth \w+, |\bl(?:nd|mp|nt)\w+"),
    re.compile(r"\bwhich (?:engaged|engages in the business)\b|\b(?:is|are) engage\b|\bin manufactur(?:e|er|es|ed)\b(?! of\b)|\b(?:the|in) manufacturer (?:and|of)\b(?=.*\bengaged\b)"),
    re.compile(r"\bundeserved (?:segments?|communit\w+|markets?|people|sections?|customers?|areas?)\b"),
    # what a second reading of the whole list showed: "used for in cooking", "which presently having", "is a registered as", "deals capital markets", "offers offering", "offers range of",
    # "a provider which offer", "supplier clutches for", "design manufacturing", a quote that opens on a space, a sentence cut at an initial ("marketing of S.G.")
    re.compile(r"\b(?:for in|in for|of in|a registered as|the business as|(?<!original )design manufacturing|offers? range|insecurities)\b|\bdeals (?!in\b|with\b|and\b|only\b|\w+ly in\b|\w+ly with\b)|\b(\w{4,})s \1ing\b", re.I),
    re.compile(r"\b(?:that|which) (?:\w+ly )?(?:having|dealing|providing|offering|doing)\b|\b(?:company|provider|manufacturer|firm|platform|bank|group) (?:which|that) (?:offer|provide|make|manufacture|sell|deal|operate|develop|supply|own)\b"),
    re.compile(r"\bsupplier (?!of\b|to\b|and\b|or\b|for\b|in\b|that\b|which\b|based\b|catering\b|providing\b|with\b|serving\b|focus\w+|speciali\w+)\w+s\b"), re.compile(r"\s[\"“] \w|''"),
    re.compile(r"\b(?!U\.[SK]\.$)[A-Z]\.[A-Z]\.$"),
]
# verbs that do not agree ("manufactures, purchase and sells", "manufactures and sale of", "manufactures and trading of", "operates is engaged")
_UNEVEN = re.compile(rf"^{_ADV}{_VERB}(?:,? (?:and |& )?(?:{_VERB},? (?:and |& )?)*(?<=[,d&] )(?:{_BASE_V}\b|sale\b|\w+ing of\b|export\b))|^{_ADV}(?:{_VERB},? (?:and |& )?)+(?:(?:\w+ing )?of|is|are)\b|^{_ADV}(?:manufactures|sells|trades|makes|produces|exports)\b(?!.*\b(?:does|undertakes|provides|engaged|carries)\b).* (?:business|(?:and|&) (?:trading|manufacturing|sale|selling|job work|marketing) of [^,]*)\.$|^{_ADV}{_VERB} (?:and|&) (?!(?:also |then |\w+ly )?{_VERB}\b)")
_LATER = re.compile(rf"(?:\band|\bor|\bbut|,) (?:also )?(?:\w+ly )?(?:have|are|do|use|rely|focus on|{'|'.join(sorted(set(BASE) - {'process', 'supply', 'design', 'market', 'mine', 'trade', 'lease', 'rent', 'license', 'export', 'import', 'print', 'finance', 'deal', 'mill', 'retail', 'wholesale', 'engineer', 'service', 'farm', 'harvest', 'host', 'broadcast', 'stream', 'franchise', 'package', 'pack', 'store', 'ship', 'transport', 'charter', 'research', 'test', 'focus', 'sponsor', 'fund', 'forge', 'cast', 'dye', 'tan', 'polish', 'cut', 'roll', 'coat', 'blend', 'roast', 'raise', 'haul', 'drill', 'purchase', 'source', 'machine', 'conduct', 'grow', 'run', 'build', 'smelt', 'machine', 'bottle', 'distil', 'recycle', 'buyback', 'produce'}))})\b")
# one company's verb left as many's ("sells software and provide support", "manages and measure")
_LATER_ONE = re.compile(rf"\b{_VERB}\b(?:(?!(?<!related )(?<!relating )\bto\b|\b(?:that|which|who|can|help|helps|for)\b)[^.;])*?(?:\band|,|&) (?:also )?(?:provide|have|are|sell|offer|operate|manufacture|produce|develop|own|manage|measure|implement|perform|utilize|use|deliver|generate|focus on|perform|conduct|undertake|rely|qualify|continue|to provide|to offer|to supply|to sell)\b(?! by\b)")
# (Healthpeak: "is a Maryland corporation and qualify as ..."; words that are never a noun after the "and")
_LATER_IS = re.compile(r"is (?:(?!\bto\b|\b(?:that|which|who|can|help|helps|for)\b)[^.;])*?\band (?:also )?(?:qualify|continue|provide|have|are|sell|operate|manage|conduct|undertake|generate|deliver)\b")
# what it does said of nothing: "sells its products across India", "operates through its subsidiaries", "sells under its own brand"
_EMPTY = re.compile(rf"^{_ADV}(?:(?!(?:deals|trades|lends|specializes|specialises|focuses|engages|operates|invests|concentrates)\b){_VERB} (?:\w+ly )?(?:under|in|through|across|to|within|via|on|at|from|by)\b|(?:{_VERB},? (?:and |& )?)+(?:(?:many|some|all|most|substantially all) of )?(?:(?:its|their) (?:platform (?:through|to|via|under)|(?:(?:various|own|wide|entire|full|principal|core|main) )*(?:products?|services|solutions|offerings?|brands?|business(?:es)?|activities|operations|portfolio|range|pipeline|goods|merchandise)(?!-))|this|these|those)\b|"
                    rf"{_VERB} (?:(?:all|substantially)\b|products (?:in|under|to|through|and provides)\b)|focuses its|conducts (?:(?:a|the) (?:majority|part|most) of )?(?:its )?business|operates outside)")
# words that say no trade by themselves
_BARE_WORDS = {"business", "businesses", "manufacturing", "manufacture", "trading", "trade", "trades", "activities", "activity", "services", "service", "products", "product", "various", "related", "allied", "other", "company", "consultancy", "and", "the", "its",
               "different", "through", "subsidiaries", "customized", "wide", "range", "engaged", "primarily", "mainly", "provides", "providing", "offers", "offering", "sale", "goods", "solutions", "industry", "in", "of", "is", "a", "an", "for", "with", "currently",
               "presently", "supplying", "manufactures", "sells", "deals", "makes", "including", "all", "types", "kinds", "to", "customers", "clients", "india", "indian", "global", "multi-product", "leading", "diversified",
               # ov r1 (the 500 largest read as one list: "provides an end-to-end solution for operations", "offers subscriptions to its products to businesses of all sizes")
               "solution", "subscriptions", "individuals", "advisors", "employers", "operations", "sizes", "enterprise", "enterprises", "digital", "broad", "technology", "technologies", "technological", "end-to-end",
               "vertically-focused", "provider", "consumers", "their", "leader", "from", "very", "small", "down", "offer", "large", "medium", "portfolio", "innovative", "managed", "service-providers", "providers",
               "multinational", "companies", "publicly", "traded", "american"}
# a second sentence hidden in the first: "is an NBFC offers loans", "makes pumps X Ltd is"
_TWO_VERBS = re.compile(rf"\b(?:is|are) (?:an?|the|one of)\b[^,;]*?(?<!and)(?<!or)(?<!that)(?<!which)(?<!who)(?<!also)(?<!primarily)(?<!mainly) (?:provides|offers|operates|manufactures|sells|makes|owns|develops|produces|has|is|are)\b")
_ASIDE = re.compile(r"^,? (?:together |along )with its (?:subsidiar(?:y|ies)|associates?|joint ventures?|JVs?|and|&|/|,| )+(?<= )(?=(?:is|are|[a-z]+s) )|^,? (?:together|along) with (?:its|the) (?:\w+ )*subsidiar(?:y|ies)(?: through which (?:its |the |our )?(?:various )?businesses are conducted)?,? |^,? and its (?:\w+ )*subsidiar(?:y|ies),? |^,? (?:directly )?(?:and|or)? ?through its (?:[\w-]+ )*subsidiar(?:y|ies),? |^, through its (?:[\w-]+ )*subsidiar(?:y|ies)"
                    r"(?:, [A-Z][\w&.' -]+)?, ")
# one company said as many ("is India's leading manufacturers of cables")
_MANY = re.compile(r"^(?:\w+ly )?(?:an?|the|(?:\w+['’]s))\b(?:(?!\b(?:of|for|in|and|one|among)\b)[^,;])*?\b(?:manufacturers|makers|producers|providers|suppliers|operators|developers|distributors|retailers|exporters|companies|banks|dealers|traders)\b"
                   r"(?! and \w+er\b)")
# many companies said as one ("is one of India's leading manufacturer of industrial chemicals")
_ONE_OF_ONE = re.compile(r"\bone of (?:the|\w+['’]s) (?:[\w-]+ ){0,4}?(?:manufacturer|maker|producer|provider|supplier|operator|developer|distributor|retailer|exporter|company|bank|dealer|trader|player)\b(?! \w+(?:ers|ors|ies|ks)\b)", re.I)
_DEFINED = re.compile(r"\s*\((?=[^()]*(?:[“”\"]|\b(?:the Company|Company|we|us|our|hereinafter|also known as|formerly|NSE|BSE|NASDAQ|NYSE)\b))[^()]*\)")
_LETTERS = re.compile(r"\s*\(([A-Z][A-Za-z&.]{1,9})\)")
# a comma's aside after the name on when it was founded, its legal form, its seat or another name of it ("Sobha Limited, incorporated in 1995, is ..."): left out like the
# founding clause before the name; what the company does stands after it
_LEGAL_ASIDE = re.compile(r"^,? ?(?:\(?(?:incorporated|established|founded|formed|organi[sz]ed|set up|headquartered|based|registered|formerly|previously|also known as|doing business as|trading as|d/b/a|or [A-Z][\w ]{1,30}(?=,? (?:is|are)\b)|(?:commonly |better |otherwise |simply )?known (?:as|by|from|in)|abbreviated (?:as|to)|operating (?:as|under)|(?:commonly|often|usually|also|now|simply) (?:referred to|abbreviated|shortened|called|branded|marketed)\b|marketed as|branded as|officially [A-Z]|"
                          r"an? (?:[A-Z][\w.]+ ){1,3}(?:corporation|company|limited partnership|limited liability company|business trust|statutory trust|REIT|trust)\b)[^;:()]{0,110}?),? (?=(?:is|are|has|"
                          r"(?:\w+ly )?(?:%s))\b)" % "|".join(sorted(map(re.escape, THIRD), key=len, reverse=True)), re.I)
_LEGAL_END = re.compile(r"^,? (?:plc|p\.l\.c\.|ltd|limited|inc|co|corp|n\.v\.|s\.a\.|se|ag|spa)\b\.?(?=[ ,])", re.I)
_SOURCE = re.compile(r"\s*\(\s*(?:Source|Ref)\s*:[^()]*\)\s*(?=\.?$)", re.I)
_FOUNDED = re.compile(r"^(?:Originally |First )?(?:Incorporated|Established|Founded|Formed|Set up|Started|Incorporatd|Headquartered) (?:in|on|by|at)\b[^,.;]{3,60}(?:, (?:19|20)\d\d)?, (?=[A-Z]|\d\w*[a-z])")
# where it works, before the name ("Operating in more than 170 countries, HP delivers ..."): left out like the founding clause
_WHERE_FIRST = re.compile(r"^(?:Operating|Present|Active|With (?:operations|a presence)) in (?:more than |over |nearly |about |approximately )?[\w,-]+ (?:countries|markets|states|cities), (?=[A-Z])")
# a count of the very things the sentence then names ("operations in three segments: Entertainment, Sports and Experiences") is no figure to be checked elsewhere
_COUNTED = re.compile(r"\b(two|three|four|five|six)((?: [a-z]+){0,2} (?:segments|businesses|divisions|business segments)): ([A-Z][^:;.()]+)(?=\.$)")
# when it began, after the name ("Newmont Corporation was incorporated in 1921 and is primarily a gold producer ..."): left out likewise
_BEGAN = re.compile(r"^(?:was|were) (?:incorporated|founded|established|formed|organi[sz]ed|set up) (?:in|on) [^.;]{3,40}?(?:, (?:19|20)\d\d)?,? and (?=(?:is|are)\b)")
_COUNT = {"two": 2, "three": 3, "four": 4, "five": 5, "six": 6}
_RUN_OF_CAPS = re.compile(r"^(?:The )?(?:[A-Z0-9]|[a-z](?=[A-Z]))[\w&.'’+!/-]*(?:,? (?:(?:and|&|of|the|de|du|la)(?= [A-Z0-9])|[A-Z0-9(][\w&.'’+!/()-]*))*")


def words_of(name: str) -> list[str]:
    """The words of a company's name that tell it from another."""
    plain = "".join(c for c in unicodedata.normalize("NFKD", str(name or "")) if not unicodedata.combining(c))          # ("Telefônica" is Telefonica)
    got = [re.sub(r"[^a-z0-9&]", "", w.lower().replace("’", "'").removesuffix("'s")) for w in re.split(r"[\s,/()-]+", plain)]
    return [w for w in got if w and w not in _LINK] if all(w in LEGAL for w in got if w) else [w for w in got if w and w not in _LINK and w not in LEGAL]


def _same(a: str, b: str) -> bool:
    return a == b or min(len(a), len(b)) >= 4 and (a.startswith(b) or b.startswith(a)) or a.rstrip("s") == b.rstrip("s") != ""


def _turned(words: list[str]) -> tuple[list[str], str] | None:
    """A name's whole words and its initials, whichever stands first ("Horton D R", as the SEC files it, is D. R. Horton); None where it has no initials."""
    few = [w for w in words if len(w) <= 2]
    return (sorted(w for w in words if len(w) > 2), "".join(few)) if few and len(few) < len(words) else None


def _by_letters(a: str, words: list[str]) -> bool:
    """Whether letters stand for a name: each of its words in turn gives its first letter and any later ones in their order ("PBMPL" for PBM Polytex Ltd,
    "SBLL" for Sundaram Brake Linings Ltd); its last words of legal form and the small ones between are free."""
    if not a:
        return all(w in LEGAL or w in ("india", "of", "and", "the") for w in words)
    if not words:
        return False
    w, rest = words[0], words[1:]
    if w in ("of", "and", "the") and _by_letters(a, rest):
        return True
    if a[0] != w[0]:
        return w in LEGAL and _by_letters(a, rest)
    i, at = 1, 1
    if _by_letters(a[1:], rest):
        return True
    while i < len(a) and (at := w.find(a[i], at)) >= 0:
        i, at = i + 1, at + 1
        if _by_letters(a[i:], rest):
            return True
    return False


def is_name(said: str, name: str, sym: str = "") -> bool:
    """Whether a run of words is the company's own name: its words from the first one on (a legal ending and a short form are free), or its letters."""
    own, got = words_of(name), words_of(said)
    if not own or not got:
        return False
    if len(got) == 1 and len(got[0]) >= 2 and re.fullmatch(r"(?:The )?[A-Z][A-Z&.]+", said.strip()):          # "NCC", "MPL"
        a = got[0].replace("&", "")
        full = [w for w in (re.sub(r"[^a-z0-9]", "", w.lower()) for w in re.split(r"[\s,/()&-]+", str(name))) if w]
        return a == own[0] or len(a) >= 3 and (a == sym.lower().replace("&", "") or _by_letters(a, full))
    if len(got) > len(own) or not all(_same(a, b) for a, b in zip(got, own)):
        return "".join(got) == "".join(own) or _turned(got) == _turned(own) != None          # noqa: E711
    return len(got) == len(own) or len(got) >= 2 or got[0] not in _GENERIC and len(got[0]) >= 3


def _subject(x: str, name: str, sym: str) -> tuple[str, str] | None:
    """(the subject as written, what follows it) of a sentence whose subject is this company, else None."""
    m = re.match(r"^(It|We|(?:The |Our )?(?:[Cc]ompany|[Cc]o\.|[Ff]irm|[Bb]ank|[Cc]orporation|[Tt]rust|[Pp]artnership|[Ff]und|REIT)) (?=(?!of\b)[a-z])", x)          # ("Bank of Baroda is ..." is its name)
    if m:
        return m.group(1), x[m.end():]
    m = _RUN_OF_CAPS.match(x)
    if not m:
        return None
    run = m.group(0).rstrip(" ,")
    rest = x[len(run):]
    if not is_name(re.sub(r"\([^)]*\)", " ", run) if "(" in run and ")" in run else run, name, sym) and not is_name(run, name, sym):
        return None
    if a := _LEGAL_END.match(rest):
        rest = rest[a.end():]
    if a := _LEGAL_ASIDE.match(rest):
        rest = rest[a.end():]
    a = _ASIDE.match(rest)
    rest = re.sub(r"^\.?, (?=(?:is|are) )", "", rest[a.end():] if a else rest.lstrip())          # ("Equinix Inc., is an American ...")
    if rest.startswith(","):
        return None
    return run, rest


_ITS = r"((?:(?:principal|main|core|primary|key) )?(?:business(?:es)?|activit(?:y|ies)|lines? of business|products|services|operations)) ((?:include|includes|comprise|comprises|is|are|consists? of|span|spans) (?!not\b|in\b|at\b|on\b|to\b|its\b|also\b|(?:currently |clinically |\w+ly )?\w+ed\b|essential|available|sold|made|manufactured|used|subject|conducted|carried|organi[sz]ed|divided|based|located|marketed|distributed|offered|regulated)(?:.+))$"


def _whose(x: str, name: str, sym: str) -> tuple[str, str] | None:
    """A sentence on the company's businesses by name: ("'s businesses", "include energy, retail and media."), else None."""
    m = re.match(rf"^(?:Its|Our|The (?:[Cc]ompany|[Gg]roup|[Bb]ank)['’]s) {_ITS}", x) or re.match(rf"^The {_ITS.replace(')) (', ')) of (?:the|our) (?:[Cc]ompany|[Bb]ank|[Cc]orporation|[Gg]roup) (')}", x)
    if not m:
        n = re.match(rf"^((?:[A-Z0-9][\w&.-]*,? ){{0,5}}[A-Z0-9][\w&.-]*)['’]s?\*? {_ITS}", x)
        if not n or not is_name(n.group(1), name, sym):
            return None
        what, rest = n.group(2), n.group(3)
    else:
        what, rest = m.group(1), m.group(2)
    rest = re.sub(r"\bour\b", "its", rest)
    if re.search(r"\b(?:[Ww]e|us|I|my|this|these|those|which|segments?)\b", rest) or len(re.findall(r"[a-z]{4,}", rest)) < 4:
        return None
    return "'s " + what, rest


def _names_them(m) -> str:
    """What the count is of, alone, where the sentence names as many as it counts; else the words as they stand."""
    n = len([w for w in re.split(r",\s*(?:and\s+)?|\s+and\s+(?=[A-Z])", m.group(3)) if w.strip()])
    return m.group(3) if n == _COUNT[m.group(1)] else m.group(0)


def _one_company(sub: str, rest: str, loose: bool = False) -> str:
    """The predicate as said of one company ("make and sell" after "We" -> "makes and sells"); "" where that is not certain. `loose`: only so
    that the checks can read it, of a sentence that will be printed as a quote."""
    if sub != "We" and not re.match(rf"^{_ADV}are\b", rest):
        return re.sub(r"\bour\b", "its", rest) if sub.startswith("Our ") and not re.search(r"\b(?:[Ww]e|us|ours|ourselves|I|my)\b", rest) else "" if sub.startswith("Our ") else rest
    t = rest
    if re.match(rf"^{_ADV}are\b", t):
        t = re.sub(r"\bare\b", "is", t, count=1)
    else:
        m = re.match(rf"^({_ADV})({_BASE_V})((?:, {_ADV}{_BASE_V})*)((?:,? (?:and|or) {_ADV}{_BASE_V})?)(?= )", t)
        if not m or not m.group(2):
            return ""
        head = re.sub(rf"\b{_BASE_V}\b", lambda k: BASE[k.group(0)], m.group(0))
        t = head + t[m.end():]
    t = re.sub(r"\bour\b", "its", t)
    if loose:
        return re.sub(r"\b(?:we|us)\b", "it", t) if not re.search(r"\b(?:ours|ourselves|I|my)\b", t) else ""
    if re.search(r"\b(?:[Ww]e|us|ours|ourselves|I|my)\b", t):
        return ""
    # a later verb still said of "we" ("we design pumps and sell them"), unless it hangs on a "to", "that" or "who" before it
    for m in _LATER.finditer(t, len(re.match(r"[\w, &-]*?(?= )", t).group(0)) + 1):
        if not re.search(r"\b(?:to|that|which|who|can|help|helps)\b[^.;]{0,90}$", t[:m.start()]):
            return ""
    return t


# verbs whose object is itself the trade ("produces and sells tea")
_MAKES = {"makes", "manufactures", "produces", "sells", "mines", "grows", "trades", "deals", "exports", "imports", "distributes", "refines", "generates", "brews", "cultivates", "processes", "fabricates", "retails"}
_NOUNS = {"process", "supply", "design", "market", "mine", "trade", "lease", "rent", "license", "export", "import", "print", "finance", "deal", "mill", "retail", "wholesale", "engineer", "service", "treat", "farm", "harvest",
          "host", "broadcast", "stream", "franchise", "package", "pack", "store", "ship", "transport", "charter", "research", "test", "focus", "sponsor", "fund", "forge", "cast", "dye", "tan", "polish", "cut", "roll", "coat",
          "blend", "roast", "raise", "haul", "drill", "support", "work", "purchase", "source", "help", "give", "power", "track", "monitor", "machine", "sell", "hold", "run", "own", "build"} - {"sell", "run", "own", "build"}


def why_not(x: str, name: str, sym: str = "") -> str:
    """Why a sentence is not printed as what the company does; "" when it proves itself."""
    return _read(x, name, sym)[0]


def said(x: str, name: str, sym: str = "", short: str = "") -> str:
    """The sentence as it is printed, its subject the company by name; "" when it does not prove itself."""
    return _read(x, name, sym, short)[1]


def _read(x: str, name: str, sym: str = "", short: str = "") -> tuple[str, str]:
    raw = " ".join(str(x or "").split())
    if q := QUOTED.match(raw):          # a line made here before: it stands where the sentence in it still does
        why, line = _read(q.group(1), name, sym, short)
        return (why, line) if why or line == raw else ("it can be said of the company by name", "")
    t = _DEFINED.sub("", raw)
    t = _WHERE_FIRST.sub("", _FOUNDED.sub("", _SOURCE.sub("", t)))
    if not re.match(r"[A-Z0-9]|[a-z][A-Z]", t):
        return "it does not start as a sentence", ""
    if not re.search(r"(?:[A-Za-z)]|\bCOVID-19)[.!]$", t) or re.search(r"\b(?:Inc|Ltd|Corp|Co|No|St|vs|Pvt|approx|viz)\.$", t) or t.endswith("..."):
        return "it does not end as a sentence", ""
    if not LEAST <= len(t) <= MOST:
        return "too short" if len(t) < LEAST else "too long", ""
    for a, b in (("(", ")"), ("“", "”"), ("[", "]")):
        if t.count(a) != t.count(b):
            return "an open bracket or quote", ""
    if t.count('"') % 2:
        return "an open bracket or quote", ""
    if own := _whose(t, name, sym):          # "Its businesses include energy, retail and media.", "The principal activities of the Company are ..."
        why = next((w for w, rx in _OUT if w != "the report, not the work" and rx.search(own[1])), "") or ("words run together or a slip in it" if any(rx.search(own[1]) for rx in _RUN) else "")
        return (why, "") if why else ("it names no trade", "") if not _TRADE.search(own[1]) else ("", f"{short or name}{own[0]} {own[1]}".replace("s's ", "s' ", 1))
    got = _subject(t, name, sym)
    if got is None:
        return "its subject is not the company", ""
    sub, rest = got
    rest = _BEGAN.sub("", rest)
    first = re.search(r"\b(?:[Ww]e|us)\b", rest) is not None and sub != "We"          # named, then "... for the markets we serve"
    body = "" if first else _one_company(sub, rest) if sub == "We" else re.sub(r"\bour\b", "its", _one_company(sub, rest))          # ("to our customers" of the company named: its)
    quote = not body and (sub == "We" or first) and t == raw and not re.search(r"[“”\"]", t)          # a quote is never cut or mended
    if quote:
        body = _one_company(sub, rest, loose=True) if sub == "We" else re.sub(r"\b(?:we|us)\b", "it", re.sub(r"\bour\b", "its", _one_company(sub, rest)))
    if not body:
        return "it cannot be said of the company by name", ""
    whole, body = body, _COUNTED.sub(_names_them, body)
    from .theme_engine.narrative.blurbs import garbled
    if garbled(f"X {body}"):
        return "words run together or a slip in it", ""
    # the parent's entry under its Indian company's name ("Novartis is a Swiss multinational ... based in Basel")
    if re.search(r"\bIndia\b", name) and sub not in ("It", "We") and "India" not in sub and re.search(r"\bmultinational\b|\b(?:Swiss|American|German|Japanese|British|French|Korean|Dutch)\b|\bworldwide\b", body):
        return "its subject is not the company", ""
    # the group's description under one company's name (Adani Total Gas "is a diversified business conglomerate with a presence across transport, logistics ...")
    if re.search(r"\bconglomerate\b", body) and (trade := _TRADE.search(name)) and trade.group(0).lower() not in body.lower():
        return "its subject is not the company", ""
    own = {w.strip("(),.") for w in name.split()}
    if m := re.match(r"operates in the ((?:[\w&-]+ ){1,4})segment\.$", body):
        whole = body = f"is in the {m.group(1)}business."
    if re.match(r"is an? (?:[\w-]+ ){0,3}company,? (?:headquartered|based|located) in\b(?!.*\b(?:that|which|speciali[sz]\w+|engaged|focus\w*|provid\w+)\b)[^.]*\.$", body.replace("publicly traded ", "")) and not _TRADE.search(re.split(r"\b(?:headquartered|based|located) in\b", body.replace("publicly traded ", ""))[0]):
        return "it does not say what it makes, sells or runs", ""
    bare = " ".join(w for w in body.split() if w.strip("(),.") not in own or w.strip("(),.").islower())
    for why, rx in _OUT:
        if rx.search(re.sub(r"\b(?:[Tt]ier[- ]?(?:1|2|3|I|II|one|two|three)|COVID-19|Web3|3D|2D|5G|4G|B2B|B2C|D2C|24x7|3PL|4PL|H2O|CO2)\b", "", bare) if why == "a figure" else bare):
            return why, ""
    if re.search(r"\bBusiness\.$", body) and not re.search(r"\bin (?:the |its )?(?!India\b)(?:[\w&/-]+ ){1,3}Business\.$", body) or _UNEVEN.match(body):
        return "words run together or a slip in it", ""
    chk = re.sub(r"\b(?:U\.S\.A?\.?|U\.K\.)|, etc\.?$", "US", body[:-1]) + "."
    if any(rx.search(chk) for rx in _RUN) or re.search(r"[a-z]{3,}[A-Z][a-z]{2,}", " ".join(w for w in body.split() if w.strip("(),.") not in own)):
        return "words run together or a slip in it", ""
    # a kind of company and no trade: "a clinical stage company", "a Delaware master limited partnership"
    if re.match(r"is an? (?:[\w-]+ ){1,3}(?:stage company|limited partnership|partnership|corporation|holding company)\.$", body) and not re.search(r"\b(?:bank|financial|insurance|exploration|utility|electric|gas|energy)\b", body):
        return "it does not say what it makes, sells or runs", ""
    if not quote and (_LATER_ONE.search(body) or _LATER_IS.match(body)):
        return "words run together or a slip in it", ""
    if re.search(r"\b(?:these|those|this)\b", body):
        return "it leans on a sentence before it", ""
    if _EMPTY.match(body) or not {w for w in re.findall(r"[a-z-]+", body.lower())} - _BARE_WORDS:
        return "it does not say what it makes, sells or runs", ""
    m = re.match(rf"^{_ADV}(is|{_VERB})\b ?", body)
    if not m:
        return "its verb does not say its work", ""
    pred = body[m.end():]
    if m.group(1) == "takes" and not pred.startswith("deposits "):
        return "its verb does not say its work", ""
    if m.group(1) == "is":
        one = re.match(rf"^{_ADV}(?:one of|among|amongst) .*?\b({_KIND})\b", pred, re.I)
        if _MANY.match(pred) or _ONE_OF_ONE.search(pred) or one and re.search(r"\bCompany\b", pred) and not re.search(r"compan(?:y|ies)", one.group(1), re.I) or one and one.group(1).lower() == "company":
            return "words run together or a slip in it", ""
        if re.match(r"the (?!(?:[\w-]+ )?(?:manufacturer|maker|owner|developer|operator|producer|holding|parent|retail|trading)\b)", pred):
            return "a claim of its own", ""
        if _TWO_VERBS.search(body):
            return "two sentences in one", ""
        if not (_IS_IN.match(pred) or _IS_A.match(pred) or _IS_DOING.match(pred)):
            return "it does not say what it makes, sells or runs", ""
    elif m.group(1) in ("focuses", "concentrates", "acquires", "invests", "creates") and len(re.findall(r"[a-z]{4,}", pred)) < 4:
        return "it does not say what it makes, sells or runs", ""
    if m.group(1) in ("operates", "conducts", "functions", "runs", "works") and re.match(r"(?:its|it|our|the) (?:business|operations?|activities)\b|(?:through|under|as|within|from|with|by|on|at|and|directly|primarily|mainly|only|"
                                                                                       r"principally|via|across|globally|worldwide|internationally|independently)\b|in (?!(?:\w+[ ,]+){0,8}(?:segments?|business(?:es)?|sectors?|industry|industries|fields?|verticals?)\b)", pred):
        return "it does not say what it makes, sells or runs", ""
    if len([w for w in re.findall(r"[a-zA-Z][a-z-]{2,}", pred) if w not in ("and", "the", "its", "for", "with", "sells", "also")]) < 1 + (m.group(1) not in _MAKES) or m.group(1) not in _MAKES and not _TRADE.search(pred):
        return "it names no trade", ""
    # the company named once more, or another whole company with a verb of its own: a second sentence run in
    if re.search(r"\b(?:Limited|Ltd|Inc|Corporation|Corp|LLC|Pvt|Private)\b", pred) or re.search(r"[a-z] (?:[A-Z][\w&-]+ ){1,4}(?:is|was|has|provides|offers|operates|manufactures) ", pred):
        return "another company in it", ""
    # (its own letters stay where it is listed under them: "TCS is an IT services ... company")
    return "", f"{SAYS}“{raw}”" if quote else f"{sym if sub == sym and sym else short or name} {whole}"
