// Time charts on canvas, with a crosshair that reads out every series.

const LIMIT = 3000;

export const color = (name) =>
  getComputedStyle(document.documentElement).getPropertyValue(`--${name}`).trim();

function niceStep(span, count) {
  const raw = span / count, power = 10 ** Math.floor(Math.log10(raw)), f = raw / power;
  return (f < 1.5 ? 1 : f < 3.5 ? 2 : f < 7.5 ? 5 : 10) * power;
}

export class TimeChart {
  constructor(parent, { title, unit, series, read }) {
    Object.assign(this, { unit, series, read, times: [], faulty: [], values: series.map(() => []) });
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
    this.values.forEach((list, i) => list.push(v[i]));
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
    for (const list of this.values) for (const v of list) { if (v < low) low = v; if (v > high) high = v; }
    if (high - low < 1e-9) { low -= 1; high += 1; }
    const step = niceStep(high - low, 4);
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
      c.fillText((Math.abs(v) < step / 1e3 ? 0 : v).toFixed(digits), left - 6, Y(v) + 4);
    }
    const minutes = t1 > 300, scale = minutes ? 60 : 1, ts = niceStep((t1 - t0) / scale, 6);
    c.textAlign = "center";
    for (let t = Math.ceil(t0 / scale / ts) * ts; t * scale <= t1; t += ts) {
      const x = X(t * scale);
      if (x < right - 20) c.fillText(`${+t.toFixed(3)} ${minutes ? "min" : "s"}`, x, h - 5);
    }
    c.lineJoin = "round";
    c.lineWidth = 1.75;
    this.values.forEach((list, k) => {
      c.strokeStyle = this.series[k].color;
      c.beginPath();
      for (let i = 0; i < n; i++) c.lineTo(X(this.times[i]), Y(list[i]));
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
      value.textContent = Number(this.values[k][i].toPrecision(4));
      row.append(key, value, ` ${s.name}`);
      this.tip.append(row);
    });
    if (this.faulty[i]) this.tip.append(Object.assign(document.createElement("div"), { textContent: "Fault active" }));
    const base = this.canvas.offsetLeft, wide = this.tip.offsetWidth;
    this.tip.style.left = `${base + (x + wide + 14 > w ? x - wide - 10 : x + 10)}px`;
    this.tip.style.top = `${this.canvas.offsetTop + 8}px`;
  }
}
