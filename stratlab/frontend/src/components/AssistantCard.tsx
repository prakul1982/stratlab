import { useEffect, useState } from "react";
import { api, CFG } from "../lib/api";
import { mcpEndpoint } from "../lib/mcp";
import { useApp } from "../lib/app";
import { ago, dateOnly, fmtDateTime, localTz } from "../lib/format";
import { Earlier } from "./Earlier";
import { Card, CardHead, ConfirmDialog, ErrorState, Field, PlanNote, Skeleton, TitleNote } from "./kit";
import { EmptyBox, OpenBoxes, Tag, type IconName, type Tint } from "./kit/blocks";
import { ChoiceBoxes, LineRow, LineRows, SetBox, SetBoxes, StandLine } from "./SetBox";
import "./assistant.css";

type Key = { id: string; name: string; paper: boolean; hint: string; created_at: string; last_used_at: string | null; revoked_at: string | null };
type Entry = { at: string; key_id: string; key: string; tool: string; args: string; result: "ok" | "error" | "refused" | "rate_limited"; detail: string; ms: number };
export type AssistantPage = {
  /** plan: the plan the feature is on; your_plan: the plan this page is seen on (View as included) */
  allowed: boolean; plan: string; your_plan?: string; endpoint: string; keys: Key[]; max_keys: number; log: Entry[];
  tools: { name: string; title: string; paper: boolean }[];
  limits: { per_minute: number; per_day: number; paper_per_hour: number; scans_per_hour: number };
};

const RESULT: Record<Entry["result"], [string, Tint]> = {
  ok: ["Done", "green"], error: ["Couldn't", "orange"], refused: ["Refused", "red"], rate_limited: ["Too many", "orange"],
};
/** A tool's icon, by what it reads or does. */
const LOOK: [RegExp, IconName, Tint][] = [[/scan/, "bolt", "purple"], [/watchlist/, "book", "gold"], [/holdings/, "list", "blue"], [/company/, "building", "green"], [/alerts/, "bell", "orange"]];
const lookOf = (tool: string): [IconName, Tint] => { const l = LOOK.find(([re]) => re.test(tool)); return l ? [l[1], l[2]] : ["candles", "grey"]; };
const SHOWN = 15;    // log lines before the rest fold away
const NAME_ID = "assistant-key-name";

/** Copies a text and says so on its own button. */
function CopyButton({ text, label }: { text: string; label: string }) {
  const [done, setDone] = useState(false);
  const copy = async () => {
    try { await navigator.clipboard.writeText(text); setDone(true); setTimeout(() => setDone(false), 1500); } catch { /* shown to copy by hand */ }
  };
  return <button type="button" className="btn quiet" onClick={() => void copy()}>{done ? "Copied" : label}</button>;
}

/** The setup for each assistant, a box each, with the user's endpoint (and the new key, while it's on screen). */
export function SetupGuide({ endpoint, token }: { endpoint: string; token?: string }) {
  const [open, setOpen] = useState<string | null>("claude-code");
  const key = token ?? "slm_YOUR_KEY";
  const claudeCode = `claude mcp add --transport http stratlab ${endpoint} \\\n  --header "Authorization: Bearer ${key}"`;
  const desktop = JSON.stringify({ mcpServers: { stratlab: { command: "npx", args: ["mcp-remote", endpoint, "--header", "Authorization:${STRATLAB_AUTH}"],
    env: { STRATLAB_AUTH: `Bearer ${key}` } } } }, null, 2);
  const openai = `tools=[{\n  "type": "mcp",\n  "server_label": "stratlab",\n  "server_url": "${endpoint}",\n  "headers": {"Authorization": "Bearer ${key}"},\n  "require_approval": "always"\n}]`;
  const steps = (how: string, text: string, label: string) => () => (
    <>
      <div className="as-head"><b>{how}</b><CopyButton text={endpoint} label="Copy server address" /><CopyButton text={text} label={`Copy ${label.toLowerCase()}`} /></div>
      <pre className="k-code" aria-label={label} tabIndex={0}>{text}</pre>
      <p className="k-small k-muted">{token ? "Your new key is filled in. Copy it now: it is shown only once." : "Your key is filled in here when you make one. Copy it then: it is shown only once."} Server address: <code className="as-addr">{endpoint}</code></p>
    </>);
  return (
    <>
      <OpenBoxes label="Set up an assistant" min={260} open={open} onOpen={setOpen} boxes={[
        { id: "claude-code", icon: "chip", tint: "blue", name: "Claude Code", what: "One command in a terminal", body: steps("Run this in a terminal", claudeCode, "Command") },
        { id: "claude-desktop", icon: "layers", tint: "orange", name: "Claude Desktop", what: "A few lines in its settings file", body: steps("Settings → Developer → Edit Config, add this to claude_desktop_config.json, and restart Claude. Needs Node.js.", desktop, "Config") },
        { id: "chatgpt", icon: "globe", tint: "green", name: "ChatGPT", what: "Through the OpenAI API", body: steps("In a Responses API request, add StratLab as a remote MCP tool with your key as a header", openai, "Tool") },
      ]} />
      <p className="k-small k-muted">The Claude and ChatGPT apps' own connector screens sign in with OAuth, which StratLab doesn't offer yet: use one of the ways above. Any other assistant that can send a header to a Streamable HTTP MCP server works the same way.</p>
    </>
  );
}

/** The /assistant page's cards: keys for Claude or ChatGPT, how to set them up, and every tool call they made. Pro. */
export function AssistantCards() {
  const { fail, notify } = useApp();
  const [p, setP] = useState<AssistantPage | null>(null);
  const [name, setName] = useState("");
  const [paper, setPaper] = useState(false);
  const [made, setMade] = useState<{ token: string; name: string } | null>(null);
  const [busy, setBusy] = useState(false);
  const [asking, setAsking] = useState<Key | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [tries, setTries] = useState(0);
  useEffect(() => {
    let live = true;
    setError(null);
    api<AssistantPage>("/me/assistant").then((x) => live && setP(x)).catch((e) => { if (!live) return; setError((e as Error).message); fail(e); });
    return () => { live = false; };
  }, [fail, tries]);

  const [nameMissing, setNameMissing] = useState(false);
  const create = async () => {
    if (!name.trim()) { setNameMissing(true); document.getElementById(NAME_ID)?.focus(); return; }   // a key needs a name to tell it apart
    setNameMissing(false);
    setBusy(true);
    try {
      const r = await api<AssistantPage & { token: string; key: Key }>("/me/assistant/keys", { method: "POST", body: { name: name.trim(), paper } });
      setP(r); setMade({ token: r.token, name: r.key.name }); setName(""); setPaper(false);
    } catch (e) { fail(e); } finally { setBusy(false); }
  };
  const revoke = async () => {
    if (!asking) return;
    setBusy(true);
    try { setP(await api<AssistantPage>(`/me/assistant/keys/${asking.id}`, { method: "DELETE" })); notify("Key revoked."); setAsking(null); } catch (e) { fail(e); } finally { setBusy(false); }
  };

  if (!p && error) return <ErrorState title="Your assistants couldn't be read" action={{ label: "Try again", onClick: () => setTries((n) => n + 1) }}>{error}</ErrorState>;
  if (!p) return <Card label="Your assistants"><Skeleton label="Loading your assistants" /></Card>;
  // the plan the page is seen on (View as included), never the feature's own plan read as the reader's (R6O-005)
  if (!p.allowed) return <PlanNote>Connecting an AI assistant is on the {p.plan} plan.{p.your_plan ? ` You are on the ${p.your_plan} plan.` : ""}</PlanNote>;

  const endpoint = mcpEndpoint(CFG.API_BASE, location.origin, p.endpoint);
  const live = p.keys.filter((k) => !k.revoked_at);
  const gone = p.keys.filter((k) => k.revoked_at);
  const row = (k: Key) => (
    <SetBox key={k.id} icon="key" tint={k.revoked_at ? "grey" : k.paper ? "orange" : "blue"} testId="assistant-key"
      name={<>{k.name} <span className="k-mono k-muted k-small">…{k.hint}</span> <Tag tint={k.paper ? "orange" : "blue"}>{k.paper ? "Reads, paper orders" : "Reads"}</Tag></>}
      line={`Made ${dateOnly(k.created_at)}, ${k.revoked_at ? `revoked ${dateOnly(k.revoked_at)}` : k.last_used_at ? `last used ${ago(k.last_used_at)}` : "not used yet"}`}
      tag={!k.revoked_at && <button type="button" className="btn quiet danger" aria-label={`Revoke ${k.name}`} onClick={() => setAsking(k)}>Revoke</button>} />
  );
  const title = (tool: string) => p.tools.find((t) => t.name === tool)?.title ?? tool;
  const line = (e: Entry, i: number) => {
    const [icon, tint] = lookOf(e.tool), [word, tone] = RESULT[e.result] ?? [e.result, "grey"];
    return (
      <LineRow key={`${e.at}-${i}`} testId="assistant-call" icon={icon} tint={tint} name={title(e.tool)} line={[e.args, e.detail].filter(Boolean).join(" · ") || undefined}>
        <span className="as-by">{e.key}</span><span className="as-at">{fmtDateTime(e.at, { year: false, tz: localTz() })}</span><Tag tint={tone}>{word}</Tag>
      </LineRow>);
  };
  const full = live.length >= p.max_keys;

  return (
    <>
      {made && (
        <Card label="Your new key" className="as-new">
          <CardHead title={<>Your new key for {made.name} <TitleNote>copy it now</TitleNote></>} actions={<><CopyButton text={made.token} label="Copy key" /><button type="button" className="btn" onClick={() => setMade(null)}>Done</button></>} />
          <div role="status"><pre className="k-code" aria-label="Key" tabIndex={0}>{made.token}</pre></div>
          <p className="k-small k-muted">StratLab keeps only a fingerprint of it and can't show it again. Until you press Done it is filled in the steps under Set it up.</p>
        </Card>
      )}
      {/* side by side once there are keys enough to fill a card beside the form; with none or one, one under the other */}
      <div className={live.length > 1 ? "k-two" : "as-stack"}>
        <Card label="Make a key">
          <CardHead title={<>Make a key <TitleNote>one for each assistant</TitleNote></>} />
          {!full ? (
            <form className="as-form" aria-label="Make a key" onSubmit={(e) => { e.preventDefault(); void create(); }}>
              <Field id={NAME_ID} label="Name of the assistant" value={name} maxLength={40} placeholder="Claude on my laptop" aria-required="true"
                aria-invalid={nameMissing || undefined} aria-describedby={nameMissing ? `${NAME_ID}-need` : undefined}
                onChange={(e) => { setName(e.target.value); if (e.target.value.trim()) setNameMissing(false); }} />
              {nameMissing && <p className="k-small k-warn-text" id={`${NAME_ID}-need`} role="alert">Name the key after the assistant that will use it, like "Claude on my laptop".</p>}
              <span className="as-k">What it may do</span>
              <ChoiceBoxes label="What it may do" look="row" n={1} value={paper ? "paper" : "read"} onChange={(v) => setPaper(v === "paper")} options={[
                { value: "read", name: "Only read", line: "It can look, and change nothing", icon: "doc", tint: "blue" },
                { value: "paper", name: "Read, and place paper orders", line: "It can open and close positions in your own running paper sessions (simulated, no money)", icon: "candles", tint: "orange" }]} />
              <button type="submit" className="btn" disabled={busy}>{busy ? "Making…" : "Make a key"}</button>
            </form>
          ) : <EmptyBox icon="key" tint="grey" name={`You have ${p.max_keys} keys, the most at a time`}>Revoke one to make another.</EmptyBox>}
        </Card>
        <Card label="Your assistants">
          <CardHead title={<>Your assistants <TitleNote>{live.length ? `${live.length} ${live.length === 1 ? "key" : "keys"}` : "none yet"}</TitleNote></>} info="Make one key for each assistant, so you can revoke one without the others." />
          {live.length ? <SetBoxes n={1}>{live.map(row)}</SetBoxes> : <EmptyBox icon="key" tint="blue" name="No keys yet">Make one for each assistant, so you can revoke one without the others.</EmptyBox>}
          <Earlier label="Revoked keys" count={gone.length}><SetBoxes n={1}>{gone.map(row)}</SetBoxes></Earlier>
          <p className="k-small k-muted">Revoke one and that assistant stops at once. The others carry on.</p>
        </Card>
      </div>

      <Card id="setup" label="Set it up">
        <CardHead title={<>Set it up <TitleNote>press the one you use</TitleNote></>} />
        <SetupGuide endpoint={endpoint} token={made?.token} />
      </Card>

      <Card label="What your assistants did">
        <CardHead title={<>What your assistants did <TitleNote>newest first</TitleNote></>} info={<>Every tool call, newest first. Up to {p.limits.per_minute} calls a minute and {p.limits.per_day.toLocaleString("en-IN")} a day per key; {p.limits.paper_per_hour} paper orders and {p.limits.scans_per_hour} scans an hour.</>} />
        {p.log.length ? <LineRows label="What your assistants did">{p.log.slice(0, SHOWN).map(line)}</LineRows> : <EmptyBox icon="list" tint="grey" name="Nothing yet">Each thing an assistant reads or does with your key is listed here.</EmptyBox>}
        <Earlier label="Earlier calls" count={Math.max(0, p.log.length - SHOWN)}><LineRows label="Earlier calls">{p.log.slice(SHOWN).map((e, i) => line(e, i + SHOWN))}</LineRows></Earlier>
      </Card>

      {asking && <ConfirmDialog title={`Revoke "${asking.name}"?`} confirmLabel="Revoke key" busy={busy} onConfirm={() => void revoke()} onClose={() => setAsking(null)}>
        Any assistant using it stops reaching StratLab at once.</ConfirmDialog>}
    </>
  );
}

const USES: [string, string, IconName, Tint][] = [["Watchlist", "the companies you watch", "book", "gold"], ["Holdings", "what you own", "list", "blue"], ["Company facts", "any listed company", "building", "green"],
  ["Watchlist scan", "what a scan finds", "bolt", "purple"], ["Alerts", "the ones you set", "bell", "orange"], ["Paper sessions", "with their P&L", "candles", "grey"]];
export const AssistantNotice = () => (
  <Card label="What it can use">
    <CardHead title={<>What it can use <TitleNote>facts only, never advice</TitleNote></>} info="Keys read only, unless you let one open and close positions in your own paper sessions. Facts only, not advice." />
    <SetBoxes n={6} small>{USES.map(([name, line, icon, tint]) => <SetBox key={name} tall icon={icon} tint={tint} name={name} line={line} />)}</SetBoxes>
    <StandLine icon="lock" tint="green">No key can place a real order with a broker. It only reads, unless you allow paper orders below.</StandLine>
  </Card>
);
