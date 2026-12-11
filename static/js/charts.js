/* Tiny dependency-free SVG chart helpers (bar, stacked bar, horizontal bar, line).
   No CDN needed, so the demo also works offline. Every chart has hover tooltips. */
const Charts = (() => {
  const NS = "http://www.w3.org/2000/svg";
  const PALETTE = ["#257de0", "#f47230", "#00b894", "#6a4ce2"];
  let tip;

  function tooltip() {
    if (!tip) { tip = document.createElement("div"); tip.className = "chart-tip"; document.body.appendChild(tip); }
    return tip;
  }
  function showTip(e, html) {
    const t = tooltip(); t.innerHTML = html; t.style.opacity = 1;
    const x = Math.min(e.clientX + 14, window.innerWidth - t.offsetWidth - 8);
    t.style.left = x + "px"; t.style.top = (e.clientY + 14) + "px";
  }
  function hideTip() { if (tip) tip.style.opacity = 0; }
  const el = (name, attrs, parent) => {
    const n = document.createElementNS(NS, name);
    for (const k in attrs) n.setAttribute(k, attrs[k]);
    if (parent) parent.appendChild(n);
    return n;
  };
  const fmt = v => Math.abs(v) >= 100000 ? (v / 100000).toFixed(1) + "L" : Math.abs(v) >= 1000 ? (v / 1000).toFixed(v >= 10000 ? 0 : 1) + "k" : String(Math.round(v * 10) / 10);
  function niceMax(v) {
    if (v <= 0) return 1;
    const p = Math.pow(10, Math.floor(Math.log10(v))), n = v / p;
    return (n <= 1 ? 1 : n <= 2 ? 2 : n <= 2.5 ? 2.5 : n <= 5 ? 5 : 10) * p;
  }
  function frame(host, h) {
    host.innerHTML = "";
    const W = host.clientWidth || 600, H = h || 240;
    const svg = el("svg", { viewBox: `0 0 ${W} ${H}`, width: "100%", height: H, role: "img" }, host);
    return { svg, W, H };
  }
  function yAxis(svg, m, W, H, max, unit) {
    for (let i = 0; i <= 4; i++) {
      const v = max * i / 4, y = H - m.b - (H - m.t - m.b) * i / 4;
      el("line", { x1: m.l, x2: W - m.r, y1: y, y2: y, class: i ? "grid" : "axis" }, svg);
      el("text", { x: m.l - 6, y: y + 4, "text-anchor": "end", class: "tick" }, svg).textContent = fmt(v) + (i === 4 && unit ? unit : "");
    }
  }
  function legend(host, names) {
    if (names.length < 2) return;
    const lg = document.createElement("div"); lg.className = "chart-legend";
    lg.innerHTML = names.map((n, i) => `<span><i style="background:${PALETTE[i]}"></i>${n}</span>`).join("");
    host.prepend(lg);
  }

  /* Vertical bars. series: [{name, values}] ; stacked if more than one */
  function bars(host, labels, series, opts = {}) {
    const { svg, W, H } = frame(host, opts.height);
    const m = { l: 44, r: 8, t: 12, b: 26 };
    const totals = labels.map((_, i) => series.reduce((s, se) => s + (+se.values[i] || 0), 0));
    const max = niceMax(Math.max(...totals));
    yAxis(svg, m, W, H, max, opts.unit);
    const bw = (W - m.l - m.r) / labels.length, gap = Math.max(2, bw * 0.22);
    const sy = v => (H - m.t - m.b) * v / max;
    const every = Math.ceil(labels.length / Math.floor((W - m.l) / 46));
    labels.forEach((lab, i) => {
      let base = H - m.b;
      series.forEach((se, si) => {
        const v = +se.values[i] || 0, h = sy(v);
        if (h <= 0) return;
        const top = si === series.length - 1;
        const r = top ? Math.min(4, (bw - gap) / 2, h) : 0;
        const x = m.l + i * bw + gap / 2, w = bw - gap, y = base - h;
        const d = r ? `M${x},${base} V${y + r} q0,-${r} ${r},-${r} H${x + w - r} q${r},0 ${r},${r} V${base} Z`
                    : `M${x},${base} V${y} H${x + w} V${base} Z`;
        el("path", { d, fill: opts.color && series.length === 1 ? opts.color : PALETTE[si], class: "mark" }, svg);
        base = y - (series.length > 1 ? 1 : 0);
      });
      const hit = el("rect", { x: m.l + i * bw, y: m.t, width: bw, height: H - m.t - m.b, fill: "transparent" }, svg);
      hit.addEventListener("mousemove", e => showTip(e, `<b>${lab}</b>` + series.map((se, si) =>
        `<div>${series.length > 1 ? `<i style="background:${PALETTE[si]}"></i>${se.name}: ` : ""}${(+se.values[i]).toLocaleString("en-IN")}${opts.unit || ""}</div>`).join("")
        + (series.length > 1 ? `<div><b>Total: ${Math.round(totals[i] * 10) / 10}${opts.unit || ""}</b></div>` : "")));
      hit.addEventListener("mouseleave", hideTip);
      if (i % every === 0) el("text", { x: m.l + i * bw + bw / 2, y: H - 8, "text-anchor": "middle", class: "tick" }, svg).textContent = lab;
    });
    legend(host, series.map(s => s.name));
  }

  /* Horizontal bars with value labels (ranked lists) */
  function hbars(host, labels, values, opts = {}) {
    host.innerHTML = "";
    const max = Math.max(...values);
    const rows = labels.map((l, i) => `<div class="hb-row" title="${l}: ${values[i].toLocaleString("en-IN")}">
        <span class="hb-label">${l}</span>
        <span class="hb-track"><span class="hb-bar" style="width:${(100 * values[i] / max).toFixed(1)}%;background:${opts.color || PALETTE[0]}"></span></span>
        <span class="hb-val">${opts.format ? opts.format(values[i]) : values[i].toLocaleString("en-IN")}</span></div>`).join("");
    host.innerHTML = `<div class="hbars">${rows}</div>`;
  }

  /* Multi-series line chart with crosshair */
  function lines(host, labels, series, opts = {}) {
    const { svg, W, H } = frame(host, opts.height);
    const m = { l: 48, r: 10, t: 12, b: 26 };
    const all = series.flatMap(s => s.values.map(Number));
    const max = niceMax(Math.max(...all));
    yAxis(svg, m, W, H, max, opts.unit);
    const sx = i => m.l + (W - m.l - m.r) * (labels.length === 1 ? 0.5 : i / (labels.length - 1));
    const sy = v => H - m.b - (H - m.t - m.b) * v / max;
    series.forEach((se, si) => {
      const d = se.values.map((v, i) => `${i ? "L" : "M"}${sx(i).toFixed(1)},${sy(+v).toFixed(1)}`).join(" ");
      el("path", { d, fill: "none", stroke: PALETTE[si], "stroke-width": se.width || 2, "stroke-linejoin": "round",
                   opacity: se.faint ? 0.45 : 1 }, svg);
    });
    const every = Math.ceil(labels.length / Math.floor((W - m.l) / 70));
    labels.forEach((l, i) => {
      if (i % every === 0) el("text", { x: sx(i), y: H - 8, "text-anchor": "middle", class: "tick" }, svg).textContent = opts.shortLabel ? opts.shortLabel(l) : l;
    });
    const cross = el("line", { y1: m.t, y2: H - m.b, class: "cross", opacity: 0 }, svg);
    const dots = series.map((_, si) => el("circle", { r: 4, fill: PALETTE[si], stroke: "#fff", "stroke-width": 2, opacity: 0 }, svg));
    const hit = el("rect", { x: m.l, y: m.t, width: W - m.l - m.r, height: H - m.t - m.b, fill: "transparent" }, svg);
    hit.addEventListener("mousemove", e => {
      const box = svg.getBoundingClientRect();
      const px = (e.clientX - box.left) * W / box.width;
      const i = Math.max(0, Math.min(labels.length - 1, Math.round((px - m.l) / (W - m.l - m.r) * (labels.length - 1))));
      cross.setAttribute("x1", sx(i)); cross.setAttribute("x2", sx(i)); cross.setAttribute("opacity", 1);
      dots.forEach((d, si) => { d.setAttribute("cx", sx(i)); d.setAttribute("cy", sy(+series[si].values[i])); d.setAttribute("opacity", 1); });
      showTip(e, `<b>${labels[i]}</b>` + series.map((se, si) => `<div><i style="background:${PALETTE[si]}"></i>${se.name}: ${(+se.values[i]).toLocaleString("en-IN")}${opts.unit || ""}</div>`).join(""));
    });
    hit.addEventListener("mouseleave", () => { hideTip(); cross.setAttribute("opacity", 0); dots.forEach(d => d.setAttribute("opacity", 0)); });
    legend(host, series.map(s => s.name));
  }

  return { bars, hbars, lines, PALETTE };
})();
