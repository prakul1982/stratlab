import { useEffect, useState } from "react";
import { Modal } from "./ui";
import { track } from "../lib/analytics";
import { whatsappUrl, xUrl } from "../lib/shareIntents";

/** auto105 (loop 2): a shared link's choices: copy it (done once as the sheet opens), WhatsApp, X. `url` already carries ?from=share. */
export function ShareSheet({ url, text, kind, onClose }: { url: string; text: string; kind: string; onClose: () => void }) {
  const [copied, setCopied] = useState<boolean | null>(null);
  const copy = async () => {
    try { await navigator.clipboard.writeText(url); setCopied(true); } catch { setCopied(false); }
  };
  useEffect(() => { void copy(); }, [url]); // eslint-disable-line react-hooks/exhaustive-deps
  const went = (channel: string) => track("share link sent", { kind, channel });
  return (
    <Modal title="Share this link" onClose={onClose}>
      <div className="k-stack" data-testid="share-sheet">
        <p className="k-small k-muted">{copied ? "Link copied. " : copied === false ? "Copy the link below. " : ""}Anyone with it sees a dated snapshot and a free way to test their own idea; it shows as a preview card on WhatsApp, X and LinkedIn.</p>
        <input className="k-input" readOnly value={url} aria-label="The link" onFocus={(e) => e.target.select()} data-testid="share-url" />
        <div className="row wrap g12">
          <button type="button" className="btn" onClick={() => { void copy(); went("copy"); }}>{copied ? "Copied" : "Copy link"}</button>
          <a className="btn outline" href={whatsappUrl(url, text)} target="_blank" rel="noopener noreferrer" onClick={() => went("whatsapp")} data-testid="share-whatsapp">WhatsApp</a>
          <a className="btn outline" href={xUrl(url, text)} target="_blank" rel="noopener noreferrer" onClick={() => went("x")} data-testid="share-x">Post on X</a>
        </div>
      </div>
    </Modal>
  );
}
