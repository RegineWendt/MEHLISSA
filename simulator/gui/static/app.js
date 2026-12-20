// MEHLISSA GUI, browser side. All data from the server (config files, run
// notes, logs) is inserted as text, never as HTML.
"use strict";
const $ = id => document.getElementById(id);
const COLORS = ["#3cc8c0", "#ff9455", "#b07cff", "#5b9dff", "#ffd166", "#ff5d8f"];

function el(tag, attrs, ...kids) {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs || {})) {
    if (k === "class") e.className = v;
    else if (k.startsWith("on")) e.addEventListener(k.slice(2), v);
    else if (v !== false && v != null) e.setAttribute(k, v === true ? "" : v);
  }
  for (const k of kids.flat()) if (k != null) e.append(k instanceof Node ? k : String(k));
  return e;
}
const svgEl = (tag, attrs) => {
  const e = document.createElementNS("http://www.w3.org/2000/svg", tag);
  for (const [k, v] of Object.entries(attrs || {})) e.setAttribute(k, v);
  return e;
};
async function api(path, body) {
  const r = await fetch(path, body === undefined ? {} : {
    method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(body)});
  const j = await r.json().catch(() => ({error: r.statusText}));
  if (!r.ok || (j && j.error)) throw new Error(j.error || r.statusText);
  return j;
}

// ------------------------------------------------------------ option layout
// Known options are grouped; every other option of the simulator lands in
// "Model parameters" automatically.
const GROUPS = [
  ["General", ["simulationDuration", "simulationStep", "numOfParticles", "injectionVessel"]],
  ["Nanodevices", ["numOfCollectors", "numOfLocators", "particleMode"]],
  ["Execution", ["isDeterministic", "parallel", "legacySkip"]],
  ["Logs", ["flowLogEvents"]],
];
const LABELS = {
  simulationDuration: "Simulation duration (s)", simulationStep: "Time step (s)",
  numOfParticles: "Particles", injectionVessel: "Injection vessel (ID)",
  numOfCollectors: "Nanocollectors", numOfLocators: "Nanolocators",
  particleMode: "Particle mode", isDeterministic: "Deterministic",
  parallel: "Parallel (threads in the simulator)", legacySkip: "Legacy skip bug",
  flowLogEvents: "Event log: vessel IDs (comma-separated)",
  networkFile: "Vessel network (CSV)", transitionsFile: "Transitions (CSV)",
  fingerprintFile: "Fingerprints (CSV)", heartVessels: "Heart vessels (IDs)",
  heartTransitTime: "Heart transit time per vessel (s)",
  transitTimeFile: "Per-vessel transit times (CSV)",
  kind2TransitTime: "Organ/capillary transit time (s)",
  leftHeart: "Left heart pump (ID)", rightHeart: "Right heart pump (ID)",
};
const MANAGED = new Set(["config", "simFile", "gwFile", "flowLog", "seed"]);
const KEEP_ON_SWITCH = new Set(GROUPS.flatMap(g => g[1]));

const S = {options: [], known: {}, configs: [], cfg: null, overrides: {}, info: null,
           runs: [], selected: null, checked: new Set(), lastDetail: ""};

const norm = (o, v) => o && o.type === "bool" ? (/^(1|true|yes)$/i.test(String(v)) ? "1" : "0") : String(v);
const baseValue = name => {
  const v = S.cfg && name in S.cfg.values ? S.cfg.values[name] : S.known[name].default;
  return norm(S.known[name], v);
};
const value = name => name in S.overrides ? S.overrides[name] : baseValue(name);

function setOverride(name, v) {
  if (norm(S.known[name], v) === baseValue(name)) delete S.overrides[name];
  else S.overrides[name] = norm(S.known[name], v);
  refreshField(name);
  summary();
}

function vesselLabel(id) {
  const v = S.vessels && S.vessels.byId[id];
  return v ? `${id}: ${v[1] || "(no name)"}` : String(id);
}

// Injection vessel: strategic sites by name, or any vessel searched by name/ID
function injField(o) {
  const sel = el("select", {id: "injsel", onchange: e => {
    const v = e.target.value;
    $("injsearch").hidden = v !== "other";
    if (v === "other") { $("injsearch").value = ""; $("injsearch").focus(); }
    else if (v === "config") setOverride(o.name, baseValue(o.name));
    else setOverride(o.name, v.split(":")[1]);
  }});
  const search = el("input", {id: "injsearch", type: "text", list: "vessellist", hidden: true,
    placeholder: "type a name or ID, e.g. saphenous", onchange: e => {
      const m = e.target.value.match(/^\s*(\d+)/);
      if (m && S.vessels.byId[m[1]]) setOverride(o.name, m[1]);
    }});
  return el("div", {class: "fld", "data-name": o.name, style: "grid-column:1/-1", title: o.help || o.name},
    el("label", {for: "injsel"}, "Injection site"), sel, search, el("datalist", {id: "vessellist"}),
    el("div", {class: "def"}, el("span", {class: "src"}),
      el("button", {type: "button", class: "reset", onclick: () => { delete S.overrides[o.name]; refreshField(o.name); summary(); }}, "reset")));
}

function fillInjection() {
  const t = S.vessels, sel = $("injsel");
  if (!t || !sel) return;
  const cfgId = String(baseValue("injectionVessel"));
  const opts = [];
  if (!t.sites.some(x => String(x.id) === cfgId))
    opts.push(el("option", {value: "config"}, `Config value: ${vesselLabel(cfgId)}`));
  opts.push(...t.sites.map(x => el("option", {value: `${x.key}:${x.id}`}, `${x.label}  \u2013  ${x.id}: ${x.name}`)));
  opts.push(el("option", {value: "other"}, "Other vessel (search by name or ID) \u2026"));
  sel.replaceChildren(...opts);
  $("vessellist").replaceChildren(...t.vessels.map(v => el("option", {value: `${v[0]} \u2013 ${v[1]} (${["artery", "vein", "organ/capillary"][v[2]] || v[2]})`})));
  refreshField("injectionVessel");
}

async function loadVessels() {
  const file = S.cfg.file;
  const t = await api("/api/vessels?config=" + encodeURIComponent(file));
  if (S.cfg.file !== file) return;
  t.byId = Object.fromEntries(t.vessels.map(v => [String(v[0]), v]));
  S.vessels = t;
  fillInjection();
  summary();
}

function field(o) {
  if (o.name === "injectionVessel") return injField(o);
  const id = "opt_" + o.name;
  let input;
  if (o.type === "bool") {
    input = el("div", {class: "seg", id},
      ["Yes", "No"].map(t => el("button", {type: "button", onclick: () => setOverride(o.name, t === "Yes" ? "1" : "0")}, t)));
  } else {
    input = el("input", {id, type: o.type === "string" ? "text" : "number",
      step: o.type === "double" ? "any" : "1", oninput: e => setOverride(o.name, e.target.value)});
  }
  const wrap = el("div", {class: "fld", "data-name": o.name, title: o.help || o.name},
    el("label", {for: id}, LABELS[o.name] || o.name),
    input,
    el("div", {class: "def"}, el("span", {class: "src"}),
      el("button", {type: "button", class: "reset", onclick: () => { delete S.overrides[o.name]; refreshField(o.name); summary(); }}, "reset")));
  return wrap;
}

function refreshField(name) {
  const w = document.querySelector(`.fld[data-name="${name}"]`);
  if (!w) return;
  const o = S.known[name], v = value(name), changed = name in S.overrides;
  if (name === "injectionVessel") {
    const sel = $("injsel");
    if (S.vessels && sel.options.length) {
      const site = S.vessels.sites.find(x => String(x.id) === String(v));
      if (site) { sel.value = `${site.key}:${site.id}`; $("injsearch").hidden = true; }
      else if (!changed) { sel.value = "config"; $("injsearch").hidden = true; }
      else { sel.value = "other"; $("injsearch").hidden = false;
        if (document.activeElement !== $("injsearch")) $("injsearch").value = vesselLabel(v); }
    }
  } else if (o.type === "bool") {
    w.querySelectorAll(".seg button").forEach(b => b.classList.toggle("on", (b.textContent === "Yes") === (v === "1")));
  } else {
    const inp = w.querySelector("input");
    if (document.activeElement !== inp) inp.value = v;
  }
  w.classList.toggle("changed", changed);
  const from = S.cfg && name in S.cfg.values ? "config" : "simulator default";
  const shown = name === "injectionVessel" ? vesselLabel(baseValue(name)) : baseValue(name);
  w.querySelector(".src").textContent = changed ? `changed (${from}: ${shown || "empty"})` : `from ${from}`;
  w.querySelector(".reset").hidden = !changed;
}

function buildCards() {
  const cards = $("cards");
  const used = new Set();
  const card = (title, names, extra, shut) => {
    const opts = names.map(n => S.known[n]).filter(Boolean);
    opts.forEach(o => used.add(o.name));
    const sec = el("section", {class: "card" + (shut ? " shut" : "")},
      el("h3", {}, title),
      el("div", {class: "bd"}, el("div", {class: "row"}, opts.map(field)), extra || []));
    sec.querySelector("h3").addEventListener("click", () => sec.classList.toggle("shut"));
    cards.append(sec);
  };
  for (const [title, names] of GROUPS) {
    let extra = null;
    if (title === "Execution") {
      extra = [
        el("div", {class: "row"},
          el("div", {}, el("label", {for: "seeds"}, "Seeds (e.g. 1, 1-10 or 3,7,9)"),
            el("input", {id: "seeds", type: "text", value: "1", oninput: summary})),
          el("div", {}, el("label", {}, "Seeds in parallel"), el("div", {id: "jobs", class: "help"}))),
        el("label", {class: "chk"}, el("input", {type: "checkbox", id: "positions", onchange: summary}),
          "Save particle positions for the visualizer (large: about 46 bytes per particle and second)"),
        el("p", {class: "help", id: "possize"}),
        el("p", {class: "help"}, "Flow logs (half circuits, vessel entries) are always written; the analysis needs them."),
      ];
    }
    card(title, names, extra, false);
  }
  const rest = S.options.map(o => o.name).filter(n => !used.has(n) && !MANAGED.has(n));
  card("Model parameters (advanced)", rest,
    el("p", {class: "help"}, "These come from the selected config. Paths are relative to simulator/run. Changing them here only affects this run."), true);
}

function parseSeeds() {
  const t = $("seeds").value.trim(), out = new Set();
  for (const part of t.split(/[,\s]+/).filter(Boolean)) {
    const m = part.match(/^(\d+)(?:-(\d+))?$/);
    if (!m) return null;
    const a = +m[1], b = m[2] ? +m[2] : a;
    if (b < a || b - a > 999) return null;
    for (let i = a; i <= b; i++) out.add(i);
  }
  return out.size && out.size <= 1000 ? [...out].sort((x, y) => x - y) : null;
}

function selectConfig(file) {
  S.cfg = S.configs.find(c => c.file === file) || S.configs[0];
  $("cfg").value = S.cfg.file;
  $("cfgdesc").textContent = S.cfg.description || "";
  const dl = $("cfgvals");
  dl.replaceChildren(...Object.entries(S.cfg.values).flatMap(([k, v]) => [el("dt", {}, k), el("dd", {}, v)]));
  for (const k of Object.keys(S.overrides)) if (!KEEP_ON_SWITCH.has(k)) delete S.overrides[k];
  for (const k of Object.keys(S.overrides)) if (S.overrides[k] === baseValue(k)) delete S.overrides[k];
  S.vessels = null;
  S.options.forEach(o => refreshField(o.name));
  summary();
  loadVessels().catch(e => { $("cfgdesc").textContent += " (vessel names: " + e.message + ")"; });
}

function summary() {
  if (!S.cfg) return;
  const seeds = parseSeeds();
  const dur = +value("simulationDuration"), n = +value("numOfParticles");
  const rows = [["Config", S.cfg.file], ["Model files", S.cfg.visModel || "custom"],
    ["Duration", dur + " s"], ["Particles", n.toLocaleString("en")],
    ["Injection", vesselLabel(value("injectionVessel"))],
    ["Seeds", seeds ? (seeds.length > 3 ? `${seeds.length} (${seeds[0]}\u2013${seeds[seeds.length - 1]})` : seeds.join(", ")) : "invalid"],
    ["Changed options", Object.keys(S.overrides).length || "none"],
    ["Positions saved", $("positions").checked ? "yes" : "no"]];
  $("sumdl").replaceChildren(...rows.flatMap(r => [el("dt", {}, r[0]), el("dd", {}, r[1])]));
  const bytes = 46 * n * dur * (seeds ? seeds.length : 1);
  $("possize").textContent = $("positions").checked
    ? `Estimated size: ${(bytes / 1e6).toFixed(bytes > 1e8 ? 0 : 1)} MB for all seeds.` + (bytes > 5e8 ? " Consider fewer particles or a shorter run." : "") : "";
  const s = seeds ? seeds[0] : 1, model = S.cfg.model, R = "../gui_runs/<run>";
  const cmd = ["../bin/Mehlissa", "--config", "../configs/" + S.cfg.file, "--seed", s,
    ...Object.entries(S.overrides).flatMap(([k, v]) => ["--" + k, v === "" ? '""' : v]),
    "--flowLog", `${R}/${model}_s${s}`, "--simFile", $("positions").checked ? `${R}/sim_s${s}.csv` : "none",
    "--gwFile", `${R}/gw_s${s}.csv`];
  $("cmdline").value = "cd simulator/run\n" + cmd.join(" ");
  $("runbtn").disabled = !seeds || !(S.info && S.info.binaryFound);
}

async function startRun() {
  const seeds = parseSeeds();
  $("runmsg").textContent = "";
  try {
    const r = await api("/api/runs", {config: S.cfg.file, options: S.overrides, seeds,
      positions: $("positions").checked, note: $("note").value});
    S.selected = r.id;
    show("runs");
    await refreshRuns(true);
  } catch (e) {
    $("runmsg").textContent = e.message;
    $("runmsg").className = "help err";
  }
}

// ------------------------------------------------------------ runs
const fmtStatus = s => ({running: "running", done: "done", failed: "failed", stopped: "stopped", interrupted: "interrupted"}[s] || s);
const progressOf = r => {
  const v = Object.values(r.progress || {});
  return v.length ? v.reduce((a, b) => a + b, 0) / (v.length * Math.max(1, r.duration)) : 0;
};

async function refreshRuns(force) {
  S.runs = await api("/api/runs");
  const tb = $("runtable").querySelector("tbody");
  tb.replaceChildren(...S.runs.map(r => {
    const p = progressOf(r);
    const cb = el("input", {type: "checkbox", "aria-label": "select for comparison", checked: S.checked.has(r.id),
      onclick: e => e.stopPropagation(),
      onchange: e => { e.target.checked ? S.checked.add(r.id) : S.checked.delete(r.id); cmpState(); }});
    return el("tr", {class: r.id === S.selected ? "sel" : "", onclick: () => { S.selected = r.id; S.lastDetail = ""; refreshRuns(true); }},
      el("td", {}, cb),
      el("td", {}, el("div", {}, r.id), r.note ? el("div", {class: "help", style: "margin:0"}, r.note) : null),
      el("td", {}, r.seeds.length), el("td", {}, r.particles), el("td", {}, r.duration + " s"),
      el("td", {}, r.status === "running"
        ? el("div", {class: "bar", title: Math.round(100 * p) + " %"}, el("i", {style: `width:${100 * p}%`}))
        : el("span", {class: r.status === "done" ? "ok" : r.status === "running" ? "" : "err"}, fmtStatus(r.status))));
  }));
  for (const id of [...S.checked]) if (!S.runs.some(r => r.id === id)) S.checked.delete(id);
  cmpState();
  const sel = S.runs.find(r => r.id === S.selected);
  if (sel) await renderDetail(sel, force);
  else { $("dtitle").textContent = "Select a run"; $("detail").replaceChildren(); }
}

function cmpState() {
  $("cmpbtn").disabled = S.checked.size < 1;
  $("cmpbtn").textContent = S.checked.size > 1 ? `Compare ${S.checked.size} runs` : "Analyse selected";
}

async function renderDetail(r, force) {
  const key = r.id + r.status + r.files.length;
  const logSeed = $("logseed") ? $("logseed").value : String(r.seeds[0]);
  if (force || key !== S.lastDetail) {
    S.lastDetail = key;
    $("dtitle").textContent = r.id;
    const done = r.status === "done";
    const kv = [["Config", r.config], ["Status", fmtStatus(r.status)], ["Seeds", r.seeds.join(", ")],
      ["Particles / duration", `${r.particles} / ${r.duration} s`],
      ["Changed options", Object.entries(r.options).map(([k, v]) => `${k}=${v}`).join(", ") || "none"],
      ["Commit", (r.git.commit || "").slice(0, 10) + (r.git.dirty ? " (uncommitted changes)" : "") + (r.git.branch ? `, ${r.git.branch}` : "")],
      ["Started", r.created], ["Finished", r.finished || "\u2013"], ["Note", r.note || "\u2013"]];
    const seedSel = (id, list) => el("select", {id, style: "width:auto"}, list.map(s => el("option", {value: s}, s)));
    const box = $("detail");
    box.replaceChildren(
      el("dl", {class: "kv"}, kv.flatMap(([k, v]) => [el("dt", {}, k), el("dd", {}, v)])),
      el("div", {class: "ctl"},
        r.status === "running" ? el("button", {class: "btn", onclick: () => api(`/api/runs/${r.id}/stop`, {}).then(() => refreshRuns(true))}, "Stop") : null,
        el("button", {class: "btn pri", disabled: !done, onclick: () => analyseRuns([r.id])}, "Analyse"),
        el("button", {class: "btn", disabled: !done, onclick: () => flowReport(r)}, "Plausibility report"),
        el("a", {class: "btn", href: `/runs/${r.id}/`, onclick: e => { e.preventDefault(); toggleFiles(r); }}, "Files"),
        el("button", {class: "btn", disabled: !done, onclick: () => saveCfg(r)}, "Save as config"),
        el("button", {class: "btn danger", disabled: r.status === "running", onclick: () => delRun(r)}, "Delete")),
      el("div", {class: "ctl"}, el("span", {class: "help", style: "margin:0"}, "Visualizer:"),
        r.positions ? [el("label", {class: "chk", style: "margin:0"}, "seed", seedSel("visseed", r.seeds)),
          el("label", {class: "chk", style: "margin:0"}, "every", el("input", {type: "number", id: "visevery", min: 1, value: Math.max(1, Math.ceil(r.particles * r.duration / 3e5))}), "th second"),
          el("button", {class: "btn", disabled: !done || !r.visModel, onclick: () => visualize(r)}, "Export & show"),
          ...r.visFiles.map(f => el("button", {class: "btn", onclick: () => openVis(r, f)}, f.replace(".csv", "")))]
          : el("span", {class: "help", style: "margin:0"}, "no particle positions saved in this run")),
      el("p", {class: "help", id: "dmsg"}),
      el("div", {id: "files", hidden: true}),
      el("div", {class: "ctl"}, el("span", {class: "help", style: "margin:0"}, "Log of seed"), seedSel("logseed", r.seeds)),
      el("pre", {class: "log", id: "logbox"}));
    $("logseed").value = r.seeds.map(String).includes(logSeed) ? logSeed : r.seeds[0];
    $("logseed").addEventListener("change", () => updateLog(r));
  }
  await updateLog(r);
}

async function updateLog(r) {
  const d = await api(`/api/runs/${r.id}?log=${$("logseed").value}`);
  const lines = (d.log || "").split("\n").filter(l => !/^New Vessel/.test(l));
  const box = $("logbox"), atEnd = box.scrollTop + box.clientHeight >= box.scrollHeight - 5;
  box.textContent = lines.slice(-60).join("\n") || "(empty)";
  if (atEnd) box.scrollTop = box.scrollHeight;
}

function msg(text, cls) { $("dmsg").textContent = text; $("dmsg").className = "help " + (cls || ""); }

function toggleFiles(r) {
  const f = $("files");
  f.hidden = !f.hidden;
  f.replaceChildren(el("p", {class: "help"}, `Folder: ${S.info.runsDir}/${r.id}`),
    el("ul", {}, r.files.map(n => el("li", {}, el("a", {href: `/runs/${r.id}/${n}`, target: "_blank", rel: "noopener"}, n)))));
}

async function flowReport(r) {
  msg("running flow_report.py \u2026");
  try {
    const seed = $("logseed").value;
    const d = await api(`/api/runs/${r.id}/flowreport`, {seed});
    msg(`evaluation/flow_report.py, seed ${seed} (also saved as flow_report_s${seed}.txt):`);
    $("logbox").textContent = d.text;
  } catch (e) { msg(e.message, "err"); }
}

async function saveCfg(r) {
  const name = prompt("Name of the new config (configs/transport_<name>.cfg):", r.model + "_gui");
  if (!name) return;
  try { const d = await api(`/api/runs/${r.id}/saveconfig`, {name}); msg(`saved as configs/${d.file}`, "ok"); await loadConfigs(); }
  catch (e) { msg(e.message, "err"); }
}

async function delRun(r) {
  if (!confirm(`Delete the run folder ${r.id} with all its files?`)) return;
  try { await api(`/api/runs/${r.id}/delete`, {}); S.selected = null; S.checked.delete(r.id); await refreshRuns(true); }
  catch (e) { msg(e.message, "err"); }
}

async function visualize(r) {
  msg("exporting for the visualizer (evaluation/bvsvis_export.py) \u2026");
  try {
    const d = await api(`/api/runs/${r.id}/visualize`, {seed: $("visseed").value, every: $("visevery").value});
    msg(`written ${d.file}`, "ok");
    S.lastDetail = "";
    openUrl(d.url, `${r.id} / ${d.file}`);
  } catch (e) { msg(e.message, "err"); }
}
function openVis(r, f) {
  openUrl(`/visualizer/index.html?model=${r.visModel}&file=${encodeURIComponent(`/runs/${r.id}/${f}`)}`, `${r.id} / ${f}`);
}
function openUrl(url, label) {
  $("visframe").src = url;
  $("visnew").href = url;
  $("vislabel").textContent = label;
  show("vis");
}

// ------------------------------------------------------------ analysis
async function analyseRuns(ids) {
  $("cmpmsg").textContent = "analysing \u2026";
  try {
    const res = ids.length === 1 ? [await api(`/api/runs/${ids[0]}/analyse`, {})] : await api("/api/compare", {ids});
    $("cmpmsg").textContent = "";
    drawAnalysis(res);
  } catch (e) { $("cmpmsg").textContent = e.message; $("cmpmsg").className = "help err"; }
}

const pct = (m, d = 1) => (100 * m[0]).toFixed(d) + (m[1] ? " \u00b1 " + (100 * m[1]).toFixed(d) : "") + " %";
const sec = m => m[0].toFixed(1) + (m[1] ? " \u00b1 " + m[1].toFixed(1) : "") + " s";

function drawAnalysis(res) {
  const sec_ = $("analysis");
  sec_.hidden = false;
  $("atitle").textContent = res.length > 1 ? `Comparison of ${res.length} runs` : `Analysis: ${res[0].id}`;
  const durs = new Set(res.map(r => r.times[r.times.length - 1]));
  $("tiles").replaceChildren(...(res.length === 1 ? [
    ["Circulation time (median)", sec(res[0].full_median)], ["Portal share (systemic)", pct(res[0].two_beds_share)],
    ["Coverage by length", pct(res[0].coverage_length)], ["Coverage by segments", pct(res[0].coverage_vessels)],
    ["Seeds", res[0].seeds.length], ["Vessels / length", `${res[0].vessels} / ${res[0].vessel_length_m.toFixed(1)} m`]]
    .map(([k, v]) => el("div", {class: "tile"}, k, el("b", {}, v)))
    : [el("div", {class: "leg"}, res.map((r, i) => el("span", {}, el("i", {style: `background:${COLORS[i % 6]}`}), r.id)))]),
    ...(durs.size > 1 ? [el("p", {class: "help warn"}, "The runs have different durations; coverage values are not directly comparable.")] : []));
  histChart($("ch1"), res);
  lineChart($("ch2"), res);
  barChart($("ch3"), res);
  const rows = [["Run", r => r.id], ["Seeds", r => r.seeds.length], ["Circulation, median", r => sec(r.full_median)],
    ["Systemic half circuit", r => sec(r.systemic_median)], ["Pulmonary half circuit", r => sec(r.pulmonary_median)],
    ["Two capillary beds (portal)", r => pct(r.two_beds_share)], ["Coverage, length", r => pct(r.coverage_length)],
    ["Coverage, segments", r => pct(r.coverage_vessels)], ["Half circuits without capillary bed", r => r.no_bed_total],
    ["Run time per seed", r => sec(r.runtime_s)],
    ...res[0].groups.map(g => [`Region: ${g}`, r => pct(r.region_share[g])])];
  $("mtable").replaceChildren(...rows.map(([k, f], j) => el("tr", {}, el(j ? "td" : "th", {}, j ? k : ""), res.map(r => el(j ? "td" : "th", {}, f(r))))));
  sec_.scrollIntoView({behavior: "smooth"});
}

function axes(svg, xmax, ymax, xl, yl, yfmt) {
  svg.replaceChildren();
  const W = 420, H = 260, L = 44, B = 34, T = 10, R = 10;
  const X = v => L + (W - L - R) * v / xmax, Y = v => H - B - (H - B - T) * v / ymax;
  for (let i = 0; i <= 4; i++) {
    const yv = ymax * i / 4;
    svg.append(svgEl("line", {x1: L, x2: W - R, y1: Y(yv), y2: Y(yv), class: "axis"}));
    const t = svgEl("text", {x: L - 4, y: Y(yv) + 3, "text-anchor": "end"}); t.textContent = yfmt(yv); svg.append(t);
    const xv = xmax * i / 4, tx = svgEl("text", {x: X(xv), y: H - B + 13, "text-anchor": "middle"});
    tx.textContent = Math.round(xv); svg.append(tx);
  }
  const a = svgEl("text", {x: (L + W - R) / 2, y: H - 4, "text-anchor": "middle"}); a.textContent = xl; svg.append(a);
  const b = svgEl("text", {x: 10, y: T + (H - B - T) / 2, transform: `rotate(-90 10 ${T + (H - B - T) / 2})`, "text-anchor": "middle"}); b.textContent = yl; svg.append(b);
  return [X, Y];
}

function histChart(svg, res) {
  const bw = 2, all = res.flatMap(r => r.full);
  if (!all.length) { svg.replaceChildren(); return; }
  const xmax = Math.ceil(Math.min(Math.max(...all), 4 * Math.max(...res.map(r => r.full_median[0]))) / 10) * 10;
  const hs = res.map(r => {
    const h = new Array(Math.ceil(xmax / bw)).fill(0);
    r.full.forEach(x => { if (x < xmax) h[Math.floor(x / bw)]++; });
    return h.map(c => c / (r.full.length * bw));
  });
  const ymax = Math.max(...hs.flat()) * 1.1 || 1;
  const [X, Y] = axes(svg, xmax, ymax, "seconds", "density", v => v.toFixed(3));
  hs.forEach((h, i) => {
    const pts = h.flatMap((d, k) => [`${X(k * bw)},${Y(d)}`, `${X((k + 1) * bw)},${Y(d)}`]);
    svg.append(svgEl("polyline", {points: `${X(0)},${Y(0)} ${pts.join(" ")} ${X(xmax)},${Y(0)}`, fill: COLORS[i % 6], "fill-opacity": 0.18, stroke: COLORS[i % 6], "stroke-width": 1.4}));
  });
}

function lineChart(svg, res) {
  const xmax = Math.max(...res.map(r => r.times[r.times.length - 1]));
  const [X, Y] = axes(svg, xmax, 1, "simulation time (s)", "covered", v => Math.round(100 * v) + "%");
  res.forEach((r, i) => {
    svg.append(svgEl("polyline", {points: r.times.map((t, k) => `${X(t)},${Y(r.coverage_curve_length[k])}`).join(" "), fill: "none", stroke: COLORS[i % 6], "stroke-width": 1.8}));
    svg.append(svgEl("polyline", {points: r.times.map((t, k) => `${X(t)},${Y(r.coverage_curve_vessels[k])}`).join(" "), fill: "none", stroke: COLORS[i % 6], "stroke-width": 1.2, "stroke-dasharray": "3 3"}));
  });
  const t = svgEl("text", {x: 60, y: 22}); t.textContent = "solid: length, dashed: segments"; svg.append(t);
}

function barChart(svg, res) {
  const groups = res[0].groups;
  const ymax = Math.max(0.05, ...res.flatMap(r => groups.map(g => r.region_share[g][0] + r.region_share[g][1]))) * 1.1;
  svg.replaceChildren();
  const W = 420, H = 260, L = 44, B = 46, T = 10;
  const Y = v => H - B - (H - B - T) * v / ymax;
  for (let i = 0; i <= 4; i++) {
    const yv = ymax * i / 4;
    svg.append(svgEl("line", {x1: L, x2: W - 10, y1: Y(yv), y2: Y(yv), class: "axis"}));
    const t = svgEl("text", {x: L - 4, y: Y(yv) + 3, "text-anchor": "end"}); t.textContent = Math.round(100 * yv) + "%"; svg.append(t);
  }
  const gw = (W - L - 10) / groups.length, bw = gw * 0.8 / res.length;
  groups.forEach((g, j) => {
    res.forEach((r, i) => {
      const [m, sd] = r.region_share[g], x = L + j * gw + gw * 0.1 + i * bw;
      svg.append(svgEl("rect", {x, y: Y(m), width: bw - 1, height: Y(0) - Y(m), fill: COLORS[i % 6]}));
      if (sd) svg.append(svgEl("line", {x1: x + bw / 2, x2: x + bw / 2, y1: Y(m - sd), y2: Y(m + sd), stroke: "currentColor", "stroke-width": 1}));
    });
    const t = svgEl("text", {x: L + j * gw + gw / 2, y: H - B + 13, "text-anchor": "middle"});
    t.textContent = g.length > 14 ? g.split(/[ /]/)[0] : g; svg.append(t);
  });
}

// ------------------------------------------------------------ setup / misc
function show(t) {
  document.querySelectorAll("nav.tabs button").forEach(b => b.classList.toggle("on", b.dataset.t === t));
  document.querySelectorAll("main.view").forEach(m => { m.hidden = m.id !== t; });
  if (t === "runs") refreshRuns(true).catch(() => {});
}

async function loadInfo() {
  S.info = await api("/api/info");
  const g = S.info.git;
  $("gitinfo").textContent = g.commit ? `${g.branch} @ ${g.commit.slice(0, 8)}${g.dirty ? " (uncommitted changes)" : ""}` : "";
  const bs = $("binstate");
  if (S.info.build.state === "running") { bs.textContent = "\u25cf building \u2026"; bs.className = "warn"; }
  else if (S.info.binaryFound) { bs.textContent = "\u25cf Mehlissa found"; bs.className = "ok"; bs.title = S.info.binary; }
  else { bs.textContent = S.info.build.state === "failed" ? "\u25cf build failed (see console)" : "\u25cf Mehlissa not built"; bs.className = "err"; bs.title = S.info.build.log || ""; }
  if (S.info.build.state === "failed") console.log(S.info.build.log);
  $("buildbtn").hidden = S.info.binaryFound;
  $("buildbtn").disabled = S.info.build.state === "running";
  $("jobs").textContent = `${S.info.jobs} (server option --jobs)`;
  $("runsdir").textContent = S.info.runsDir;
  summary();
}

async function loadConfigs() {
  S.configs = await api("/api/configs");
  const cur = S.cfg ? S.cfg.file : "transport_bp3d_icrp_vu.cfg";
  $("cfg").replaceChildren(...S.configs.map(c => el("option", {value: c.file}, c.file.replace(/^variants\/transport_(.*)\.cfg$/, "variant: $1").replace(/^transport_|\.cfg$/g, ""))));
  selectConfig(S.configs.some(c => c.file === cur) ? cur : S.configs[0].file);
}

async function init() {
  S.options = await api("/api/options");
  S.options.forEach(o => { S.known[o.name] = o; });
  buildCards();
  $("cfg").addEventListener("change", e => selectConfig(e.target.value));
  const modelCard = document.querySelector("#cards > .card");
  modelCard.querySelector("h3").addEventListener("click", () => modelCard.classList.toggle("shut"));
  document.querySelectorAll("nav.tabs button").forEach(b => b.addEventListener("click", () => show(b.dataset.t)));
  $("runbtn").addEventListener("click", startRun);
  $("cmpbtn").addEventListener("click", () => analyseRuns([...S.checked]));
  $("buildbtn").addEventListener("click", async () => { await api("/api/build", {}); loadInfo(); });
  await loadConfigs();
  await loadInfo();
  setInterval(() => {
    if (S.info && S.info.build.state === "running") loadInfo();
    if (!$("runs").hidden && (S.runs.some(r => r.status === "running") || !S.runs.length)) refreshRuns(false).catch(() => {});
  }, 1500);
}
init().catch(e => { document.body.prepend(el("p", {class: "err", style: "padding:10px 20px"}, "GUI could not start: " + e.message)); });
