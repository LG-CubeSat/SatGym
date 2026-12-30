import { SpikeChart, TimeChart, color } from "./charts.js";
import { AttitudeView, OrbitView } from "./views.js";

const $ = (id) => document.getElementById(id);
const attitude = new AttitudeView($("attitude")), orbit = new OrbitView($("orbit"));
let socket, meta, latest, charts = [], spikes, scenarios = [], playing = false, fresh = false;

const send = (message) => socket?.readyState === 1 && socket.send(JSON.stringify(message));
const XYZ = () => ["x", "y", "z"].map((name) => ({ name, color: color(name) }));
const WHEELS = ["#338ced", "#e76624", "#00a888", "#d28e05", "#e24d8b", "#0aac23", "#9887ef", "#eb6263"];

// ------------------------------------------------------------ live connection

function connect() {
  socket = new WebSocket(`ws://${location.host}/api/live`);
  socket.onopen = () => { $("connection").textContent = "Connected"; checkVersion(); };
  socket.onclose = () => {
    $("connection").textContent = "Disconnected. Is the app still running?";
    setTimeout(connect, 1500);
  };
  let first = true;
  socket.onmessage = ({ data }) => {
    const m = JSON.parse(data);
    if (first) { first = false; if (wanted.has("scenario")) visit(); else if (m.type === "state") start(); }
    if (m.type === "sample") { m.pace = speed(m.t); add(m); }
    else if (m.type === "history") m.samples.forEach(add);
    else if (m.type === "meta") show(m);
    else if (m.type === "frame") photo(m);
    else if (m.type === "software") software(m);
    else if (m.type === "error") fail(m.text);
    else if (m.type === "state") {
      playing = m.playing;
      $("play").textContent = playing ? "Pause" : "Play";
      const speeds = [...$("speed").options];
      for (const o of speeds) o.disabled = m.limit != null && Number(o.value) > m.limit;
      if (speeds.some((o) => o.value === String(m.speed))) $("speed").value = m.speed;
      $("limited").hidden = m.limit == null;
      $("limited").textContent = `Speed is limited to ${m.limit}x while the Kalman filter or a learned filter runs, because each step takes more computing. This changes only how fast you watch, not the results. For higher speeds, set "Attitude from" to None, TRIAD or QUEST.`;
    }
  };
}

// The page comes from disk but the server keeps the code it started with, so they can differ.
let served;
async function checkVersion() {
  const reply = await fetch("/api/version");
  const { running = "before versions", outdated = true } = reply.ok ? await reply.json() : {};
  if (served && served !== running) location.reload();
  served = running;
  $("outdated").hidden = !outdated;
}

// Nothing loaded yet: open the demo so there is something to see.
function start() {
  if (!scenarios.length) return;
  $("scenario").value = scenarios.some((s) => s.name === "demo_detumble") ? "demo_detumble" : scenarios[0].name;
  choose();
  load("bdot");
  send({ cmd: "play", on: true });
}

// The guide links to runs, as in /#scenario=leo_all_sensors&estimator=mekf&speed=3
let wanted = new URLSearchParams(location.hash.slice(1));
window.addEventListener("hashchange", () => { // a second link, with the app already open
  wanted = new URLSearchParams(location.hash.slice(1));
  if (wanted.has("scenario")) { tab("simulate"); visit(); }
});
function visit() {
  const pick = (name, other) => wanted.get(name) ?? other;
  history.replaceState(null, "", location.pathname + location.search);
  $("scenario").value = pick("scenario");
  choose();
  const about = { yaml: $("yaml").value, cubesat: pick("cubesat", "demo"), seed: Number(pick("seed", 0)), controller: pick("controller", "none"), estimator: pick("estimator", "mekf"), camera: {} };
  if (about.yaml) {
    send({ cmd: "load", ...about });
    send({ cmd: "speed", value: Number(pick("speed", 3)) });
    send({ cmd: "play", on: true });
  } else fail(`There is no scenario called “${pick("scenario")}”.`);
  wanted.delete("scenario");
}

function load(controller) {
  $("error").hidden = true;
  send({ cmd: "load", yaml: $("yaml").value, cubesat: $("cubesat").value, seed: Number($("seed").value), controller: controller ?? $("controller").value, estimator: $("estimator").value || "mekf", camera: tuned });
}

let tuned = {};  // camera settings changed since the scenario was chosen
function choose() {
  tuned = {};
  $("yaml").value = scenarios.find((s) => s.name === $("scenario").value)?.yaml ?? "";
}

function fail(text) {
  $("error").textContent = text;
  $("error").hidden = false;
}

function show(m) {
  meta = m;
  latest = null;
  $("seed").value = m.seed;
  if (scenarios.some((s) => s.name === m.name) && $("scenario").value !== m.name) { $("scenario").value = m.name; choose(); }
  // A scenario may describe a whole spacecraft itself. Then there is no CubeSat to name.
  $("cubesat").value = m.cubesat ?? "";
  const names = { none: "None", bdot: "B-dot", ppo: "Learned detumble (PPO)", sun: "Point at the Sun", nadir: "Point at the Earth", inertial: "Turn 90° and hold" };
  $("controller").replaceChildren(...m.controllers.map((c) => new Option(names[c] ?? c, c)));
  $("estimator").replaceChildren(...Object.entries(m.estimators).map(([k, title]) => new Option(title, k)));
  attitude.load(m);
  orbit.aimed = false;
  frame = picture = null;
  $("camera").hidden = !m.camera;
  $("views").classList.toggle("with-camera", Boolean(m.camera));
  $("image-note").textContent = "Waiting for the first image.";
  settings(m);
  faultTargets(m);
  $("image").width = $("image").width;
  $("charts").replaceChildren();
  const error = new TimeChart($("charts"), {
    title: "Attitude estimate", unit: "deg", log: true, read: (s) => s.estimate,
    series: [{ name: "Error", color: color("x") }, { name: "Expected limit (3σ)", color: color("muted") }],
  });
  error.empty = "No estimate yet.";
  spikes = new SpikeChart($("charts"));
  charts = [error, spikes, new TimeChart($("charts"), { title: "Body rate", unit: "deg/s", series: XYZ(), read: (s) => s.rate })];
  software(m);
  if (m.torquers === 3) charts.push(new TimeChart($("charts"), { title: "Coil dipole, average", unit: "A m²", series: XYZ(), read: (s) => s.dipole }));
  if (m.wheels) charts.push(new TimeChart($("charts"), {
    title: "Wheel speed", unit: "rpm", read: (s) => s.wheels,
    series: Array.from({ length: m.wheels }, (_, i) => ({ name: `${i + 1}`, color: WHEELS[i] })),
  }));
  charts.push(new TimeChart($("charts"), { title: "Magnetic field in the body frame", unit: "µT", series: XYZ(), read: (s) => s.field }));
  $("sensors").tBodies[0].replaceChildren(...m.sensors.map(({ name }) => {
    const row = document.createElement("tr");
    row.append(...[name, "", "", ""].map((t) => Object.assign(document.createElement("td"), { textContent: t })));
    return row;
  }));
  $("note").textContent = [
    m.provisional.length ? `Estimated or typical values, not measurements: ${m.provisional.join(", ")}.` : "",
    m.left_out.length ? `Left out of this scenario, because this CubeSat has no such part: ${m.left_out.join(", ")}.` : "",
  ].join(" ");
}

function software(m) {
  $("controller").value = m.controller;
  $("estimator").value = m.estimator;
  if (spikes) spikes.box.hidden = !["fusion_spiking", "robust_spiking", "robust_if"].includes(m.estimator);
}

// One box or tick per camera setting. Settings that were changed stand out.
function settings(m) {
  $("tune").hidden = !m.camera;
  if (!m.camera) $("camera-form").hidden = true;
  $("tune").setAttribute("aria-expanded", !$("camera-form").hidden);
  if (!m.camera) return;
  $("camera-fields").replaceChildren(...m.camera_settings.map((group) => {
    const box = document.createElement("fieldset");
    box.append(Object.assign(document.createElement("legend"), { textContent: group.title }));
    for (const f of group.fields) {
      const label = document.createElement("label"), input = document.createElement("input");
      const tick = typeof f.value === "boolean";
      input.type = tick ? "checkbox" : "number";
      input.name = f.path;
      if (tick) input.checked = input.defaultChecked = f.value;
      else { input.step = "any"; input.required = true; input.value = input.defaultValue = f.value; }
      label.classList.toggle("changed", f.path in tuned);
      label.append(Object.assign(document.createElement("span"), { textContent: f.label }), input,
        Object.assign(document.createElement("small"), { textContent: f.unit }));
      box.append(label);
    }
    return box;
  }));
  const [w, h] = m.camera_view_deg, n = Object.keys(tuned).length;
  $("camera-about").textContent = `Field of view ${w}° x ${h}°. ` + (n
    ? `${n} setting${n > 1 ? "s" : ""} changed for this run.`
    : "This is a stand-in camera with typical values, not a real product.");
}

// ------------------------------------------------------------ CubeSats

let crafts = [], form = [], extra = {}, inputs = {}, asked = 0;

async function listCubesats(select) {
  const listed = await (await fetch("/api/cubesats")).json();
  crafts = listed.cubesats;
  form = listed.form;
  $("cubesat").replaceChildren(new Option("As in the scenario", ""), ...crafts.map((c) =>
    Object.assign(new Option(c.name, c.name), { title: c.given.about ?? "" })));
  $("cubesat").value = select;
}

// The form holds only what a person entered. Estimates show as placeholders.
function design(name) {
  const craft = crafts.find((c) => c.name === name), given = craft?.given ?? {};
  extra = Object.fromEntries(Object.entries(given).filter(([k]) => ["about", "advanced"].includes(k)));
  $("cubesat-name").value = craft?.own ? name : craft ? `my_${name}` : "";
  inputs = {};
  $("cubesat-fields").replaceChildren(...form.map((group) => {
    const box = Object.assign(document.createElement("fieldset"), { className: "part" });
    box.append(Object.assign(document.createElement("legend"), { textContent: group.title }));
    for (const f of group.fields) {
      const row = document.createElement("label"), value = given[f.path];
      let input;
      if (f.kind === "fitted" || f.kind === "choice") {
        input = document.createElement("select");
        const options = f.kind === "fitted" ? [["yes", "Yes"], ["no", "No"]] : f.choices.map((c) => [c, String(c).replace("_", "/")]);
        input.append(new Option("", ""), ...options.map(([v, t]) => new Option(t, v)));
        input.value = value == null ? "" : f.kind === "fitted" ? (value ? "yes" : "no") : value;
      } else {
        input = document.createElement("input");
        input.inputMode = f.kind === "number" ? "decimal" : "text";
        input.value = value == null ? "" : [value].flat().join(", ");
      }
      const why = document.createElement("em");
      row.append(Object.assign(document.createElement("span"), { textContent: f.label }), input,
        Object.assign(document.createElement("small"), { textContent: f.unit }), why);
      inputs[f.path] = { ...f, input, why, row };
      box.append(row);
    }
    return box;
  }));
  estimate();
}

function entered() {
  const given = { ...extra };
  for (const [path, { kind, choices, input }] of Object.entries(inputs)) {
    const text = input.value.trim();
    if (!text) continue;
    if (kind === "fitted") given[path] = text === "yes";
    else if (kind === "choice") given[path] = choices.find((c) => String(c) === text);
    else {
      const numbers = text.split(/[,;\s]+/).filter(Boolean).map(Number);
      // Text that is not a number goes as it is, so that the answer names this field.
      if (numbers.some(Number.isNaN) || (kind === "number" && numbers.length > 1)) given[path] = text;
      else given[path] = kind === "vector" ? numbers : numbers[0];
    }
  }
  return given;
}

const ask = (path, body) => fetch(path, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });

async function estimate() {
  const mine = ++asked, reply = await ask("/api/cubesats/estimate", { given: entered() }), m = await reply.json();
  if (mine !== asked) return; // something was typed since
  const show = (v) => typeof v === "boolean" ? (v ? "Yes" : "No") : Array.isArray(v) ? v.join(", ") : String(v).replace("_", "/");
  $("cubesat-error").hidden = !m.error && !m.warnings?.length;
  $("cubesat-error").className = m.error ? "" : "warning";
  $("cubesat-error").textContent = m.error ?? (m.warnings ?? []).join("\n");
  let known = 0, guessed = 0;
  for (const [path, { kind, input, why, row }] of Object.entries(inputs)) {
    const value = m.values?.[path], isGuess = !input.value.trim();
    const part = path.split(".").slice(0, path.startsWith("sensors") ? 2 : 1).join(".");
    row.hidden = Boolean(m.values) && kind !== "fitted" && part in inputs && inputs[part].kind === "fitted" && !m.values[part];
    const text = isGuess && value != null ? show(value) : "";
    if (input.tagName === "SELECT") input.options[0].textContent = text || "–";
    else input.placeholder = text;
    input.classList.toggle("guess", isGuess);
    why.textContent = isGuess && value != null ? m.why[path] ?? "" : "";
    if (!row.hidden && value != null) isGuess ? guessed++ : known++;
  }
  $("cubesat-about").textContent = m.error ? "" : `${known} given, ${guessed} estimated.`;
}

async function saveCubesat(replace) {
  const name = $("cubesat-name").value.trim(), known = crafts.find((c) => c.name === name);
  // Saving over the CubeSat being edited is what the button says. Over another one, ask.
  const reply = await ask("/api/cubesats", { name, given: entered(), replace: replace || (known?.own && name === $("cubesat").value) });
  const m = await reply.json();
  if (m.exists && confirm(`Replace the CubeSat “${name}”?`)) return saveCubesat(true);
  if (m.error) {
    $("cubesat-error").hidden = false;
    $("cubesat-error").className = "";
    $("cubesat-error").textContent = m.error;
    return;
  }
  await listCubesats(m.name);
  openDesign(false);
  fly();
}

function openDesign(open) {
  $("cubesat-form").hidden = !open;
  $("design").setAttribute("aria-expanded", open);
  if (open) design($("cubesat").value);
}

// Load the chosen CubeSat, and go on running if the simulation was.
function fly() {
  const resume = playing;
  load();
  if (resume) send({ cmd: "play", on: true });
}

// ------------------------------------------------------------ faults

const pretty = (target) => target.replace(/^(\w+)s\.(\d+)$/, (_, name, i) => `${name} ${Number(i) + 1}`).replace(/_/g, " ");
const title = (type) => meta.faults.flatMap((p) => p.faults).find((f) => f.type === type)?.title ?? type;

function faultTargets(m) {
  const kept = $("fault-target").value;
  $("fault-target").replaceChildren(...m.faults.map((p) => new Option(pretty(p.target), p.target)));
  if (m.faults.some((p) => p.target === kept)) $("fault-target").value = kept;
  $("break").hidden = !m.faults.length;
  if (!m.faults.length) $("fault-form").hidden = true;
  else faultTypes();
}

function faultTypes() {
  const kept = $("fault-type").value, offered = meta.faults.find((p) => p.target === $("fault-target").value).faults;
  $("fault-type").replaceChildren(...offered.map((f) => new Option(f.title, f.type)));
  if (offered.some((f) => f.type === kept)) $("fault-type").value = kept;
  explainFault();
}

function explainFault() {
  const offered = meta.faults.find((p) => p.target === $("fault-target").value).faults;
  $("fault-level").textContent = `${Math.round(100 * $("fault-severity").value)}%`;
  $("fault-about").textContent = `At 100%: ${offered.find((f) => f.type === $("fault-type").value).full}.`;
}

function faultsNow(s) {
  $("fault-now").hidden = !s.faults.length;
  $("fault-now").textContent = "Faults now: " + s.faults.map((f) =>
    `${pretty(f.target)}, ${title(f.type).toLowerCase()}${["frozen", "failure"].includes(f.type) ? "" : ` ${Math.round(100 * f.severity)}%`}`).join("; ");
}

// The newest camera image, with a ring where each bright catalogue star should be.
let frame, picture;
async function photo(m) {
  frame = m;
  const image = new Image();
  image.src = `data:image/png;base64,${m.png}`;
  await image.decode();
  if (frame !== m) return;
  picture = image;
  drawPhoto();
}

function drawPhoto() {
  if (!picture) return;
  const canvas = $("image"), scale = 2, g = canvas.getContext("2d");
  canvas.width = frame.width * scale;
  canvas.height = frame.height * scale;
  g.imageSmoothingEnabled = false;
  g.drawImage(picture, 0, 0, canvas.width, canvas.height);
  if ($("mark").checked) {
    g.strokeStyle = "#d28e05";
    g.lineWidth = 2;
    for (const [x, y] of frame.stars) {
      g.beginPath();
      g.arc((x + 0.5) * scale, (y + 0.5) * scale, 14, 0, 7);
      g.stroke();
    }
  }
  if ($("mark-picked").checked && frame.guess) {
    // A square around stars that it recognised, a cross on spots that it turned down.
    for (const [x, y, star] of frame.guess.picked) {
      const cx = (x + 0.5) * scale, cy = (y + 0.5) * scale, r = star ? 9 : 5;
      g.strokeStyle = star ? "#5aa9ff" : "#ff7a7a";
      g.lineWidth = 2;
      g.beginPath();
      if (star) g.rect(cx - r, cy - r, 2 * r, 2 * r);
      else { g.moveTo(cx - r, cy - r); g.lineTo(cx + r, cy + r); g.moveTo(cx + r, cy - r); g.lineTo(cx - r, cy + r); }
      g.stroke();
    }
  }
  const full = frame.saturated > 0.001 ? `, ${(100 * frame.saturated).toFixed(frame.saturated < 0.1 ? 1 : 0)}% of pixels saturated` : "";
  $("image-note").textContent = `Taken at ${frame.t.toFixed(2)} s. Background ${frame.background.toFixed(0)} counts${full}. Brightened to show faint stars.`;
  drawGuess(frame.guess);
}

// What the spiking star tracker makes of the image, and where its neurons fire, layer by layer.
function drawGuess(guess) {
  $("guess").hidden = !guess;
  if (!guess) return;
  const deg = (x) => x < 0.1 ? `${x.toFixed(3)}°` : `${x.toFixed(x < 10 ? 1 : 0)}°`;
  const stars = guess.picked.filter((p) => p[2]).length, other = guess.picked.length - stars;
  const seen = `It sees ${stars} stars${other ? ` and turned down ${other} other spots` : ""}.`;
  $("guess-note").textContent = guess.sure
    ? `Spiking star tracker: off by ${deg(guess.error_deg)}, and it expects about ${deg(guess.sigma_deg)}. ${seen} Spikes of the star picker, layer by layer:`
    : `Spiking star tracker: too few stars that it is sure of, so no answer. ${seen} Spikes of the star picker, layer by layer:`;
  const box = $("guess-maps");
  while (box.children.length < guess.spikes.length) box.append(document.createElement("canvas"));
  while (box.children.length > guess.spikes.length) box.lastChild.remove();
  guess.spikes.forEach((rows, k) => {
    const canvas = box.children[k], n = rows.length, g = canvas.getContext("2d"), image = g.createImageData(n, n);
    canvas.width = canvas.height = n;
    rows.flat().forEach((v, i) => image.data.set([37 + 0.6 * v, 60 + 0.7 * v, 90 + 0.64 * v, 255 * (0.25 + 0.75 * v / 255)], 4 * i));
    g.putImageData(image, 0, 0);
  });
}

// Simulated seconds per real second, over about the last two seconds.
const pace = [];
function speed(t) {
  const now = performance.now() / 1e3;
  if (pace.length && t < pace.at(-1)[1]) pace.length = 0;
  pace.push([now, t]);
  while (now - pace[0][0] > 2) pace.shift();
  const [was, then] = pace[0];
  return now - was > 0.5 ? (t - then) / (now - was) : null;
}

function add(sample) {
  latest = sample;
  fresh = true;
  charts.forEach((c) => c.add(sample));
}

// ------------------------------------------------------------ drawing

const fixed = (x) => (x == null ? "" : x >= 100 ? x.toFixed(0) : x.toPrecision(3));

function facts(s) {
  const total = Math.hypot(...s.rate), r = Math.hypot(...s.r), e = s.earth;
  const fixedR = [0, 3, 6].map((i) => e[i] * s.r[0] + e[i + 1] * s.r[1] + e[i + 2] * s.r[2]);
  const lat = (Math.asin(fixedR[2] / r) * 180) / Math.PI, lon = (Math.atan2(fixedR[1], fixedR[0]) * 180) / Math.PI;
  const when = new Date(Date.parse(meta.epoch) + s.t * 1000).toISOString().slice(0, 19).replace("T", " ");
  return {
    "Simulated time": `${Math.floor(s.t / 60)} min ${String(Math.floor(s.t % 60)).padStart(2, "0")} s of ${(meta.duration_s / 60).toFixed(0)} min`,
    "Date (UTC)": when,
    "Body rate": `${total.toFixed(3)} deg/s`,
    "Over": `${Math.abs(lat).toFixed(1)}° ${lat < 0 ? "S" : "N"}, ${Math.abs(lon).toFixed(1)}° ${lon < 0 ? "W" : "E"}`,
    "Sunlight": s.lit >= 1 ? "Full" : s.lit > 0 ? "Partial" : "Eclipse",
    "Average power": `${s.power.toFixed(2)} W`,
    ...($("estimator").value !== "none" ? { "Attitude error": s.estimate ? `${fixed(s.estimate[0])}°` : "No estimate yet" } : {}),
    ...(playing && s.pace ? { "Actual speed": `${s.pace < 10 ? s.pace.toFixed(1) : s.pace.toFixed(0)}x` } : {}),
  };
}

function draw() {
  requestAnimationFrame(draw);
  if ($("page-simulate").hidden) return;
  if (fresh && latest && meta) {
    fresh = false;
    attitude.update(latest);
    orbit.update(latest);
    $("facts").replaceChildren(...Object.entries(facts(latest)).flatMap(([k, v]) => [
      Object.assign(document.createElement("dt"), { textContent: k }),
      Object.assign(document.createElement("dd"), { textContent: v }),
    ]));
    faultsNow(latest);
    [...$("sensors").tBodies[0].rows].forEach((row, i) => {
      const s = latest.sensors[meta.sensors[i].name], cells = row.cells;
      row.classList.toggle("faulty", latest.faults.some((f) => f.target === meta.sensors[i].name));
      cells[1].textContent = s.age == null ? "Waiting" : s.valid ? "Valid" : "No reading";
      cells[1].className = s.valid ? "pass" : "";
      cells[2].textContent = s.age == null ? "" : `${s.age.toFixed(2)} s`;
      cells[3].textContent = s.error == null ? "" : `${fixed(s.error)} ${s.unit}`;
    });
  }
  charts.forEach((c) => c.draw());
  attitude.draw();
  orbit.draw();
}

// ------------------------------------------------------------ progress page

function showBenchmark(rows) {
  $("bench").hidden = !rows.length;
  $("bench-state").textContent = rows.length
    ? "Median error, and the share of spacecraft or images that failed."
    : "Not run yet. Run “cubesat-adcs bench” in a terminal.";
  const words = (t) => t.replaceAll("_", " ").replace(/^./, (c) => c.toUpperCase());
  let last;
  $("bench").tBodies[0].replaceChildren(...rows.map((r) => {
    const row = document.createElement("tr");
    const cell = (level) => {
      if (!r[level]) return "";
      const [error, failed] = r[level];
      const size = error == null ? "No answer" : `${Number(error.toPrecision(2))}${r.unit}`;
      return `${size}, ${Math.round(100 * failed)}% failed`;
    };
    const cells = [r.task === last ? "" : words(r.task), r.method, ...["nominal", "degraded", "severe", "held_out"].map(cell)];
    last = r.task;
    row.append(...cells.map((t) => Object.assign(document.createElement("td"), { textContent: t })));
    return row;
  }));
}

function showSpiking(s) {
  $("spiking").hidden = !s;
  if (!s) return;
  const deg = (x) => `${Number(x.toPrecision(2))}°`, share = (x) => (x == null ? "" : `${(100 * x).toFixed(0)}%`);
  $("spiking-state").textContent = `${s.neurons} neurons, of which ${share(s.firing_rate)} fire in a step. Trained for ${s.trained_minutes} minutes on ${s.trained_flights.toLocaleString()} flights, then tested on ${s.flights} new ones with sensor faults. To watch it live, choose "Learned, spiking" under "Attitude from".`;
  $("spiking-table").tBodies[0].replaceChildren(...s.results.map((r) => {
    const row = document.createElement("tr");
    const cells = [r.method, deg(r.median_deg), deg(r.p95_deg), share(r.within_1_deg), share(r.within_5_deg), share(r.confidently_wrong)];
    row.append(...cells.map((t) => Object.assign(document.createElement("td"), { textContent: t })));
    return row;
  }));
  $("spiking-plot").src = "/api/plots/spiking.png";
}

function showStarSnn(s) {
  $("star-snn").hidden = !s;
  if (!s) return;
  const deg = (x) => `${Number(x.toPrecision(2))}°`, share = (x) => `${(100 * x).toFixed(0)}%`;
  const noisy = s.results.find((r) => r.level === "degraded" && r.method === "Star SNN");
  $("star-snn-state").textContent = `One star camera image in, attitude out, with ${s.neurons.toLocaleString()} integrate-and-fire neurons and ${(s.weights / 1e6).toFixed(1)} million weights. ${share(s.firing)} of the neurons fire for an image. Tested on images from spacecraft it never saw, leaving out the ${share(s.flooded)} where the Earth, Moon or Sun takes more than a fifth of the view. To watch it live, run the star_camera scenario.${noisy ? ` With a noisier camera its median error is ${deg(noisy.median_deg)}. Guessing gives about 130°.` : ""}`;
  $("star-snn-table").tBodies[0].replaceChildren(...s.results.filter((r) => r.level === "nominal").map((r) => {
    const row = document.createElement("tr");
    const cells = [r.method, deg(r.median_deg), r.p95_deg >= 179 ? "No answer" : deg(r.p95_deg), share(r.within_5_deg), share(r.within_20_deg), share(r.answers)];
    row.append(...cells.map((t) => Object.assign(document.createElement("td"), { textContent: t })));
    return row;
  }));
  $("star-snn-plot").src = "/api/plots/star_snn.png";
}

let timer;
async function progress() {
  const { phases, validation: v, benchmark, spiking: snn, star_snn: star } = await (await fetch("/api/progress")).json();
  const words = { done: "✓ Done", active: "● In progress", next: "○ Not started" };
  $("phases").replaceChildren(...phases.map((p) => {
    const li = document.createElement("li"), h = document.createElement("h3"), state = document.createElement("div"), ul = document.createElement("ul");
    state.className = "state";
    state.textContent = words[p.status];
    h.textContent = p.name;
    ul.append(...p.parts.map((t) => Object.assign(document.createElement("li"), { textContent: t, style: "padding:0;background:none" })));
    li.append(state, h, ul);
    return li;
  }));
  $("validate").disabled = v.running;
  $("validate").textContent = v.running ? "Running" : "Run checks";
  const good = v.checks.filter((c) => c.passed).length;
  $("validation-state").textContent = v.running
    ? `${v.log.length} checks finished so far. Takes a few minutes.`
    : v.finished ? `${good} of ${v.checks.length} passed on ${new Date(v.finished).toLocaleString()}.` : "Not run yet.";
  $("checks").tBodies[0].replaceChildren(...v.checks.map((c) => {
    const row = document.createElement("tr"), unit = c.unit ? ` ${c.unit}` : "";
    const cells = [c.passed ? "✓ Pass" : "✕ Fail", c.name, c.measured == null ? "" : `${Number(c.measured.toPrecision(2))}${unit}`, `${c.limit}${unit}`, c.reference];
    row.append(...cells.map((t) => Object.assign(document.createElement("td"), { textContent: t })));
    row.cells[0].className = c.passed ? "pass" : "fail";
    return row;
  }));
  if (!v.running) $("plots").replaceChildren(...v.images.map((name) =>
    Object.assign(document.createElement("img"), { src: `/api/plots/${name}?${v.finished}`, alt: name.replace(/_|\.png/g, " ") })));
  showSpiking(snn);
  showStarSnn(star);
  showBenchmark(benchmark);
  clearTimeout(timer);
  if (v.running) timer = setTimeout(progress, 1500);
}

function tab(name) {
  for (const t of ["simulate", "progress"]) {
    $(`page-${t}`).hidden = t !== name;
    $(`tab-${t}`).setAttribute("aria-pressed", t === name);
  }
  if (name === "progress") progress();
}

$("tab-simulate").onclick = () => tab("simulate");
$("tab-progress").onclick = () => tab("progress");
$("validate").onclick = async () => { await fetch("/api/validate", { method: "POST" }); progress(); };
$("scenario").onchange = () => { choose(); load(); };
$("load").onclick = () => load();
$("cubesat").onchange = () => { tuned = {}; fly(); if (!$("cubesat-form").hidden) design($("cubesat").value); };
$("design").onclick = () => openDesign($("cubesat-form").hidden);
$("cubesat-blank").onclick = () => { design(null); $("cubesat-name").focus(); };
$("cubesat-form").onsubmit = (event) => { event.preventDefault(); saveCubesat(false); };
$("cubesat-form").oninput = (event) => { if (event.target !== $("cubesat-name")) estimate(); };
$("play").onclick = () => send({ cmd: "play", on: !playing });
$("step").onclick = () => send({ cmd: "step" });
$("speed").onchange = () => send({ cmd: "speed", value: Number($("speed").value) });
$("controller").onchange = () => send({ cmd: "controller", name: $("controller").value });
$("estimator").onchange = () => send({ cmd: "estimator", name: $("estimator").value });
$("frame").onchange = () => { attitude.frame = $("frame").value; fresh = true; };
$("mark").onchange = $("mark-picked").onchange = drawPhoto;
$("tune").onclick = () => {
  $("camera-form").hidden = !$("camera-form").hidden;
  $("tune").setAttribute("aria-expanded", !$("camera-form").hidden);
};
$("camera-form").onsubmit = (event) => {
  event.preventDefault();
  for (const i of $("camera-form").querySelectorAll("input")) {
    if (i.type === "checkbox" ? i.checked !== i.defaultChecked : i.value !== i.defaultValue)
      tuned[i.name] = i.type === "checkbox" ? i.checked : Number(i.value);
  }
  const resume = playing;
  load();
  if (resume) send({ cmd: "play", on: true });
};
$("break").onclick = () => {
  $("fault-form").hidden = !$("fault-form").hidden;
  $("break").setAttribute("aria-expanded", !$("fault-form").hidden);
};
$("fault-target").onchange = faultTypes;
$("fault-type").onchange = $("fault-severity").oninput = explainFault;
$("fault-form").onsubmit = (event) => {
  event.preventDefault();
  $("error").hidden = true;
  send({ cmd: "inject", fault: {
    type: $("fault-type").value, targets: [$("fault-target").value], severity: Number($("fault-severity").value),
    ramp_s: Number($("fault-ramp").value), duration_s: $("fault-duration").value ? Number($("fault-duration").value) : null,
  } });
  if (!playing) $("fault-about").textContent = "Added. It starts when the simulation runs.";
};
$("fault-clear").onclick = () => send({ cmd: "clear_faults" });
$("camera-reset").onclick = () => { tuned = {}; load(); };
$("edit").onclick = () => {
  $("editor").hidden = !$("editor").hidden;
  $("edit").setAttribute("aria-expanded", !$("editor").hidden);
};

const listed = await (await fetch("/api/scenarios")).json();
scenarios = listed.scenarios;
$("scenario").replaceChildren(...scenarios.map((s) => Object.assign(new Option(s.name, s.name), { title: s.about })));
choose();
await listCubesats("demo");
connect();
if (location.hash === "#progress") tab("progress");
draw();
