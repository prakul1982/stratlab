import { Card, CardHead, usePhone } from "../kit";
import { blockHeadlineSpans, blockKey, blockRole, cellText, headlineSpans, sourceLine, spanOf, widthClass, type Block, type DocSection, type DocSpecWeb, type SceneSet, type WidthClass } from "./docspec";
import { Spans } from "./blocks/Spans";
import { TableBlock } from "./blocks/TableBlock";
import { ListBlock, TextBlock } from "./blocks/TextBlock";
import { TilesBlock } from "./blocks/TilesBlock";
import { VisualBlock } from "./blocks/VisualBlock";
import "./docspec.css";

/* The theme page from the server's web DocSpec (theme engine release 2): every section is a card, its headline the server's words and
 * figures, its blocks drawn by kind (a visual from its scene, tiles, a table, text). The page formats, counts and lays out nothing of its own:
 * the figures are the model's, printed as the analysis deck and the guide print them (gates/parity.py checks that on the server). */

function BlockView({ section, block, scenes, cls, region }: { section: DocSection; block: Block; scenes: Record<string, SceneSet>; cls: WidthClass; region?: string }) {
  const set = scenes[blockKey(section, block)];
  const role = blockRole(block, set);
  const body = role === "visual" ? <VisualBlock block={block} scenes={set} cls={cls} />
    : role === "tiles" ? <TilesBlock block={block} />
    : role === "table" ? <TableBlock block={block} region={region} />
    : role === "text" ? <TextBlock block={block} region={region} />
    : <ListBlock block={block} />;
  const action = blockHeadlineSpans(block);
  return (
    <div className="te-block" data-span={spanOf(block)} data-kind={block.kind} data-role={role}>
      {action.length > 0 && <p className="te-action" data-testid="te-block-headline"><Spans spans={action} region={region} /></p>}
      {block.title && role !== "visual" && <h3 className="te-block-title">{block.title}</h3>}
      {body}
      {role !== "visual" && block.how_to_read && <p className="k-note">{block.how_to_read}</p>}
      {role !== "visual" && block.excluded_note && <p className="k-note">{block.excluded_note}</p>}
    </div>
  );
}

export function DocSpecView({ spec, scenes, region }: { spec: DocSpecWeb; scenes?: Record<string, SceneSet> | null; region?: string }) {
  const cls = widthClass(usePhone());
  const sc = scenes ?? {};
  const asOf = spec.header?.prices_as_of;
  const source = sourceLine(spec.header);
  return (
    <div className="te-page" data-testid="theme-v2" data-theme-id={spec.theme_id}>
      {asOf != null && <p className="k-note" data-testid="theme-v2-asof">Figures from the theme's model, prices to the {cellText(asOf)} close.</p>}
      {spec.sections.map((s) => {
        const head = headlineSpans(s);
        return (
          <Card key={s.id} id={`te-${s.id}`} label={s.title || s.id} testId={`te-section-${s.id}`}>
            {s.title && <CardHead title={s.title} />}
            {head.length > 0 && <p className="k-lede" data-testid="te-headline"><Spans spans={head} region={region} /></p>}
            <div className="te-blocks">
              {(s.blocks ?? []).map((b, i) => <BlockView key={b.id || `${b.kind}-${i}`} section={s} block={b} scenes={sc} cls={cls} region={region} />)}
            </div>
            <p className="te-source" data-testid="te-source">{source}</p>
          </Card>
        );
      })}
      {(spec.omitted ?? []).length > 0 && (
        <p className="k-note" data-testid="theme-v2-omitted">Not shown for this theme: {(spec.omitted ?? []).map((o) => `${o.title || o.section || o.id || ""}${o.why ? ` (${o.why})` : ""}`).join("; ")}.</p>
      )}
    </div>
  );
}
