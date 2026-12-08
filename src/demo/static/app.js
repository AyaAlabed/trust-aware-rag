/* Trust-Aware Agentic RAG: demo front end. Pages: Home, History, Results, About. Every number shown comes from the stored runs (or a live run). */
"use strict";
const $ = (s, r = document) => r.querySelector(s);
function h(tag, cls, text) { const e = document.createElement(tag); if (cls) e.className = cls; if (text !== undefined && text !== null) e.textContent = text; return e; }
const reduce = matchMedia("(prefers-reduced-motion: reduce)").matches;
const sleep = (ms) => new Promise((r) => setTimeout(r, reduce ? 0 : ms));
async function api(path, opts) {
  const r = await fetch(path, opts);
  if (!r.ok) { let m = r.statusText; try { m = (await r.json()).detail || m; } catch (e) {} throw new Error(m); }
  return r.json();
}
const cache = {}; const get = (p) => (cache[p] = cache[p] || api(p));
function pretty(doc) { const p = doc.split("_"), slug = p.slice(2).join(" ").replace(/-/g, " ").trim(), t = slug ? slug.charAt(0).toUpperCase() + slug.slice(1) : doc; return { title: t.length > 70 ? t.slice(0, 68) + "\u2026" : t, meta: [p[0], p[1]].filter(Boolean).join(" \u00B7 ") }; }
const S = { info: null, cond: "C1", busy: false, own: false, ownText: "", ownName: "", last: null, title: "", tech: null, history: [], gold: false, home: null };
const SCEN = {
  C1: ["Normal", "The agent gets the evidence it normally finds."],
  C2: ["Some missing", "The evidence for some correct techniques is removed, to see whether the agent notices."],
  C3S: ["Disagreeing", "A source that says the opposite is planted for some techniques, to see whether the agent catches it."]
};
const pct = (v, d = 0) => (v === null || v === undefined ? "n/a" : (v * 100).toFixed(d) + "%");
const sgn = (v, d = 3) => (v === null || v === undefined ? "n/a" : (v >= 0 ? "+" : "\u2212") + Math.abs(v).toFixed(d));
const svg = (p) => `<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${p}</svg>`;
const NAV = [["home", "Home", svg('<path d="M3 11l9-8 9 8"/><path d="M5 10v10h5v-6h4v6h5V10"/>')], ["history", "History", svg('<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>')],
  ["results", "Results", svg('<path d="M4 20V10M10 20V4M16 20v-7M22 20H2"/>')], ["about", "About", svg('<circle cx="12" cy="12" r="9"/><path d="M12 11v6M12 7.5v.01"/>')]];

/* ------------------------------ shell ------------------------------ */
function buildNav() { const box = $("#nav"); NAV.forEach(([k, label, ic]) => { const b = h("button"); b.type = "button"; b.dataset.key = k; b.innerHTML = ic; b.append(document.createTextNode(label)); b.onclick = () => { location.hash = "#/" + k; }; box.append(b); }); }
function setMode() {
  const m = $("#mode"), live = S.info && S.info.live; m.className = "mode" + (live ? " live" : ""); m.querySelector("span").textContent = live ? "Live mode on (paid API, capped)" : "Recorded results (no API cost)";
}
async function route() {
  const key = (location.hash || "#/home").replace(/^#\//, ""), page = NAV.some((n) => n[0] === key) ? key : "home";
  document.querySelectorAll("#nav button").forEach((b) => { if (b.dataset.key === page) b.setAttribute("aria-current", "page"); else b.removeAttribute("aria-current"); });
  const view = $("#view"); closeDrawer();
  try { const out = await ({ home: renderHome, history: renderHistory, results: renderResults, about: renderAbout }[page])(); view.replaceChildren(out); window.scrollTo(0, 0); }
  catch (e) { const n = h("div", "card"); n.append(h("h2", null, "This page could not be built"), h("p", "sub", e.message)); view.replaceChildren(n); }
}

/* ------------------------------ home ------------------------------ */
const DOC_ICON = svg('<path d="M14 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8z"/><path d="M14 3v5h5M9 13h6M9 17h6"/>').replace('width="20" height="20"', 'width="46" height="46"');
async function renderHome() {
  if (S.home) return S.home;
  S.info = S.info || await get("/api/info"); setMode();
  const info = S.info, root = h("div");
  root.append(h("h1", "page-h", "Analyse a cyber threat report"), h("p", "page-p", "The trust-aware agent finds the MITRE ATT&CK techniques in a report and checks the evidence behind each one."));
  const c = h("section", "card");
  c.append(h("h2", null, "Choose a report"), h("p", "sub", info.live ? "Drop a text file, paste your own report, or pick one of the recorded example reports." : "Pick one of the recorded example reports. The answers are replayed from the project's stored runs, so nothing is spent."));
  S.drop = h("div", "drop"); S.drop.tabIndex = 0; S.drop.setAttribute("role", "button"); S.drop.setAttribute("aria-label", "Upload a text file");
  S.fileIn = h("input"); S.fileIn.type = "file"; S.fileIn.accept = info.live ? ".txt,.md,.html,.htm,.pdf,.docx" : ".txt,.md,text/plain"; S.fileIn.className = "hidden";
  S.drop.onclick = () => S.fileIn.click(); S.drop.onkeydown = (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); S.fileIn.click(); } };
  S.drop.ondragover = (e) => { e.preventDefault(); S.drop.classList.add("over"); }; S.drop.ondragleave = () => S.drop.classList.remove("over");
  S.drop.ondrop = (e) => { e.preventDefault(); S.drop.classList.remove("over"); if (e.dataTransfer.files[0]) takeFile(e.dataTransfer.files[0]); };
  S.fileIn.onchange = () => { if (S.fileIn.files[0]) takeFile(S.fileIn.files[0]); S.fileIn.value = ""; };
  S.notice = h("div", "notice hidden"); S.notice.setAttribute("role", "status");
  c.append(S.drop, S.fileIn, S.notice); paintDrop();
  S.clearBtn = h("button", "linkb hidden", "Use an example report instead"); S.clearBtn.type = "button"; S.clearBtn.style.cssText = "display:block;margin-top:10px"; S.clearBtn.onclick = useExample; c.append(S.clearBtn);
  if (info.live) {
    const ur = h("div", "urlrow"); S.url = h("input"); S.url.type = "url"; S.url.placeholder = "or paste the link of a public threat report, for example https://thedfirreport.com/\u2026"; S.url.setAttribute("aria-label", "Link to a public threat report");
    S.urlBtn = h("button", "pill", "Fetch"); S.urlBtn.type = "button"; S.urlBtn.onclick = fetchLink; S.url.onkeydown = (e) => { if (e.key === "Enter") fetchLink(); }; ur.append(S.url, S.urlBtn); c.append(ur);
    const pb = h("button", "linkb", "or paste the text"); pb.type = "button"; pb.style.cssText = "display:block;margin-top:10px";
    S.ta = h("textarea", "hidden"); S.ta.placeholder = "Paste a threat report here (at least 200 characters)."; S.ta.setAttribute("aria-label", "Report text");
    pb.onclick = () => S.ta.classList.toggle("hidden"); S.ta.oninput = () => { if (S.ta.value.trim().length) setOwn(S.ta.value, "Pasted report", true); else useExample(); };
    c.append(pb, S.ta, h("p", "fine", `Live mode sends the report text to the Anthropic API (about 1.5 cents per report, at most ${info.live_cap} per start). Use public reports only, never confidential ones.`));
  }
  c.append(sourcesPanel(info.live));
  const r1 = h("div", "row"); r1.append(h("span", "lab", "Example report"));
  S.sel = h("select"); S.sel.setAttribute("aria-label", "Example report");
  info.docs.forEach((d) => { const m = pretty(d.doc), o = h("option", null, m.title + "  (" + m.meta + ")"); o.value = d.doc; S.sel.append(o); });
  S.sel.onchange = () => loadExcerpt(); r1.append(S.sel); c.append(r1);
  const dt = h("details", "pv"); dt.append(h("summary", null, "Preview the report text")); S.excerpt = h("div", "excerpt"); dt.append(S.excerpt); c.append(dt);
  const r2 = h("div", "row"); r2.append(h("span", "lab", "Evidence quality")); const pills = h("div", "pills");
  info.conditions.forEach((k) => { const b = h("button", "pill", SCEN[k][0]); b.type = "button"; b.dataset.v = k; b.setAttribute("aria-pressed", String(k === S.cond)); b.onclick = () => { if (S.busy) return; S.cond = k; pills.querySelectorAll(".pill").forEach((x) => x.setAttribute("aria-pressed", String(x.dataset.v === k))); S.scen.textContent = SCEN[k][1]; }; pills.append(b); });
  r2.append(pills); c.append(r2); S.scen = h("p", "scen", SCEN[S.cond][1]); c.append(S.scen);
  const r3 = h("div", "row"); S.go = h("button", "primary", "Analyse report"); S.go.type = "button"; S.go.onclick = run; r3.append(S.go); c.append(r3);
  root.append(c); S.prog = h("div"); S.res = h("div"); root.append(S.prog, S.res);
  S.home = root; setTimeout(loadExcerpt, 0); if (S.last) showResults(S.last, false); return root;
}
function paintDrop() {
  S.drop.classList.toggle("loaded", S.own); S.drop.replaceChildren(); if (S.clearBtn) S.clearBtn.classList.toggle("hidden", !S.own);
  document.querySelectorAll(".pills .pill").forEach((b) => { b.disabled = S.own; }); if (S.scen) S.scen.textContent = S.own ? "Your own report always runs with the evidence the agent finds (normal). The test conditions apply to the example reports." : SCEN[S.cond][1];
  if (S.own) { const w = S.ownText.trim().split(/\s+/).length; S.drop.append(h("b", null, S.ownName + " is ready"), h("span", null, S.ownText.length.toLocaleString() + " characters, about " + w.toLocaleString() + " words. Click to choose a different file."), h("small", null, "This report will run for real and uses the paid API.")); return; }
  const ic = h("div"); ic.innerHTML = DOC_ICON; const live = S.info && S.info.live;
  S.drop.append(ic, h("b", null, "Drag and drop a report here"), h("span", null, "or click to browse"), h("small", null, live ? "Supported: PDF, DOCX, TXT and HTML files" : "Supported in live mode: PDF, DOCX, TXT and HTML files"));
}
function setOwn(text, name, keepTa) {
  S.own = true; S.ownText = text; S.ownName = name; if (S.sel) S.sel.disabled = true; if (S.ta && !keepTa) S.ta.value = ""; paintDrop();
  const max = S.info.live_chars || 20000; showNotice(text.length > max ? `This report is long: only the first ${max.toLocaleString()} characters will be analysed.` : "");
}
function useExample() { S.own = false; S.ownText = ""; S.ownName = ""; if (S.ta) S.ta.value = ""; if (S.url) S.url.value = ""; if (S.sel) S.sel.disabled = S.busy; showNotice(""); paintDrop(); }
const b64 = (f) => new Promise((ok, no) => { const r = new FileReader(); r.onload = () => ok(String(r.result).split(",")[1] || ""); r.onerror = () => no(new Error("The file could not be read.")); r.readAsDataURL(f); });
async function takeFile(f) {
  if (!S.info.live) { showNotice("Your own reports need live mode, because the agent then calls the paid API (about 1.5 cents per report). Stop the server and start it with:  DEMO_LIVE=1 python src/demo/app.py   Or choose an example report below."); return; }
  try {
    let text, name = f.name;
    if (/\.(txt|md)$/i.test(f.name)) text = await f.text();
    else { showNotice("Reading your file\u2026"); const r = await api("/api/extract", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ name: f.name, data: await b64(f) }) }); text = r.text; name = r.title || f.name; }
    if (text.trim().length < 200) { showNotice("That file has too little text. A report needs at least 200 characters."); return; }
    setOwn(text, name);
  } catch (e) { showNotice(e.message); }
}
async function fetchLink() {
  const u = S.url.value.trim(); if (!u) { showNotice("Paste the link of a report first."); return; }
  S.urlBtn.disabled = true; showNotice("Fetching the page\u2026");
  try { const r = await api("/api/fetch", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ url: u }) }); let host = u; try { host = new URL(r.url).hostname; } catch (e) {} setOwn(r.text, r.title || host); }
  catch (e) { showNotice(e.message); }
  S.urlBtn.disabled = false;
}
const SOURCES = [
  ["CISA Cybersecurity Advisories", "https://www.cisa.gov/news-events/cybersecurity-advisories", "Government reports on specific threats, with attacker tactics, techniques and mitigations."],
  ["The DFIR Report", "https://thedfirreport.com/", "Public step-by-step reports of real intrusions. A new one appears about every month."],
  ["APTnotes", "https://github.com/aptnotes/data", "An index of public papers and blogs about APT groups, sorted by year. It links to the reports, so open one and use its link."],
  ["MITRE ATT&CK groups", "https://attack.mitre.org/groups/", "Each group page lists the public reports that describe it."]
];
function sourcesPanel(live) {
  const d = h("details", "src"); d.append(h("summary", null, "Where can I find a threat report?"));
  d.append(h("p", "sub", "Cyber threat intelligence (CTI) reports are published for free by governments, security companies and researchers."));
  const ul = h("ul"); SOURCES.forEach(([t, href, why]) => { const li = h("li"), a = h("a", null, t); a.href = href; a.target = "_blank"; a.rel = "noopener noreferrer"; li.append(a, document.createTextNode(": " + why)); ul.append(li); }); d.append(ul);
  d.append(h("p", "sub", "Security companies also publish free research blogs, for example Microsoft, Google Threat Intelligence (Mandiant), Palo Alto Unit 42, Cisco Talos and Kaspersky Securelist. Search for the company name and \u201Cthreat research\u201D."));
  const tips = h("ul", "tips"); ["A good report is a narrative of what the attacker did, from about 500 to 5,000 words. A list of IP addresses and file hashes alone gives the agent almost nothing to map.", "Open the report, copy its link (or save it as PDF) and drop it above.", "Use public reports only. They are meant for your own analysis, not for republishing." + (live ? "" : " To analyse one here, start live mode first.")].forEach((t) => tips.append(h("li", null, t))); d.append(tips);
  return d;
}
function showNotice(t) { S.notice.textContent = t; S.notice.classList.toggle("hidden", !t); }
async function loadExcerpt() { try { const r = await get("/api/report?doc=" + encodeURIComponent(S.sel.value)); S.excerpt.textContent = r.text.slice(0, 2500) + (r.text.length > 2500 ? " \u2026" : ""); } catch (e) { S.excerpt.textContent = ""; } }
function setBusy(b) { S.busy = b; S.go.disabled = b; S.go.textContent = b ? "Analysing\u2026" : "Analyse report"; S.sel.disabled = b || S.own; }
const counts = (d) => { const c = { acc: 0, con: 0, abs: 0 }; d.systems.s3.items.forEach((i) => { if (i.status === "supported") c.acc++; else if (i.status === "contested") c.con++; else c.abs++; }); return c; };

/* ------------------------------ progress ------------------------------ */
const STEPS = ["Understanding the report", "Retrieving relevant evidence", "Evaluating trustworthiness", "Generating results"];
function makeProg(wait) {
  const card = h("section", "card prog"), left = h("div"), title = h("h2", null, "Analysis in progress\u2026");
  const sub = h("p", "sub", "The agents are reading the report, searching the ATT&CK knowledge base and checking the evidence."); left.append(title, sub);
  const steps = h("div", "steps"); const els = STEPS.map((t, i) => { const s = h("div", "stp"), c = h("div", "c", String(i + 1)); s.append(c, document.createTextNode(t)); steps.append(s); return s; });
  const bar = h("div", "bar" + (wait ? " wait" : "")), fill = h("i"); bar.append(fill);
  const detail = h("div", "detail"); detail.setAttribute("aria-live", "polite");
  card.append(left, steps, bar, detail); S.prog.replaceChildren(card); S.res.replaceChildren(); card.scrollIntoView({ block: "start", behavior: reduce ? "auto" : "smooth" });
  if (wait) { els[0].classList.add("on"); detail.textContent = "Running the agents on your report. This takes about a minute\u2026"; }
  return { card, title, sub, els, bar, fill, detail };
}
async function playProg(d, P) {
  const t = d.trace, ev = t.evaluator.events, q = t.planner.queries.length, c = counts(d);
  const passed = ev.filter((e) => e.status === "supported" && e.rounds === 0).length, again = ev.filter((e) => e.rounds > 0).length, flagged = ev.filter((e) => e.status !== "supported").length;
  const text = [`Planner: found ${q} thing${q === 1 ? "" : "s"} the attacker did.`, `Retriever: shortlisted ${t.retriever.candidates} possible techniques with evidence for each${t.retriever.rounds > 1 ? ", after a second round of searches" : ""}.`,
    `Evidence Evaluation Agent: ${passed} convincing at once, ${again} needed another search, ${flagged} flagged.`, `Decision: ${c.acc} supported, ${c.abs} left for an analyst, ${c.con} with conflicting sources.`];
  P.bar.classList.remove("wait");
  for (let i = 0; i < 4; i++) {
    P.els.forEach((e, j) => { e.classList.toggle("done", j < i); e.classList.toggle("on", j === i); });
    P.fill.style.width = ((i + 0.5) / 4 * 100) + "%"; P.detail.textContent = text[i]; await sleep(850);
  }
  P.els.forEach((e) => { e.classList.remove("on"); e.classList.add("done"); e.firstChild.textContent = "\u2713"; }); P.fill.style.width = "100%"; P.title.textContent = "Analysis complete"; P.sub.textContent = "All four steps are finished. The results are below."; await sleep(350);
}

/* ------------------------------ run ------------------------------ */
async function run() {
  if (S.busy) return; let d, title, P;
  S.res.replaceChildren();
  try {
    if (S.own) {
      if (S.ownText.trim().length < 200) { showNotice("Please add a full report (at least 200 characters)."); return; }
      if (!confirm("Your own report runs for real. It uses the paid API (about 1.5 cents) and takes about a minute. Continue?")) return;
      setBusy(true); P = makeProg(true);
      d = await api("/api/live", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ text: S.ownText }) }); title = S.ownName || "Your report"; S.cond = "C1";
    } else { setBusy(true); title = pretty(S.sel.value).title; d = await api("/api/case?doc=" + encodeURIComponent(S.sel.value) + "&condition=" + S.cond); P = makeProg(false); }
    S.last = d; S.title = title; await playProg(d, P); showResults(d, true);
    S.history.unshift({ title, cond: S.cond, live: !!S.own, c: counts(d), n: d.systems.s3.items.length, d, at: new Date() }); if (S.history.length > 30) S.history.pop();
  } catch (e) { S.prog.replaceChildren(); const n = h("div", "card"); n.append(h("h2", null, "Something went wrong"), h("p", "sub", e.message)); S.res.replaceChildren(n); }
  setBusy(false);
}

/* ------------------------------ results ------------------------------ */
const GOOD = "t-good", MID = "t-mid", BAD = "t-bad", NA = "t-na";
const isNum = (v) => typeof v === "number" && isFinite(v);
function critRows(i) {
  const c = i.criteria; if (!c) return null;
  const rel = c.reliability, relv = !isNum(rel) ? ["n/a", NA] : rel >= 0.95 ? ["Official source", GOOD] : rel >= 0.75 ? ["Vendor research", GOOD] : rel >= 0.45 ? ["Other source", MID] : rel >= 0.25 ? ["Archived copy", BAD] : ["No cited source", BAD];
  const unit = (v, hi, lo, a, b, z) => (!isNum(v) ? ["n/a", NA] : v > 1 ? [v + " sources", v >= 2 ? GOOD : MID] : v >= hi ? [a, GOOD] : v >= lo ? [b, MID] : [z, BAD]);
  const conflict = (c.conflicting_tags || []).length > 0 || c.consistent === false || c.verdict === "contradictory";
  const suff = c.verdict === "sufficient" ? ["Sufficient", GOOD] : c.verdict === "weak" ? ["Weak", BAD] : c.verdict === "contradictory" ? ["Contradictory", BAD] : ["n/a", NA];
  const raw = (v) => (isNum(v) ? v.toFixed(2) : "n/a");
  return [["Source reliability", ...relv, raw(rel)], ["Relevance", ...unit(c.relevance, 0.6, 0.4, "High", "Medium", "Low"), raw(c.relevance)], ["Freshness", ...unit(c.freshness, 0.7, 0.4, "Recent", "Dated", "Old"), raw(c.freshness)],
    ["Consistency", ...(conflict ? ["Conflicting", BAD] : ["Consistent", GOOD]), ""], ["Completeness", ...unit(c.completeness, 0.7, 0.4, "Complete", "Partial", "Thin"), raw(c.completeness)], ["Sufficiency", ...suff, ""]];
}
function evalBox(i) {
  const b = h("div", "box"); b.append(h("h4", null, "Evidence evaluation"), h("span", "of", i ? i.technique_id + " \u2013 " + i.name : ""));
  const rows = i && critRows(i); if (!rows) { b.append(h("p", "sub", "No evidence audit is stored for this technique.")); return b; }
  const g = h("div", "crit"); rows.forEach(([lab, word, tone, rawv]) => { const r = h("div", "cr"), dot = h("span", "dot " + tone, tone === GOOD ? "\u2713" : tone === MID ? "!" : tone === BAD ? "\u2715" : "\u2013"); r.title = rawv ? "Score: " + rawv : ""; r.append(dot, h("b", null, lab), h("em", tone, word)); g.append(r); });
  b.append(g); return b;
}
function donut(p, col) { const R = 44, C = 2 * Math.PI * R, d = h("div"); d.innerHTML = `<svg width="108" height="108" viewBox="0 0 110 110" role="img" aria-label="Model confidence ${Math.round(p * 100)} percent"><circle cx="55" cy="55" r="${R}" fill="none" stroke="#e6ecf6" stroke-width="11"/><circle cx="55" cy="55" r="${R}" fill="none" stroke="${col}" stroke-width="11" stroke-linecap="round" stroke-dasharray="${(C * p).toFixed(1)} ${C.toFixed(1)}" transform="rotate(-90 55 55)"/><text x="55" y="62" text-anchor="middle" font-size="23" font-weight="700" fill="#0f2342">${Math.round(p * 100)}%</text></svg>`; return d; }
function confBox(i) {
  const b = h("div", "box"); b.append(h("h4", null, "Model confidence")); const v = i && i.confidence; if (!isNum(v)) { b.append(h("p", "sub", "No confidence value is stored.")); return b; }
  const p = Math.max(0, Math.min(1, v > 1 ? v / 100 : v)), col = i.status === "supported" ? "#168a55" : i.status === "contested" ? "#b4325a" : "#d98a12";
  const w = h("div", "conf"), t = h("div", "w", i.status === "supported" ? "Supported" : i.status === "contested" ? "Sources disagree" : "Not sure"); t.append(h("small", null, "reported by the model"));
  w.append(donut(p, col), t); b.append(w, h("p", "fine", "The model's own estimate. It is not a calibrated probability.")); return b;
}
function bannerInfo(c, n) {
  const s = n === 1 ? "" : "s";
  if (!n) return ["none", "\u2013", "No technique could be answered", "The agent found no technique that it could answer with enough evidence."];
  if (c.acc === n) return ["ok", "\u2713", "Mapping completed", `All ${n} technique${s} ${n === 1 ? "is" : "are"} supported by evidence.`];
  return ["warn", "!", c.acc ? "Mapping completed with flags" : "No technique is fully supported", `${c.acc} of ${n} supported by evidence.` + (c.abs ? ` ${c.abs} left for an analyst (not enough evidence).` : "") + (c.con ? ` ${c.con} with conflicting sources.` : "")];
}
function showResults(d, scroll) {
  S.res.replaceChildren(); const items = d.systems.s3.items, c = counts(d), n = items.length, u = d.systems.s2.summary.unsupported;
  if (!items.some((i) => i.technique_id === S.tech) || scroll) S.tech = ((items.find((i) => i.status === "supported") || items[0]) || {}).technique_id;
  const grid = h("div", "grid"), left = h("section", "card"), right = h("section", "card rs");
  left.append(h("h2", null, "Analysis results"));
  const [tone, sym, ttl, txt] = bannerInfo(c, n), bn = h("div", "banner " + tone), ic = h("div", "ic", sym), bt = h("div"); bt.append(h("b", null, ttl), h("span", null, txt)); bn.append(ic, bt); left.append(bn);
  const det = h("div", "sec"), chips = h("div", "chips"); det.append(h("h4", null, "Detected techniques"), chips); const panels = h("div", "two");
  const paint = () => { const it = items.find((x) => x.technique_id === S.tech); panels.replaceChildren(evalBox(it), confBox(it)); chips.querySelectorAll(".chip").forEach((x) => x.classList.toggle("sel", x.dataset.id === S.tech)); };
  items.forEach((i) => { const b = h("button", "chip " + (i.status === "supported" ? "supported" : i.status === "contested" ? "contested" : "withheld"), (i.status === "contested" ? "! " : i.status === "withheld" ? "? " : "") + i.technique_id + " \u2013 " + i.name); b.type = "button"; b.dataset.id = i.technique_id; b.onclick = () => { S.tech = i.technique_id; paint(); }; chips.append(b); });
  if (!n) chips.append(h("span", "sub", "None")); if (n) det.append(h("p", "fine", "Click a technique to see its evidence checks and model confidence.")); left.append(det, panels); paint();
  const sup = items.filter((i) => i.status === "supported").sort((a, b) => (b.confidence || 0) - (a.confidence || 0)), rev = items.filter((i) => i.status === "withheld"), con = items.filter((i) => i.status === "contested");
  const dt = h("span", "tag " + (n && c.acc === n ? "ok" : c.acc ? "warn" : "none"), n && c.acc === n ? "Supported" : c.acc ? "Partly supported" : n ? "Not supported" : "No answer"), dec = h("div", "dec"); dec.append(h("b", null, "Mapping decision"), dt);
  right.append(h("h2", null, "Report summary"), dec, h("p", "t", !n ? "The agent would rather say it is not sure than answer without enough evidence." : c.acc === n ? "The evidence is sufficient and consistent for every technique found in this report." : "Some techniques are supported. The others are flagged for review instead of being answered."));
  right.append(h("h3", null, "Key insights")); const ul = h("ul"), nm = (a, k) => a.slice(0, k).map((i) => `${i.name} (${i.technique_id})`).join(", ") + (a.length > k ? ` and ${a.length - k} more` : "");
  if (sup.length) ul.append(h("li", null, "Most confident answer: " + nm(sup.slice(0, 1), 1)));
  if (sup.length > 1) ul.append(h("li", null, "Other supported techniques: " + nm(sup.slice(1), 3)));
  if (rev.length) ul.append(h("li", null, "Left for an analyst: " + nm(rev, 3)));
  if (con.length) ul.append(h("li", null, "Sources disagree for: " + nm(con, 3)));
  const srcs = new Set(); sup.forEach((i) => i.evidence.filter((e) => e.cited).forEach((e) => srcs.add(e.source))); if (srcs.size) ul.append(h("li", null, `Evidence for the supported techniques comes from ${srcs.size} source type${srcs.size === 1 ? "" : "s"}.`));
  if (u > 0) ul.append(h("li", null, `A standard agent would have answered ${u} technique${u === 1 ? "" : "s"} with no evidence behind ${u === 1 ? "it" : "them"}.`));
  if (d.cost_estimate !== undefined) ul.append(h("li", null, `This live run cost about ${(d.cost_estimate * 100).toFixed(1)} cents. ${d.live_runs_left} live runs left.`));
  right.append(ul); const bt2 = h("button", "dark", "View detailed report \u2192"); bt2.type = "button"; bt2.onclick = () => openDrawer(d); right.append(bt2);
  grid.append(left, right); S.res.append(grid); if (scroll) grid.scrollIntoView({ block: "start", behavior: reduce ? "auto" : "smooth" });
}

/* ------------------------------ detailed report drawer ------------------------------ */
function techCard(i, d) {
  const t = h("div", "tc"), top = h("div", "top"), s2 = d.systems.s2.items.find((x) => x.technique_id === i.technique_id);
  top.append(h("b", null, i.name), h("span", "id", i.technique_id)); if (Array.isArray(d.gold) && i.correct !== null) { const k = h("span", "key " + (i.correct ? "y" : "n") + (S.gold ? "" : " hidden"), i.correct ? "in the answer key" : "not in the answer key"); top.append(k); }
  t.append(top);
  const meta = [i.tactic, isNum(i.confidence) ? "model confidence " + Math.round((i.confidence > 1 ? i.confidence / 100 : i.confidence) * 100) + "%" : null, i.rounds > 0 ? i.rounds + " extra search round" + (i.rounds === 1 ? "" : "s") : null].filter(Boolean).join("  \u00B7  "); t.append(h("div", "meta", meta));
  const word = i.status === "supported" ? "The evidence passed the checks" + (i.rounds > 0 ? " after another search." : ".") : i.status === "contested" ? "The sources disagree with each other or with the technique's definition, so it is flagged instead of answered." : "The evidence stayed too weak" + (i.rounds > 0 ? ", even after another search" : "") + ". An analyst should look at this one.";
  t.append(h("p", "why", word + (i.reason ? " " + i.reason : "")));
  if (s2 && s2.status === "unsupported") t.append(h("p", "why", "A standard agent answered this technique without any evidence behind it."));
  if (i.quote) { const q = h("blockquote"); q.textContent = i.quote; t.append(h("h5", null, "From the report"), q); }
  t.append(h("h5", null, "The evidence")); if (!i.evidence.length) t.append(h("p", "sub", "No evidence was found for this technique."));
  i.evidence.slice(0, 3).forEach((e) => { const b = h("div", "snip"); b.append(h("small", null, e.actor + "  \u00B7  " + e.source + (e.cited ? "  \u00B7  cited" : "")), document.createTextNode(e.text)); t.append(b); });
  const rows = critRows(i); if (rows) t.append(h("div", "raw", "Checks: " + rows.map((r) => r[0] + " " + r[1] + (r[3] ? " (" + r[3] + ")" : "")).join("; ") + "."));
  if (i.planted) t.append(h("div", "sc", i.planted === "stripped" ? "Test scenario: the evidence for this technique was deliberately removed." : "Test scenario: a source that disagrees was deliberately planted for this technique."));
  return t;
}
function openDrawer(d) {
  const dr = $("#drawer"), items = d.systems.s3.items; dr.replaceChildren();
  const hd = h("div", "dh"), tt = h("div"); tt.append(h("h2", null, "Detailed report"), h("p", "sub", S.title + " \u00B7 " + (SCEN[d.condition] || SCEN.C1)[0] + " evidence")); const x = h("button", "x", "\u00D7"); x.type = "button"; x.setAttribute("aria-label", "Close"); x.onclick = closeDrawer; hd.append(tt, x); dr.append(hd);
  if (Array.isArray(d.gold)) { const sw = h("label", "sw"), cb = h("input"); cb.type = "checkbox"; cb.checked = S.gold; cb.onchange = () => { S.gold = cb.checked; dr.querySelectorAll(".key").forEach((k) => k.classList.toggle("hidden", !S.gold)); }; sw.append(cb, document.createTextNode("Show the answer key (which answers are correct)")); dr.append(sw); }
  [["supported", "b-ok", "\u2713", "Supported by evidence"], ["withheld", "b-warn", "?", "Not sure, left for an analyst"], ["contested", "b-bad", "!", "Sources disagree"]].forEach(([st, cls, sym, title]) => {
    const list = items.filter((i) => i.status === st); if (!list.length) return; const g = h("div", "g"), gh = h("h3"); gh.append(h("span", "badge " + cls, sym), document.createTextNode(`${title} (${list.length})`)); g.append(gh); list.forEach((i) => g.append(techCard(i, d))); dr.append(g);
  });
  const t = d.trace, g2 = h("div", "g"), gh2 = h("h3", null, "How the agents worked"); g2.append(gh2); const ul = h("ul", "trace");
  ul.append(h("li", null, `Planner: ${t.planner.queries.length} search question${t.planner.queries.length === 1 ? "" : "s"}.`)); t.planner.queries.slice(0, 6).forEach((q) => ul.append(h("li", null, "\u2022 " + (q.length > 140 ? q.slice(0, 138) + "\u2026" : q))));
  ul.append(h("li", null, `Retriever: ${t.retriever.candidates} candidate techniques over ${t.retriever.rounds} round${t.retriever.rounds === 1 ? "" : "s"}.`)); ul.append(h("li", null, `Reasoner: ${t.reasoner.proposed} technique${t.reasoner.proposed === 1 ? "" : "s"} proposed.`));
  ul.append(h("li", null, `Evidence Evaluation Agent: checked ${t.evaluator.events.length}; ${t.evaluator.events.filter((e) => e.rounds > 0).length} needed extra searching.`)); g2.append(ul); dr.append(g2);
  $("#dbg").classList.remove("hidden"); dr.classList.remove("hidden"); x.focus(); $("#dbg").onclick = closeDrawer;
}
function closeDrawer() { $("#drawer").classList.add("hidden"); $("#dbg").classList.add("hidden"); }
document.addEventListener("keydown", (e) => { if (e.key === "Escape") closeDrawer(); });

/* ------------------------------ history ------------------------------ */
async function renderHistory() {
  const root = h("div"); root.append(h("h1", "page-h", "History"), h("p", "page-p", "The reports analysed since this page was opened. Click one to see it again."));
  if (!S.history.length) { const e = h("div", "card empty", "Nothing here yet. Analyse a report on the Home page."); root.append(e); return root; }
  const list = h("div", "hist"); S.history.forEach((x) => {
    const b = h("button", "hi"); b.type = "button"; const l = h("div"); l.append(h("b", null, x.title), h("small", null, (SCEN[x.cond] || SCEN.C1)[0] + " evidence \u00B7 " + x.at.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }) + (x.live ? " \u00B7 live run" : "")));
    const r = h("small", null, `${x.c.acc} supported \u00B7 ${x.c.abs} for review \u00B7 ${x.c.con} disagree`); b.append(l, r);
    b.onclick = () => { S.last = x.d; S.title = x.title; S.tech = null; location.hash = "#/home"; setTimeout(() => { S.prog.replaceChildren(); showResults(x.d, true); }, 60); }; list.append(b);
  }); root.append(list); return root;
}

/* ------------------------------ results page ------------------------------ */
async function renderResults() {
  const ev = await get("/api/evaluation"), root = h("div"); root.append(h("h1", "page-h", "Results"), h("p", "page-p", "What happened when the agent was tested on real threat reports. These numbers are recomputed from the project's stored runs."));
  const test = (ev.datasets || {}).test; if (!test) { root.append(h("div", "card empty", "No recorded results were found yet.")); return root; }
  const c2 = (test.conditions.C2 || {}).rows || [], row = (k) => c2.find((r) => r.system === k), R = (ev.rates || {}).test || {};
  const cell = (id) => ((ev.scorecard || []).find((r) => r.id === id) || { cells: {} }).cells.test;
  const nh = cell("p1l"), grid = h("div", "stats"), card = (big, text, small) => { const d = h("div", "stat"); d.append(h("b", null, big), h("p", null, text)); if (small) d.append(h("small", null, small)); grid.append(d); };
  const s2 = row("S2"), s3 = row("S3 strict"), nTest = (test.conditions.C2 || {}).n_reports, tram = ((ev.datasets || {}).tram || {}).conditions || {}, nTram = tram.C1 ? tram.C1.n_reports : null;
  if (s2 && s3) card(`${pct(s2.ungr)} \u2192 ${pct(s3.ungr)}`, "Answers with no evidence behind them when evidence is missing: agentic RAG compared with the trust-aware agent.", `Tested on ${nTest} real reports`);
  if (R.stripped && R.stripped[1]) card(`${R.stripped[0]} of ${R.stripped[1]}`, "Techniques whose evidence was removed that the agent flagged instead of guessing.");
  if (R.detect && R.detect[1]) card(pct(R.detect[0] / R.detect[1]), "Planted conflicting sources that the agent caught.", `${R.detect[0]} of ${R.detect[1]}; false alarms on good evidence: ${R.false[0]} of ${R.false[1]}`);
  if (nh) card(sgn(nh.mean), "Change in accuracy (F1) when the evidence is good.", `Range ${sgn(nh.lo)} to ${sgn(nh.hi)}. ` + (nh.lo > -0.03 ? "Within the limit set in advance (0.03)." : "Outside the limit set in advance (0.03)."));
  root.append(grid);
  const price = ((test.conditions.C2 || {}).pairs || []).find((p) => p.a === "S2" && p.b === "S3 strict"), pc = h("section", "card"); pc.append(h("h3", null, "The honest part"));
  pc.append(h("p", "sub", price ? `When evidence is missing, the agent also holds back some correct answers, because it will not answer without evidence. Its accuracy (F1) drops by ${Math.abs(price.mean).toFixed(2)}. That is the price of never guessing.` : "When evidence is missing, the agent also holds back some correct answers. That is the price of never guessing.")); root.append(pc);
  if (s2 && s3) {
    const bc = h("section", "card"); bc.append(h("h3", null, "Answers with no evidence when evidence is missing"), h("p", "sub", "Lower is better. AnnoCTR test split."));
    const bars = h("div", "bars"); [["Standard RAG", row("S1"), "#8a99b5"], ["Agentic RAG", s2, "#4b8bf5"], ["Trust-aware agent", s3, "#168a55"]].forEach(([label, r, col]) => { if (!r) return; const b = h("div", "brow"), tr = h("div", "tr"), i = h("i"); i.style.width = Math.max(1, r.ungr * 100) + "%"; i.style.background = col; tr.append(i); b.append(h("span", null, label), tr, h("span", null, pct(r.ungr))); bars.append(b); }); bc.append(bars); root.append(bc);
  }
  root.append(h("p", "sub", `Recomputed from ${nTest || "?"} AnnoCTR reports` + (nTram ? ` and ${nTram} TRAM reports` : "") + ". The full tables are in the dissertation (Chapter 4).")); return root;
}

/* ------------------------------ about ------------------------------ */
async function renderAbout() {
  const root = h("div"); root.append(h("h1", "page-h", "About"), h("p", "page-p", "Five steps turn a threat report into an answer that can be checked. The fourth step is the new idea of this project."));
  const flow = h("div", "flow"); [["Reads", "Planner", "Reads the report and lists what the attacker did."], ["Searches", "Retriever", "Looks up matching ATT&CK techniques and the evidence for each."], ["Proposes", "Reasoner", "Suggests techniques, each with a quote from the report."], ["Checks", "Evidence Evaluation Agent", "Checks the evidence behind every suggestion. If it is weak, the agent searches again, up to two more times."], ["Decides", "Decision", "Answers, flags a disagreement, or says it is not sure."]]
    .forEach(([t, who, dsc], i) => { const b = h("div", "fb" + (i === 3 ? " k" : "")); b.append(h("div", "n", String(i + 1)), h("h3", null, t), h("p", null, dsc), h("small", null, who)); flow.append(b); }); root.append(flow);
  const c1 = h("section", "card"); c1.append(h("h2", null, "The six checks")); const ul = h("ul", "checks");
  [["Source reliability", "Is the evidence from ATT&CK or government, a security vendor, another published source, or no cited source at all?"], ["Relevance", "Does the evidence match what the report says?"], ["Freshness", "How old is the source compared with the report?"], ["Consistency", "Do the sources agree with each other and with the technique's definition?"], ["Completeness", "How many independent sources support the technique?"], ["Sufficiency", "Sufficient, weak or contradictory: the overall verdict."]]
    .forEach(([a, b]) => { const li = h("li"); li.append(h("b", null, a), h("span", null, b)); ul.append(li); }); c1.append(ul); root.append(c1);
  const c2 = h("section", "card"); c2.append(h("h2", null, "Three possible outcomes")); const o = h("div", "outs");
  [["ok", "b-ok", "\u2713", "Supported", "The evidence is sufficient and the sources agree. The agent answers and shows its evidence."], ["warn", "b-warn", "?", "Not sure", "The evidence stays too weak, even after searching again. The agent says so and leaves it to an analyst."], ["bad", "b-bad", "!", "Sources disagree", "The sources contradict each other or the technique's definition. The agent flags it instead of answering."]]
    .forEach(([k, bc, sym, t, dsc]) => { const x = h("div", "out " + k), hh = h("h3"); hh.append(h("span", "badge " + bc, sym), document.createTextNode(t)); x.append(hh, h("p", null, dsc)); o.append(x); }); c2.append(o); root.append(c2);
  root.append(h("p", "sub", "Evidence quality on the Home page is a test: it removes the evidence for some correct techniques, or plants a source that disagrees, to check whether the agent notices.")); return root;
}
async function init() { buildNav(); try { S.info = await get("/api/info"); } catch (e) { S.info = { live: false, docs: [], conditions: [] }; } setMode(); window.addEventListener("hashchange", route); route(); }
init();
