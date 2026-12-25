// Small SVG charts with keyboard-free hover. Every chart is also described by text or a table.
const NS = "http://www.w3.org/2000/svg";

export function s(tag, attrs = {}, ...kids) {
  const el = document.createElementNS(NS, tag);
  for (const [k, v] of Object.entries(attrs)) if (v != null) el.setAttribute(k, v);
  el.append(...kids);
  return el;
}

const tip = document.getElementById("tip");
export function showTip(event, text) {
  tip.textContent = text;
  tip.hidden = false;
  const { width, height } = tip.getBoundingClientRect();
  const x = Math.min(event.clientX + 14, innerWidth - width - 8);
  tip.style.left = `${Math.max(8, x)}px`;
  tip.style.top = `${Math.max(8, event.clientY - height - 12)}px`;
}
export const hideTip = () => { tip.hidden = true; };

export function ticks(lo, hi, n = 5) {
  const raw = (hi - lo) / n || 1;
  const mag = 10 ** Math.floor(Math.log10(raw));
  const step = [1, 2, 5, 10].find((m) => m * mag >= raw) * mag;
  const out = [];
  for (let k = Math.ceil(lo / step - 1e-9); k * step <= hi + step * 1e-9; k++) out.push(k * step);
  return { values: out, digits: Math.max(0, -Math.floor(Math.log10(step) + 1e-9)) };
}

function frame(width, height, box, x, y, opt) {
  const svg = s("svg", { class: "chart", viewBox: `0 0 ${width} ${height}`, role: "img",
    "aria-label": opt.label });
  for (const v of y.ticks.values) {
    svg.append(
      s("line", { class: "grid-line", x1: box.l, x2: box.r, y1: y.at(v), y2: y.at(v) }),
      s("text", { x: box.l - 8, y: y.at(v) + 4, "text-anchor": "end" },
        opt.yFormat ? opt.yFormat(v) : v.toFixed(y.ticks.digits)),
    );
  }
  for (const v of x.ticks.values) {
    svg.append(s("text", { x: x.at(v), y: box.b + 18, "text-anchor": "middle" },
      opt.xFormat ? opt.xFormat(v) : v.toFixed(x.ticks.digits)));
  }
  svg.append(
    s("line", { class: "axis-line", x1: box.l, x2: box.r, y1: box.b, y2: box.b }),
    s("text", { class: "label", x: box.r, y: height - 4, "text-anchor": "end" }, opt.xLabel ?? ""),
    s("text", { class: "label", x: 0, y: 12 }, opt.yLabel ?? ""),
  );
  return svg;
}

const linear = (lo, hi, a, b, n) =>
  ({ lo, hi, at: (v) => a + ((v - lo) / (hi - lo || 1)) * (b - a), ticks: ticks(lo, hi, n) });

// series: [{name, color, x:[], y:[], dash}], null y breaks the line
export function lineChart(series, opt) {
  const width = opt.width ?? 640, height = opt.height ?? 220;
  const box = { l: 54, r: width - 12, t: 24, b: height - 40 };
  const xs = series.flatMap((d) => d.x);
  const ys = series.flatMap((d) => d.y).filter((v) => v != null);
  if (!ys.length) return null;
  let [lo, hi] = opt.yRange ?? [Math.min(...ys), Math.max(...ys)];
  if (!opt.yRange) {
    const pad = Math.max((hi - lo) * 0.08, opt.minPad ?? 1e-6);
    lo -= pad; hi += pad;
  }
  const x = linear(Math.min(...xs), Math.max(...xs), box.l, box.r, width > 500 ? 7 : 4);
  const y = linear(lo, hi, box.b, box.t, 4);
  const svg = frame(width, height, box, x, y, opt);
  for (const m of opt.marks ?? []) {
    if (m.x < x.lo || m.x > x.hi) continue;
    svg.append(
      s("line", { x1: x.at(m.x), x2: x.at(m.x), y1: box.t, y2: box.b, stroke: "var(--ink-3)",
        "stroke-dasharray": "3 3" }),
      s("text", { class: "label", x: x.at(m.x) + (m.x > (x.lo + x.hi) / 2 ? -5 : 5), y: box.t + 10,
        "text-anchor": m.x > (x.lo + x.hi) / 2 ? "end" : "start" }, m.text),
    );
  }
  for (const d of series) {
    let path = "", pen = false;
    d.x.forEach((v, k) => {
      if (d.y[k] == null) { pen = false; return; }
      path += `${pen ? "L" : "M"}${x.at(v).toFixed(1)} ${y.at(d.y[k]).toFixed(1)}`;
      pen = true;
    });
    svg.append(s("path", { d: path, fill: "none", stroke: d.color, "stroke-width": 2,
      "stroke-linejoin": "round", "stroke-linecap": "round", "stroke-dasharray": d.dash }));
  }
  const cross = s("line", { class: "axis-line", y1: box.t, y2: box.b, visibility: "hidden" });
  svg.append(cross);
  svg.addEventListener("pointermove", (e) => {
    const r = svg.getBoundingClientRect();
    const at = x.lo + (((e.clientX - r.left) / r.width) * width - box.l) / (box.r - box.l) * (x.hi - x.lo);
    if (at < x.lo || at > x.hi) return;
    cross.setAttribute("x1", x.at(at)); cross.setAttribute("x2", x.at(at));
    cross.setAttribute("visibility", "visible");
    const lines = series.map((d) => {
      let best = 0;
      d.x.forEach((v, k) => { if (Math.abs(v - at) < Math.abs(d.x[best] - at)) best = k; });
      const v = d.y[best];
      return `${d.name}: ${v == null ? "missing" : (opt.valueFormat ?? ((q) => q.toFixed(3)))(v)}`;
    });
    showTip(e, [`${opt.xLabel}: ${(opt.xFormat ?? ((q) => q.toFixed(x.ticks.digits)))(at)}`, ...lines].join("\n"));
  });
  svg.addEventListener("pointerleave", () => { cross.setAttribute("visibility", "hidden"); hideTip(); });
  return svg;
}

export function legend(series) {
  const el = document.createElement("div");
  el.className = "legend";
  for (const d of series) {
    const item = document.createElement("span");
    const key = document.createElement("i");
    key.style.background = d.color;
    item.append(key, d.name);
    el.append(item);
  }
  return el;
}

// rows: [{label, value, lo, hi, text}] as a dot with its 95% interval
export function dotPlot(rows, opt) {
  const width = opt.width ?? 560, step = 38, left = opt.left ?? 170;
  const height = rows.length * step + 58;
  const box = { l: left, r: width - 64, t: 14, b: height - 42 };
  const x = linear(opt.range[0], opt.range[1], box.l, box.r, 4);
  const svg = frame(width, height, box, x, { ticks: { values: [] } }, opt);
  for (const v of x.ticks.values) {
    svg.append(s("line", { class: "grid-line", x1: x.at(v), x2: x.at(v), y1: box.t, y2: box.b }));
  }
  if (opt.reference != null) {
    svg.append(
      s("line", { x1: x.at(opt.reference), x2: x.at(opt.reference), y1: box.t, y2: box.b,
        stroke: "var(--ink-3)", "stroke-dasharray": "3 3" }),
      s("text", { class: "label", x: x.at(opt.reference), y: 10, "text-anchor": "middle" }, opt.referenceText));
  }
  rows.forEach((d, k) => {
    const cy = box.t + step * (k + 0.5);
    const g = s("g", {});
    g.append(
      s("rect", { x: 0, y: cy - step / 2, width, height: step, fill: "transparent" }),
      s("text", { class: "label", x: box.l - 12, y: cy + 4, "text-anchor": "end" }, d.label),
      s("line", { x1: x.at(d.lo), x2: x.at(d.hi), y1: cy, y2: cy, stroke: "var(--series-1)",
        "stroke-width": 2, "stroke-linecap": "round", opacity: 0.5 }),
      s("circle", { cx: x.at(d.value), cy, r: 6, fill: "var(--series-1)", stroke: "var(--surface)",
        "stroke-width": 2 }),
      s("text", { class: "label", x: box.r + 10, y: cy + 4 }, opt.format(d.value)));
    g.addEventListener("pointermove", (e) => showTip(e,
      `${d.label}\n${opt.format(d.value)} (95% interval ${opt.format(d.lo)} to ${opt.format(d.hi)})`));
    g.addEventListener("pointerleave", hideTip);
    svg.append(g);
  });
  return svg;
}

export function scatter(points, opt) {
  const width = 460, height = 400;
  const box = { l: 54, r: width - 12, t: 24, b: height - 44 };
  const x = linear(...opt.range, box.l, box.r, 5), y = linear(...opt.range, box.b, box.t, 5);
  const svg = frame(width, height, box, x, y, opt);
  svg.append(s("line", { x1: x.at(opt.range[0]), y1: y.at(opt.range[0]), x2: x.at(opt.range[1]),
    y2: y.at(opt.range[1]), class: "axis-line" }));
  for (const p of points) {
    const missed = Math.abs(p.value - p.truth) > p.half;
    const dot = s("circle", { cx: x.at(p.truth), cy: y.at(p.value), r: missed ? 5 : 3.5,
      fill: missed ? "var(--series-2)" : "var(--series-1)", "fill-opacity": missed ? 1 : 0.55 });
    dot.addEventListener("pointermove", (e) => showTip(e,
      `Cell ${p.cell}\nMeasured ${opt.format(p.truth)}\nPredicted ${opt.format(p.value)} ± ${opt.format(p.half)}`));
    dot.addEventListener("pointerleave", hideTip);
    svg.append(dot);
  }
  return svg;
}
