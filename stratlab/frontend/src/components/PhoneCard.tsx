import { useEffect, useState } from "react";
import { api } from "../lib/api";
import { useApp } from "../lib/app";
import { canInstall, disablePush, enablePush, install, installed, isIos, onInstallChange, pushOnHere, pushSupported } from "../lib/pwa";
import { Card, CardHead, TitleNote } from "./kit";
import { Tag } from "./kit/blocks";
import { AppLink, InstallSteps, onPhone } from "./InstallSteps";
import { planOf } from "../lib/plans";
import { LogoMark } from "./Logo";
import { SetBox, SetBoxes } from "./SetBox";

/** Put StratLab on the home screen and get trade alerts and the daily report as phone notifications. */
export function PhoneCard() {
  const { notify, fail, me } = useApp();
  const [, tick] = useState(0);
  const [on, setOn] = useState<boolean | null>(null);
  const [busy, setBusy] = useState(false);
  useEffect(() => onInstallChange(() => tick((x) => x + 1)), []);
  useEffect(() => { pushOnHere().then(setOn); }, []);
  const feats = me?.plan_info.features;

  const turnOn = async () => {
    setBusy(true);
    try {
      const problem = await enablePush();
      if (problem) notify(problem); else { setOn(true); notify("Notifications are on for this device."); }
    } catch (e) { fail(e); } finally { setBusy(false); }
  };
  const test = async () => {
    try {
      const r = await api<{ sent: number }>("/push/test", { method: "POST" });
      notify(r.sent ? "Test sent. It should appear in a few seconds." : "Nothing was sent: turn notifications off and on again on this device.");
    } catch (e) { fail(e); }
  };
  const turnOff = async () => {
    setBusy(true);
    try { await disablePush(); setOn(false); notify("Notifications are off for this device."); } catch (e) { fail(e); } finally { setBusy(false); }
  };

  const lock = (flag: "alerts" | "daily_report") => (feats?.[flag] === false ? `, on the ${planOf(flag) === "pro" ? "Pro" : "Basic"} plan` : "");
  const able = pushSupported() || isIos();
  return (
    <>
      <Card label="Install StratLab">
        <div className="app-hero">
          {/* a drawing of what it looks like, no one's own figures */}
          <div className="app-phone" aria-hidden="true"><p><b>StratLab</b> <span>now</span><br />Reliance Industries crossed ₹1,400</p><p><b>StratLab</b> <span>4:15 pm</span><br />Your daily report is ready</p>
            <div className="app-icons">{[0, 1, 2, 3, 4, 5, 6].map((i) => <i key={i} />)}<i><LogoMark size={18} /></i></div></div>
          <div>
            <h2>StratLab on your phone</h2>
            {/* no word of Telegram: Settings has no Telegram option to compare with (DI-029) */}
            <p>Its own icon and the full screen, with your alerts and the daily report as notifications. There is nothing to download from a store.</p>
            {installed() ? <><Tag tint="green">Installed</Tag><p>StratLab is installed on this device.</p></> : canInstall() && <button type="button" className="btn" onClick={() => void install()}>Install StratLab</button>}
            {!onPhone() && <AppLink />}
          </div>
        </div>
      </Card>
      {!installed() && <Card label="Put it on your home screen">
        <CardHead title={<>Put it on your home screen <TitleNote>pick your device</TitleNote></>} />
        <InstallSteps ios={isIos()} phone={onPhone()} />
      </Card>}
      <Card label="Notifications on this device">
        <CardHead title="Notifications on this device" actions={on == null ? undefined : <span data-testid="push-state"><Tag tint={on ? "green" : "grey"}>{on ? "On" : "Off"}</Tag></span>} />
        <SetBoxes n={3} label="What is sent">
          <SetBox icon="bell" tint="orange" name="Your alerts" line="When a stock does what you asked about" />
          <SetBox icon="candles" tint="blue" name="Paper trades" line={`A message for each one${lock("alerts")}`} />
          <SetBox icon="list" tint="green" name="The daily report" line={`After each close${lock("daily_report")}`} />
        </SetBoxes>
        <div className="app-note">
          {on ? <>
            <button type="button" className="btn outline" disabled={busy} onClick={() => void test()}>Send a test</button>
            <button type="button" className="btn quiet" disabled={busy} onClick={() => void turnOff()}>Turn off here</button>
          </> : <button type="button" className="btn" disabled={busy || !able} onClick={() => void turnOn()}>{busy ? "Turning on…" : "Turn on notifications"}</button>}
          <p className="k-small k-muted">{able ? "" : "This browser can't show notifications. "}Works in Chrome, Edge and Firefox. On an iPhone, put StratLab on the Home Screen first.</p>
        </div>
      </Card>
    </>
  );
}
