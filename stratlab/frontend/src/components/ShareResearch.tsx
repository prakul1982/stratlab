import { useState } from "react";
import { useApp } from "../lib/app";
import type { ShareMade } from "../lib/researchShare";
import { researchShareApi } from "../lib/researchShareApi";
import type { Region } from "../lib/research";
import { track } from "../lib/analytics";
import { withShareFrom } from "../lib/shareIntents";
import { ShareSheet } from "./ShareSheet";
import { Share } from "./Icons";

/** "Share link" on a deep dive or a theme: the server keeps a dated public teaser of it at /r/<token> (no account details in it), with its
 *  own preview picture (auto105: drawn by the server), then the link is copied and the share sheet offers WhatsApp and X (auto105). The link
 *  carries ?from=share, so visits from it are counted. Counted against the plan's share links a month; over the limit the page's own upgrade
 *  message shows (fail). Turned off from Account. */
export function ShareResearchButton({ kind, region, target, label }: { kind: "deep" | "theme"; region: Region; target: string; label: string }) {
  const { fail } = useApp();
  const [busy, setBusy] = useState(false);
  const [made, setMade] = useState<ShareMade | null>(null);
  const run = async () => {
    setBusy(true);
    try {
      const out: ShareMade = kind === "deep" ? await researchShareApi.deep(region, target) : await researchShareApi.theme(region, target);
      track("research shared", { kind, region, channel: "sheet" });
      setMade(out);
    } catch (e) { fail(e); } finally { setBusy(false); }
  };
  return (
    <>
      <button type="button" className="btn quiet sm" onClick={() => void run()} disabled={busy} data-testid="share-research"
        title={`A public link to a dated snapshot of ${label}: the headline facts and a way into StratLab`}>
        <Share size={16} /> {busy ? "Making the link…" : "Share link"}
      </button>
      {made && <ShareSheet url={withShareFrom(made.url)} text={`${made.title}: a dated snapshot from StratLab.`} kind={kind} onClose={() => setMade(null)} />}
    </>
  );
}
