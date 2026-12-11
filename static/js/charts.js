"use strict";

function niceStep(max) {
  const raw = Math.max(max, 1) / 4;
  const base = 10 ** Math.floor(Math.log10(raw));
  return Math.max(1, [1, 2, 5, 10].map((m) => m * base).find((s) => s >= raw));
}

/** Grafik batang SVG (satu sumbu), opsional garis kedua pada skala yang sama, dengan tooltip + tabel. */
function barChart(el, { title, labels, values, valueName = "Laporan", line = null, lineName = "", width = 560, height = 230 }) {
  const W = width, H = height, L0 = 34, R = 6, T = 10, B = 24;
  const step = niceStep(Math.max(...values, ...(line || [0])));
  const top = Math.max(step, Math.ceil(Math.max(...values, ...(line || [0]), 1) / step) * step);
  const slot = (W - L0 - R) / Math.max(values.length, 1);
  const gap = slot > 6 ? 2 : 0;
  const y = (v) => T + (H - T - B) * (1 - v / top);
  let svg = "";
  for (let v = 0; v <= top; v += step) {
    svg += `<line class="${v ? "grid" : "axis"}" x1="${L0}" x2="${W - R}" y1="${y(v)}" y2="${y(v)}"/>
      <text x="${L0 - 6}" y="${y(v) + 4}" text-anchor="end">${v}</text>`;
  }
  const every = Math.ceil(values.length / 8);
  values.forEach((v, i) => {
    const x = L0 + i * slot + gap / 2, w = Math.max(slot - gap, 1), h = y(0) - y(v), r = Math.min(4, w / 2, h);
    const tip = `${labels[i]}\n${valueName}: ${fmt(v)}${line ? `\n${lineName}: ${fmt(line[i], 1)}` : ""}`;
    if (h > 0) svg += `<path class="bar" d="M${x} ${y(0)}V${y(v) + r}Q${x} ${y(v)} ${x + r} ${y(v)}H${x + w - r}Q${x + w} ${y(v)} ${x + w} ${y(v) + r}V${y(0)}Z"/>`;
    svg += `<rect fill="transparent" x="${L0 + i * slot}" y="${T}" width="${slot}" height="${H - T - B}" data-tip="${esc(tip)}"/>`;
    if (i % every === 0) svg += `<text x="${x + w / 2}" y="${H - 7}" text-anchor="middle">${esc(labels[i])}</text>`;
  });
  if (line) {
    svg += `<polyline class="line" pointer-events="none" points="${line.map((v, i) => `${L0 + (i + 0.5) * slot},${y(v)}`).join(" ")}"/>`;
  }
  el.innerHTML = `<h3>${esc(title)}</h3>
    ${line ? `<div class="legend"><span><i style="background:var(--series)"></i>${esc(valueName)}</span>
      <span><i style="background:var(--series-2)"></i>${esc(lineName)}</span></div>` : ""}
    <svg viewBox="0 0 ${W} ${H}" role="img" aria-label="${esc(title)}">${svg}</svg>
    <details><summary class="muted">Lihat tabel</summary><div class="table-wrap" style="max-height:220px;overflow:auto"><table>
      <tr><th>Periode</th><th class="num">${esc(valueName)}</th></tr>
      ${labels.map((l, i) => `<tr><td>${esc(l)}</td><td class="num">${fmt(values[i])}</td></tr>`).join("")}</table></div></details>`;
}

document.addEventListener("mousemove", (e) => {
  const tip = $("#tip");
  if (!tip) return;
  const text = e.target.dataset?.tip;
  tip.style.display = text ? "block" : "none";
  if (!text) return;
  tip.textContent = text;
  tip.style.left = Math.min(e.clientX + 12, innerWidth - tip.offsetWidth - 8) + "px";
  tip.style.top = Math.max(e.clientY - tip.offsetHeight - 10, 8) + "px";
});
