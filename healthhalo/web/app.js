// Start, navigation and the alert watcher.
import { hideTip } from "./charts.js";
import { $, api, h, pick, state, toast } from "./kit.js";
import * as pages from "./pages.js";
import { calm, closeStage, gate, playIntro } from "./session.js";
import * as talk from "./talk.js";
import * as views from "./views.js";

const GROUPS = {
  Battery: { overview: ["Overview", pages.overview], live: ["Live monitoring", views.live], health: ["Battery health", pages.health], rul: ["RUL prediction", pages.life], timeline: ["Battery history", pages.timeline], passport: ["LifeCycle Passport", pages.passport], twin: ["Digital twin", pages.twin] },
  Intelligence: { halo: ["HALO AI", talk.halo], voice: ["Voice notes", talk.voice], sensors: ["Sensor intelligence", views.faults], trust: ["TrustCore", pages.trustcore], adaptive: ["Adaptive Intelligence", pages.adaptive], shield: ["DecisionShield", pages.shield], cause: ["RootCause analysis", pages.cause] },
  Research: { benchmark: ["Battery-C benchmark", views.lab], datasets: ["Dataset explorer", pages.datasets], experiments: ["Experiment results", pages.experiments], reports: ["Research reports", pages.reports] },
  System: { alerts: ["Alerts", pages.alerts], hardware: ["Hardware", pages.hardware], profile: ["Profile", pages.profile], security: ["Security", pages.security], settings: ["Settings", pages.settings], admin: ["Admin control center", pages.admin, "admin"] } };
const VIEWS = Object.assign({}, ...Object.values(GROUPS));
const OLD = { prediction: "health", faults: "sensors", uncertainty: "shield", lab: "benchmark", report: "reports", history: "experiments" };

let turn = 0;
async function show(keepScroll) {
  if (!state.user) return;
  const mine = ++turn, want = location.hash.slice(1), id = VIEWS[want] ? want : OLD[want] ?? "overview";
  views.stopLive(); pages.leave(); hideTip(); document.body.classList.remove("menu");
  const [title, view, role] = VIEWS[id];
  $("title").textContent = title; document.title = `${title} | HEALTHHALO`;
  for (const a of $("nav").querySelectorAll("a")) a.hash === `#${id}` ? a.setAttribute("aria-current", "page") : a.removeAttribute("aria-current");
  $("nav").querySelector("[aria-current]")?.scrollIntoView({ block: "nearest" });
  let content;
  try {
    if (role && state.user.role !== role) throw new Error("This page is for administrators.");
    content = await view();
  } catch (e) { content = [h("div", { class: "card empty" }, h("h2", {}, "This page cannot be shown"), h("p", {}, e.message))]; }
  if (mine !== turn) return;
  const main = $("main"); main.replaceChildren(...content.filter(Boolean));
  if (!keepScroll) { scrollTo(0, 0); if (!calm()) { main.classList.remove("enter"); void main.offsetWidth; main.classList.add("enter"); } }
}
state.rerender = () => show(true);

// --- alert watcher ---------------------------------------------------------------------------
let seen = null, watcher = null;
async function watch() {
  if (!state.user) return;
  let list;
  try { ({ alerts: list } = await api("/api/alerts")); } catch { return; }
  const open = list.filter((a) => !a.acknowledged_at).length, badge = $("badge");
  if (badge) { badge.textContent = open; badge.hidden = !open; }
  const newest = list[0]?.id ?? 0;
  if (seen !== null) for (const a of list.filter((x) => x.id > seen).slice(0, 3).reverse()) {
    const text = a.text[state.user.language], serious = ["CRITICAL", "DATA UNRELIABLE"].includes(a.severity);
    toast(text, serious ? "stop" : "warn");
    if (state.user.consent.browser && "Notification" in window && Notification.permission === "granted") { new Notification("HEALTHHALO", { body: text, tag: `hh-${a.id}`, icon: "icon.svg" }); api(`/api/alerts/${a.id}/shown`, {}).catch(() => {}); }
    if (state.user.consent.voice) talk.play(a.text[state.user.language === "ta" ? "ta" : "en"], state.user.language === "ta" ? "ta" : "en").catch(() => {});
  }
  seen = newest;
}

// --- start -----------------------------------------------------------------------------------
async function enter() {
  $("who").textContent = `${state.user.username}, ${state.user.role}`;
  $("mode").textContent = state.mode === "demo" ? "Demo mode. Dataset recordings, simulated messages." : "Dataset recordings.";
  $("nav").replaceChildren(...Object.entries(GROUPS).map(([name, items]) => h("div", { class: "group" }, h("h2", {}, name), ...Object.entries(items).filter(([, v]) => !v[2] || v[2] === state.user.role).map(([id, [t]]) =>
    h("a", { href: `#${id}` }, t, id === "alerts" ? h("span", { id: "badge", class: "badge", hidden: "" }) : null)))));
  $("main").replaceChildren(h("p", { class: "muted" }, "Loading…"));
  try {
    [state.status, state.cells, state.families] = await Promise.all([api("/api/status"), api("/api/cells"), api("/api/families")]);
  } catch (e) { $("main").replaceChildren(h("div", { class: "card empty" }, `The server did not respond. ${e.message}`)); return; }
  const start = state.cells.find((c) => c.cell === pick.cell) ?? state.cells.find((c) => c.cell === "G28C1") ?? state.cells[0];
  if (start) { pick.cell = start.cell; if (!start.tests.some((t) => t.rpt === pick.rpt)) pick.rpt = start.tests[Math.floor(start.tests.length / 3)].rpt; }
  seen = null; clearInterval(watcher); watcher = setInterval(watch, 5000); watch();
  await show(false);
}
state.signedOut = () => {
  if (!state.user) return;
  state.user = null; clearInterval(watcher); views.stopLive(); pages.leave(); $("main").replaceChildren(); gate(enter);
};
const themeButton = () => { $("theme").textContent = document.documentElement.dataset.theme === "dark" ? "Light theme" : "Dark theme"; };
$("theme").onclick = () => { const next = document.documentElement.dataset.theme === "dark" ? "light" : "dark"; document.documentElement.dataset.theme = next; localStorage.setItem("hh-theme", next); themeButton(); };
$("logout").onclick = async () => { await api("/api/auth/logout", {}).catch(() => {}); state.signedOut(); };
$("menu").onclick = () => { const on = document.body.classList.toggle("menu"); $("menu").setAttribute("aria-expanded", String(on)); };
document.addEventListener("hh-replay", () => { document.body.classList.add("outside"); playIntro(() => { document.body.classList.remove("outside"); closeStage(); }); });
addEventListener("hashchange", () => show(false));
themeButton();
// A free host puts the server to sleep. Waking it takes a minute or more, so say so and keep trying.
async function wake() {
  const say = setTimeout(() => $("panel").replaceChildren(h("div", { class: "stack", role: "status" }, h("h2", {}, "Waking the server"),
    h("p", { class: "muted" }, "It sleeps when nobody uses it. This can take one to three minutes. The page continues by itself."))), 2500);
  for (const end = Date.now() + 240000; ;) {
    try { const me = await api("/api/auth/me"); clearTimeout(say); return me; } catch (e) {
      if (Date.now() > end) { clearTimeout(say); throw e; }
      await new Promise((r) => setTimeout(r, 4000));
    }
  }
}
try {
  const me = await wake();
  state.mode = me.mode; state.app = me.signin === "app"; state.invite = me.invite; state.demoOtp = me.demo_otp; state.user = me.user;
  if (me.user) { document.body.classList.remove("outside"); $("intro").hidden = true; await enter(); } else await gate(enter);
} catch (e) { document.body.classList.add("outside"); $("intro").hidden = true; $("panel").replaceChildren(h("p", { class: "banner stop" }, `The server did not respond. ${e.message}`)); }
