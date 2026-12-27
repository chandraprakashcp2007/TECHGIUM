// Overview, intelligence, passport, alerts, hardware, account and administration pages.
import { legend, lineChart, s } from "./charts.js";
import { $, act, api, can, card, ci, decisionPill, facts, faultBanner, full, h, halo, needData, note, num, pct, pick, pickQuery, pill, recordingControls, row, size, source, state, table, today, toast, verdict, when } from "./kit.js";
import { COUNTRIES, calm } from "./session.js";
import * as sound from "./sound.js";
import { canSpeak, play, voiceReady } from "./talk.js";
import { eventTable, history as runs, prediction, tracePair, uncertainty } from "./views.js";

const rerender = () => state.rerender();
const SEVERITY = { INFO: "info", NOTICE: "info", WARNING: "warn", CRITICAL: "stop", "DATA UNRELIABLE": "stop" };
const severity = (x) => pill(SEVERITY[x], x[0] + x.slice(1).toLowerCase());
const TRUST = { UNRELIABLE: "stop", DOUBTFUL: "warn", "NO FAULT FOUND": "ok" };
const trustPill = (t) => pill(TRUST[t], t[0] + t.slice(1).toLowerCase());
const points = (x) => (x * 100).toFixed(2).replace(/^-(0\.00)$/, "$1");
const empty = (title, text) => h("div", { class: "card empty" }, h("h2", {}, title), h("p", {}, text));
const estimate = (e) => `${pct(e.value)} (${pct(e.lower)} to ${pct(e.upper)})`;

function historyChart(rows, height = 260) {
  const x = rows.map((r) => r.days);
  const series = [{ name: "Laboratory measurement", color: "var(--series-1)", x, y: rows.map((r) => r.measured) },
    { name: "Accepted estimate", color: "var(--series-2)", x, y: rows.map((r) => r.estimate), dash: "6 4" }];
  return [legend(series), lineChart(series, { height, xLabel: "Days since the first reference test", yLabel: "Share of rated capacity", yFormat: (v) => pct(v, 0), valueFormat: (v) => pct(v), xFormat: (v) => String(Math.round(v)), label: "Laboratory capacity and accepted estimates over time" })];
}

// --- battery --------------------------------------------------------------------------------
export async function overview() {
  needData();
  const [a, rows, live, { alerts }] = await Promise.all([full(), api(`/api/history/${pick.cell}`), api("/api/live?since=999999999"), api("/api/alerts")]);
  const open = alerts.filter((x) => !x.acknowledged_at), e = a.assessment.estimates[0];
  const latest = rows.findLast((r) => r.estimate != null), on = live.kind && live.state === "running";
  const hardware = on && live.kind === "serial";
  const stage = h("div", { class: "hero-stage" });
  hero(stage);
  const value = (label, now, from, text) => [label, now, source(from), text];
  return [
    h("section", { class: "hero" }, stage, h("div", { class: "hero-copy" },
      h("p", { class: "tag" }, "Intelligence Behind Every Charge."), h("p", { class: "tag soft" }, "Understand. Predict. Protect. Extend."),
      h("p", { class: "hero-note" }, "Illustrative vehicle. The data below comes from laboratory cells."), h("div", { class: "controls" },
        h("a", { class: "button", href: "#halo" }, "Ask HALO AI"), h("a", { class: "button ghost", href: "#twin" }, "Open digital twin")))),
    card("c12", null, recordingControls(rerender), faultBanner(a), verdict(a)),
    row(card("c7", "Everything on one page", table(["Item", "Now", "Source", "Detail"], [
      value("Current battery status", decisionPill(a.decision), a.origin, `Cell ${a.cell}, test ${a.rpt}, day ${a.days}`),
      value("State of health", e ? estimate(e) : "Withheld", e ? "PREDICTED" : "WITHHELD", e ? "Estimate with its 90% interval" : a.assessment.reasons[0] ?? ""),
      value("Latest accepted estimate", latest ? `${pct(latest.estimate)} ± ${pct(latest.half_width)}` : "None", latest ? "PREDICTED" : "NOT AVAILABLE", latest ? `Test ${latest.rpt}, day ${latest.days}` : ""),
      value("Remaining useful life", a.rul.value_days == null ? "Withheld" : `${Math.round(a.rul.value_days)} ± ${Math.round(a.rul.half_width_days)} days`, a.rul.value_days == null ? "WITHHELD" : "PREDICTED", a.rul.reason || a.rul.meaning),
      value("Data reliability", trustPill(a.trust.overall), a.origin, `${a.findings.length} checks fired`),
      value("Sensor status", on ? (live.active.length ? pill("warn", `${live.active.length} warnings`) : pill("ok", "No warning")) : "No live sensor", on ? live.origin : "NOT AVAILABLE", on ? live.label : "Start a source in Live monitoring"),
      value("Open alerts", String(open.length), open[0]?.origin ?? "NOT AVAILABLE", open[0]?.text.en ?? "None"),
      value("Hardware", hardware ? pill("ok", "Connected") : "Not connected", hardware ? "HARDWARE" : "NOT AVAILABLE", hardware ? live.device ?? "" : "No Arduino has been tested yet"),
      value("Last telemetry", live.kind ? `${live.count} samples` : "None", live.kind ? live.origin : "NOT AVAILABLE", live.kind ? (on ? `Last line ${live.link.silent_s} s ago` : live.state) : ""),
      value("Model", `Linear, ${state.status.model_version}`, "RECORDED", `Run ${state.status.run_id}`)])),
    h("div", { class: "c5 stack" },
      card("", `History of cell ${pick.cell}`, ...historyChart(rows, 240), h("a", { href: "#timeline" }, "Open battery history")),
      card("", "Limitations", h("ul", { class: "reasons" }, state.status.limitations.map((t) => h("li", {}, t)))))),
  ];
}
let heroStage = null;
async function hero(host) {
  try {
    const { createStage } = await import("./bike.js");
    if (!host.isConnected) await new Promise((r) => setTimeout(r, 400));
    if (host.isConnected) heroStage = createStage(host, { still: true });
  } catch { host.classList.add("flat"); }
}
export function leave() { heroStage?.dispose(); heroStage = null; twinStage?.dispose(); twinStage = null; }

export async function health() {
  const [content, rows] = await Promise.all([prediction(), api(`/api/history/${pick.cell}`)]);
  content.splice(1, 0, card("c12", `Cell ${pick.cell} over time`, ...historyChart(rows), note("Gaps in the dashed line are tests where the prediction was withheld.")));
  return content;
}

export async function life() {
  needData();
  const [a, ex] = await Promise.all([full(), api("/api/experiments/E08")]);
  const r = a.rul, m = ex.metrics, names = { ridge: "Ridge regression (in use)", mean_life: "Average lifetime", trend: "Straight-line trend" };
  return [
    card("c12", null, recordingControls(rerender), faultBanner(a), h("div", { class: "stack" },
      r.value_days == null ? pill("stop", "Withheld") : pill("ok", "Issued"),
      h("h2", { class: "large" }, r.value_days == null ? "Prediction withheld — insufficient reliable evidence." : `${Math.round(r.value_days)} days, plus or minus ${Math.round(r.half_width_days)}`),
      h("p", {}, r.reason), note(`${r.meaning} It is not a vehicle lifetime.`))),
    row(card("c7", "Methods on held-out cells", table(["Method", "Mean error, days", "95% interval", "Median half-width, days"],
      Object.entries(m.methods).map(([k, v]) => [names[k], v.mae_days.value.toFixed(1), v.mae_days.ci95.map((x) => x.toFixed(1)).join(" to "), Math.round(v.median_half_width_days)]), [1, 2, 3]),
      note(`${m.tests_scored} tests from ${m.cells_scored} cells that reached 80%. Run ${ex.manifest.run_id}.`)),
    card("c5", "Why no number is shown", h("p", {}, `The best method is wrong by ${m.methods.ridge.mae_days.value.toFixed(0)} days on average, but an interval that covers 90% of cells needs about ${Math.round(m.methods.ridge.median_half_width_days)} days either way. The limit for showing a number is 60 days.`),
      h("p", {}, `At that limit the gate answered ${pct(m.answered_by_gate, 0)} of tests. Data from more cells is the likely way to narrow it.`)))];
}

export async function timeline() {
  needData();
  const rows = await api(`/api/history/${pick.cell}`);
  return [card("c12", null, recordingControls(rerender), ...historyChart(rows, 300)),
    card("c12", "Every reference test", table(["Test", "Day", "Laboratory measurement", "Estimate", "Decision"], rows.map((r) => [
      r.rpt, r.days, r.measured == null ? "Defect in source" : pct(r.measured), r.estimate == null ? "Withheld" : `${pct(r.estimate)} ± ${pct(r.half_width)}`, decisionPill(r.decision)]), [1, 2, 3]))];
}

const reportLink = (kind, text) => h("a", { class: "button ghost", href: `/api/documents/${kind}?${pickQuery()}`, target: "_blank", rel: "noopener" }, text);
export async function passport() {
  needData();
  const p = await api(`/api/passport/${pick.cell}`), l = p.latest_accepted;
  const add = h("form", { class: "controls", onsubmit: async (e) => {
    e.preventDefault();
    try { await api(`/api/passport/${pick.cell}`, Object.fromEntries(new FormData(e.target))); toast("Event added", "ok"); rerender(); } catch (x) { toast(x.message, "stop"); }
  } }, h("label", {}, "Kind", h("select", { name: "kind" }, ["repair", "recalibration", "inspection", "note"].map((k) => h("option", {}, k)))),
    h("label", {}, "Date", h("input", { type: "date", name: "happened_on", value: today(), required: "" })),
    h("label", { class: "grow" }, "Detail", h("input", { name: "detail", maxlength: "500", required: "" })), h("button", {}, "Add event"));
  return [
    h("p", { class: "banner" }, "A research record of a published laboratory cell. It is not an EU battery passport."),
    card("c12", null, recordingControls(rerender), h("div", { class: "controls" }, reportLink("passport", "Open printable passport"))),
    row(card("c6", "Identity", table(["Field", "Value", "Source"], p.identity.map((i) => [i.field, i.value, source(i.source === "PUBLISHED DATASET" ? "RECORDED" : i.source)]))),
      card("c6", "Now", facts([["Latest accepted health", l ? `${pct(l.estimate)} ± ${pct(l.half_width)}, day ${l.days}` : "None"], ["Remaining life history", "None. No RUL estimate has passed the gate."],
        ["Tests with a warning or no estimate", String(p.data_faults.length)], ["Charge history", p.charge_history], ["Second life", `Not assessed. ${p.second_life.reason}`]]))),
    row(card("c6", "Battery configuration", facts([["Chemistry", p.configuration.chemistry], ["Format", p.configuration.format], ["Configuration", p.configuration.configuration], ["Rated capacity", `${p.configuration.rated_ah} Ah`], ["Voltage range", `${p.configuration.voltage_v.join(" to ")} V`], ["Model use", p.configuration.status], ["Source", p.configuration.source]])),
      card("c6", "Consistency of this history", h("div", {}, pill(...COHERENT[p.coherence.status])), h("p", {}, p.coherence.caution), h("a", { href: "#adaptive" }, "Open the coherence audit"))),
    card("c12", "Health history", ...historyChart(p.history)),
    card("c12", "Repairs, recalibration and notes", p.events.length ? table(["Date", "Kind", "Detail", "Entered by"], p.events.map((e) => [e.happened_on, e.kind, e.detail, e.username ?? "removed user"])) : h("p", { class: "muted" }, "No events yet."),
      can("engineer") ? add : note("Adding events needs the engineer role."), note("Events are entered by users and are not verified."))];
}

// --- digital twin ---------------------------------------------------------------------------
const TWIN = {
  arrival: ["1. Arrival", "The machine wakes and rolls in."], riding: ["2. Riding", "Energy moves from the pack through the controller and motor to the rear wheel. Telemetry shown here is simulated."],
  charging: ["Charging", "Energy flows from the socket into the pack."], ageing: ["3. Ageing", "Cells age at different rates. Colour change is illustrative; it is not a measurement of any pack."],
  analysis: ["4. BMS and AI analysis", "The analysis plane stands for the checks that run before any estimate is shown."], exploded: ["5. Exploded pack", "Cells, monitoring board, cooling plate, motor and controller, with typical sensor positions."],
  interface: ["6. Into the interface", "From the pack to its data."], live: ["7. Live dashboard", ""] };
let twinStage = null, twinScene = "arrival";
export async function twin() {
  const host = h("div", { class: "twin-stage" }), labels = h("div", { class: "labels", "aria-hidden": "true" }), caption = h("p", { class: "lede" }), gauge = h("div", { class: "gauge" });
  const buttons = Object.entries(TWIN).map(([k, [name]]) => h("button", { type: "button", class: "ghost", "data-scene": k, onclick: () => choose(k) }, name));
  const inspect = h("button", { type: "button", class: "ghost", "aria-pressed": "false", onclick: () => { const on = inspect.getAttribute("aria-pressed") !== "true"; inspect.setAttribute("aria-pressed", String(on)); twinStage?.inspect(on); } }, "Free look");
  const turn = (a, t) => h("button", { type: "button", class: "ghost", onclick: () => { if (inspect.getAttribute("aria-pressed") !== "true") inspect.click(); twinStage?.turn(a); } }, t);
  function choose(k) {
    if (k === "live") { location.hash = "live"; return; }
    twinScene = k; twinStage?.set(k); caption.textContent = TWIN[k][1];
    for (const b of buttons) b.setAttribute("aria-pressed", String(b.dataset.scene === k));
    if (k === "interface") setTimeout(() => { if (host.isConnected && twinScene === k) { host.classList.add("dive"); setTimeout(() => { if (host.isConnected) location.hash = "overview"; }, 900); } }, calm() ? 0 : 1800);
  }
  (async () => {
    try {
      const { createStage } = await import("./bike.js");
      while (!host.isConnected) await new Promise((r) => setTimeout(r, 30));
      twinStage = createStage(host, { still: calm() });
      const tags = {};
      twinStage.onFrame = () => {
        const show = twinStage.explode() > 0.8 && twinScene === "exploded";
        labels.classList.toggle("on", show);
        if (show) for (const l of twinStage.labels()) { const t = tags[l.name] ??= labels.appendChild(h("span", {}, l.name)); t.style.transform = `translate(${l.x.toFixed(1)}px, ${l.y.toFixed(1)}px)`; }
        const v = twinStage.speed(), riding = twinScene === "riding";
        gauge.hidden = !riding; if (riding) gauge.textContent = `SIMULATED  power demand ${Math.round(v * 62 + Math.sin(performance.now() / 700) * 4 * v)}%`;
      };
      choose(twinScene);
    } catch { host.classList.add("flat"); host.append(h("p", { class: "empty" }, "This browser cannot show 3D graphics. The rest of HEALTHHALO works without it.")); }
  })();
  if (twinScene === "interface") twinScene = "arrival";
  return [h("section", { class: "twin" }, host, labels, gauge, h("span", { class: "ribbon" }, "Illustrative animation")),
    h("div", { class: "controls", role: "group", "aria-label": "Scenes" }, buttons), caption,
    h("div", { class: "controls", role: "group", "aria-label": "View" }, inspect, turn(-Math.PI / 6, "Turn left"), turn(Math.PI / 6, "Turn right"), turn(Math.PI, "Other side")),
    note("Free look: drag to orbit, scroll to zoom. The motorcycle is drawn by code and does not represent a real product or its specifications.")];
}

// --- intelligence -----------------------------------------------------------------------------
const DIMENSION = { PASS: "ok", WARNING: "warn", FAIL: "stop", "NOT CHECKED": "info" };
export async function trustcore() {
  needData();
  const a = await full();
  return [card("c12", null, recordingControls(rerender), faultBanner(a), h("div", { class: "stack" }, trustPill(a.trust.overall),
    h("h2", { class: "large" }, { UNRELIABLE: "This recording should not be trusted.", DOUBTFUL: "Parts of this recording are doubtful.", "NO FAULT FOUND": "No fault was found in this recording." }[a.trust.overall]))),
    row(card("c7", "Reliability by dimension", table(["Dimension", "Result", "Meaning"], a.trust.dimensions.map((d) => [d.name, pill(DIMENSION[d.status], d.status[0] + d.status.slice(1).toLowerCase()), d.detail])),
      note("There is no single trust percentage, because no test data supports one.")),
    card("c5", "What these checks cannot see", h("ul", { class: "reasons" }, a.trust.blind_spots.map((b) => h("li", {}, b))), reportLink("sensor", "Sensor reliability report")))];
}

export async function adaptive() {
  needData();
  const [a, { manifest, metrics: m }, { metrics: x }, { metrics: k12 }, known] = await Promise.all([full(), api("/api/experiments/E07"), api("/api/experiments/E09"), api("/api/experiments/E12"), api("/api/batteries")]);
  const c = a.change, names = { linear: "Linear (in use)", hybrid: "Linear with learned residual", boosting: "Gradient boosting", random_forest: "Random forest" };
  return [
    card("c12", null, recordingControls(rerender), faultBanner(a), h("h2", {}, "This cell against its own history"),
      c.status === "NOT AVAILABLE" ? h("p", {}, c.reason) : h("div", { class: "stack" }, c.status === "OUTSIDE" ? pill("warn", "Outside its own trend") : pill("ok", "Within its own trend"),
        h("p", {}, `The estimate is ${pct(c.deviation)} from the line through the last three accepted estimates. The limit is ${pct(c.limit)}.`)),
      note(`On simulated faults this check caught 32% of the largest current errors and raised a false alarm on ${ci(m.history.false_alarm)} of clean tests. It adds evidence. It does not change the decision.`)),
    card("c12", "Which model should adapt?", table(["Model", "Mean error", "Difference from linear", "Coverage", "Worst cell"], Object.entries(m.models).map(([k, v]) => [names[k], pct(v.mae.value, 2),
      k === "linear" ? "Reference" : `${points(v.mae_minus_linear.value)} points (${v.mae_minus_linear.ci95.map(points).join(" to ")})`, pct(v.coverage.value), pct(v.worst_cell_coverage)]), [1, 2, 3, 4]),
      h("p", {}, "The learned residual gave no gain. The tree models are more accurate on this dataset. On cells from another laboratory they were confidently wrong more often than linear, so linear stays in use (run E11)."),
      note(`24 cells, exploratory. Run ${manifest.run_id}.`)),
    card("c12", "Which batteries may use these models?", table(["Battery", "Chemistry", "Rated", "Use", "Reason"], known.batteries.map((b) => [b.name, b.chemistry, b.rated_ah == null ? "Any" : `${b.rated_ah} Ah`,
      b.refusals.length ? pill("stop", "Refused") : pill("ok", "Allowed"), b.refusals.join(" ") || b.source]), []), note("Estimates for a refused battery are always withheld, whatever the signal looks like.")),
    coherenceCard(a.coherence),
    card("c12", "Frozen models on two cells from another laboratory", table(["Cell", "Cycles", "Mean error", "Interval coverage", "Abstained"], Object.entries(x.cells).map(([k, v]) => [k.replace("_1-3.csv", ""), v.cycles, pct(v.mae), pct(v.coverage), pct(v.decisions.ABSTAIN ?? 0)]), [1, 2, 3, 4]),
      h("p", {}, "The models do not transfer: errors are large on a different cell size, chemistry and discharge rate. DecisionShield withheld nearly all of these estimates, which is the wanted result."), note("Two cells are a case study, not a validation.")),
    card("c12", "Frozen models on a CALCE cell", facts([["Cell", `${k12.cell}, ${k12.chemistry}, ${k12.rated_ah} Ah`], ["Discharges", String(k12.discharges)], ["Mean error", pct(k12.mae)], ["Withheld", pct(k12.gate_with_battery_rule.withheld, 0)]]),
      note("Another chemistry and tester, but the same discharge rate as the training data. One cell is a case study."))];
}
const COHERENT = { CONSISTENT: ["ok", "Consistent"], INCONSISTENT: ["stop", "Inconsistent"], "NOT AVAILABLE": ["info", "Not available"] };
const coherenceCard = (c) => card("c12", "Prediction Coherence Audit", h("div", {}, pill(...COHERENT[c.status])),
  facts([["Estimates compared", String(c.judged)], ["Withheld tests, not compared", String(c.withheld)], ["Largest step between two tests", c.largest_step == null ? "None" : pct(c.largest_step)]]),
  c.problems.length ? table(["Test", "Day", "Problem"], c.problems.map((p) => [p.rpt, p.days, p.meaning]), [1]) : null,
  note(`${c.caution} In simulated faults it noticed 1.4% of the silent errors, about its false-alarm rate, so it is weak evidence (run E14).`));

export async function shield() {
  const [content, { metrics: m }] = await Promise.all([uncertainty(), api("/api/experiments/E07")]);
  const c = m.risk_gate.matched_on_corrupted.corrupted, d = c.silent_large.risk_minus_width;
  content.push(card("c12", "Does a learned risk score work better?", h("p", {}, `Not here. At the same answer rate, the learned score left ${pct(c.silent_large.risk.value, 2)} silent large errors and the simple width limit left ${pct(c.silent_large.width.value, 2)}. The difference is ${(d.value * 100).toFixed(2)} points (${d.ci95.map((q) => (q * 100).toFixed(2)).join(" to ")}).`),
    note("The learned score was not adopted.")));
  return content;
}

export async function cause() {
  needData();
  const a = await full(), r = a.rootcause;
  const evaluate = h("button", { type: "button", disabled: !can("engineer"), onclick: act(async () => { const d = await api("/api/alerts/evaluate", pick); toast(d.alerts.length ? `${d.alerts.length} alert recorded` : "Nothing to alert about", "ok"); }) }, "Send to alerts");
  return [card("c12", null, recordingControls(rerender), faultBanner(a), h("h2", { class: "large" }, r.summary), h("div", { class: "controls" }, decisionPill(a.decision), evaluate, reportLink("rootcause", "RootCause report"))),
    card("c12", "What was observed", r.observations.length ? table(["Observation", "Value", "Limit", "Meaning"], r.observations.map((o) => [o.what, o.value, o.limit, o.meaning]), [1, 2]) : h("p", {}, "No observation."),
      r.gate_reasons.length ? h("ul", { class: "reasons" }, r.gate_reasons.map((t) => h("li", {}, t))) : null),
    row(card("c6", "Other possible explanations", r.alternatives.length ? h("ul", { class: "reasons" }, r.alternatives.map((t) => h("li", {}, h("b", {}, `${t.check}: `), t.text))) : h("p", {}, "None.")),
      card("c6", "What to inspect", r.inspect.length ? h("ol", { class: "reasons" }, r.inspect.map((t) => h("li", {}, t))) : h("p", {}, "Nothing special."), note(r.caution)))];
}

// --- research -------------------------------------------------------------------------------
export async function datasets() {
  const list = await api("/api/datasets"), a = state.status.problem ? null : await full();
  return [a ? card("c12", "Look inside a recording", recordingControls(rerender), faultBanner(a), row(card("c6 flat", null, h("h3", {}, "Voltage"), ...tracePair(a, "v", { yLabel: "V", label: "Voltage" })), card("c6 flat", null, h("h3", {}, "Current"), ...tracePair(a, "i", { yLabel: "A", minPad: 0.01, valueFormat: (v) => v.toFixed(4), label: "Current" })))) : null,
    ...list.map((d) => card("c12", d.name, h("div", { class: "controls" }, pill(d.download === "none" ? "info" : "ok", d.download === "none" ? "Not downloaded" : `Downloaded: ${d.download}`), h("span", { class: "muted" }, d.proposed_role)),
      h("details", {}, h("summary", {}, "Verified facts and their sources"), table(["Fact", "Value", "Source"], Object.entries(d.facts).map(([k, f]) => [k.replaceAll("_", " "), f.value, f.source]))), h("a", { href: d.landing_page, target: "_blank", rel: "noopener noreferrer" }, "Dataset page")))];
}
export async function experiments() {
  return [card("c12", "Comparison", h("div", { class: "controls" }, reportLink("experiments", "Experiment comparison report"))), ...await runs()];
}
export async function reports() {
  needData();
  const kinds = { report: "Battery health", sensor: "Sensor reliability", rootcause: "RootCause", rul: "Remaining useful life", passport: "LifeCycle passport", alerts: "Alert history", experiments: "Experiment comparison" };
  const url = (k) => (k === "report" ? `/api/report?${pickQuery()}` : `/api/documents/${k}?${pickQuery()}`);
  const frame = h("iframe", { src: url(reports.kind ??= "report"), title: "Report" });
  return [card("c12", null, recordingControls(rerender), h("div", { class: "controls" },
    h("label", {}, "Report", h("select", { onchange: (e) => { reports.kind = e.target.value; rerender(); } }, Object.entries(kinds).map(([k, t]) => h("option", { value: k, selected: k === reports.kind }, t)))),
    h("a", { class: "button", href: `${url(reports.kind)}&download=true` }, "Download"), h("button", { type: "button", class: "ghost", onclick: () => frame.contentWindow.print() }, "Print or save as PDF")), frame)];
}

// --- alerts ---------------------------------------------------------------------------------
export async function alerts() {
  const [{ alerts: list, rules }, voices] = await Promise.all([api("/api/alerts"), voiceReady()]);
  const lang = state.user.language, demo = state.mode === "demo";
  const one = (a) => {
    const call = a.deliveries.find((d) => d.channel === "call" && d.status === "SIMULATED");
    return card(`c12 alert ${SEVERITY[a.severity]}`, null,
      h("div", { class: "controls" }, severity(a.severity), source(a.origin), h("span", { class: "muted" }, `#${a.id}, ${when(a.created_at)}${a.count > 1 ? `, seen ${a.count} times` : ""}`)),
      h("p", { class: "message", lang: lang === "ta" ? "ta" : "en" }, a.text[lang]), lang !== "en" ? h("p", { class: "muted" }, a.text.en) : null,
      call ? h("p", { class: "banner" }, h("b", {}, "SIMULATED CALL. "), "No phone was called. Play the message to hear what a call would say.") : null,
      h("div", { class: "controls" }, h("button", { type: "button", class: "ghost", disabled: !canSpeak(voices, "ta"), onclick: act(() => play(a.text.ta, "ta")) }, "Play in Tamil"),
        h("button", { type: "button", class: "ghost", disabled: !canSpeak(voices, "en"), onclick: act(() => play(a.text.en, "en")) }, "Play in English"),
        h("button", { type: "button", class: "ghost", disabled: !voices["tts-ta"], onclick: act(() => play(a.text.ta, "ta", `healthhalo-alert-${a.id}.wav`)) }, "Download Tamil audio"),
        a.acknowledged_at ? h("span", { class: "muted" }, `Acknowledged by ${a.acknowledged_name ?? "removed user"}, ${when(a.acknowledged_at)}`) : h("button", { type: "button", onclick: act(async () => { await api(`/api/alerts/${a.id}/acknowledge`, {}); rerender(); }) }, "Acknowledge")),
      h("details", {}, h("summary", {}, "Evidence and delivery"), facts([["Battery", a.battery], ...Object.entries(a.evidence).map(([k, v]) => [k.replaceAll("_", " "), String(v)])]),
        table(["Channel", "Status", "Mode", "Tries", "Consent", "Detail"], a.deliveries.map((d) => [d.channel, d.status.toLowerCase(), d.mode.toLowerCase(), d.attempts, d.consent ? "yes" : "no", d.detail]), [3])));
  };
  return [
    card("c12", null, h("div", { class: "controls" }, h("button", { type: "button", disabled: !can("engineer"), onclick: act(async () => { await api("/api/alerts/test", {}); rerender(); }) }, "Send a test alert"),
      h("a", { class: "button ghost", href: "#profile" }, "Choose channels"), h("a", { class: "button ghost", href: "/api/documents/alerts", target: "_blank", rel: "noopener" }, "Alert history report")),
      demo ? h("p", { class: "banner" }, h("b", {}, "Demo mode. "), "SMS, email and phone calls are simulated and never leave this computer.") : null,
      note(`An unanswered critical alert goes to the call channel after ${rules.escalate_after_s} s, at most ${rules.max_calls_per_hour} calls an hour. Repeats within ${rules.repeat_after_s / 60} minutes update one alert. HEALTHHALO never contacts emergency services.`)),
    ...(list.length ? list.slice(0, 40).map(one) : [empty("No alerts", "Alerts appear when a check fires on live data, or when you send a recording from RootCause.")]),
    card("c12", "Rules in use", table(["Rule", "Value"], [...Object.entries(rules.bench).map(([k, v]) => [`Bench ${k.replaceAll("_", " ")}`, String(v)]), ["Notice when health is below", pct(rules.soh_notice_below, 0)]]), note(`${rules.source}. These are not battery safety limits.`))];
}

// --- hardware -------------------------------------------------------------------------------
function wiring() {
  const box = (x, y, w, hgt, title, sub) => [s("rect", { x, y, width: w, height: hgt, rx: 8, class: "node" }), s("text", { x: x + w / 2, y: y + 22, "text-anchor": "middle", class: "node-title" }, title), ...sub.map((t, k) => s("text", { x: x + w / 2, y: y + 40 + k * 16, "text-anchor": "middle" }, t))];
  const wire = (d, text, x, y) => [s("path", { d, class: "wire" }), s("text", { x, y, class: "wire-text", "text-anchor": "middle" }, text)];
  return h("div", { class: "scroll" }, s("svg", { viewBox: "0 0 900 330", class: "wiring", role: "img", "aria-label": "Wiring: supply through the INA219 to a resistor, sensors to the Arduino, USB to the Raspberry Pi" },
    ...wire("M190 80 H280", "+3.3 V", 235, 72), ...wire("M420 80 H520", "load", 470, 72), ...wire("M350 130 V200", "I2C: A4 SDA, A5 SCL", 430, 170), ...wire("M190 245 H250", "D2", 220, 237), ...wire("M450 245 H520", "A2", 485, 237), ...wire("M350 290 V312 H760 V290", "USB, 115200 baud", 560, 306),
    ...box(30, 40, 160, 90, "Bench supply", ["3.3 V, limit 50 mA", "no battery"]), ...box(280, 40, 140, 90, "INA219", ["VIN+ and VIN−", "0.1 Ω shunt"]), ...box(520, 40, 160, 90, "Resistor", ["100 Ω, 0.25 W", "return to GND"]),
    ...box(30, 200, 160, 90, "DS18B20", ["4.7 kΩ pull-up", "to 5 V"]), ...box(250, 200, 200, 90, "Arduino Uno", ["common ground", "with the supply"]), ...box(520, 200, 130, 90, "NTC 10 kΩ", ["10 kΩ to 5 V"]), ...box(680, 200, 170, 90, "Raspberry Pi 5", ["USB only;", "no 5 V on GPIO"])));
}
export async function hardware() {
  const live = await api("/api/live?since=999999999"), st = live.status, on = live.kind === "serial" && live.state === "running";
  return [
    h("p", { class: "banner stop" }, h("b", {}, "DESIGNED — NOT PHYSICALLY VALIDATED. "), "The sketch has never run on a board, and no sensor has been measured."),
    row(card("c5", "Connection", h("div", {}, on ? pill("ok", "Device connected") : pill("info", "No device")), facts([["Source", live.kind ? `${live.label} (${live.origin.toLowerCase()})` : "None"], ["Device", live.device ?? "None"],
      ["Current sensor", st?.current_sensor ?? "No report"], ["Temperature sensor", st?.temperature_sensor ?? "No report"], ["NTC", st?.ntc_c == null ? "No reading" : `${st.ntc_c.toFixed(1)} °C`], ["Calibration", st?.calibration ?? "No record"],
      ["Link", live.kind ? `${live.link.received} lines, ${live.link.lost} lost, ${live.link.checksum + live.link.malformed} rejected` : "None"]]), h("a", { class: "button", href: "#live" }, "Open live monitoring")),
    card("c7", "Pins", table(["Part", "Arduino Uno", "Note"], [["INA219", "A4 (SDA), A5 (SCL), 5 V, GND", "Address 0x40. In series with the resistor"], ["DS18B20", "D2, 5 V, GND", "4.7 kΩ from D2 to 5 V"], ["NTC divider", "A2", "10 kΩ from 5 V to A2, NTC from A2 to GND"], ["Raspberry Pi 5", "USB cable", "Never wire a 5 V pin to Pi GPIO"]]),
      note("Use the current-limited 3.3 V supply and resistor only. Do not connect a lithium cell or a vehicle battery."))),
    card("c12", "Wiring", wiring()),
    card("c12", "Events", eventTable(live.events))];
}

// --- account --------------------------------------------------------------------------------
async function contactsCard() {
  const list = await api("/api/contacts");
  const confirm = (c) => h("form", { class: "controls", onsubmit: async (e) => { e.preventDefault(); try { await api(`/api/contacts/${c.id}/confirm`, { code: new FormData(e.target).get("code") }); toast("Contact confirmed", "ok"); rerender(); } catch (x) { toast(x.message, "stop"); } } },
    h("input", { name: "code", "aria-label": `Code from ${c.name}`, inputmode: "numeric", pattern: "[0-9]{6}", maxlength: "6", required: "", placeholder: "6-digit code" }), h("button", {}, "Confirm"));
  const add = h("form", { class: "controls", onsubmit: async (e) => { e.preventDefault();
    try { const r = await api("/api/contacts", Object.fromEntries(new FormData(e.target))); toast(r.demo_code ? `DEMO code: ${r.demo_code}. No SMS was sent.` : "Code sent to your contact", "ok"); rerender(); } catch (x) { toast(x.message, "stop"); } } },
    h("label", {}, "Name", h("input", { name: "name", maxlength: "60", required: "", autocomplete: "off" })),
    h("label", {}, "Country code", h("select", { name: "country" }, COUNTRIES.map(([c, n]) => h("option", { value: c }, `${c} ${n}`)))),
    h("label", {}, "Phone number", h("input", { name: "phone", inputmode: "numeric", maxlength: "15", required: "", autocomplete: "off" })),
    h("label", {}, "Language", h("select", { name: "language" }, [["ta", "Tamil"], ["en", "English"]].map(([v, t]) => h("option", { value: v }, t)))), h("button", {}, "Add contact"));
  return card("c12", "Emergency contacts", list.length ? table(["Name", "Phone", "Status", ""], list.map((c) => [c.name, `Ends in ${c.phone_hint}`, c.confirmed ? pill("ok", "Agreed") : confirm(c),
    h("div", { class: "controls" }, h("button", { type: "button", class: "ghost", onclick: act(async () => { await navigator.clipboard.writeText(new URL(c.stop_link, location.href).href); }, "Link copied. Send it to your contact") }, "Copy opt-out link"), h("button", { type: "button", class: "ghost", onclick: act(async () => { await api(`/api/contacts/${c.id}/remove`, {}); rerender(); }) }, "Remove"))])) : h("p", { class: "muted" }, "No contacts yet."),
    list.length < 3 ? add : null, note("A contact is called only if a critical alert is not acknowledged. They must first agree by giving you the code sent to their phone. HEALTHHALO never contacts emergency services."));
}
export async function profile() {
  const u = state.user, lang = h("select", { name: "language" }, [["en", "English"], ["ta", "தமிழ் (Tamil)"], ["tanglish", "Tanglish"]].map(([v, t]) => h("option", { value: v, selected: v === u.language }, t)));
  const names = { browser: "Browser notifications", voice: "Speak new alerts aloud in this browser", sms: "SMS", email: "Email", call: "Phone call for unanswered critical alerts" };
  const boxes = Object.entries(names).map(([k, t]) => { const b = h("input", { type: "checkbox", name: k }); b.checked = u.consent[k]; return h("label", { class: "check" }, b, t); });
  const save = h("form", { class: "stack", onsubmit: async (e) => {
    e.preventDefault(); const f = e.target, consent = Object.fromEntries(Object.keys(names).map((k) => [k, f.elements[k].checked]));
    if (consent.browser && "Notification" in window && Notification.permission === "default") await Notification.requestPermission();
    try { await api("/api/profile", { language: lang.value, consent }); Object.assign(u, { language: lang.value, consent }); toast("Saved", "ok"); } catch (x) { toast(x.message, "stop"); }
  } }, h("label", { class: "field" }, "Alert and assistant language", lang), h("fieldset", {}, h("legend", {}, "Ways you agree to be contacted"), ...boxes), h("button", {}, "Save"));
  return [row(card("c5", "Account", facts([["Username", u.username], ["Role", u.role], ["Phone", u.phone_hint ? `Ends in ${u.phone_hint}${u.phone_proof === "demo" ? ". Not verified: only a demo code was used" : ""}` : "Not stored"], ["Authenticator app", u.app ? "In use" : "Not set up"], ["Member since", when(u.created_at)]]), ...appSetup(u)),
    card("c7", "Messages", save, note("In-app alerts are always on. Everything else is off until you turn it on. You can withdraw at any time."))), await contactsCard()];
}
// The stronger second check is a choice. The account changes only after a code from the app is given.
function appSetup(u) {
  if (u.app) return [];
  const box = h("div", {});
  const text = (id, value) => h("output", { id, class: "key" }, value);
  const input = (label, attrs) => h("label", { class: "field" }, label, h("input", { required: "", ...attrs }));
  const ask = (fields, action, send) => box.replaceChildren(h("form", { class: "stack", onsubmit: async (e) => {
    e.preventDefault(); const d = Object.fromEntries(new FormData(e.target));
    try { await send(d); } catch (x) { toast(x.message, "stop"); }
  } }, ...fields, h("button", {}, action)));
  const begin = () => ask([h("p", { class: "muted" }, "Your password first."), input("Password", { name: "password", type: "password", autocomplete: "current-password" })], "Show the key", async (d) => {
    const s = await api("/api/profile/app", d);
    ask([h("p", {}, "Add this key to an authenticator app (time-based), or ", h("a", { href: s.link }, "open the app"), " on this phone."), text("app-secret", s.secret.match(/.{4}/g).join(" ")),
      input("6-digit code from the app", { name: "code", inputmode: "numeric", autocomplete: "one-time-code", pattern: "[0-9]{6}", maxlength: "6" })], "Turn on", async (c) => {
      const done = await api("/api/profile/app/confirm", c); Object.assign(u, done, { app: true });
      box.replaceChildren(h("p", {}, "The app is on. Save this new recovery key. It is shown only now; an older key no longer works."), text("recovery-key", done.recovery_key), h("button", { type: "button", onclick: () => location.reload() }, "I have saved it"));
    });
  });
  box.append(h("button", { type: "button", class: "ghost", onclick: begin }, "Set up an authenticator app"), note("Optional. It protects your account far better than a code shown on the page."));
  return [box];
}
export async function security() {
  const d = await api("/api/security");
  return [row(card("c6", "Signed-in sessions", table(["Started", "Last used", "Ends"], d.sessions.map((x) => [when(x.created_at), when(x.seen_at), when(x.expires_at)])),
    h("div", {}, h("button", { type: "button", onclick: act(async () => { await api("/api/auth/logout", { everywhere: true }); state.signedOut(); }) }, "Sign out everywhere"))),
    card("c6", "How your account is protected", h("ul", { class: "reasons" }, ["Passwords are stored as Argon2id hashes.", state.user.phone_hint ? "Your phone number is encrypted." : "No phone number is stored for your account.", state.user.app ? "Every sign-in needs a code from your authenticator app. Each code works once." : "Every sign-in needs a one-time code: 5 minutes, 5 attempts.", "5 wrong passwords lock the account for 15 minutes.", "Sessions end after 1 hour without use, or after 12 hours.", state.mode === "demo" ? "Demo mode shows codes on screen, so it is not secure for real use." : state.user.app ? "Your recovery key resets a forgotten password or a lost phone." : state.demoOtp ? "Sign-in codes are shown on the page. That is a demonstration, not protection. Set up an authenticator app in Profile." : "Codes go only to your phone."].map((t) => h("li", {}, t))))),
    card("c12", "Recent account activity", table(["Time", "Event", "Detail"], d.events.map((x) => [when(x.at), x.action, x.detail])))];
}
export async function settings() {
  const voices = await voiceReady();
  const toggle = (text, on, change) => { const b = h("input", { type: "checkbox" }); b.checked = on; b.addEventListener("change", () => change(b.checked)); return h("label", { class: "check" }, b, text); };
  const local = { "tts-ta": "Tamil speech", "tts-en": "English speech", "asr-ta": "Tamil voice input", "asr-en": "English voice input" };
  return [row(card("c6", "Appearance and motion",
    toggle("Light theme", document.documentElement.dataset.theme === "light", (v) => $("theme").click()),
    toggle("Reduce motion", localStorage.getItem("hh-motion") === "off", (v) => { localStorage.setItem("hh-motion", v ? "off" : "on"); toast("Applies to the next scene", "ok"); }),
    toggle("Sound in the opening film", sound.enabled(), sound.setEnabled),
    h("button", { type: "button", class: "ghost", onclick: () => { sessionStorage.removeItem("hh-intro"); document.dispatchEvent(new Event("hh-replay")); } }, "Play the opening film")),
    card("c6", "Voice models on this computer", table(["Feature", "Status"], Object.entries(local).map(([k, t]) => [t, voices[k] ? pill("ok", "Installed") : pill("info", "Not installed")])),
      note("Speech runs locally. Recordings are not stored or sent anywhere. The speech voices are licensed for non-commercial use only.")))];
}
export async function admin() {
  const d = await api("/api/admin"), y = d.system;
  return [row(card("c8", "Users", table(["Username", "Role", "Phone", "Status", ""], d.users.map((u) => {
    const role = h("select", { "aria-label": `Role of ${u.username}` }, ["viewer", "engineer", "admin"].map((r) => h("option", { selected: r === u.role }, r)));
    const send = (disabled) => act(async () => { await api(`/api/admin/users/${u.id}`, { role: role.value, disabled }); rerender(); }, "Saved");
    return [u.username, role, u.phone_hint ? `Ends in ${u.phone_hint}` : "None", u.disabled ? pill("stop", "Disabled") : !u.verified ? pill("info", "Unverified") : pill("ok", "Active"), h("div", { class: "controls" }, h("button", { type: "button", class: "ghost", onclick: send(!!u.disabled) }, "Save role"), h("button", { type: "button", class: "ghost", onclick: send(!u.disabled) }, u.disabled ? "Enable" : "Disable"))];
  }))), card("c4", "System", facts([["Mode", y.mode], ["Running for", `${Math.round(y.uptime_s / 60)} min`], ["Errors since start", y.errors ? `${y.errors}, last ${when(y.last_error_at)}` : "0"], ["Python", y.python], ["Database version", String(y.database_version)], ...Object.entries(y.channels).map(([k, v]) => [k, v]), ["Language model", y.language_model ?? "None (templates only)"]]),
    h("button", { type: "button", onclick: act(async () => { const b = await api("/api/admin/backup", {}); toast(`Backup ${b.file} saved. Your browser downloads a copy.`, "ok"); location.assign(`/api/admin/backups/${b.file}`); }) }, "Back up database"))),
    card("c12", "Audit log", table(["Time", "User", "Event", "Detail"], d.audit.map((x) => [when(x.at), x.username ?? "", x.action, x.detail])))];
}
