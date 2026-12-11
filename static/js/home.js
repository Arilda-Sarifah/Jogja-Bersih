"use strict";

window.NO_REDIRECT = true;
let map, data, groups = {}, sortBy = "score";

const focus = (lat, lng, zoom = 16) => {
  if (!map) return;
  map.setView([lat, lng], zoom);
  if (innerWidth < 900) $("#home-map").scrollIntoView({ block: "center", behavior: "smooth" });
};
const stat = (value, label) => `<div class="stat"><b>${value}</b><span>${esc(label)}</span></div>`;

function renderStats() {
  $("#stats").innerHTML = stat(fmt(data.analyzed), "laporan terverifikasi dianalisis") +
    stat(fmt(data.counts.terverifikasi), "menunggu penanganan") +
    stat(fmt(data.critical_open), "kritis belum ditangani") +
    stat(fmt(data.counts.selesai), "sudah ditangani");
  $("#updated").textContent = "Diperbarui " + fmtDate(data.generated_at);
  const demo = $("#demo");
  demo.classList.toggle("hidden", !data.demo_reports);
  demo.textContent = `Mode demonstrasi: ${data.demo_reports} laporan adalah data sintetis untuk uji coba, bukan kondisi nyata.`;
}

function buildLayers() {
  groups = Object.fromEntries(["heat", "rank", "clusters", "decisions", "fac"].map((k) => [k, L.layerGroup()]));
  if (window.L.heatLayer && data.heat.length) {
    L.heatLayer(data.heat, { radius: 24, blur: 18, maxZoom: 15, max: 8, minOpacity: 0.3,
      gradient: { 0.2: "#ffe0b2", 0.45: "#fdae6b", 0.65: "#f47230", 0.85: "#c83719", 1: "#7d1517" } }).addTo(groups.heat);
  }
  data.ranking.slice(0, 10).forEach((r) => pin(r.lat, r.lng, "rec", r.rank)
    .bindTooltip(`Peringkat ${r.rank} · skor ${fmt(r.score, 1)} · ${r.open_reports} laporan terbuka`).addTo(groups.rank));
  data.clusters.forEach((c) => {
    const style = { color: "#2563eb", weight: 2, fillOpacity: 0.15 };
    (c.hull.length >= 3 ? L.polygon(c.hull, style) : L.circle([c.lat, c.lng], { ...style, radius: Math.max(c.radius_m, 30) }))
      .bindTooltip(`Klaster ${c.rank}: ${c.count} laporan`).addTo(groups.clusters);
  });
  data.decisions.forEach((d) => pin(d.latitude, d.longitude, "dec", "✓")
    .bindTooltip(esc(`${d.title} — ${d.status}`)).addTo(groups.decisions));
  data.facilities.forEach((f) => {
    L.circle([f.lat, f.lng], { radius: f.radius, color: "#15803d", weight: 1, fillOpacity: 0.07, interactive: false }).addTo(groups.fac);
    pin(f.lat, f.lng, "fac", "T").bindTooltip(esc(f.name)).addTo(groups.fac);
  });
  $$("#toggles input").forEach((box) => {
    const apply = () => box.checked ? groups[box.dataset.layer].addTo(map) : map.removeLayer(groups[box.dataset.layer]);
    box.onchange = apply;
    apply();
  });
}

function renderRanking() {
  const items = data.ranking.slice();
  if (sortBy === "reports") items.sort((a, b) => b.open_reports - a.open_reports || b.score - a.score);
  const max = Math.max(...items.map((i) => (sortBy === "score" ? i.score : i.open_reports)), 1);
  $("#ranking").innerHTML = items.length ? items.map((r, i) => `
    <button class="rank" data-lat="${r.lat}" data-lng="${r.lng}">
      <span class="no">${i + 1}</span>
      <span><b>${r.open_reports} laporan terbuka</b> <span class="badge ${r.category}">${r.category}</span><br>
        <span class="muted">Skor ${fmt(r.score, 1)} · keparahan rata-rata ${fmt(r.mean_severity, 1)} · tertua ${r.oldest_open_days} hari<br>
        Saran: ${r.actions.map((a) => ACTIONS[a]).join(", ")}</span>
        <span class="bar"><i style="width:${100 * (sortBy === "score" ? r.score : r.open_reports) / max}%"></i></span></span>
    </button>`).join("") : '<p class="muted">Belum ada lokasi dengan laporan terbuka.</p>';
  $$("#ranking .rank").forEach((b) => b.onclick = () => focus(+b.dataset.lat, +b.dataset.lng));
}

function card(kind, key, value, text, at, cls = "") {
  return `<div class="card an ${cls}" ${at ? `data-lat="${at[0]}" data-lng="${at[1]}" style="cursor:pointer"` : ""}>
    <span class="k">${esc(kind)}</span><span class="v">${value}</span><p>${text}</p></div>`;
}

function renderAnalysis() {
  const d = data;
  if (!d.analyzed) {
    $("#analysis").innerHTML = '<div class="card muted">Belum ada laporan terverifikasi, sehingga analisis belum dapat dihitung.</div>';
    return;
  }
  const top = d.clusters[0], c = d.coverage, t = d.trend;
  const change = t.prev_30_complete && t.prev_30 ? `${t.last_30 >= t.prev_30 ? "naik" : "turun"} ${fmt(Math.abs(100 * (t.last_30 - t.prev_30) / t.prev_30))}% dari 30 hari sebelumnya` : "";
  if (t.weekly.length) $("#period").textContent = `Data ${fmtDay(t.weekly[0].start)} – ${fmtDay(t.weekly.at(-1).start)}`;
  $("#analysis").innerHTML = [
    card("Klaster DBSCAN", "cl", `${fmt(d.clusters_summary.n)} <small>klaster</small>`,
      top ? `Terbesar: ${top.count} laporan (${top.open_count} belum ditangani), radius ±${fmt(top.radius_m)} m. ${fmt(d.clusters_summary.noise)} laporan tersebar sendiri-sendiri.` : "Belum ada kelompok laporan yang cukup rapat.",
      top && [top.lat, top.lng], "blue"),
    card("Jangkauan tempat sampah", "cov", `${fmt(c.severity_coverage_pct, 0)}<small>% terlayani</small>`,
      `${fmt(c.facilities)} fasilitas menjangkau ${fmt(c.report_coverage_pct, 0)}% laporan. Dengan ${c.recommendations.length} tempat sampah baru yang diusulkan, cakupan keparahan naik menjadi ${fmt(c.projected_severity_coverage_pct, 0)}%.`,
      c.recommendations[0] && [c.recommendations[0].lat, c.recommendations[0].lng]),
    card("Tren 30 hari", "trend", `${fmt(t.last_30)} <small>laporan</small>`,
      `${change ? change + ". " : ""}Tren mingguan: <b>${esc(t.mk.trend)}</b>${t.mk.p_value !== null ? ` (p = ${fmt(t.mk.p_value, 3)})` : ""}.`, null, "blue"),
    `<div class="card chart" id="c-weekly" style="grid-column: 1 / -1"></div>`,
  ].join("");
  const short = (x) => new Date(x + "T00:00:00").toLocaleDateString("id-ID", { day: "numeric", month: "short" });
  barChart($("#c-weekly"), { title: "Laporan terverifikasi per minggu", labels: t.weekly.map((w) => short(w.start)), values: t.weekly.map((w) => w.count), width: 1100, height: 230 });
  $$("#analysis [data-lat]").forEach((el) => el.onclick = () => focus(+el.dataset.lat, +el.dataset.lng, 15));
}

function renderDecisions() {
  const rows = data.decisions;
  $("#decisions").innerHTML = rows.length ? `<div class="table-wrap"><table>
    <tr><th>Tindakan</th><th>Keputusan</th><th>Status</th><th>Target</th><th>Dicatat</th><th class="num">Skor</th></tr>
    ${rows.map((x) => `<tr data-lat="${x.latitude}" data-lng="${x.longitude}"><td>${esc(ACTIONS[x.action_type])}</td><td><b>${esc(x.title)}</b></td>
      <td><span class="badge ${esc(x.status)}">${esc(x.status)}</span></td><td>${x.due_date ? fmtDay(x.due_date) : "–"}</td>
      <td>${fmtDate(x.created_at)}</td><td class="num">${x.priority_score === null ? "–" : fmt(x.priority_score, 1)}</td></tr>`).join("")}</table></div>`
    : '<p class="muted" style="margin:0">Belum ada keputusan yang dicatat petugas.</p>';
  $$("#decisions tr[data-lat]").forEach((tr) => tr.onclick = () => focus(+tr.dataset.lat, +tr.dataset.lng));
}

(async () => {
  api("/api/auth/me").then((u) => renderHeader("/", u), () => renderHeader("/", null));
  data = await api("/api/public/overview");
  renderStats();
  map = createMap("home-map", data.boundary);
  if (map) buildLayers();
  renderRanking();
  renderAnalysis();
  renderDecisions();
  $$(".seg button").forEach((b) => b.onclick = () => {
    sortBy = b.dataset.sort;
    $$(".seg button").forEach((x) => x.setAttribute("aria-pressed", x === b));
    renderRanking();
  });
})().catch(fail);
