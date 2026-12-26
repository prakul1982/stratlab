import { useCallback, useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { api } from "../../lib/api";
import { useApp } from "../../lib/app";
import { fmtDate, fmtDateTime, IST, safeHref } from "../../lib/format";
import { Card, CardHead, CheckField, ConfirmDialog, DataTable, EmptyState, Light, Skeleton, type Column } from "../../components/kit";
import { useAdmin } from "./AdminContext";
import { DAY_SHORT, LIMIT, RESULT, STATUS, connectWord, isPage, netState, pageSteps, type SocialNet, type SocialPost, type SocialState } from "./socialState";
export type { SocialNet, SocialPost, SocialState } from "./socialState";

/* Admin → Emails and posts → LinkedIn (social103, owner 28 Nov: "daily posting on X and LinkedIn fully automated; I have no time to post"): connect each account
 * (the network's own sign-in, done by the server: no token ever reaches this page), switch its posts on, see the next post and the last
 * ones, and send one now to test.
 * social104 (owner 2 Dec: "its posting on my personal ac … dont post from my ac"): LinkedIn posts only as the StratLab Company Page. Until
 * the page's own LinkedIn app is set up the card lists the steps; with several pages the owner picks StratLab's; the old personal sign-in
 * shows as not used for posting, with Disconnect. The next post shows with its image. */

function NetCard({ n, busy, act }: { n: SocialNet; busy: string | null; act: (key: string, fn: () => Promise<void>) => Promise<void> }) {
  const [ask, setAsk] = useState<"post" | "disconnect" | "legacy" | null>(null);
  const s = netState(n);
  const [cap, setCap] = useState(String(n.month?.cap ?? ""));
  const [days, setDays] = useState<number[]>(n.days ?? []);
  const [org, setOrg] = useState(n.page?.id ?? n.pages?.[0]?.id ?? "");
  useEffect(() => { setDays(n.days ?? []); }, [n.days]);
  const connect = () => act(`${n.key}-connect`, async () => {
    const { url } = await api<{ url: string }>(`/admin/social/${n.key}/connect`, { method: "POST" });
    window.location.assign(url);
  });
  const sameDays = days.length === (n.days ?? []).length && days.every((d) => (n.days ?? []).includes(d));
  const where = isPage(n) ? `the Company Page ${n.page?.name ?? "StratLab"}` : (n.account ?? "your account");
  return (
    <Card label={n.name}>
      <CardHead title={isPage(n) ? "LinkedIn: the StratLab page" : n.name} info={isPage(n)
        ? `Posts only as the StratLab Company Page, never your own profile: LinkedIn's Community Management API on a LinkedIn app of its own (scopes: ${n.scopes}). The server keeps the sign-in sealed and never shows it here.`
        : `Signs in as you with ${n.name}'s own page (scopes: ${n.scopes}); the server keeps the sign-in sealed and never shows it here.`} />
      <div className="k-stack" data-testid={`social-${n.key}`}>
        <p className="k-small"><Light state={s.state} word={s.word} /> {s.detail}</p>
        {isPage(n) && !n.configured && (
          <ol className="k-small adm-steps" data-testid="social-page-steps">{pageSteps(n.callback, n.vars).map((t, i) => <li key={i}>{t}</li>)}</ol>
        )}
        {isPage(n) && n.signed_in && (n.pages?.length ?? 0) > 1 && (
          <div className="k-row" data-testid="social-page-pick">
            <label className="k-small">Post as <select className="k-input sm" value={org} onChange={(e) => setOrg(e.target.value)}>
              {(n.pages ?? []).map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}</select></label>
            <button type="button" className="btn outline sm" disabled={busy !== null || !org || org === n.page?.id}
              onClick={() => { void act(`${n.key}-page`, async () => { await api(`/admin/social/linkedin/page`, { method: "PUT", body: { org } }); }); }}>Use this page</button>
          </div>
        )}
        <CheckField label={`Post on ${isPage(n) ? "the StratLab page" : n.name}, ${n.schedule ?? ""}`} checked={n.enabled} disabled={!n.connected || busy !== null}
          onChange={(on) => { void act(`${n.key}-switch`, async () => { await api(`/admin/social/${n.key}`, { method: "PUT", body: { enabled: on } }); }); }} />
        {n.days && (
          <div className="k-row" role="group" aria-label={`Days ${n.name} posts on`} data-testid={`social-days-${n.key}`}>
            {DAY_SHORT.map((d, i) => <CheckField key={d} label={d} checked={days.includes(i)} disabled={busy !== null}
              onChange={(on) => setDays((x) => (on ? [...x, i] : x.filter((y) => y !== i)).sort((a, b) => a - b))} />)}
            <button type="button" className="btn outline sm" disabled={busy !== null || !days.length || sameDays}
              onClick={() => { void act(`${n.key}-days`, async () => { await api(`/admin/social/${n.key}`, { method: "PUT", body: { days } }); }); }}>Save days</button>
          </div>
        )}
        <div className="k-row">
          <button type="button" className={`btn sm${n.connected ? " outline" : ""}`} disabled={!n.configured || busy !== null} onClick={() => { void connect(); }}>
            {n.connected || n.signed_in ? `Reconnect ${connectWord(n)}` : `Connect ${connectWord(n)}`}</button>
          <button type="button" className="btn outline sm" disabled={!n.connected || !n.next || busy !== null} onClick={() => setAsk("post")}>Post now</button>
          {(n.connected || n.signed_in) && <button type="button" className="btn quiet sm" disabled={busy !== null} onClick={() => setAsk("disconnect")}>Disconnect</button>}
        </div>
        {isPage(n) && n.legacy && (
          <div className="k-row" data-testid="social-legacy">
            <p className="k-small"><Light state="warn" word="Old personal sign-in — not used for posting" /> {n.legacy.name}
              {n.legacy.connected_at ? `, signed in ${fmtDate(n.legacy.connected_at, { tz: IST })}` : ""}. StratLab never posts with it.</p>
            <button type="button" className="btn quiet sm" disabled={busy !== null} onClick={() => setAsk("legacy")}>Disconnect</button>
          </div>
        )}
        {n.month && (
          <div className="k-stack k-tight" data-testid={`social-month-${n.key}`}>
            <p className="k-small">This month: <b>{n.month.posts}</b> post{n.month.posts === 1 ? "" : "s"}{n.month.replies ? ` and ${n.month.replies} repl${n.month.replies === 1 ? "y" : "ies"}` : ""},
              about <b>${n.month.cost_usd.toFixed(2)}</b>{n.month.usd_inr ? ` (₹${Math.round(n.month.cost_usd * n.month.usd_inr).toLocaleString("en-IN")})` : ""} at
              ${n.month.rates.link_post.toFixed(2)} a post with a link and ${n.month.rates.reply.toFixed(2)} a reply. Cap: {n.month.cap} a month.</p>
            {n.month.paused && <p className="k-small k-down" role="status">{n.month.paused}</p>}
            <div className="k-row">
              <label className="k-small">Posts a month before X pauses <input className="k-input sm adm-cap" type="number" min={0} max={200} value={cap} onChange={(e) => setCap(e.target.value)} /></label>
              <button type="button" className="btn outline sm" disabled={busy !== null || !/^\d+$/.test(cap) || Number(cap) === n.month.cap}
                onClick={() => { void act(`${n.key}-cap`, async () => { await api(`/admin/social/${n.key}`, { method: "PUT", body: { cap: Number(cap) } }); }); }}>Save cap</button>
            </div>
          </div>
        )}
        {n.configured && <p className="k-note k-muted">Address to register in the {isPage(n) ? "page's LinkedIn" : n.name} app: <span className="adm-mono adm-break">{n.callback}</span></p>}
        <div className="k-stack k-tight" data-testid={`social-next-${n.key}`}>
          <b className="k-small">Next post{n.next ? `: ${n.next.theme}, ${n.enabled ? n.next.at : "when switched on"}` : ""}</b>
          {n.next ? n.next.parts.map((p, i) => (
            <div key={i} className="adm-post">
              <p className="adm-post-t">{p}</p>
              {i === 0 && n.next!.image && <img className="adm-post-img" src={n.next!.image} width={1200} height={627} loading="lazy"
                alt={`The image that goes with the post: ${n.next!.theme}`} />}
              <span className="k-note k-muted">{n.next!.parts.length > 1 ? `Post ${i + 1} of ${n.next!.parts.length} · ` : ""}{p.length} of {LIMIT[n.key]} characters</span>
            </div>
          )) : <p className="k-small k-muted">{n.next_note ?? "No post to preview."}</p>}
        </div>
      </div>
      {ask === "post" && <ConfirmDialog title={`Post to ${isPage(n) ? "the StratLab page" : n.name} now?`} confirmLabel={`Post to ${isPage(n) ? "the page" : n.name}`} danger={false} busy={busy !== null}
        onClose={() => setAsk(null)} onConfirm={() => { setAsk(null); void act(`${n.key}-post`, async () => { await api(`/admin/social/${n.key}/post-now`, { method: "POST" }); }); }}>
        The next post ({n.next?.theme}) goes to {where} now, for real. The scheduled posts still go at their time.</ConfirmDialog>}
      {ask === "disconnect" && <ConfirmDialog title={`Disconnect ${connectWord(n)}?`} confirmLabel="Disconnect" busy={busy !== null}
        onClose={() => setAsk(null)} onConfirm={() => { setAsk(null); void act(`${n.key}-off`, async () => { await api(`/admin/social/${n.key}/disconnect`, { method: "POST" }); }); }}>
        StratLab forgets the sign-in and stops posting to {n.name}. To remove its access fully, remove the app in {n.name}'s own settings too.</ConfirmDialog>}
      {ask === "legacy" && <ConfirmDialog title="Disconnect the old personal sign-in?" confirmLabel="Disconnect" busy={busy !== null}
        onClose={() => setAsk(null)} onConfirm={() => { setAsk(null); void act(`${n.key}-legacy`, async () => { await api(`/admin/social/linkedin/legacy/disconnect`, { method: "POST" }); }); }}>
        StratLab forgets the personal LinkedIn sign-in made before (it hasn't been used to post since posting moved to the Company Page). To remove the old app's access fully, remove it in LinkedIn → Settings → Data privacy → Permitted services too.</ConfirmDialog>}
    </Card>
  );
}

export function SocialSection() {
  const { fail, notify } = useApp();
  const { reload } = useAdmin();
  const [v, setV] = useState<SocialState | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [params, setParams] = useSearchParams();
  const load = useCallback(async () => { try { setV(await api<SocialState>("/admin/social")); } catch (e) { fail(e); } }, [fail]);
  useEffect(() => { void load(); }, [load]);
  // back from X's or LinkedIn's sign-in page: say how it went, once
  useEffect(() => {
    const net = params.get("social"), result = params.get("result");
    if (!net || !result) return;
    notify(`${net === "x" ? "X" : "LinkedIn"} ${RESULT[result] ?? "sign-in finished."}`);
    setParams((p) => { p.delete("social"); p.delete("result"); return p; }, { replace: true });
  }, [params, setParams, notify]);
  const act = useCallback(async (key: string, fn: () => Promise<void>) => {
    setBusy(key);
    try { await fn(); } catch (e) { fail(e); } finally { setBusy(null); await load(); void reload(); }
  }, [fail, load, reload]);
  const cols: Column<SocialPost>[] = [
    { key: "at", header: "When", sortValue: (r) => r.at, cell: (r) => fmtDateTime(r.at, { zone: true, tz: IST }) },
    { key: "net", header: "Network", cell: (r) => `${r.name}${r.kind === "manual" ? " (test)" : ""}` },
    { key: "theme", header: "Theme", rowHeader: true, wrap: true, lead: true, cell: (r) => (
      <span className="k-stack k-tight"><span>{r.theme ?? "–"}{r.region ? <span className="k-note k-muted"> · {r.region === "IN" ? "India" : "US"}</span> : null}</span>
        {r.text && <span className="k-note k-muted adm-break">{r.text.length > 140 ? `${r.text.slice(0, 139)}…` : r.text}</span>}</span>) },
    { key: "status", header: "Status", sortValue: (r) => STATUS[r.status]?.word ?? r.status, wrap: true, cell: (r) => (
      <span className="k-stack k-tight"><Light state={STATUS[r.status]?.state ?? "warn"} word={STATUS[r.status]?.word ?? r.status} />
        {r.error && <span className="k-note adm-break">{r.error}{r.attempts > 1 ? ` (tried ${r.attempts} times)` : ""}</span>}</span>) },
    { key: "link", header: "Link", sortable: false, cell: (r) => r.url ? <a className="link" href={safeHref(r.url)} target="_blank" rel="noopener noreferrer">Open post ↗</a>
      : r.link ? <a className="link" href={safeHref(r.link)} target="_blank" rel="noopener noreferrer">Theme page ↗</a> : "–" },
  ];
  if (!v) return <Card label="Social"><Skeleton label="Loading Social" lines={4} /></Card>;
  return (
    <div className="k-stack">
      {!v.vault_ready && <p className="k-small k-down" role="alert">CONNECT_SECRET_KEY isn't set on the server, so no sign-in can be stored: add it in Railway → Variables first.</p>}
      {v.offline && <p className="k-small k-muted" role="status">This server is a test copy: it never calls X or LinkedIn.</p>}
      <div className="adm-social">
        {v.networks.map((n) => <NetCard key={n.key} n={n} busy={busy} act={act} />)}
      </div>
      <Card label="Last posts">
        <CardHead title={`Last posts (${v.posts.length})`} info="The last 20 posts, newest first: scheduled ones and tests sent with Post now. A post the network refused is tried once more 15 minutes later; one cut off without an answer is never sent again by itself, as it may have gone out." />
        {v.posts.length ? <DataTable label="Last posts" rows={v.posts} rowKey={(r) => r.id} columns={cols} stack />
          : <EmptyState title="Nothing posted yet">Posts show here once a network is connected and switched on, or after Post now.</EmptyState>}
      </Card>
    </div>
  );
}
