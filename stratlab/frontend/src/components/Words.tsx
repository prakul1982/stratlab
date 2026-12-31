import { FIRST_WORDS } from "../content/words";

/** The first words a person new to shares meets, on Help signed in and signed out (Release 225). */
export function Words() {
  return (
    <dl className="words-list" data-testid="words">
      {FIRST_WORDS.map((w) => <div key={w.word}><dt>{w.word}</dt><dd>{w.text}</dd></div>)}
    </dl>
  );
}
