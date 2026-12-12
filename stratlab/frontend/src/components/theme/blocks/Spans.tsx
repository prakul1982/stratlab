import { Link } from "react-router-dom";
import type { Span } from "../docspec";

/** A line of the server's words and figures: a figure is a span naming its model id (data-ref), printed exactly as sent; a company's name
 *  links to its page. */
export function Spans({ spans, region }: { spans: Span[]; region?: string }) {
  return (
    <>
      {spans.map((s, i) => s.ref ? <span key={i} className="te-num" data-ref={s.ref}>{s.text}</span>
        : s.name && region ? <Link key={i} className="link" to={`/research/${region}/${encodeURIComponent(s.name)}`}>{s.text}</Link>
        : <span key={i}>{s.text}</span>)}
    </>
  );
}
