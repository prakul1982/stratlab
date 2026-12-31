import { useState } from "react";
import { CsvIcon, DownloadNote, PlanNote, Working } from "./kit";
import { Download } from "./Icons";
import { api } from "../lib/api";
import { useApp } from "../lib/app";
import { deckDay } from "../lib/deckName";
import { deckWhenReady } from "../lib/deckReady";
import { csvName } from "../lib/csv";
import { istToday } from "../lib/format";
import { REGION_NAME, type Region } from "../lib/research";
import { download } from "../lib/share";
import type { Dive } from "../lib/theme";

/* f4: a theme's Excel workbook and its companies' CSV, beside the deck downloads. R211 (the owner): the page's "What changed"
 * card is gone for everyone; the server keeps the log for its own placement checks. wb211: the workbook is made from the deck's own model
 * (theme_engine/docs/workbook.py) and has no such sheet either. */

/** "Workbook (XLSX)" beside the deck downloads: Basic and up, counted as the theme's deck of the month (its PDF, PowerPoint and workbook are one deck). */
export function WorkbookButton({ region, theme, dive, locked: shown, onLock }: { region: Region; theme: string; dive: Dive | null;
  /** LIVE11A-014: the download row's one plan line: set, this button's lock shows only while the row says it is the one shown */
  locked?: boolean; onLock?: () => void }) {
  const { me, fail, refreshMe } = useApp();
  const [making, setMaking] = useState(false);
  const [preparing, setPreparing] = useState<string | null>(null);
  const [own, setOwn] = useState(false);
  const locked = shown ?? own;
  const off = (me?.plan_info.features as Record<string, boolean> | undefined)?.theme_workbook === false;
  const go = async () => {
    if (off) { (onLock ?? (() => setOwn(true)))(); return; }
    setMaking(true);
    try {
      const url = `/research/theme-dive/workbook?region=${region}&q=${encodeURIComponent(theme)}`;
      const blob = await deckWhenReady(() => api<Response>(url, { raw: true }), { onWait: (t) => setPreparing(t.replace("deck", "workbook")) });
      download(blob, `StratLab - ${`${theme} theme (${REGION_NAME[region]})`.normalize("NFKD").replace(/[^\x20-\x7e]+/g, " ").replace(/[\\/:*?"<>|]+/g, " ").replace(/\s+/g, " ").trim().slice(0, 120)} - ${deckDay()}.xlsx`);
      void refreshMe();
    } catch (e) { fail(e); } finally { setMaking(false); setPreparing(null); }
  };
  return (
    <>
      <button type="button" className="btn quiet sm" disabled={making || !dive} onClick={go} aria-describedby={locked ? "theme-workbook-lock" : undefined}
        aria-label={making ? "Making the workbook…" : "Workbook (Excel)"}
        title="This theme as an Excel workbook, with the deck's own figures: every company counted, each part's totals and medians as live formulas, valuation, balance sheets, five years with charts, the industry's own measures, and the sources and method">
        <Download size={16} />{making ? "Making…" : "Excel"}
      </button>
      {(preparing || locked) && <DownloadNote words={preparing || "workbook lock"}>{preparing && <Working small label={preparing} />}
      {locked && <div id="theme-workbook-lock" className="theme-wb-lock" data-testid="theme-workbook-lock"><PlanNote plan="basic">A theme's workbook (Excel) is on the Basic plan; it counts as the theme's deck of the month.</PlanNote></div>}</DownloadNote>}
    </>
  );
}

/** Release 43: every company in the theme as a CSV, made by the server (GET /research/theme-dive/companies.csv): a download, so Basic and
 * up with the theme's workbook; Free sees the same companies on the page, and the plan note here. Not counted as a deck. */
export function ThemeCsvButton({ region, theme, dive, locked: shown, onLock }: { region: Region; theme: string; dive: Dive | null;
  /** LIVE11A-014: the download row's one plan line: set, this button's lock shows only while the row says it is the one shown */
  locked?: boolean; onLock?: () => void }) {
  const { me, fail } = useApp();
  const [making, setMaking] = useState(false);
  const [own, setOwn] = useState(false);
  const locked = shown ?? own;
  const off = (me?.plan_info.features as Record<string, boolean> | undefined)?.theme_workbook === false;
  const go = async () => {
    if (off) { (onLock ?? (() => setOwn(true)))(); return; }
    setMaking(true);
    try {
      const url = `/research/theme-dive/companies.csv?region=${region}&q=${encodeURIComponent(theme)}`;
      const blob = await deckWhenReady(() => api<Response>(url, { raw: true }), {});
      download(blob, csvName(`theme ${theme} ${region} companies`, istToday()));          // the name every table CSV has
    } catch (e) { fail(e); } finally { setMaking(false); }
  };
  return (
    <>
      {/* its word stays beside the arrow: it stands in a row of files, each named by its kind */}
      <CsvIcon says="CSV: every company in this theme" title="Every company in this theme as a CSV file, to open in a spreadsheet" busy={making} disabled={!dive} onClick={go} aria-describedby={locked ? "theme-csv-lock" : undefined}
        data-csv="theme companies">{making ? "Making…" : "CSV"}</CsvIcon>
      {locked && <DownloadNote words="csv lock"><div id="theme-csv-lock" className="theme-wb-lock" data-testid="theme-csv-lock"><PlanNote plan="basic">Downloading a theme's companies as a CSV is on the Basic plan; every company is listed on this page.</PlanNote></div></DownloadNote>}
    </>
  );
}
