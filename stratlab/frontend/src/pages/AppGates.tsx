import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { Card, CardHead, PageHeader, TitleNote } from "../components/kit";
import { BoxRow, OpenBoxes, type IconName, type Tint } from "../components/kit/blocks";
import { SetBox, SetBoxes } from "../components/SetBox";
import { WORDS, type WordGroup } from "../content/words";
import { useApp } from "../lib/app";
import { INTRO_SAVED, loadState, tourStand, TOURS, TOUR_IDS, type TourId } from "../lib/intro";
import { HOME_LINE, MINE_PAGES } from "../lib/minePages";
import { ALL_GROUPS, NAV, SPACE_LIST, type SpaceId } from "../lib/nav";
import { pageLook, SPACE_LOOK, type Look } from "../lib/pageLook";
import { MINE_NAME } from "../lib/spaces";
import { placeTrail } from "../lib/placeTrail";
import { openTour } from "../components/Onboarding";
import { openFeedback } from "../components/FeedbackOpen";
import { useDocTitle } from "../lib/title";
import { HELP_GROUPS, HELP_TOPICS } from "../lib/helpTopics";
import "./help.css";

/* The pages for someone who is signed in and asked for something they can't have, and Help. (The pages for a visitor, "Sign
 * in to see …" and "Page not found", are in Gate.tsx, which doesn't need the app's account code.) */

/** A page this account can't open (Admin for someone who isn't an admin): say so, rather than going home in silence. */
export function NoAccess({ what, email }: { what: string; email?: string | null }) {
  useDocTitle("No access");
  return (
    <div className="k-page gate">
      <PageHeader eyebrow="No access" title="You don't have access to this page"
        lede={`${what} ${/s$/.test(what) ? "are" : "is"} only for StratLab's team.${email ? ` You're signed in as ${email}.` : ""}`} />
      <div className="gate-actions">
        <Link className="btn" to="/">Go to My space</Link>
        <Link className="btn quiet" to="/contact">Contact us</Link>
      </div>
    </div>
  );
}

/** The four tours with how far each got, started or picked up here. */
const TOUR_LOOK: Record<TourId, Look> = { mine: ["compass", "blue"], trade: SPACE_LOOK.trade, invest: SPACE_LOOK.invest, money: SPACE_LOOK.money };
function Tours() {
  const { me } = useApp();
  const [, again] = useState(0);
  useEffect(() => { const f = () => again((n) => n + 1); window.addEventListener(INTRO_SAVED, f); return () => window.removeEventListener(INTRO_SAVED, f); }, []);
  const s = loadState(me?.id);
  return (
    <SetBoxes n={4} label="Tours" testId="help-tours">
      {TOUR_IDS.map((t) => {
        const { resume, seen, steps } = tourStand(s, t), name = TOURS[t].name, say = resume ? `Resume at step ${resume + 1}` : seen ? "Start again" : "Start";
        return (
          <SetBox key={t} icon={TOUR_LOOK[t][0]} tint={TOUR_LOOK[t][1]} name={name} line={`${steps} steps${resume ? `, stopped at ${resume + 1}` : seen ? ", seen" : ""}`}>
            <p>{TOURS[t].line}</p>
            <button type="button" className="btn quiet" aria-label={`${say}: ${name}`} onClick={() => openTour(t, resume)}>{say}</button>
          </SetBox>);
      })}
    </SetBoxes>);
}

/** Words or explanations, their names in bold over what they mean. */
const Terms = ({ list, testId }: { list: { key: string; name: string; text: string }[]; testId?: string }) =>
  <dl className="help-terms" data-testid={testId}>{list.map((w) => <div key={w.key}><dt>{w.name}</dt><dd>{w.text}</dd></div>)}</dl>;

interface Place { to: string; label: string; was?: string; where: string; words: string; look: Look }
/** Every page, by the space All features has it in: its name now, the name it had, and where the menu has it (IA-1: found by its old name or its new one). */
const PLACES: { id: "mine" | SpaceId; name: string; pages: Place[] }[] = [
  { id: "mine", name: MINE_NAME, pages: MINE_PAGES.map((p) => ({ to: p.to, label: p.label, where: MINE_NAME, words: `${p.line} ${p.words ?? ""}`, look: pageLook(p.to, "mine") })) },
  ...SPACE_LIST.map((s) => ({ id: s, name: NAV[s].label, pages: [
    { to: NAV[s].home, label: `${NAV[s].label} home`, where: NAV[s].label, words: HOME_LINE[s], look: SPACE_LOOK[s] },
    ...ALL_GROUPS.filter((x) => x.space === s).flatMap(({ group: g }) => g.pages.map((p) => ({ to: p.to, label: p.label, was: p.was, words: `${g.label} ${p.words}`, look: pageLook(p.to, s),
      where: placeTrail([NAV[s].label, ...(g.pages.length > 1 ? [g.label] : []), p.label]) })))] })),
];
const Pages = ({ list, label, testId }: { list: Place[]; label: string; testId?: string }) => (
  <div className="help-pages" role="group" aria-label={label} data-testid={testId}>
    {list.map((p) => <BoxRow key={`${p.where}:${p.to}`} testId="help-page" to={p.to} icon={p.look[0]} tint={p.look[1]} name={p.label} tags={p.was && <span className="help-was">was {p.was}</span>}>{p.where}</BoxRow>)}
  </div>);

const WORD_BOXES: { id: WordGroup; name: string; icon: IconName; tint: Tint }[] = [
  { id: "company", name: "A company", icon: "building", tint: "green" }, { id: "prices", name: "Prices and value", icon: "percent", tint: "blue" },
  { id: "chart", name: "Reading a chart", icon: "line", tint: "orange" }, { id: "test", name: "Testing an idea", icon: "candles", tint: "purple" },
  { id: "options", name: "Futures and options", icon: "layers", tint: "gold" }, { id: "tax", name: "Tax", icon: "doc", tint: "teal" }];
const TOPIC_LOOK: Look[] = [["pulse", "green"], ["shield", "orange"], ["book", "gold"], ["layers", "blue"], ["building", "purple"]];
const many = (n: number, one: string) => `${n} ${one}${n === 1 ? "" : "s"}`;
const askAll = () => window.dispatchEvent(new Event("stratlab:search"));

/** /help: one search over the pages, the words and every explanation StratLab has written (the (i) texts search also finds); the ways to reach a person; the tours; and each of the three
 * lists in boxes that open in place. Reached from the account menu and from search (DI-014). */
export function HelpPage() {
  const [q, setQ] = useState("");
  const t = q.trim().toLowerCase(), has = (...s: (string | undefined)[]) => s.join(" ").toLowerCase().includes(t);
  const [word, setWord] = useState<string | null>("words-company");
  const pages = t ? PLACES.flatMap((s) => s.pages).filter((p, i, all) => has(p.label, p.was, p.where, p.words) && all.findIndex((x) => x.to === p.to) === i) : [];
  const words = t ? WORDS.filter((w) => has(w.word, w.text)) : [], topics = t ? HELP_TOPICS.filter((h) => has(h.title, h.words, h.text)) : [];
  const found = [pages.length && many(pages.length, "page"), words.length && many(words.length, "word"), topics.length && many(topics.length, "explanation")].filter(Boolean).join(", ");
  return (
    // the page's own width, like every other page (LIVE1B-043: a 640px column pinned to the left with 40% of the screen empty)
    <div className="k-page">
      <PageHeader title="Help" lede="Find your way, see how each figure is worked out, or reach a person." />
      <div className="help-find">
        <input className="k-input" type="search" value={q} onChange={(e) => setQ(e.target.value)} placeholder="A page like Screener, or a word like drawdown" aria-label="Search help" />
        <button type="button" className="btn quiet" aria-label="Search all of StratLab" title="Companies, pages, these explanations and ideas to test, from any page" onClick={askAll}><span className="help-keys">Ctrl K</span><span className="help-tap">Search all</span></button>
      </div>
      <SetBoxes n={4} label="Reach us, or check" testId="help-quick">
        <BoxRow icon="flag" tint="orange" name="Report or suggest" onOpen={openFeedback}>Something broken, or an idea</BoxRow>
        <BoxRow icon="mail" tint="blue" name="Contact us" to="/contact">Questions reach a person</BoxRow>
        <BoxRow icon="check" tint="green" name="Connection check" to="/settings#check">If prices or the idea builder look stuck</BoxRow>
        {/* a page of the API (like the blog), so a plain link: when each dataset was last updated and is next due */}
        <BoxRow icon="calendar" tint="purple" name={<a className="help-out" href="/status">Data status</a>}>When each dataset was updated and is next due</BoxRow>
      </SetBoxes>
      {t ? (
        <Card label="What matches" testId="help-found">
          <CardHead title={<>What matches <TitleNote>{found || "nothing yet"}</TitleNote></>} actions={<button type="button" className="btn quiet" onClick={askAll}>Search all of StratLab</button>} />
          {!found && <p className="k-small k-muted">Nothing in Help matches that. Try a shorter word, or search all of StratLab.</p>}
          {pages.length > 0 && <Pages label="Pages" list={pages} />}
          {words.length + topics.length > 0 && <Terms list={[...words.map((w) => ({ key: w.word, name: w.word, text: w.text })), ...topics.map((h) => ({ key: h.key, name: h.title, text: h.text }))]} />}
        </Card>
      ) : <>
        <Card label="Take a tour">
          <CardHead title={<>Take a tour <TitleNote>a minute or two on the real pages</TitleNote></>} />
          <Tours />
        </Card>
        {/* Release 225: Help opened on page names; someone new to shares had nothing here */}
        <Card label="New to shares? The words, explained" id="words" testId="help-words">
          <CardHead title={<>New to shares? The words, explained <TitleNote>{WORDS.length} words</TitleNote></>} />
          <OpenBoxes label="Words by what they are about" min={210} open={word} onOpen={setWord} boxes={WORD_BOXES.map((b) => { const list = WORDS.filter((w) => w.group === b.id); return {
            id: `words-${b.id}`, icon: b.icon, tint: b.tint, name: b.name, what: many(list.length, "word"), body: () => <Terms testId="words" list={list.map((w) => ({ key: w.word, name: w.word, text: w.text }))} /> }; })} />
        </Card>
        <Card label="Explanations" testId="help-topics">
          <CardHead title={<>How things are worked out <TitleNote>{HELP_TOPICS.length} explanations</TitleNote></>} />
          <OpenBoxes label="Explanations by group" min={210} boxes={HELP_GROUPS.map(([g], i) => { const list = HELP_TOPICS.filter((h) => h.group === g); return {
            id: `how-${i + 1}`, icon: TOPIC_LOOK[i][0], tint: TOPIC_LOOK[i][1], name: g, what: `${list.length} explained`, body: () => <Terms testId="help-group" list={list.map((h) => ({ key: h.key, name: h.title, text: h.text }))} /> }; })} />
        </Card>
        <Card label="Where things are" testId="help-places">
          <CardHead title={<>Where things are <TitleNote>every page, with its old name if it moved</TitleNote></>} actions={<Link className="btn quiet" to="/features">All features</Link>}
            info="The menu has one entry for each kind of work; the pages that were entries of their own are its tabs, at the same addresses. A page that was renamed says the name it had." />
          <OpenBoxes label="Pages by space" min={210} boxes={PLACES.map((s) => ({ id: `where-${s.id}`, icon: SPACE_LOOK[s.id][0], tint: SPACE_LOOK[s.id][1], name: s.name, what: many(s.pages.length, "page"), body: () => <Pages label={`${s.name} pages`} list={s.pages} /> }))} />
        </Card>
      </>}
    </div>
  );
}
