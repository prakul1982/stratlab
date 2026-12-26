import { useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { api } from "../../lib/api";
import { useApp } from "../../lib/app";
import { dateOnly, istToday } from "../../lib/format";
import { Card, FigureTable, Skeleton, StatusList, StatusRow } from "../../components/kit";
import { useAdmin } from "./AdminContext";
import { loginAt, services } from "./attention";

/** Admin → Data → Broker login: whether Indian data is connected, the two ways to log in, and what depends on it. */
export function BrokerPage() {
  const { fail, notify } = useApp();
  const { ov, reload } = useAdmin();
  const [kite, setKite] = useState<string | null>(null);
  const run = async (key: string, fn: () => Promise<void>) => { setKite(key); try { await fn(); } catch (e) { fail(e); } finally { setKite(null); } };
  const sv = ov?.server;
  const broker = services(ov).filter((s) => ["kite", "feed", "auto"].includes(s.key));     // the same lights as Home's
  const kiteLogin = () => run("kite", async () => {
    const { url } = await api<{ url: string }>("/admin/kite/login-url", { method: "POST" });
    window.open(url, "_blank", "noopener");
    notify("Broker login opened in a new tab. Come back and refresh when it says it's saved.");
  });
  // the morning alert's link (kite_auto.LOGIN_LINK): opens Zerodha's own login page in this tab, in one tap from the phone, unless
  // today's login already went through (an old notification tapped later)
  const [params, setParams] = useSearchParams();
  const fromAlert = params.get("kite") === "login";
  const loggedInToday = !!sv?.kite_ready && sv?.kite_token_day === istToday();
  useEffect(() => {
    if (!fromAlert || !sv) return;
    setParams((p) => { p.delete("kite"); return p; }, { replace: true });
    if (loggedInToday) { notify("Already logged in to the broker today: nothing to do."); return; }
    notify("Opening the broker's own sign-in page…");                  // LIVE1C-016: a blank wait, then Zerodha, with no word on why
    void run("kite", async () => {
      const { url } = await api<{ url: string }>("/admin/kite/login-url", { method: "POST" });
      window.location.assign(url);
    });
  }, [fromAlert, sv, loggedInToday]);    // eslint-disable-line react-hooks/exhaustive-deps
  const autoLogin = () => run("auto", async () => {
    const r = await api<{ ok: boolean; message: string }>("/admin/kite/auto-login-now", { method: "POST" });
    notify(r.message); await reload();
  });
  if (!sv) return <Card label="India broker data"><Skeleton label="Loading" lines={4} /></Card>;
  const rec = sv.option_recorder;
  return (
    <>
      <Card label="India broker data">
        <StatusList label="India broker data">{broker.map((s) => <StatusRow key={s.key} state={s.state} label={s.label} detail={s.fix ?? s.detail} />)}</StatusList>
        <div className="k-row">
          <button type="button" className={`btn sm${sv.kite_ready ? " outline" : ""}`} disabled={kite === "kite"} onClick={kiteLogin}>Log in to the broker</button>
          {sv.auto_login_configured && <button type="button" className="btn quiet sm" disabled={kite === "auto"} onClick={autoLogin}>{kite === "auto" ? "Logging in…" : "Run the automatic login now"}</button>}
        </div>
      </Card>
      <Card label="What it feeds">
        <FigureTable label="What it feeds" header="What" noteHeader="What it is" rows={[
          { key: "day", label: "Login is for", value: sv.kite_token_day ? dateOnly(sv.kite_token_day) : "–", note: "The broker ends every login early the next morning" },
          { key: "next", label: "Next automatic login", value: sv.auto_login_next ? loginAt(sv.auto_login_next) : "Not set up", note: "Before the market opens on each trading day" },
          { key: "live", label: "Paper trading sessions running", value: sv.live_sessions, note: "They wait for Indian prices when the login is missing" },
          ...(rec ? [{ key: "rec", label: "Option chains kept today", value: rec.enabled ? rec.today : "Off", note: rec.enabled ? `${rec.targets.join(", ")}, every ${rec.every_minutes} minutes in market hours${rec.last_error ? `. Last problem: ${rec.last_error}` : ""}` : "Recording is switched off" }] : [])]} />
      </Card>
    </>
  );
}
