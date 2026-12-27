// Starts Edge or Chrome and drives it, for the browser tests. No packages needed (Node 22+).
import { spawn } from "node:child_process";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";

export const [, , base, out, audio] = process.argv;
fs.mkdirSync(out, { recursive: true });
const exe = [process.env.BROWSER_EXE, "C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe", "C:/Program Files/Google/Chrome/Application/chrome.exe", "/usr/bin/google-chrome", "/usr/bin/chromium"].find((p) => p && fs.existsSync(p));
const profile = fs.mkdtempSync(path.join(os.tmpdir(), "hh-ui-"));
const browser = spawn(exe, ["--headless=new", "--remote-debugging-port=0", `--user-data-dir=${profile}`, "--no-first-run", "--autoplay-policy=no-user-gesture-required", "--use-fake-ui-for-media-stream", "--use-fake-device-for-media-stream", "--enable-unsafe-swiftshader", ...(process.env.NO_3D ? ["--disable-3d-apis"] : []), ...(audio ? [`--use-file-for-fake-audio-capture=${path.resolve(audio)}`] : []), "about:blank"], { stdio: ["ignore", "ignore", "pipe"] });
let said = ""; browser.stderr.on("data", (d) => { said = (said + d).slice(-600); });
export const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const portFile = path.join(profile, "DevToolsActivePort");
for (let k = 0; !fs.existsSync(portFile); k++) { if (k > 300) { console.log(`FAIL browser did not start: ${exe} ${said.replaceAll("\n", " ")}`); browser.kill(); process.exit(1); } await sleep(100); }
await sleep(200);
const port = fs.readFileSync(portFile, "utf8").split("\n")[0];
const results = [];
export const errors = [], outside = new Set();
export const check = (name, ok, detail = "") => { results.push(ok); console.log(`${ok ? "ok  " : "FAIL"} ${name}${detail && !ok ? `: ${detail}` : ""}`); };

export async function tab() {
  const t = await (await fetch(`http://127.0.0.1:${port}/json/new?about:blank`, { method: "PUT" })).json();
  const ws = new WebSocket(t.webSocketDebuggerUrl); await new Promise((r) => { ws.onopen = r; });
  let id = 0; const waiting = {};
  ws.onmessage = (m) => {
    const d = JSON.parse(m.data);
    if (d.id) waiting[d.id](d.result ?? d);
    else if (d.method === "Runtime.exceptionThrown") errors.push(d.params.exceptionDetails.exception?.description ?? d.params.exceptionDetails.text);
    else if (d.method === "Log.entryAdded" && d.params.entry.level === "error" && !/401|403/.test(d.params.entry.text)) errors.push(`${d.params.entry.text} ${d.params.entry.url ?? ""}`);
    else if (d.method === "Network.requestWillBeSent" && !d.params.request.url.startsWith(base) && !/^(data|blob|about):/.test(d.params.request.url)) outside.add(d.params.request.url);
  };
  const send = (method, params = {}) => new Promise((r) => { waiting[++id] = r; ws.send(JSON.stringify({ id, method, params })); });
  for (const x of ["Runtime", "Log", "Page", "Network"]) await send(`${x}.enable`);
  const run = async (code) => { const r = await send("Runtime.evaluate", { expression: code, awaitPromise: true, returnByValue: true, userGesture: true }); if (r.exceptionDetails) throw new Error(r.exceptionDetails.exception?.description); return r.result?.value; };
  const until = async (code, ms = 15000) => { const end = Date.now() + ms; while (Date.now() < end) { try { if (await run(code)) return true; } catch { /* page still loading */ } await sleep(100); } return false; };
  const shot = async (name) => { const s = await send("Page.captureScreenshot", { format: "png" }); fs.writeFileSync(path.join(out, `${name}.png`), Buffer.from(s.data, "base64")); };
  const size = (width, height) => send("Emulation.setDeviceMetricsOverride", { width, height, deviceScaleFactor: 1, mobile: width < 600 });
  return { send, run, until, shot, size };
}
// Simple accessibility rules: names for controls, labels for inputs, one h1, no duplicate ids.
export const A11Y = `(() => { const bad = [], see = (e) => e.checkVisibility();
  for (const b of document.querySelectorAll("button, a[href]")) if (see(b) && !(b.textContent.trim() || b.getAttribute("aria-label"))) bad.push("no name: " + b.outerHTML.slice(0, 80));
  for (const i of document.querySelectorAll("input, select")) if (see(i) && !i.labels?.length && !i.getAttribute("aria-label")) bad.push("no label: " + i.outerHTML.slice(0, 80));
  for (const i of document.querySelectorAll("img:not([alt]), iframe:not([title]), svg[role=img]:not([aria-label])")) bad.push("no text: " + i.outerHTML.slice(0, 80));
  const ids = [...document.querySelectorAll("[id]")].map((e) => e.id); for (const x of new Set(ids)) if (ids.filter((y) => y === x).length > 1) bad.push("duplicate id " + x);
  const lum = (c) => { const v = c.map((x) => { x /= 255; return x <= 0.03928 ? x / 12.92 : ((x + 0.055) / 1.055) ** 2.4; }); return 0.2126 * v[0] + 0.7152 * v[1] + 0.0722 * v[2]; };
  const rgb = (t) => t.match(/^rgba?\\(([^)]+)\\)/)?.[1].split(",").map(Number);
  for (const e of document.querySelectorAll("#main *, #nav *, .door *")) { if (![...e.childNodes].some((n) => n.nodeType === 3 && n.textContent.trim()) || !see(e) || e.closest("svg, :disabled, .hero, .twin")) continue;
    let p = e, bg; while (p) { const c = rgb(getComputedStyle(p).backgroundColor); if (c && (c[3] ?? 1) === 1) { bg = c; break; } if (c && c[3] > 0) break; p = p.parentElement; } const fg = rgb(getComputedStyle(e).color); if (!bg || !fg) continue;
    const [a, b] = [lum(fg), lum(bg)].sort((x, y) => y - x), ratio = (a + 0.05) / (b + 0.05), big = parseFloat(getComputedStyle(e).fontSize) >= 24; if (ratio < (big ? 3 : 4.5)) bad.push("contrast " + ratio.toFixed(1) + ": " + e.textContent.slice(0, 40)); }
  return [...new Set(bad)]; })()`;
export const type = (name, value) => `(() => { const e = document.querySelector('#panel [name="${name}"]'); e.value = ${JSON.stringify(value)}; e.dispatchEvent(new Event("input")); })()`;
export const click = (text, scope = "body") => `(() => { const b = [...document.querySelectorAll('${scope} button, ${scope} a')].find((x) => x.textContent.trim() === ${JSON.stringify(text)} && x.checkVisibility()); if (!b) return false; b.click(); return true; })()`;
export const has = (text, scope = "#main") => `document.querySelector('${scope}').textContent.includes(${JSON.stringify(text)})`;

export async function finish() {
  console.log(`${results.filter(Boolean).length} of ${results.length} checks passed`);
  const v = await (await fetch(`http://127.0.0.1:${port}/json/version`)).json(), b = new WebSocket(v.webSocketDebuggerUrl);
  b.onopen = () => { b.send(JSON.stringify({ id: 1, method: "Browser.close" })); setTimeout(() => process.exit(results.every(Boolean) ? 0 : 1), 500); };
}
