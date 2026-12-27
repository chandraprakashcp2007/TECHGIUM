// Shared helpers: elements, requests, session, the chosen recording, status pills.
import { s } from "./charts.js";

export const $ = (id) => document.getElementById(id);
export const pct = (v, d = 1) => (v == null ? "n/a" : `${(v * 100).toFixed(d)}%`);
export const ci = (m, d = 1) => (m.value == null ? "n/a" : `${pct(m.value, d)} (${pct(m.ci95[0], d)} to ${pct(m.ci95[1], d)})`);
export const num = (v) => (v == null ? "n/a" : Number(v.toPrecision(3)).toString());

export function h(tag, attrs = {}, ...kids) {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (k.startsWith("on")) el.addEventListener(k.slice(2), v);
    else if (k === "value" || k === "selected" || k === "disabled") el[k] = v ?? "";
    else if (v != null) el.setAttribute(k, v);
  }
  el.append(...kids.flat().filter((k) => k != null));
  return el;
}
export const card = (cls, title, ...kids) =>
  h("section", { class: `card ${cls}` }, title ? h("h2", {}, title) : null, ...kids);
export const row = (...kids) => h("div", { class: "row" }, ...kids);
export const note = (text) => h("p", { class: "note" }, text);
export const facts = (pairs) => h("dl", { class: "facts" }, pairs.flatMap(([a, b]) => [h("dt", {}, a), h("dd", {}, b)]));
export function table(head, rows, numeric = []) {
  const cls = (k) => (numeric.includes(k) ? "n" : null);
  return h("div", { class: "scroll" }, h("table", {},
    h("thead", {}, h("tr", {}, head.map((t, k) => h("th", { class: cls(k), scope: "col" }, t)))),
    h("tbody", {}, rows.map((r) => h("tr", {}, r.map((c, k) =>
      k === 0 ? h("th", { scope: "row" }, c) : h("td", { class: cls(k) }, c)))))));
}


export const state = { user: null, mode: "demo", status: null, cells: [], families: [], signedOut: () => {}, rerender: () => {} };
const STARTING = "It may be starting or offline. Try again in a few minutes.";
export async function request(path, options = {}) {
  const headers = { ...options.headers };
  if (options.method === "POST" && state.user) headers["X-CSRF-Token"] = state.user.csrf;
  const r = await fetch(path, { ...options, headers });
  if (r.ok) return r;
  const data = await r.json().catch(() => ({}));
  if (r.status === 401 && state.user) state.signedOut();
  if (r.status >= 500 && !data.detail) throw new Error(STARTING);
  throw new Error(typeof data.detail === "string" ? data.detail : "Some fields are not valid. Check them and try again.");
}
export async function api(path, body) {
  const r = await request(path, body === undefined ? {} : {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
  if (!r.headers.get("content-type")?.includes("json")) throw new Error(STARTING); // a host's "waking up" page
  return r.json();
}
const rank = { viewer: 0, engineer: 1, admin: 2 };
export const can = (role) => rank[state.user?.role] >= rank[role];
export const when = (t) => new Date(t * 1000).toLocaleString("en-GB", { dateStyle: "medium", timeStyle: "short" });
export const today = () => new Date().toLocaleDateString("en-CA");

const saved = new URLSearchParams(location.search);
export const pick = { cell: saved.get("cell"), rpt: Number(saved.get("rpt") ?? NaN),
  family: saved.get("family") ?? "F05I", level: Number(saved.get("level") ?? 0), seed: 0 };
export const pickQuery = () => new URLSearchParams(pick).toString();
export const full = () => api(`/api/full?${pickQuery()}`);

// Every value on a page says where it came from.
const KIND = { HARDWARE: "ok", RECORDED: "info", SYNTHETIC: "warn", "SIMULATED FAULT": "warn", TEST: "info", PREDICTED: "info", MEASURED: "ok", WITHHELD: "stop", "NOT AVAILABLE": "info" };
export const source = (name) => pill(KIND[name] ?? "info", name[0] + name.slice(1).toLowerCase());
export function toast(text, kind = "info") {
  const el = h("div", { class: `toast ${kind}`, role: "status" }, text);
  $("toasts").append(el);
  setTimeout(() => el.remove(), 6000);
}
// Runs an action from a button: no double clicks, errors shown to the person.
export const act = (work, done) => async (e) => {
  const b = e.currentTarget; b.disabled = true;
  try { await work(); if (done) toast(done, "ok"); } catch (error) { toast(error.message, "stop"); } finally { b.disabled = false; }
};

export const size = (v, unit) => `${v}${unit.startsWith("%") ? "" : " "}${unit}`;
export const ICONS = {
  ok: "M3 8.5 6.5 12 13 4.5", warn: "M8 3v6M8 12.4v.1", stop: "M4 4l8 8M12 4l-8 8", info: "M8 7v5M8 3.6v.1" };
export function pill(kind, text) {
  return h("span", { class: `pill ${kind}` },
    s("svg", { viewBox: "0 0 16 16", "aria-hidden": "true" },
      s("path", { d: ICONS[kind] ?? ICONS.info, fill: "none", stroke: "currentColor", "stroke-width": 2, "stroke-linecap": "round", "stroke-linejoin": "round" })),
    text);
}
export const DECISION = { NORMAL: ["ok", "Normal"], WARNING: ["warn", "Warning"], ABSTAIN: ["stop", "Abstained"] };
export const decisionPill = (d) => pill(...DECISION[d]);

export function recordingControls(onChange) {
  const tests = () => state.cells.find((c) => c.cell === pick.cell).tests;
  const rpt = h("select", { onchange: (e) => { pick.rpt = Number(e.target.value); onChange(); } });
  const fillTests = () => rpt.replaceChildren(...tests().map((t) =>
    h("option", { value: t.rpt, selected: t.rpt === pick.rpt },
      `Test ${t.rpt}, day ${Math.round(t.days)}${t.defect ? " (defect in source)" : ""}`)));
  fillTests();
  const fault = state.families.find((f) => f.id === pick.family);
  return h("div", { class: "controls" },
    h("label", {}, "Cell", h("select", { onchange: (e) => {
      pick.cell = e.target.value; pick.rpt = tests()[0].rpt; onChange(); } },
      state.cells.map((c) => h("option", { value: c.cell, selected: c.cell === pick.cell }, c.cell)))),
    h("label", {}, "Reference test", rpt),
    h("label", {}, "Simulated fault", h("select", { onchange: (e) => {
      if (e.target.value === "") pick.level = 0;
      else { pick.family = e.target.value; pick.level ||= 3; }
      onChange(); } },
      h("option", { value: "", selected: !pick.level }, "None, original recording"),
      state.families.map((f) => h("option", { value: f.id, selected: pick.level > 0 && f.id === pick.family }, f.name)))),
    pick.level ? h("label", {}, "Severity", h("select", { onchange: (e) => { pick.level = Number(e.target.value); onChange(); } },
      fault.levels.map((v, k) => h("option", { value: k + 1, selected: k + 1 === pick.level },
        `${k + 1}: ${size(v, fault.unit)}`)))) : null);
}
export const faultBanner = (a) => a.simulated_fault && h("p", { class: "banner" },
  h("b", {}, "Simulated fault. "),
  `${a.simulated_fault.name}, ${size(a.simulated_fault.size, a.simulated_fault.unit)}, was added to a real recording.`,
  a.simulated_fault.sourced ? " This level matches a sensor datasheet limit." : " This level is illustrative.");

export function halo(estimate) {
  const svg = s("svg", { class: "halo", viewBox: "0 0 240 240", role: "img" });
  const circle = (width, extra) => s("circle", { cx: 120, cy: 120, r: 96, fill: "none", "stroke-width": width, ...extra });
  const text = (y, cls, t) => s("text", { x: 120, y, class: cls, "text-anchor": "middle" }, t);
  if (estimate) {
    const half = (estimate.upper - estimate.lower) / 2;
    svg.setAttribute("aria-label", `State of health ${pct(estimate.value)}, plus or minus ${pct(half)}`);
    svg.append(circle(4 + Math.min(half / state.status.gate.max_half_width, 1) * 28, { stroke: "var(--accent)", opacity: 0.3 }),
      circle(3, { stroke: "var(--accent)" }), text(126, "big", pct(estimate.value)), text(152, "small", `± ${pct(half)}`));
  } else {
    svg.setAttribute("aria-label", "No reliable estimate");
    svg.append(circle(4, { stroke: "var(--axis)", "stroke-dasharray": "480 124", "stroke-linecap": "round", transform: "rotate(-53 120 120)" }),
      text(116, "small", "No reliable"), text(136, "small", "estimate"));
  }
  return svg;
}
export function verdict(a) {
  const e = a.assessment.estimates[0];
  const heading = { NORMAL: "Estimate available. All enabled checks pass.",
    WARNING: "Estimate available, with a warning.", ABSTAIN: "Prediction withheld — insufficient reliable evidence." }[a.decision];
  return h("div", { class: "verdict" }, halo(e), h("div", { class: "stack" },
    decisionPill(a.decision), h("h2", {}, heading),
    e ? h("p", {}, `State of health is estimated at ${pct(e.value)} of rated capacity. The ${pct(e.nominal_coverage, 0)} interval runs from ${pct(e.lower)} to ${pct(e.upper)}.`) : null,
    a.assessment.reasons.length ? h("ul", { class: "reasons" }, a.assessment.reasons.map((r) => h("li", {}, r))) : null,
    h("p", { class: "muted" }, h("b", {}, `Evidence grade ${a.grade}. `), a.grade_meaning),
    e ? note("Ring thickness shows the interval width. The interval is an average over clean records, not a promise about this battery.") : null));
}
export const current = () => api(`/api/assess?${pickQuery()}`);
export const needData = () => { if (state.status.problem) throw new Error(state.status.problem); };
