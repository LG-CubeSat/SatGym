// Time charts on canvas, with a crosshair that reads out every series.

const LIMIT = 3000;

export const color = (name) =>
  getComputedStyle(document.documentElement).getPropertyValue(`--${name}`).trim();

function niceStep(span, count) {
  const raw = span / count, power = 10 ** Math.floor(Math.log10(raw)), f = raw / power;
  return (f < 1.5 ? 1 : f < 3.5 ? 2 : f < 7.5 ? 5 : 10) * power;
}

export class TimeChart {
  constructor(parent, { title, unit, series, read, log = false }) {
    Object.assign(this, { unit, series, read, log, times: [], faulty: [], values: series.map(() => []) });
    const box = document.createElement("div");
    box.className = "chart";
    const head = document.createElement("h3");
    head.textContent = `${title} (${unit})`;
    const legend = document.createElement("div");
    legend.className = "legend";
    for (const s of series) {
      const item = document.createElement("span"), key = document.createElement("i");
      key.className = "key";
      key.style.background = s.color;
      item.append(key, s.name);
      legend.append(item);
    }
    this.canvas = document.createElement("canvas");
    this.canvas.setAttribute("role", "img");
    this.canvas.setAttribute("aria-label", `${title} over time`);
    this.tip = document.createElement("div");
    this.tip.className = "tip";
    this.tip.hidden = true;
    box.append(head, legend, this.canvas, this.tip);
    parent.append(box);
    this.canvas.addEventListener("pointermove", (e) => { this.pointer = e.offsetX; this.dirty = true; });
    this.canvas.addEventListener("pointerleave", () => { this.pointer = null; this.dirty = true; });
    this.dirty = true;
  }

  add(sample) {
    const v = this.read(sample);
    this.times.push(sample.t);
    this.faulty.push(sample.faults.length > 0);
    this.values.forEach((list, i) => list.push(v?.[i] ?? null));
    if (this.times.length > LIMIT) { this.times.shift(); this.faulty.shift(); this.values.forEach((l) => l.shift()); }
    this.dirty = true;
  }

  draw() {
    const w = this.canvas.clientWidth, h = this.canvas.clientHeight, ratio = devicePixelRatio || 1;
    if (w !== this.w || h !== this.h || ratio !== this.ratio) {
      [this.w, this.h, this.ratio, this.dirty] = [w, h, ratio, true];
      this.canvas.width = w * ratio;
      this.canvas.height = h * ratio;
    }
    if (!this.dirty || !w) return;
    this.dirty = false;
    const c = this.canvas.getContext("2d"), n = this.times.length;
    c.setTransform(ratio, 0, 0, ratio, 0, 0);
    c.clearRect(0, 0, w, h);
    c.font = "11px system-ui, sans-serif";
    if (n < 2) {
      c.fillStyle = color("muted");
      c.fillText("Press Play to start.", 8, h / 2);
      return;
    }
    let low = Infinity, high = -Infinity;
    // A logarithmic chart is drawn in powers of ten. Missing values leave gaps.
    const scaled = this.log ? (v) => (v == null ? null : Math.log10(Math.max(v, 1e-4))) : (v) => v;
    const lists = this.values.map((list) => list.map(scaled));
    for (const list of lists) for (const v of list) if (v != null) { if (v < low) low = v; if (v > high) high = v; }
    if (low > high) {
      c.fillStyle = color("muted");
      c.fillText(this.empty ?? "Nothing to show yet.", 8, h / 2);
      return;
    }
    if (high - low < 1e-9) { low -= 1; high += 1; }
    const step = this.log ? 1 : niceStep(high - low, 4);
    low = Math.floor(low / step) * step;
    high = Math.ceil(high / step) * step;
    const left = 46, right = w - 6, top = 8, bottom = h - 20, t0 = this.times[0], t1 = this.times[n - 1];
    const X = (t) => left + ((t - t0) / (t1 - t0)) * (right - left);
    const Y = (v) => bottom - ((v - low) / (high - low)) * (bottom - top);
    c.fillStyle = "#3a2f1c";  // a band behind the lines while any fault acts
    for (let i = 0, from; i <= n; i++) {
      if (i < n && this.faulty[i]) from ??= i;
      else if (from != null) {
        const x = X(this.times[from]);
        c.fillRect(x, top, Math.max(X(this.times[Math.min(i, n - 1)]) - x, 1), bottom - top);
        from = null;
      }
    }
    c.fillStyle = color("muted");
    c.strokeStyle = color("line");
    c.lineWidth = 1;
    c.textAlign = "right";
    const digits = Math.max(0, -Math.floor(Math.log10(step) + 1e-9));
    for (let v = low; v <= high + step / 2; v += step) {
      c.beginPath(); c.moveTo(left, Y(v)); c.lineTo(right, Y(v)); c.stroke();
      const mark = this.log ? `${+(10 ** v).toPrecision(1)}` : (Math.abs(v) < step / 1e3 ? 0 : v).toFixed(digits);
      c.fillText(mark, left - 6, Y(v) + 4);
    }
    const minutes = t1 > 300, scale = minutes ? 60 : 1, ts = niceStep((t1 - t0) / scale, 6);
    c.textAlign = "center";
    for (let t = Math.ceil(t0 / scale / ts) * ts; t * scale <= t1; t += ts) {
      const x = X(t * scale);
      if (x < right - 20) c.fillText(`${+t.toFixed(3)} ${minutes ? "min" : "s"}`, x, h - 5);
    }
    c.lineJoin = "round";
    c.lineWidth = 1.75;
    lists.forEach((list, k) => {
      c.strokeStyle = this.series[k].color;
      c.beginPath();
      for (let i = 0, pen = false; i < n; i++) {
        if (list[i] == null) { pen = false; continue; }
        c[pen ? "lineTo" : "moveTo"](X(this.times[i]), Y(list[i]));
        pen = true;
      }
      c.stroke();
    });
    this.tip.hidden = this.pointer == null;
    if (this.pointer == null) return;
    const at = t0 + ((this.pointer - left) / (right - left)) * (t1 - t0);
    let a = 0, b = n - 1;
    while (b - a > 1) { const m = (a + b) >> 1; if (this.times[m] < at) a = m; else b = m; }
    const i = at - this.times[a] < this.times[b] - at ? a : b, x = X(this.times[i]);
    c.strokeStyle = color("muted");
    c.lineWidth = 1;
    c.beginPath(); c.moveTo(x, top); c.lineTo(x, bottom); c.stroke();
    this.tip.replaceChildren(document.createTextNode(`${this.times[i].toFixed(1)} s`));
    this.series.forEach((s, k) => {
      const row = document.createElement("div"), key = document.createElement("i"), value = document.createElement("b");
      key.className = "key";
      key.style.background = s.color;
      value.textContent = this.values[k][i] == null ? "none" : Number(this.values[k][i].toPrecision(4));
      row.append(key, value, ` ${s.name}`);
      this.tip.append(row);
    });
    if (this.faulty[i]) this.tip.append(Object.assign(document.createElement("div"), { textContent: "Fault active" }));
    const base = this.canvas.offsetLeft, wide = this.tip.offsetWidth;
    this.tip.style.left = `${base + (x + wide + 14 > w ? x - wide - 10 : x + 10)}px`;
    this.tip.style.top = `${this.canvas.offsetTop + 8}px`;
  }
}

// One dot for each neuron that fires, over the same time axis as the other charts.
export class SpikeChart {
  constructor(parent) {
    Object.assign(this, { times: [], spikes: [], dirty: true });
    this.box = document.createElement("div");
    this.box.className = "chart";
    const head = document.createElement("h3");
    head.textContent = "Spikes of the network";
    this.rate = document.createElement("div");
    this.rate.className = "legend";
    this.canvas = document.createElement("canvas");
    this.canvas.setAttribute("role", "img");
    this.canvas.setAttribute("aria-label", "Which neurons fire over time");
    this.box.append(head, this.rate, this.canvas);
    parent.append(this.box);
  }

  add(sample) {
    this.times.push(sample.t);
    this.spikes.push(sample.spikes ?? null);
    if (this.times.length > LIMIT) { this.times.shift(); this.spikes.shift(); }
    if (sample.firing != null) this.rate.textContent = `${(100 * sample.firing).toFixed(0)}% of neurons fire in a step`;
    this.dirty = true;
  }

  draw() {
    const w = this.canvas.clientWidth, h = this.canvas.clientHeight, ratio = devicePixelRatio || 1;
    if (w !== this.w || h !== this.h || ratio !== this.ratio) {
      [this.w, this.h, this.ratio, this.dirty] = [w, h, ratio, true];
      this.canvas.width = w * ratio;
      this.canvas.height = h * ratio;
    }
    if (!this.dirty || !w) return;
    this.dirty = false;
    const c = this.canvas.getContext("2d"), n = this.times.length;
    c.setTransform(ratio, 0, 0, ratio, 0, 0);
    c.clearRect(0, 0, w, h);
    c.font = "11px system-ui, sans-serif";
    c.fillStyle = color("muted");
    const first = this.spikes.findIndex((s) => s);
    if (n < 2 || first < 0) return void c.fillText("Press Play to start.", 8, h / 2);
    const left = 46, right = w - 6, top = 8, bottom = h - 20, gap = 6;
    const t0 = this.times[0], t1 = this.times[n - 1], count = this.spikes[first].length;
    const half = count > 64 ? count / 2 : count;  // 64 neurons of each layer, and one or two layers
    const X = (t) => left + ((t - t0) / (t1 - t0)) * (right - left), tall = (bottom - top - gap) / count;
    c.textAlign = "right";
    c.fillText("Layer 1", left - 6, top + (half * tall) / 2 + 4);
    if (half < count) c.fillText("Layer 2", left - 6, bottom - (half * tall) / 2 + 4);
    const minutes = t1 > 300, scale = minutes ? 60 : 1, ts = niceStep((t1 - t0) / scale, 6);
    c.textAlign = "center";
    for (let t = Math.ceil(t0 / scale / ts) * ts; t * scale <= t1; t += ts) {
      const x = X(t * scale);
      if (x < right - 20) c.fillText(`${+t.toFixed(3)} ${minutes ? "min" : "s"}`, x, h - 5);
    }
    // At most one sample for each dot's width, or dots of different moments would pile up.
    const wide = 1.5, one = color("x"), two = color("y");
    for (let i = 0, last = -Infinity; i < n; i++) {
      const x = X(this.times[i]), s = this.spikes[i];
      if (!s || x - last < wide) continue;
      last = x;
      for (let k = 0; k < count; k++) {
        if (s[k] !== "1") continue;
        c.fillStyle = k < half ? one : two;
        c.fillRect(x - wide, top + k * tall + (k < half ? 0 : gap), wide, Math.max(tall - 0.25, 0.75));
      }
    }
  }
}
