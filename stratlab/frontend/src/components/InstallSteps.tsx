import { useState } from "react";
import type { IconName, Tint } from "./kit/blocks";
import { SetBox, SetBoxes } from "./SetBox";
import "./getapp.css";

/** How to put StratLab on a home screen, a box a device, the reader's own first.
 * Pure (no account code), so the signed-out /app shows it too (DI-029: only Chrome's step was given, none for an iPhone, and
 * a visitor on /app was told to sign in first). */
export function InstallSteps({ ios, phone }: { ios: boolean; phone: boolean }) {
  const box = (id: string, name: string, where: string, icon: IconName, tint: Tint, steps: string[]) => (
    <SetBox key={id} icon={icon} tint={tint} name={name} line={where} testId={`install-${id}`}><ol className="app-steps">{steps.map((s) => <li key={s}>{s}</li>)}</ol></SetBox>);
  const android = box("android", "Android", "in Chrome", "play", "green", ["Open the browser menu", "Choose Install app, or Add to Home screen"]);
  const iphone = box("iphone", "iPhone or iPad", "in Safari", "upload", "blue", ["Tap Share, the square with an arrow", "Choose Add to Home Screen, then Add"]);
  const computer = box("computer", "Computer", "in Chrome or Edge", "grid", "purple", ["Open the browser menu", "Choose Install app"]);
  return <SetBoxes n={3} label="Pick your device" testId="install-steps">{ios ? [iphone, android, computer] : phone ? [android, iphone, computer] : [android, iphone, computer]}</SetBoxes>;
}

/** On a computer, the way to get this page onto the phone. */
export function AppLink() {
  const [copied, setCopied] = useState(false);
  const url = typeof location !== "undefined" ? `${location.origin}/app` : "/app";
  const copy = async () => {
    try { await navigator.clipboard.writeText(url); setCopied(true); } catch { setCopied(false); }
  };
  return (
    <div className="app-link"><span>Or open this on your phone</span>
      <div className="set-line"><code className="k-address">{url}</code><button type="button" className="btn quiet" onClick={() => void copy()}>{copied ? "Link copied" : "Copy the link"}</button></div>
    </div>);
}

/** A phone or a tablet (a touch screen), not a laptop. */
export const onPhone = () => { try { return matchMedia("(hover: none) and (pointer: coarse)").matches; } catch { return false; } };
