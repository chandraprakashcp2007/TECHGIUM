// End-to-end check in a real browser (Edge or Chrome, Node 22+). No packages needed.
//   node tests/browser/ui.mjs http://127.0.0.1:8765 outdir [question.wav]
// The server must be in demo mode with an empty database: the first account becomes the administrator.
import { spawn } from "node:child_process";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";

const [, , base, out, audio] = process.argv;
fs.mkdirSync(out, { recursive: true });
const exe = [process.env.BROWSER_EXE, "C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe", "C:/Program Files/Google/Chrome/Application/chrome.exe", "/usr/bin/google-chrome", "/usr/bin/chromium"].find((p) => p && fs.existsSync(p));
const profile = fs.mkdtempSync(path.join(os.tmpdir(), "hh-ui-"));
const browser = spawn(exe, ["--headless=new", "--remote-debugging-port=0", `--user-data-dir=${profile}`, "--no-first-run", "--autoplay-policy=no-user-gesture-required", "--use-fake-ui-for-media-stream", "--use-fake-device-for-media-stream", "--enable-unsafe-swiftshader", ...(process.env.NO_3D ? ["--disable-3d-apis"] : []), ...(audio ? [`--use-file-for-fake-audio-capture=${path.resolve(audio)}`] : []), "about:blank"], { stdio: ["ignore", "ignore", "pipe"] });
let said = ""; browser.stderr.on("data", (d) => { said = (said + d).slice(-600); });
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const portFile = path.join(profile, "DevToolsActivePort");
for (let k = 0; !fs.existsSync(portFile); k++) { if (k > 300) { console.log(`FAIL browser did not start: ${exe} ${said.replaceAll("\n", " ")}`); browser.kill(); process.exit(1); } await sleep(100); }
await sleep(200);
const port = fs.readFileSync(portFile, "utf8").split("\n")[0];
const results = [], errors = [], outside = new Set();
const check = (name, ok, detail = "") => { results.push(ok); console.log(`${ok ? "ok  " : "FAIL"} ${name}${detail && !ok ? `: ${detail}` : ""}`); };

async function tab() {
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
const A11Y = `(() => { const bad = [], see = (e) => e.checkVisibility();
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
const type = (name, value) => `(() => { const e = document.querySelector('#panel [name="${name}"]'); e.value = ${JSON.stringify(value)}; e.dispatchEvent(new Event("input")); })()`;
const click = (text, scope = "body") => `(() => { const b = [...document.querySelectorAll('${scope} button, ${scope} a')].find((x) => x.textContent.trim() === ${JSON.stringify(text)} && x.checkVisibility()); if (!b) return false; b.click(); return true; })()`;
const has = (text, scope = "#main") => `document.querySelector('${scope}').textContent.includes(${JSON.stringify(text)})`;

try {
  const t = await tab();
  await t.size(1440, 900);
  const began = Date.now();
  await t.send("Page.navigate", { url: base });
  check("opening film starts", await t.until(`!document.getElementById("intro").hidden && !!document.querySelector("#stage canvas")`));
  console.log(`     film ready after ${Date.now() - began} ms`);
  for (const [name, wait] of [["film-1", 1500], ["film-2", 3500], ["film-3", 3500], ["film-4", 4200]]) { await sleep(wait); await t.shot(name); }
  check("film ends at the sign-in form", await t.until(`document.getElementById("intro").hidden && !!document.querySelector("#panel form")`, 20000));
  await sleep(600); await t.shot("sign-in");
  check("sign-in accessibility", !(await t.run(A11Y)).length, JSON.stringify(await t.run(A11Y)));
  await t.run(click("Replay opening film")); await sleep(300);
  check("skip works", await t.run(`(document.getElementById("skip").click(), document.getElementById("intro").hidden)`));

  // register, code, enter
  await t.run(click("Create an account"));
  for (const [k, v] of Object.entries({ username: "browser.test", password: "a-long-test-phrase", phone: "9876543210" })) await t.run(type(k, v));
  await t.run(`document.querySelector("#panel form").requestSubmit()`);
  check("demo code is shown and labelled", await t.until(`/^\\d{6}$/.test(document.getElementById("demo-code")?.textContent ?? "") && document.querySelector(".demo").textContent.includes("No SMS was sent")`));
  await t.shot("code");
  await t.run(type("code", "000000")); await t.run(`document.querySelector("#panel form").requestSubmit()`);
  check("wrong code is refused", await t.until(`!document.querySelector("#panel [role=alert]").hidden`));
  await t.run(`(() => { const e = document.querySelector('#panel [name="code"]'); e.value = document.getElementById("demo-code").textContent; document.querySelector("#panel form").requestSubmit(); })()`);
  check("signed in", await t.until(`!document.body.classList.contains("outside") && document.querySelectorAll("#main .card").length > 2`));

  // every page, wide and narrow
  const pages = await t.run(`[...document.querySelectorAll("#nav a")].map((a) => a.hash.slice(1))`);
  check("all 24 pages are in the menu", pages.length === 24, String(pages.length));
  for (const [label, w, hgt] of [["wide", 1440, 900], ["phone", 390, 844]]) {
    await t.size(w, hgt);
    for (const p of pages) {
      await t.run(`location.hash = "about:blank"; document.getElementById("main").replaceChildren(); location.hash = "${p}"`);
      const ready = await t.until(`document.querySelectorAll("#main > *").length > 0 && !document.getElementById("main").textContent.startsWith("Loading")`);
      await sleep(p === "twin" || p === "overview" ? 1800 : 250);
      const bad = await t.run(A11Y), over = await t.run("document.documentElement.scrollWidth - innerWidth"), broken = await t.run(has("This page cannot be shown"));
      check(`${label} ${p}`, ready && !broken && over <= 0 && !bad.length, JSON.stringify({ ready, broken, over, bad: bad.slice(0, 6) }));
      await t.shot(`${label}-${p}`);
    }
  }
  await t.size(1440, 900);

  // digital twin scenes
  await t.run(`location.hash = "twin"`); await t.until(`!!document.querySelector(".twin-stage canvas")`);
  for (const [name, text] of [["riding", "SIMULATED"], ["charging", ""], ["ageing", ""], ["analysis", ""], ["exploded", "Current sensor"]]) {
    await t.run(`document.querySelector('[data-scene="${name}"]').click()`); await sleep(2600);
    if (text) check(`twin ${name} is labelled`, await t.run(has(text, ".twin")));
    await t.shot(`twin-${name}`);
  }
  await t.run(click("Free look")); const before = await t.run(`document.querySelector('[aria-pressed="true"][data-scene]').dataset.scene`);
  check("twin can be turned", (await t.run(click("Other side"))) && before === "exploded"); await sleep(400); await t.shot("twin-other-side");
  await t.run(`document.querySelector('[data-scene="interface"]').click()`);
  check("scene six leads into the dashboard", await t.until(`location.hash === "#overview"`, 8000));

  // a withheld prediction is withheld everywhere
  await t.send("Page.navigate", { url: `${base}/?family=F03&level=5#overview` });
  check("withheld wording", await t.until(has("Prediction withheld — insufficient reliable evidence.")));
  await t.shot("withheld");
  for (const p of ["health", "rul", "shield"]) { await t.run(`location.hash = "${p}"`); check(`withheld on ${p}`, await t.until(has("Prediction withheld — insufficient reliable evidence."))); }
  await t.run(`location.hash = "cause"`); await t.until(has("Simulated fault"));
  await t.until(click("Send to alerts")); await sleep(600);
  await t.run(`location.hash = "alerts"`);
  check("alert shows Tamil audio and origin", await t.until(`${has("Simulated fault")} && ${has("Play in Tamil")}`));
  await t.shot("alert");

  // assistant
  await t.run(`location.hash = "halo"`); await t.until(`!!document.querySelector(".ask input")`);
  await t.run(`(() => { document.querySelector(".ask input").value = "என் பேட்டரி health இப்போ எப்படி இருக்கு?"; document.querySelector(".ask").requestSubmit(); })()`);
  check("Tamil question gets a Tamil answer that abstains", await t.until(`[...document.querySelectorAll(".bubble.halo")].at(-1)?.textContent.includes("நிறுத்தி வைக்கப்பட்டுள்ளது")`));
  await t.shot("chat");
  if (audio) {
    await t.run(`document.querySelector(".ask select").value = "ta"`);
    const count = await t.run(`document.querySelectorAll(".bubble.user").length`);
    await t.run(click("Speak", ".ask")); await sleep(5500); await t.run(click("Stop", ".ask"));
    check("spoken question is understood", await t.until(`document.querySelectorAll(".bubble.halo").length > ${count}`, 40000));
    console.log("     heard:", await t.run(`[...document.querySelectorAll(".bubble.user p")].at(-1).textContent`));
    await t.shot("spoken");
    await t.run(`location.hash = "voice"`); await t.until(has("Record a voice note"));
    await t.run(click("Record a voice note", "#main")); await sleep(1500); await t.run(click("Stop recording", "#main"));
    check("voice note recorded, playable, deletable", await t.until(`${has("Play")} && ${has("Delete")}`));
    await t.run(click("Delete", "#main")); check("voice note deleted", await t.until(has("No notes yet.")));
  }

  // live mock with an injected fault
  await t.run(`location.hash = "live"`); await t.until(click("Start mock bench"));
  check("mock bench runs", await t.until(has("Signal checks pass"), 30000));
  await t.run(click("Dropout", "#main")); check("injected fault is seen", await t.until(has("Missing values"), 20000)); await t.shot("live-fault");
  await t.run(click("Stop", "#main"));

  // reduced motion and light theme
  await t.send("Emulation.setEmulatedMedia", { features: [{ name: "prefers-reduced-motion", value: "reduce" }] });
  await t.run(click("Sign out"));
  check("signed out", await t.until(`document.body.classList.contains("outside") && !!document.querySelector("#panel form")`));
  await t.run(`sessionStorage.clear()`); await t.send("Page.navigate", { url: `${base}/?theme=light` }); await sleep(1500);
  check("no film with reduced motion", await t.run(`document.getElementById("intro").hidden && !!document.querySelector("#panel form")`));
  await t.size(390, 844); await sleep(800); await t.shot("phone-sign-in");
  check("phone sign-in fits", (await t.run("document.documentElement.scrollWidth - innerWidth")) <= 0);
  check("no script or console errors", !errors.length, JSON.stringify([...new Set(errors)].slice(0, 8)));
  check("no request left this computer", !outside.size, [...outside].join(" "));
} catch (e) { check("run completed", false, e.stack); }
console.log(`${results.filter(Boolean).length} of ${results.length} checks passed`);
const v = await (await fetch(`http://127.0.0.1:${port}/json/version`)).json(), b = new WebSocket(v.webSocketDebuggerUrl);
b.onopen = () => { b.send(JSON.stringify({ id: 1, method: "Browser.close" })); setTimeout(() => process.exit(results.every(Boolean) ? 0 : 1), 500); };
