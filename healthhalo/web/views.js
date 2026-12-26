// Battery-C, evidence and live pages.
import { dotPlot, legend, lineChart, s, scatter } from "./charts.js";
import { $, api, can, card, ci, current, decisionPill, facts, faultBanner, h, needData, note, num, pct, pick, pickQuery, pill, recordingControls, row, size, state, table, verdict } from "./kit.js";

const rerender = () => state.rerender();

export async function prediction() {
  needData();
  const [a, { manifest, metrics: m }] = await Promise.all([current(), api("/api/experiments/E02")]);
  const e = a.assessment.estimates[0];
  const names = { mean: "Mean, ignores input", window_ratio: "Window charge ratio", linear: "Linear (in use)", random_forest: "Random forest" };
  return [
    card("c12", null, recordingControls(rerender), faultBanner(a), verdict(a),
      e && a.laboratory_reference != null ? note(`Laboratory measurement for this test: ${pct(a.laboratory_reference)}. It is shown for evaluation and was not given to the model.`) : null),
    row(
      card("c7", "Baselines on held-out cells, clean data",
        table(["Model", "Mean absolute error", "Coverage", "Worst cell", "Half-width"],
          Object.entries(m.models).map(([k, r]) => [names[k], `${pct(r.mae)} (${pct(r.mae_ci95[0])} to ${pct(r.mae_ci95[1])})`,
            pct(r.coverage), pct(r.worst_cell_coverage), pct(r.median_half_width)]), [1, 2, 3, 4]),
        note(`${m.cells} cells and ${m.records} tests; each cell is tested by a model that never saw it. Errors are in points of rated capacity, with 95% intervals over cells. Run ${manifest.run_id}.`),
        note("Linear is used although the forest is more accurate here, because its interval widens on unfamiliar input. The worst cell falls below the 90% target.")),
      card("c5", "Predicted against measured", legend([{ name: "Truth inside interval", color: "var(--series-1)" }, { name: "Truth outside interval", color: "var(--series-2)" }]),
        scatter(m.linear_points, { range: [0.3, 1.25], format: pct, xFormat: (v) => pct(v, 0), yFormat: (v) => pct(v, 0),
          xLabel: "Measured state of health", yLabel: "Predicted", label: "Predicted against measured state of health on clean held-out records" }))),
  ];
}

export function tracePair(a, key, opt) {
  const series = [];
  const minutes = (d) => d.t.map((t) => (t == null ? null : t / 60));
  if (a.clean_telemetry) series.push({ name: "Original", color: "var(--series-1)", x: minutes(a.clean_telemetry), y: a.clean_telemetry[key] });
  series.push({ name: a.clean_telemetry ? "With fault" : "Recorded", color: a.clean_telemetry ? "var(--series-2)" : "var(--series-1)", x: minutes(a.telemetry), y: a.telemetry[key] });
  const marks = a.simulated_fault?.onset_s > 0 ? [{ x: a.simulated_fault.onset_s / 60, text: "Fault starts" }] : [];
  return [series.length > 1 ? legend(series) : null, lineChart(series, { ...opt, marks, xLabel: "Minutes" })];
}

export async function faults() {
  needData();
  const [a, live] = await Promise.all([current(), api("/api/live?since=999999999")]);
  const f = a.simulated_fault;
  const known = f && f.onset_s != null;
  return [
    card("c12", null, recordingControls(rerender), faultBanner(a), h("div", {}, decisionPill(a.decision))),
    row(
      card("c6", "Voltage", ...tracePair(a, "v", { yLabel: "V", label: "Voltage during the discharge window" })),
      card("c6", "Current", ...tracePair(a, "i", { yLabel: "A", minPad: 0.01, valueFormat: (v) => v.toFixed(4), label: "Current during the discharge window" }))),
    card("c12", "Checks that fired",
      a.findings.length ? table(["Check", "Severity", "Measured", "Warning limit", "Detected at", "Latency"], a.findings.map((x) => [
        x.label, x.severity === "ABSTAIN" ? pill("stop", "Abstain") : pill("warn", "Warning"),
        `${num(x.statistic)} ${x.unit}`, `${num(x.limit)} ${x.unit}`, `${Math.round(x.detected_at_s)} s`,
        known && x.detected_at_s >= f.onset_s ? `${Math.round(x.detected_at_s - f.onset_s)} s` : "n/a"]), [2, 3, 4, 5])
        : h("p", {}, f ? "No check fired. This simulated fault went unnoticed." : "No check fired."),
      note(`Checks run: ${a.checks_run.join(", ")}. A finding means unusual data. It does not prove tampering or identify a broken part.`)),
    card("c12", "Live session events", eventTable(live.events)),
  ];
}
export function eventTable(events) {
  if (!events?.length) return h("p", { class: "muted" }, "No events. Start a source in Live monitoring.");
  return table(["Time", "Event", "Level", "Detail"], events.slice(0, 40).map((e) => [
    `${e.at_s.toFixed(1)} s`, e.check,
    { WARNING: () => pill("warn", "Warning"), ABSTAIN: () => pill("stop", "Abstain"), CLEARED: () => pill("ok", "Cleared") }[e.severity]?.() ?? pill("info", "Note"),
    e.detail]));
}

export const POLICY = { never: "Always answer", width: "Interval width", quality: "Sensor quality", both: "Both (in use)", both_ref: "Both, current known" };
export async function uncertainty() {
  needData();
  const [a, { manifest, metrics: m }] = await Promise.all([current(), api("/api/experiments/E04")]);
  const g = state.status.gate;
  const e = a.assessment.estimates[0];
  const plot = (key, title, max) => dotPlot(Object.entries(m.overall.policies).map(([k, p]) => ({
    label: POLICY[k], value: p[key].value, lo: p[key].ci95[0], hi: p[key].ci95[1] })),
    { range: [0, max], format: (v) => pct(v), xFormat: (v) => pct(v, 0), xLabel: "Share of all corrupted cases", label: title });
  const w = m.matched_answer_rate;
  return [
    card("c12", null, recordingControls(rerender), faultBanner(a), verdict(a)),
    row(
      card("c6", "Decision gate", table(["Rule", "Limit", "Now"], [
        ["Window covered, 4.0 V to 3.6 V", "Required", a.assessment.reasons.some((r) => r.includes("window")) ? "Not met" : "Met"],
        ["Interval half-width", `at most ${pct(g.max_half_width, 0)}`, e ? pct((e.upper - e.lower) / 2) : "Withheld"],
        ["Sensor checks: warn", `${g.warn_margin}x the clean maximum`, `${a.findings.filter((f) => f.severity === "WARNING").length} fired`],
        ["Sensor checks: abstain", `${g.abstain_ratio}x the warning limit`, `${a.findings.filter((f) => f.severity === "ABSTAIN").length} fired`],
        ["Known test current", g.use_current_reference ? "On" : "Off", g.use_current_reference ? "Used" : "Not used"]]),
        note("Limits are set in config/gate.yaml. They are engineering choices, not safety limits.")),
      card("c6", "Evidence grades", table(["Grade", "Mean absolute error", "Error above 10 points"],
        Object.entries(m.error_by_grade).map(([k, r]) => [k, pct(r.mae), pct(r.share_large)]), [1, 2]),
        note("Measured over clean and simulated-fault cases. Grade B had a larger error than C, because the faults that pass every check are the harmful ones. A grade describes data quality. It is not an accuracy rating."))),
    row(
      card("c6", "Unflagged errors above 10 points", plot("silent_large", "Silent large errors by policy", 0.2)),
      card("c6", "Cases answered without a warning", plot("normal", "Normal answers by policy", 1))),
    card("c12", "Do the sensor checks beat a tighter width limit?",
      h("p", {}, `Not in this pilot. At the same normal-answer rate (${pct(w.normal_rate)}), a tighter width limit left ${pct(w.silent_large.width.value)} unflagged large errors and the combined gate left ${pct(w.silent_large.both.value)}.`),
      note(`Equal weight for 19 fault types and 5 severities, which is not how often faults occur in use. Exploratory, 24 cells. Run ${manifest.run_id}.`)),
  ];
}

export const METRICS = {
  recall: { name: "Detection rate", color: "--series-1", get: (l) => l.recall },
  reference: { name: "Detection rate, current known", color: "--series-1", get: (l) => l.recall_with_reference },
  silent: { name: "Silent interval misses", color: "--series-2", get: (l) => l.policies.both.silent_miss },
  coverage: { name: "Interval coverage", color: "--series-1", get: (l) => l.interval_coverage },
  mae: { name: "Mean absolute error", color: "--series-2", get: (l) => l.mae, scale: 0.3 },
};
let metric = "silent", chosen = "F05I";
export async function lab() {
  const { manifest, metrics: m } = await api("/api/experiments/E04");
  const spec = METRICS[metric];
  const heat = h("div", { class: "scroll" }, h("table", { class: "heat" },
    h("thead", {}, h("tr", {}, h("th", {}), [1, 2, 3, 4, 5].map((k) => h("th", { scope: "col" }, `Severity ${k}`)))),
    h("tbody", {}, Object.entries(m.families).map(([id, f]) => h("tr", {},
      h("th", { scope: "row" }, h("button", { class: "fam", type: "button", "aria-pressed": String(id === chosen), onclick: () => { chosen = id; rerender(); } }, f.name)),
      f.by_level.map((l) => {
        const v = spec.get(l).value;
        const share = Math.min(1, (v ?? 0) / (spec.scale ?? 1));
        return h("td", { class: v == null ? "none" : null, title: `${f.name}, ${size(l.size, f.unit)}`,
          style: v == null ? null : `background: color-mix(in srgb, var(${spec.color}) ${Math.round(share * 58)}%, var(--sunken))` },
          v == null ? "none" : pct(v, 0));
      }))))));
  const f = m.families[chosen], fa = m.false_alarm.base.value;
  const names = [["recall", (l) => l.recall.value, "var(--series-1)", "Detected"], ["miss", (l) => l.policies.both.silent_miss.value, "var(--series-2)", "Silent miss"]];
  const series = names.map(([, get, color, name]) => ({ name, color, x: [1, 2, 3, 4, 5], y: f.by_level.map(get) }));
  return [
    h("p", { class: "lede" }, `Real held-out recordings with simulated faults: ${m.corrupted_cases.toLocaleString("en")} cases from ${m.cells} cells. These are not recordings of failed sensors.`),
    card("c12", "Fault type and severity",
      h("div", { class: "controls", role: "group", "aria-label": "Measure" }, Object.entries(METRICS).map(([k, d]) =>
        h("button", { type: "button", class: "ghost", "aria-pressed": String(k === metric), onclick: () => { metric = k; rerender(); } }, d.name))),
      heat, note("Silent interval miss: the gate said Normal and the measured value lay outside the interval. “none” means no case produced an estimate. Select a fault for detail.")),
    row(
      card("c5", f.name, legend(series),
        lineChart(series, { height: 260, width: 460, yRange: [0, 1], yFormat: (v) => pct(v, 0), xFormat: (v) => String(Math.round(v)), valueFormat: (v) => pct(v), xLabel: "Severity", yLabel: "Share of cases", label: `Detection and silent misses for ${f.name}` }),
        note(f.source ? `Severity ${f.sourced_levels.join(" and ")} from: ${f.source}. Other levels are illustrative.` : "All levels are illustrative. No sensor source has been found.")),
      card("c7", `${f.name}: detail`,
        table(["Severity", "Size", "Recall", "Precision", "Latency", "Error", "Seed spread"], f.by_level.map((l) => [
          l.level, size(l.size, f.unit), pct(l.recall.value, 0),
          l.recall.value > fa + 0.1 ? pct(l.precision_equal_mix, 0) : "n/a",
          l.recall.value > fa + 0.1 && l.median_latency_s != null ? `${Math.round(l.median_latency_s)} s` : "n/a",
          pct(l.mae.value), pct(l.recall_sd_over_seeds, 2)]), [2, 3, 4, 5, 6]),
        note(`False-alarm rate on clean records: ${ci(m.false_alarm.base)}. Precision assumes equal numbers of clean and faulty records. Precision and latency are omitted where detection is no better than false alarms. Seed spread is the standard deviation of recall over three seeds.`))),
    card("c12", "Broken records found in the published data",
      table(["Cell", "Test", "Problem", "Decision"], m.natural_defects.map((d) => [d.cell, d.rpt, d.problem, decisionPill(d.decision)])),
      note(`These defects are real, not simulated. Run ${manifest.run_id}.`)),
  ];
}

export async function reportView() {
  needData();
  const a = await current();
  const url = `/api/report?${pickQuery()}`;
  return [card("c12", null, recordingControls(rerender), faultBanner(a),
    h("div", { class: "controls" }, h("a", { class: "button", href: `${url}&download=true` }, "Download report"),
      h("button", { type: "button", class: "ghost", onclick: () => $("report").contentWindow.print() }, "Print or save as PDF")),
    h("iframe", { id: "report", src: url, title: "Battery Health Evidence Report" }))];
}

export async function history() {
  const runs = await api("/api/experiments");
  if (!runs.length) return [h("div", { class: "card empty" }, "No experiment runs yet. See Reproduce in README.md.")];
  const names = { E02: "Clean baselines", E04: "Battery-C pilot", E07: "Models, risk score and history check", E08: "Remaining useful life", E09: "External cells", E10: "HALO AI understanding", E11: "Interval width on unfamiliar cells", E12: "CALCE external cell", E13: "Detection and calibration", E14: "Prediction Coherence Audit", E15: "Why outside cells fail", S00: "Maths audit", "SYN-v1": "Synthetic data" };
  return runs.map((r) => card("c12", `${names[r.experiment_id] ?? r.experiment_id}`,
    facts([["Run", r.run_id], ["Time", `${r.created_at.slice(0, 19).replace("T", " ")} UTC`],
      ["Data", r.is_synthetic ? "Synthetic or simulated only" : `ISU-ILCC subset. ${Object.entries(r.inputs).map(([k, v]) => `${k} ${v.slice(0, 10)}`).join(", ")}`],
      ["Code", `Version ${r.code.version}, ${r.code.git_commit ? r.code.git_commit.slice(0, 10) : "not committed"}${r.code.git_dirty ? ", with uncommitted changes" : ""}`],
      ["Environment", `Python ${r.environment.python}, ${r.environment.platform}`],
      ["Limitations", r.limitations.join(" ")]]),
    h("details", {}, h("summary", {}, "Full manifest"), h("pre", {}, JSON.stringify(r, null, 2)))));
}

// --- live -----------------------------------------------------------------------------------
let timer = null;
export const stopLive = () => clearInterval(timer);
export async function live() {
  const samples = [];
  let startError = "";
  const panel = h("div", { class: "stack" }), charts = h("div", { class: "row" }), log = h("div");
  const run = async (body) => {
    startError = "";
    try { await api("/api/live/start", body); samples.length = 0; } catch (e) { startError = e.message; }
    await poll();
  };
  const port = h("input", { placeholder: "COM3 or /dev/ttyACM0", "aria-label": "Serial port" });
  const canReplay = !state.status.problem;
  const bar = h("div", { class: "controls" },
    h("button", { type: "button", disabled: !can("engineer"), onclick: () => run({ kind: "mock" }) }, "Start mock bench"),
    h("button", { type: "button", class: "ghost", disabled: !canReplay, onclick: () => run({ kind: "replay", cell: pick.cell, rpt: pick.rpt }) },
      canReplay ? `Replay cell ${pick.cell}, test ${pick.rpt}` : "Replay needs data"),
    h("label", {}, "Arduino port", port),
    h("button", { type: "button", class: "ghost", onclick: () => run({ kind: "serial", port: port.value.trim() }) }, "Connect"),
    h("button", { type: "button", class: "ghost", disabled: !can("engineer"), onclick: async () => { await api("/api/live/stop", {}).catch(() => {}); await poll().catch(() => {}); } }, "Stop"),
    can("engineer") ? h("a", { class: "button ghost", href: "/api/live/recording" }, "Download readings") : null);
  const inject = h("div", { class: "controls", role: "group", "aria-label": "Inject a software fault" });

  async function poll() {
    const d = await api(`/api/live?since=${samples.length}`);
    if (d.kind && d.since === 0) samples.length = 0;
    if (d.kind) samples.push(...d.samples);
    const last = samples.at(-1);
    const running = d.state === "running";
    inject.replaceChildren(...[null, ...state.status.live_faults].map((f) => h("button", { type: "button", class: "ghost",
      disabled: !running, "aria-pressed": String(running && (d.injected ?? null) === f),
      onclick: async () => { await api("/api/live/inject", { fault: f }); await poll().catch(() => {}); } }, f ? f[0].toUpperCase() + f.slice(1) : "No fault")));
    if (!d.kind) {
      panel.replaceChildren(startError ? h("p", { class: "banner stop" }, startError) : "", h("p", { class: "muted" }, "No source is running."));
      return;
    }
    const stale = running && d.link.silent_s > 3;
    panel.replaceChildren(
      startError ? h("p", { class: "banner stop" }, startError) : "",
      h("h2", {}, d.label),
      h("div", { class: "controls" },
        pill(d.state === "error" || stale ? "stop" : running ? "ok" : "info", stale ? `No data for ${Math.round(d.link.silent_s)} s` : d.state[0].toUpperCase() + d.state.slice(1)),
        d.assessment ? decisionPill(d.assessment.decision) : "",
        ...(d.active.length ? d.active.map((x) => pill("warn", x.check)) : [d.baseline_ready ? pill("ok", "Signal checks pass") : pill("info", "Learning baseline")])),
      d.error ? h("p", { class: "banner stop" }, d.error) : "",
      facts([["Device", d.device ?? "waiting"], ["Latest", last ? `${last[1]?.toFixed(3) ?? "missing"} V, ${last[2] == null ? "missing" : (last[2] * 1000).toFixed(1)} mA, ${last[3] == null ? "no temperature" : `${last[3].toFixed(1)} °C`}` : "waiting"],
        ["Link", `${d.link.received} lines received, ${d.link.lost} lost, ${d.link.checksum} failed checksum, ${d.link.malformed} malformed, ${d.link.restarts} restarts`],
        ["State of health", d.assessment?.assessment.estimates[0] ? `${pct(d.assessment.assessment.estimates[0].value)} (${pct(d.assessment.assessment.estimates[0].lower)} to ${pct(d.assessment.assessment.estimates[0].upper)})` : `No reliable estimate. ${d.assessment?.assessment.reasons[0] ?? ""}`],
        ["Clocks", !d.clock ? "Not compared for a replay" : `Device and computer differ by ${d.clock.difference_s.toFixed(2)} s${d.clock.drift_percent == null ? ". Drift is judged after one minute" : `, drift ${d.clock.drift_percent.toFixed(2)}%`}`],
        ["Detection latency", d.detection_latency_s == null ? "n/a" : `${d.detection_latency_s.toFixed(1)} s after injection`]]));
    if (last) {
      const view = d.kind === "replay" ? samples : samples.slice(-240);
      const t = view.map((r) => r[0]);
      const plot = (k, title, unit, scale, pad, digits) => {
        const c = lineChart([{ name: title, color: "var(--series-1)", x: t, y: view.map((r) => (r[k] == null ? null : r[k] * scale)) }],
          { yLabel: unit, xLabel: "Device time, s", minPad: pad, width: 520, height: 210, valueFormat: (v) => `${v.toFixed(digits)} ${unit}`, label: `${title} over time` });
        return c && card(view.some((r) => r[3] != null) ? "c4" : "c6", title, c);
      };
      charts.replaceChildren(...[plot(1, "Voltage", "V", 1, 0.02, 3), plot(2, "Current", "mA", 1000, 1, 1), plot(3, "Temperature", "°C", 1, 1, 1)].filter(Boolean));
    }
    log.replaceChildren(eventTable(d.events));
  }
  await poll();
  timer = setInterval(() => poll().catch((e) => panel.replaceChildren(h("p", { class: "banner stop" }, `Lost contact with the local server. ${e.message}`))), 1000);
  return [card("c12", null, bar, panel), charts,
    card("c12", "Software fault injection", inject, note("Changes readings after they arrive, so the checks can be seen working. This does not imitate a real failed sensor.")),
    card("c12", "Events", log),
    note("The mock bench is synthetic: a supply across a resistor, not a battery. Bench signals never produce a state of health. A replay sends a real recording through the same serial protocol, faster than real time.")];
}

