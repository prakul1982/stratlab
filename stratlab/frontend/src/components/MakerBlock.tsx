import { useEffect, useState } from "react";
import { publicGet } from "../lib/http";

/* LIVE20B-010 (auto105): "Who makes StratLab" on the landing page and About: the maker's name and background as the owner typed them in Admin,
 * where to write (the server's REPLY_TO_EMAIL), a photo only once one is set, and one real usage figure from the server (shown only from its
 * floor up). Nothing is drawn while the name is empty. Loaded on its own (lazy), so the landing page's code stays inside its budget. */
type Maker = { name: string; background: string; photo: string | null; contact: string; usage: string | null };

export default function MakerBlock({ className = "" }: { className?: string }) {
  const [m, setM] = useState<Maker | null>(null);
  useEffect(() => {
    let live = true;
    publicGet<{ maker: Maker | null }>("/public/maker").then((r) => { if (live) setM(r.maker); }).catch(() => undefined);
    return () => { live = false; };
  }, []);
  if (!m?.name) return null;
  return (
    <section className={`maker stack g8 ${className}`} aria-labelledby="maker-h" data-testid="maker">
      <h2 id="maker-h" className="serif lp-h3">Who makes StratLab</h2>
      <div className="row g12">
        {m.photo && <img className="maker-photo" src={m.photo} alt="" width={64} height={64} loading="lazy" />}
        <div className="stack g4">
          <b data-testid="maker-name">{m.name}</b>
          {m.background && <p className="small muted">{m.background}</p>}
          <p className="small">Write to <a className="link" href={`mailto:${m.contact}`}>{m.contact}</a></p>
        </div>
      </div>
      {m.usage && <p className="small muted" data-testid="maker-usage">{m.usage}</p>}
    </section>
  );
}
