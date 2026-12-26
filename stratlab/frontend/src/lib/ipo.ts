/* IPOs (Invest → IPOs): the types of the server's answers (ipo.py) and the calls the two pages make. The words and figures they
 * show are worked out in ipoText.ts (pure, so the unit tests can read it). */
import { api } from "./api";

export type Market = "IN" | "US";
/* "withdrawn" holds the issues the exchange names withdrawn, postponed or cancelled (issue_status says which) and "social" the Social
 * Stock Exchange fund raises, which are not IPOs: neither is a stage an issue passes through, so neither is a tab. */
export type Stage = "filed" | "upcoming" | "open" | "closed" | "listed" | "withdrawn" | "social";
export type IssueStatus = "withdrawn" | "postponed" | "cancelled";
export type EventKind = "open" | "close" | "allotment" | "listing";

export interface Perf { listing_price?: number; listing_change_pct?: number; latest?: number; change_pct?: number; latest_date?: string; at?: string }
export interface IpoRow {
  id: string; market: Market; segment?: "mainboard" | "sme"; name: string; symbol?: string; stage: Stage;
  open?: string; close?: string; close_time?: string; allotment?: string; allotment_expected?: boolean; listing?: string; listing_expected?: boolean;
  low?: number; high?: number; price?: number; /** set when no list has published the issue price: it is the base price in the exchange's file of the listing day */ price_source?: string; lot?: number; /** one lot's cost; min_amount is the smallest bid, min_lots lots of it (two or more on the SME board) */ lot_amount?: number; min_lots?: number; min_amount?: number; min_basis?: string; size?: number; size_basis?: string; /** LIVE9A-015: a US size without the underwriters' option */ size_base?: number | null;
  exchanges?: string[]; exchange?: string; expected?: string; priced?: string; filed?: string; shares?: number; currency: string;
  docs?: string[]; sub_times?: number; sub_as_of?: string; sub_read?: string; perf?: Perf;
  issue_status?: IssueStatus;
  /** LIVE14A-013 (India, before listing): whether the app has the issue's own NSE page, where its lot and bids are read, and when it read it */
  page?: boolean; page_at?: string;
  /** A book-built issue with one part in rupees and one in shares: the parts, shown instead of a size until the price band gives a total. */
  size_parts?: { fresh_cr?: number; ofs_cr?: number; fresh?: number; ofs?: number };
  /** LIVE15A-015: the size before its latest change between two reads, and the day it changed */
  size_was?: { amount: number; on: string };
}
export interface AlertPrefs { on: boolean; events: EventKind[]; markets: Market[]; sme: boolean; /** the single issues to be reminded of, by "Remind me" on an issue's own page */ issues?: string[]; allowed: boolean; plan: string; channels: string[]; event_names: Record<EventKind, string> }
export interface IpoList {
  market: Market; as_of: string | null; bids_read?: string | null; problems_at?: string | null; next_read?: string | null; tabs: Record<Stage, IpoRow[]>; counts: Record<Stage, number>; note: string; problems: string[]; prefs: AlertPrefs; today: string;
}
export interface SubRow { label: string; sr: string; offered: number | null; bid: number | null; times: number | null }
export interface Subscription { rows: SubRow[]; times: number | null; as_of: string | null; live?: boolean; read?: string }
export interface DocLink { kind: string; label: string; source: string; url: string; date: string | null; read: boolean }
export interface Financials { page: number; unit: string; years: string[]; rows: { key: string; label: string; values: (number | null)[] }[] }
/** The tables the rules read from an Indian offer document (ipo_docs.py): each with the page it is on. */
export interface Utilisation { page: number; unit: string; rows: { label: string; amount: number | null }[] }
export interface Risk { n: number; page?: number; text: string }
export interface KpiPeriod { label: string; values: Record<string, number | null>; peers: Record<string, (number | null)[]> }
export interface Kpis { page: number; unit: string; peers: string[]; periods: KpiPeriod[] }
export interface Holder { group: string; name: string; shares: number | null; pct: number | null; post_shares?: number | null; post_pct: number | null; total: boolean; promoter?: boolean }
/** The promoter and public split before the offer (and after it once the document has the figures), from the document's own tables (LO1-2). */
export interface HoldSplit { page: number; promoter_shares: number; promoter_pct: number; public_shares: number; public_pct: number; basis: "pattern" | "holders";
  post_promoter_pct?: number; post_public_pct?: number; post_promoter_shares?: number; post_public_shares?: number }
export interface PeerRow { name: string; price: number | null; revenue: number | null; eps: number | null; nav: number | null; pe: number | null; ronw: number | null }
export interface PeerTable { page: number; price_on?: string; company: { revenue?: number | null; eps?: number | null; nav?: number | null; ronw?: number | null }; peers: PeerRow[] }
/** What else the rules read from the same document (ipo_more.py, Release 241): each with the page it is on, and none where the rules found none. */
export interface SplitRow { key: "total" | "fresh" | "ofs" | "maker" | "staff" | "owners" | "net" | "qib" | "anchor" | "nii" | "retail"; label: string; shares?: number; /** ₹ crore */ amount?: number; /** percent of the net offer */ pct?: number; /** "not less than" */ least?: boolean }
export interface OfferSplit { page: number; rows: SplitRow[]; before?: number; after?: number }
export interface CostRow { name: string; role?: string; shares?: number; /** ₹ a share; 0 is nil */ cost: number }
export interface Statements { unit: string; years: string[]; rows: { key: string; label: string; page: number; values: (number | null)[] }[] }
export interface Contingent { page: number; amount: number; on?: string | null; rows?: { label: string; amount: number }[] }
export interface CaseRow { who: string; kind: string; label: string; side?: "by" | "against"; count: number; amount?: number }
export interface Handlers { page: number; managers?: string[]; registrar?: string; registrar_email?: string; registrar_phone?: string }
export interface Said { key: string; label: string; page?: number; text: string }
export interface Facts {
  split?: OfferSplit; cost?: { page: number; rows: CostRow[] }; statements?: Statements; contingent?: Contingent; cases?: { page: number; rows: CaseRow[]; lines?: number }; handlers?: Handlers; says?: Said[];
  state: "none" | "pending" | "ready"; kind?: string; read_at?: string; pages_read?: number;
  utilisation?: Utilisation; risks?: Risk[]; kpis?: Kpis; holding?: { page: number; layout?: "holders" | "promoters" | "pattern"; rows: Holder[]; split?: HoldSplit | null }; holding_unread?: boolean; peers?: PeerTable; eps?: { page: number; rows: { period: string; basic: number | null; diluted: number | null }[] };
  promoters?: string[]; selling?: { name: string; kind: string }[];
  objects?: { page: number; text: string; table?: { unit: string | null; rows: { label: string; figures: string | null }[] } }; financials?: Financials;
  us?: { company_shares?: number; selling_shares?: number; price?: number; range?: number[]; listing?: string; symbol?: string; proceeds?: string;
    /** Release 241: the underwriters' cut a share and in all, what reaches the company, their option, the shares there will be, the holders' lock-up */
    discount?: number; discount_total?: number; net_total?: number; option?: number; after?: number; before?: number; lockup_days?: number; underwriters?: string[] };
}
export interface Statement { text: string; quote: string }
export interface Summary {
  allowed: boolean; plan: string; state: "locked" | "none" | "pending" | "problem" | "ready"; kind?: string | null; at?: string; message?: string;
  items?: { business: Statement | null; segments: Statement[] };
}
export interface IpoDetail {
  ipo: IpoRow & {
    isin?: string; industry?: string; retail_max?: number; face_value?: number; fresh?: number; ofs?: number; fresh_cr?: number; ofs_cr?: number; size_shares?: number;
    issue_type?: string; hours?: string; credit?: string; credit_expected?: boolean; size_in_bids?: number; anchor_shares?: number; issue_text?: string; lead_managers?: string[]; registrar?: string; amount?: number; company_link?: string;
  };
  documents: DocLink[]; facts: Facts; summary: Summary; subscription: Subscription | null; perf: (Perf & { issue_price?: number; day_close?: number; day_change_pct?: number; listed?: string; basis?: string }) | null;
  note: string; prefs: AlertPrefs;
  /** seo208: the issue's public page on the site (/ipo/in/<issue>), for sharing; none for a US offering or a raise with no page */
  public_page?: string | null;
}

export const ipoApi = {
  list: (m: Market) => api<IpoList>(`/invest/ipos?market=${m}`),
  one: (id: string) => api<IpoDetail>(`/invest/ipos/${encodeURIComponent(id)}`),
  summary: (id: string) => api<{ facts: Facts; summary: Summary }>(`/invest/ipos/${encodeURIComponent(id)}/summary`, { method: "POST" }),
  saveAlerts: (p: { on: boolean; events: EventKind[]; markets: Market[]; sme: boolean; issues?: string[] }) => api<AlertPrefs>("/invest/ipos/alerts", { method: "PUT", body: p }),
};
