/* Small SVG chart toolkit for the dark theme. No external libraries, so the demo works offline. */
const SVGNS = "http://www.w3.org/2000/svg";
function S(tag, attrs, ...kids) {
  const e = document.createElementNS(SVGNS, tag);
  for (const k in attrs || {}) e.setAttribute(k, attrs[k]);
  kids.flat().forEach((c) => { if (c !== null && c !== undefined) e.append(c.nodeType ? c : document.createTextNode(String(c))); });
  return e;
}
const CC = { grid: "#16233b", axis: "#2a3a5c", text: "#8b9bb5", ink: "#e8eef9", blue: "#4c9aff", cyan: "#5fd6f5", teal: "#2dd4bf", amber: "#f5b942", violet: "#a78bfa", red: "#f87171", grey: "#7d8da8" };
function niceMax(v) { const steps = [5, 10, 20, 25, 50, 100]; return steps.find((s) => s >= v) || 100; }

function groupedBars({ categories, series, max, unit = "%", height = 300, width = 540 }) {
  const m = { l: 50, r: 14, t: 24, b: 56 }, w = width - m.l - m.r, h = height - m.t - m.b;
  const top = max || niceMax(Math.max(1, ...series.flatMap((s) => s.values.filter((v) => v !== null))));
  const svg = S("svg", { viewBox: `0 0 ${width} ${height}`, role: "img" });
  const ticks = 4;
  for (let i = 0; i <= ticks; i++) {
    const y = m.t + h - (h * i) / ticks, val = (top * i) / ticks;
    svg.append(S("line", { x1: m.l, x2: width - m.r, y1: y, y2: y, stroke: CC.grid, "stroke-width": 1 }), S("text", { x: m.l - 8, y: y + 4, "text-anchor": "end", fill: CC.text, "font-size": 13 }, Math.round(val) + unit));
  }
  const gw = w / categories.length, bw = Math.min(46, (gw * 0.72) / series.length);
  categories.forEach((cat, ci) => {
    const gx = m.l + gw * ci + gw / 2;
    const words = String(cat).split(" "), lines = [];
    let cur = "";
    words.forEach((wd) => { if ((cur + " " + wd).trim().length > 22) { lines.push(cur); cur = wd; } else cur = (cur + " " + wd).trim(); });
    lines.push(cur);
    lines.forEach((ln, li) => svg.append(S("text", { x: gx, y: height - m.b + 20 + li * 15, "text-anchor": "middle", fill: CC.text, "font-size": 13.5 }, ln)));
    series.forEach((s, si) => {
      const v = s.values[ci];
      if (v === null || v === undefined) return;
      const x = gx - (bw * series.length) / 2 + si * bw + 2, bh = Math.max(1.5, (h * Math.min(v, top)) / top), y = m.t + h - bh;
      svg.append(S("rect", { x, y, width: bw - 4, height: bh, rx: 5, fill: s.color }), S("text", { x: x + (bw - 4) / 2, y: y - 6, "text-anchor": "middle", fill: CC.ink, "font-size": 13.5, "font-weight": 600 }, (v >= 10 ? Math.round(v) : v.toFixed(1)) + unit));
    });
  });
  svg.append(S("line", { x1: m.l, x2: width - m.r, y1: m.t + h, y2: m.t + h, stroke: CC.axis, "stroke-width": 1.2 }));
  return svg;
}

function legend(items) {
  const d = document.createElement("div"); d.className = "legend";
  items.forEach(([name, color]) => { const s = document.createElement("span"), i = document.createElement("i"); i.style.background = color; s.append(i, document.createTextNode(name)); d.append(s); });
  return d;
}

function forest(items, margin) {
  const rowH = 30, left = 360, right = 24, width = 960, top = 28, bottom = 50, height = top + items.length * rowH + bottom;
  const lo = Math.min(margin - 0.03, ...items.map((i) => i.lo)) - 0.01, hi = Math.max(0.05, ...items.map((i) => i.hi)) + 0.01;
  const x = (v) => left + ((v - lo) / (hi - lo)) * (width - left - right - 200);
  const svg = S("svg", { viewBox: `0 0 ${width} ${height}`, role: "img" });
  const step = 0.1, start = Math.ceil(lo / step) * step;
  for (let k = 0; start + k * step <= hi; k++) { const v = Math.round((start + k * step) * 10) / 10; svg.append(S("line", { x1: x(v), x2: x(v), y1: top - 6, y2: height - bottom + 4, stroke: CC.grid }), S("text", { x: x(v), y: height - bottom + 22, "text-anchor": "middle", fill: CC.text, "font-size": 12 }, (v > 0 ? "+" : "") + (Object.is(v, -0) ? 0 : v).toFixed(1))); }
  svg.append(S("line", { x1: x(0), x2: x(0), y1: top - 6, y2: height - bottom + 4, stroke: "#c8d4ea", "stroke-width": 1.2 }), S("line", { x1: x(margin), x2: x(margin), y1: top - 6, y2: height - bottom + 4, stroke: CC.red, "stroke-width": 1.2, "stroke-dasharray": "5 4" }));
  svg.append(S("text", { x: x(margin), y: top - 12, "text-anchor": "middle", fill: CC.red, "font-size": 12 }, "margin " + margin.toFixed(2)));
  const col = { agent: CC.blue, trust: CC.teal, ablation: CC.violet };
  items.forEach((it, i) => {
    const y = top + i * rowH + rowH / 2;
    if (i % 2 === 0) svg.append(S("rect", { x: 0, y: y - rowH / 2, width, height: rowH, fill: "rgba(255,255,255,.018)" }));
    svg.append(S("text", { x: left - 14, y: y + 4.5, "text-anchor": "end", fill: CC.ink, "font-size": 13 }, it.label),
      S("line", { x1: x(it.lo), x2: x(it.hi), y1: y, y2: y, stroke: col[it.kind] || CC.cyan, "stroke-width": 3.5, "stroke-linecap": "round" }), S("circle", { cx: x(it.mean), cy: y, r: 5, fill: "#fff" }),
      S("text", { x: width - right, y: y + 4.5, "text-anchor": "end", fill: CC.text, "font-size": 12, "font-family": "ui-monospace,Menlo,monospace" }, `${it.mean >= 0 ? "+" : ""}${it.mean.toFixed(3)}  [${it.lo.toFixed(3)}, ${it.hi.toFixed(3)}]`));
  });
  svg.append(S("text", { x: left + (width - left - right - 200) / 2, y: height - 8, "text-anchor": "middle", fill: CC.text, "font-size": 12.5 }, "Paired change in F1 (95% interval)"));
  return svg;
}

const MARK = { "Standard RAG": ["#7d8da8", "circle"], "Agentic RAG": [CC.blue, "square"], "Agentic + caution prompt": [CC.red, "tri"], "Trust-aware, strict": [CC.teal, "diamond"], "Trust-aware, lenient": [CC.amber, "plus"], "Trust-aware, strict, no retrieval": [CC.violet, "down"] };
function marker(shape, x, y, color) {
  const r = 7;
  if (shape === "circle") return S("circle", { cx: x, cy: y, r, fill: color });
  if (shape === "square") return S("rect", { x: x - r, y: y - r, width: 2 * r, height: 2 * r, rx: 2, fill: color });
  if (shape === "tri") return S("path", { d: `M${x} ${y - r - 1} L${x + r + 1} ${y + r} L${x - r - 1} ${y + r} Z`, fill: color });
  if (shape === "down") return S("path", { d: `M${x} ${y + r + 1} L${x + r + 1} ${y - r} L${x - r - 1} ${y - r} Z`, fill: color });
  if (shape === "diamond") return S("path", { d: `M${x} ${y - r - 2} L${x + r + 2} ${y} L${x} ${y + r + 2} L${x - r - 2} ${y} Z`, fill: color });
  return S("path", { d: `M${x - r} ${y} H${x + r} M${x} ${y - r} V${y + r}`, stroke: color, "stroke-width": 4, "stroke-linecap": "round", fill: "none" });
}
function scatter(points, { width = 420, height = 320, title }) {
  const m = { l: 56, r: 18, t: 38, b: 50 }, w = width - m.l - m.r, h = height - m.t - m.b;
  const xs = points.map((p) => p.coverage), ys = points.map((p) => p.precision);
  const x0 = Math.floor(Math.min(...xs, 0.95) * 20) / 20 - 0.03, x1 = 1.04, y0 = Math.max(0, Math.floor(Math.min(...ys) * 20) / 20 - 0.04), y1 = Math.min(1, Math.ceil(Math.max(...ys) * 20) / 20 + 0.04);
  const X = (v) => m.l + ((v - x0) / (x1 - x0)) * w, Y = (v) => m.t + h - ((v - y0) / (y1 - y0)) * h;
  const svg = S("svg", { viewBox: `0 0 ${width} ${height}`, role: "img" });
  svg.append(S("text", { x: m.l, y: 22, fill: CC.ink, "font-size": 15, "font-weight": 650 }, title));
  for (let i = 0; i <= 4; i++) {
    const yv = y0 + ((y1 - y0) * i) / 4, xv = x0 + ((x1 - x0) * i) / 4;
    svg.append(S("line", { x1: m.l, x2: width - m.r, y1: Y(yv), y2: Y(yv), stroke: CC.grid }), S("text", { x: m.l - 8, y: Y(yv) + 4, "text-anchor": "end", fill: CC.text, "font-size": 11.5 }, yv.toFixed(2)),
      S("text", { x: X(xv), y: height - m.b + 20, "text-anchor": "middle", fill: CC.text, "font-size": 11.5 }, xv.toFixed(2)));
  }
  svg.append(S("line", { x1: m.l, x2: width - m.r, y1: m.t + h, y2: m.t + h, stroke: CC.axis }), S("line", { x1: m.l, x2: m.l, y1: m.t, y2: m.t + h, stroke: CC.axis }),
    S("text", { x: m.l + w / 2, y: height - 8, "text-anchor": "middle", fill: CC.text, "font-size": 12 }, "Answers given, relative to Agentic RAG"),
    S("text", { x: 14, y: m.t + h / 2, "text-anchor": "middle", fill: CC.text, "font-size": 12, transform: `rotate(-90 14 ${m.t + h / 2})` }, "Precision of answers"));
  points.forEach((p) => { const [color, shape] = MARK[p.label] || [CC.cyan, "circle"]; const g = S("g", {}, marker(shape, X(p.coverage), Y(p.precision), color), S("title", {}, `${p.label}: ${(p.coverage * 100).toFixed(0)}% of the answers, precision ${p.precision.toFixed(3)}`)); svg.append(g); });
  return svg;
}
function markerLegend(labels) {
  const d = document.createElement("div"); d.className = "legend";
  labels.forEach((l) => { const [color, shape] = MARK[l] || [CC.cyan, "circle"], s = document.createElement("span"); const sv = S("svg", { width: 16, height: 16, viewBox: "0 0 16 16", style: "vertical-align:-3px;margin-right:7px" }, marker(shape, 8, 8, color)); s.append(sv, document.createTextNode(l)); d.append(s); });
  return d;
}
