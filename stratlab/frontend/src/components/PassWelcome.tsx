import { Link } from "react-router-dom";
import { dateOnly } from "../lib/format";
import type { Welcomed } from "../lib/passWelcome";
import { Dialog } from "./kit/Dialog";
import { LogoMark } from "./Logo";
import "./passwelcome.css";

const STARTS = [
  { to: "/research/themes", name: "Explore a theme", line: "Listed companies by where they sit in the value chain, with a deck to download." },
  { to: "/research", name: "Look up a company", line: "Its filings and calls read for you, and what management promised against what it delivered." },
  { to: "/research/compare", name: "Compare companies", line: "Two to four companies side by side, on the page or as a deck." },
];

/** The welcome after a private Pro link: who it is for, until when Pro is on, and three places to start. */
export function PassWelcome({ who, onClose }: { who: Welcomed; onClose: () => void }) {
  return (
    <Dialog title={who.label ? `Welcome, ${who.label}` : "Welcome to StratLab Pro"} onClose={onClose} startOnClose>
      <div className="pw" data-testid="pass-welcome">
        <p className="pw-on"><LogoMark size={40} /><span><b>StratLab Pro is on for this account</b><br />Until {dateOnly(who.until)}. No card needed.</span></p>
        <p className="pw-ask">Where would you like to start?</p>
        <ul className="pw-starts">
          {STARTS.map((s) => (
            <li key={s.to}><Link className="pw-start" to={s.to} onClick={onClose}><b>{s.name}</b><span>{s.line}</span></Link></li>
          ))}
        </ul>
      </div>
    </Dialog>
  );
}
