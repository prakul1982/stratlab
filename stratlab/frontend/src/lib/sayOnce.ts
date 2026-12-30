/** What the buttons of one row say under it, in the order they said it. */
export type Said = [button: string, words: string][];

/** Of the buttons that say the same words, the first to say them: the only one whose words are drawn. */
export const saysIt = (said: Said, me: string, words: string): boolean => {
  const first = said.find(([, w]) => w === words);
  return !first || first[0] === me;
};
