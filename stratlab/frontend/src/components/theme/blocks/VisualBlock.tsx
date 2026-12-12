import tokens from "../../../lib/designTokens.json";
import { flatten, pickScene, sceneBox, sceneLabel, type Block, type SceneSet, type WidthClass } from "../docspec";

const FAM = tokens.type.web_families;

/** A visual: the server's scene for the width class drawn as inline SVG, in points, as the server's own SVG renderer draws it (the same
 *  picture as the PDF). A bar or dot with a note shows it on hover (<title>). Under it, how to read it and the members it left out. */
export function VisualBlock({ block, scenes, cls }: { block: Block; scenes: SceneSet; cls: WidthClass }) {
  const sc = pickScene(scenes, cls);
  if (!sc) return null;
  const box = sceneBox(sc);
  const prims = flatten(sc, tokens.type.line_height);
  const label = sceneLabel(sc, block);
  return (
    <figure className="te-visual" data-scene={sc.id || block.id} data-class={cls}>
      <div className="te-visual-art">
        <svg viewBox={`0 0 ${box.w} ${box.h}`} role="img" aria-label={label || undefined}>
          {sc.bg && <rect x={0} y={0} width={box.w} height={box.h} fill={`#${sc.bg}`} />}
          {prims.map((p, i) => {
            switch (p.t) {
              case "rect": return <rect key={i} x={p.x} y={p.y} width={p.w} height={p.h} fill={p.fill} rx={p.rx} stroke={p.stroke} strokeWidth={p.strokeW}>{p.tip && <title>{p.tip}</title>}</rect>;
              case "line": return <line key={i} x1={p.x1} y1={p.y1} x2={p.x2} y2={p.y2} stroke={p.stroke} strokeWidth={p.width} strokeDasharray={p.dash} />;
              case "poly": return <polygon key={i} points={p.points} fill={p.fill} />;
              case "circle": return <circle key={i} cx={p.cx} cy={p.cy} r={p.r} fill={p.fill} stroke={p.stroke}>{p.tip && <title>{p.tip}</title>}</circle>;
              default: return <text key={i} x={p.x} y={p.y} fontSize={p.size} fontFamily={p.head ? FAM.serif : FAM.sans} fontWeight={p.bold || p.head ? 600 : undefined}
                fill={p.fill} textAnchor={p.anchor}>{p.text}</text>;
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
