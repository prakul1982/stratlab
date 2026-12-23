import tokens from "../../../lib/designTokens.json";
import { flatten, pickScene, sceneBox, sceneLabel, type Block, type SceneSet, type WidthClass } from "../docspec";
import { nativeKind } from "../../chart/web/model";
import { FRAMED, WebChart } from "../../chart/web/WebCharts";

const FAM = tokens.type.web_families;

/* web203 (owner, 21 Dec: "white screenshots everywhere", "not a photo"): a visual is a web chart drawn from the block's own data
 * (charts/WebCharts.tsx) in the site's colours, at its real width, with chart text of 11 to 13 px. A kind the web charts do not cover yet
 * falls back to the server's scene, and that too takes the site's colours (each of the deck's token colours is the site's variable of the
 * same name, so dark mode holds), sits on the card with no panel of its own, and is drawn at its own size (a point a pixel), never
 * stretched to the block's width. */
const SITE: Record<string, string> = {
  paper: "var(--paper)", paper2: "var(--paper-2)", card: "var(--card)", white: "var(--card)", missing: "var(--card)", ink: "var(--ink)", navy: "var(--ink)",
  ink2: "var(--ink-2)", muted: "var(--muted)", line: "var(--line)", line2: "var(--line-2)", chip: "var(--chip)", up: "var(--up)", down: "var(--down)",
  up_soft: "var(--up-soft)", down_soft: "var(--down-soft)", accent: "var(--orange)", accent_soft: "var(--orange-soft)", bar: "var(--series-1)",
  bar_soft: "var(--blue-soft)", rest: "var(--dash)", brand: "var(--up)",
};
const BY_HEX = new Map<string, string>();
for (const [k, v] of Object.entries(tokens.color as Record<string, string>)) if (SITE[k] && !BY_HEX.has(v.toUpperCase())) BY_HEX.set(v.toUpperCase(), SITE[k]);
(tokens.categorical as string[]).forEach((h, i) => { if (!BY_HEX.has(h.toUpperCase())) BY_HEX.set(h.toUpperCase(), `var(--wc-cat-${i + 1})`); });

/** A scene colour ("#1F4FB5" or "none") as the site's variable for that token, so it follows light and dark. */
export function siteColor(c: string | undefined): string | undefined {
  if (!c || c === "none" || !c.startsWith("#")) return c;
  return BY_HEX.get(c.slice(1).toUpperCase()) ?? c;
}

export function VisualBlock({ block, scenes, cls, region, money, note }: { block: Block; scenes?: SceneSet | null; cls: WidthClass; region?: string; money?: string; note?: string }) {
  const sc = pickScene(scenes, cls);
  const native = nativeKind(block);
  if (native) {
    return (
      <figure className="te-visual" data-scene={block.id} data-native={native}>
        {block.title && native !== "kpi_tiles" && !FRAMED.has(native) && <h3 className="te-block-title">{block.title}</h3>}
        <WebChart kind={native} block={block} scene={sc} region={region} money={money} />
        {(block.how_to_read || block.excluded_note || note || (sc?.dropped ?? []).length > 0) && (
          <figcaption className="k-note">
            {block.how_to_read && <>{block.how_to_read} </>}
            {(sc?.dropped ?? []).length > 0 && <>Not shown: {(sc?.dropped ?? []).map((d) => `${d.member} (${d.why})`).join("; ")}. </>}
            {block.excluded_note}
            {note && <>{block.excluded_note ? " " : ""}{note}</>}
          </figcaption>
        )}
      </figure>
    );
  }
  if (!sc) return null;
  const box = sceneBox(sc);
  const prims = flatten(sc, tokens.type.line_height);
  const label = sceneLabel(sc, block);
  return (
    <figure className="te-visual" data-scene={sc.id || block.id} data-class={cls} data-fallback="">
      <div className="te-visual-art">
        <svg viewBox={`0 0 ${box.w} ${box.h}`} width={box.w} height={box.h} role="img" aria-label={label || undefined}>
          {prims.map((p, i) => {
            switch (p.t) {
              case "rect": return <rect key={i} x={p.x} y={p.y} width={p.w} height={p.h} fill={siteColor(p.fill)} rx={p.rx} stroke={siteColor(p.stroke)} strokeWidth={p.strokeW}>{p.tip && <title>{p.tip}</title>}</rect>;
              case "line": return <line key={i} x1={p.x1} y1={p.y1} x2={p.x2} y2={p.y2} stroke={siteColor(p.stroke)} strokeWidth={p.width} strokeDasharray={p.dash} />;
              case "poly": return <polygon key={i} points={p.points} fill={siteColor(p.fill)} />;
              case "circle": return <circle key={i} cx={p.cx} cy={p.cy} r={p.r} fill={siteColor(p.fill)} stroke={siteColor(p.stroke)}>{p.tip && <title>{p.tip}</title>}</circle>;
              default: return <text key={i} x={p.x} y={p.y} fontSize={p.size} fontFamily={FAM.sans} fontWeight={p.bold || p.head ? 600 : undefined}
                fill={siteColor(p.fill)} textAnchor={p.anchor}>{p.text}</text>;
            }
          })}
        </svg>
      </div>
      {(block.how_to_read || block.excluded_note || (sc.dropped ?? []).length > 0) && (
        <figcaption className="k-note">
          {block.how_to_read && !sc.how_to_read && <>{block.how_to_read} </>}
          {(sc.dropped ?? []).length > 0 && <>Not shown: {(sc.dropped ?? []).map((d) => `${d.member} (${d.why})`).join("; ")}. </>}
          {block.excluded_note}
        </figcaption>
      )}
    </figure>
  );
}
