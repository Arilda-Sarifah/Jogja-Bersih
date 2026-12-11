"use strict";

const TABS = {
  points: "Peta Laporan", priority: "Prioritas & Keputusan", heatmap: "Heatmap Kepadatan",
  clusters: "Clustering", coverage: "Coverage",
  temporal: "Tren Temporal", facilities: "Tempat Sampah/TPS",
};
const FACILITY_TYPES = { tps: "TPS", tps3r: "TPS 3R", kontainer: "Kontainer", tong: "Tong sampah" };

let tab = "points", map, layers, config, token = 0, params = {};
const panel = () => $("#panel");

function query(extra = {}) {
  const q = new URLSearchParams();
  new FormData($("#filters")).forEach((v, k) => { if (v !== "") q.set(k, v); });
  Object.entries(extra).forEach(([k, v]) => { if (v !== "" && v !== undefined) q.set(k, v); });
  return "?" + q.toString();
}

const stat = (value, label) => `<div class="stat"><b>${value}</b><span>${esc(label)}</span></div>`;
const focus = (lat, lng, zoom = 17) => map?.setView([lat, lng], zoom);
function bindFocus() {
  $$("#panel [data-lat]").forEach((el) => el.addEventListener("click", (e) => {
    if (!e.target.closest("[data-decide]")) focus(+el.dataset.lat, +el.dataset.lng);
  }));
}
function add(layer) { if (map) layer.addTo(layers); return layer; }

/** Kartu pengaturan parameter untuk satu tab; nilai disimpan di params[tab]. */
function controls(fields, note) {
  const saved = params[tab] || {};
  const inputs = fields.map((f) => `<label>${f.label}${f.options
    ? `<select name="${f.name}">${f.options.map(([v, l]) => `<option value="${v}" ${String(saved[f.name] ?? f.value) === String(v) ? "selected" : ""}>${l}</option>`).join("")}</select>`
    : `<input name="${f.name}" type="number" min="${f.min}" max="${f.max}" step="${f.step || 1}" value="${esc(saved[f.name] ?? f.value ?? "")}" placeholder="${f.placeholder || ""}">`}</label>`).join("");
  return `<div class="card"><h2>${TABS[tab]}</h2><p class="muted">${note}</p>
    ${fields.length ? `<form class="row" id="params">${inputs}<button type="submit">Hitung</button></form>` : ""}</div>`;
}
function bindControls() {
  const form = $("#params");
  if (form) form.onsubmit = (e) => { e.preventDefault(); params[tab] = Object.fromEntries(new FormData(form)); render(); };
}
const values = (defaults) => ({ ...defaults, ...(params[tab] || {}) });
const WEIGHT_FIELD = { name: "weight", label: "Bobot", options: [["severity", "Keparahan (1–4)"], ["count", "Jumlah laporan"]], value: "severity" };

function decideButton(data, label = "Buat keputusan") {
  return `<button class="small" data-decide="${esc(JSON.stringify(data))}">${label}</button>`;
}
function bindDecide() {
  $$("[data-decide]").forEach((b) => b.onclick = () => openDecision(JSON.parse(b.dataset.decide)));
}
let draft = null;
function openDecision(data) {
  draft = data;
  const form = $("#decision-form");
  form.reset();
  form.elements.title.value = data.title;
  form.elements.action_type.value = data.action_type;
  form.elements.note.value = data.note || "";
  $("#decision-where").textContent = `Lokasi: ${data.latitude.toFixed(6)}, ${data.longitude.toFixed(6)}`;
  $("#decision").showModal();
}

const views = {
  async points(live) {
    const rows = await api("/api/dashboard/points");
    if (!live()) return;
    const f = Object.fromEntries(new FormData($("#filters")));
    const shown = rows.filter((r) => {
      const day = r.created_at.slice(0, 10);
      if (f.date_from && day < f.date_from) return false;
      if (f.date_to && day > f.date_to) return false;
      if (f.open_only === "true" && r.status !== "terverifikasi") return false;
      return !(Number(f.min_severity) > 1 && !(r.severity >= Number(f.min_severity)));
    });
    shown.slice().reverse().forEach((r) => {
      if (!map) return;
      add(reportPin(r)).bindPopup(`<b>Laporan #${r.id}</b><br>${badges(r)}<br>${fmtDate(r.created_at)}<br>
        <img src="/api/reports/${r.id}/photo?thumb=true" width="180" alt="Foto laporan"><br>${esc(r.description)}<br>
        <a href="/review?id=${r.id}">Buka di halaman review</a>`);
    });
    panel().innerHTML = controls([], "Titik semua laporan. Angka pada penanda = tingkat keparahan hasil review; ? menunggu, ✓ selesai, × ditolak.") +
      `<div class="card"><b>${fmt(shown.length)} laporan ditampilkan</b><div class="list" style="margin-top:.5rem">
      ${shown.slice(0, 25).map((r) => `<button class="item" data-lat="${r.latitude}" data-lng="${r.longitude}">
        <div><b>#${r.id}</b> ${badges(r)}<br><span class="muted">${fmtDate(r.created_at)}</span></div></button>`).join("")}</div></div>`;
  },

  async heatmap(live) {
    const v = values({ weight: "severity" });
    const d = await api("/api/analytics/heatmap" + query(v));
    if (!live()) return;
    if (map && window.L.heatLayer && d.points.length) {
      add(L.heatLayer(d.points, { radius: 24, blur: 18, maxZoom: 15, max: v.weight === "severity" ? 8 : 3,
        minOpacity: 0.3, gradient: { 0.2: "#ffe0b2", 0.45: "#fdae6b", 0.65: "#f47230", 0.85: "#c83719", 1: "#7d1517" } }));
    }
    panel().innerHTML = controls([WEIGHT_FIELD], "Peta panas dari laporan yang sudah diverifikasi. Klik baris untuk memperbesar sel terpadat.") +
      `<div class="card"><div class="ramp" style="background:linear-gradient(90deg,#ffe0b2,#fdae6b,#f47230,#c83719,#7d1517)"></div>
      <div class="legend" style="justify-content:space-between"><span>Rendah</span><span>Tinggi</span></div>
      <h3>10 sel ${d.cell_m} m terpadat (dari ${fmt(d.total)} laporan)</h3><div class="table-wrap"><table>
      <tr><th>#</th><th>Koordinat</th><th class="num">Laporan</th><th class="num">Bobot</th></tr>
      ${d.top_cells.map((c, i) => `<tr data-lat="${c.lat}" data-lng="${c.lng}" style="cursor:pointer"><td>${i + 1}</td>
        <td>${c.lat.toFixed(5)}, ${c.lng.toFixed(5)}</td><td class="num">${c.count}</td><td class="num">${fmt(c.weight)}</td></tr>`).join("")}</table></div></div>`;
    d.top_cells.slice(0, 5).forEach((c, i) => map && add(L.rectangle(c.bounds, { color: "#191919", weight: 1, fill: false })).bindTooltip(`Peringkat ${i + 1}`));
  },

  async clusters(live) {
    const v = values({ eps_m: 120, min_samples: 5 });
    const d = await api("/api/analytics/clusters" + query(v));
    if (!live()) return;
    d.clusters.forEach((c) => {
      if (!map) return;
      const style = { color: "#1b64be", weight: 2, fillOpacity: 0.18 };
      add(c.hull.length >= 3 ? L.polygon(c.hull, style) : L.circle([c.lat, c.lng], { ...style, radius: Math.max(c.radius_m, 25) }))
        .bindTooltip(`Klaster ${c.rank}: ${c.count} laporan`);
      add(pin(c.lat, c.lng, "rec", c.rank));
    });
    panel().innerHTML = controls([
      { name: "eps_m", label: "Jarak tetangga eps (m)", min: 20, max: 1000, step: 10, value: 120 },
      { name: "min_samples", label: "Minimal titik", min: 2, max: 50, value: 5 },
    ], "DBSCAN mengelompokkan laporan yang berdekatan. Titik terpencil dianggap noise.") +
      `<div class="stats">${stat(d.clusters.length, "klaster")}${stat(fmt(d.noise), "titik noise")}${stat(fmt(d.total), "laporan dianalisis")}</div>
      <div class="list">${d.clusters.map((c) => `<button class="item" data-lat="${c.lat}" data-lng="${c.lng}"><div><b>Klaster ${c.rank}</b>
        · ${c.count} laporan (${c.open_count} belum ditangani)<br><span class="muted">keparahan rata-rata ${fmt(c.mean_severity, 1)} ·
        radius ${fmt(c.radius_m)} m · ${fmtDay(c.first_report)} – ${fmtDay(c.last_report)}</span></div></button>`).join("")}</div>`;
  },

  async coverage(live) {
    const v = values({ new_radius_m: 250, k: 5 });
    const [d, facilities] = await Promise.all([api("/api/analytics/coverage" + query(v)), api("/api/facilities")]);
    if (!live()) return;
    drawFacilities(facilities, true);
    d.uncovered.forEach((p) => map && add(L.circleMarker([p.lat, p.lng], { radius: 4, color: "#b2182b", weight: 1, fillOpacity: 0.8 }))
      .bindTooltip(`#${p.id} di luar jangkauan${p.nearest_m ? ", terdekat " + fmt(p.nearest_m) + " m" : ""}`));
    d.recommendations.forEach((r) => {
      if (!map) return;
      add(L.circle([r.lat, r.lng], { radius: d.new_radius_m, color: "#1b64be", dashArray: "5 5", weight: 2, fillOpacity: 0.06 }));
      add(pin(r.lat, r.lng, "rec", r.rank)).bindTooltip(`Usulan ${r.rank}`);
    });
    panel().innerHTML = controls([
      { name: "new_radius_m", label: "Radius layanan titik baru (m)", min: 50, max: 2000, step: 25, value: 250 },
      { name: "k", label: "Jumlah usulan", min: 1, max: 20, value: 5 },
    ], "Kotak = fasilitas yang ada beserta radius layanannya. Titik merah = laporan di luar jangkauan. Jarak dihitung garis lurus; kelayakan lahan perlu dicek di lapangan.") +
      `<div class="stats">${stat(fmt(d.severity_coverage_pct, 1) + "%", "keparahan terlayani")}${stat(fmt(d.report_coverage_pct, 1) + "%", "laporan terlayani")}
      ${stat(fmt(d.area_coverage_pct, 1) + "%", "luas wilayah terlayani")}${stat(fmt(d.projected_severity_coverage_pct, 1) + "%", "keparahan terlayani bila usulan dipenuhi")}</div>
      <h3>Usulan lokasi tambahan tempat sampah</h3><div class="list">${d.recommendations.map((r) => `<div class="item" data-lat="${r.lat}" data-lng="${r.lng}"><div>
        <b>Usulan ${r.rank}</b> · menjangkau ${r.new_reports} laporan baru<br><span class="muted">${r.lat.toFixed(5)}, ${r.lng.toFixed(5)}
        ${r.nearest_existing_m ? " · fasilitas terdekat " + fmt(r.nearest_existing_m) + " m" : ""} · kumulatif ${fmt(r.cumulative_severity_pct, 1)}%</span><br>
        ${decideButton({ title: `Tambah tempat sampah (usulan ${r.rank})`, action_type: "tambah_tempat_sampah", latitude: r.lat, longitude: r.lng,
          note: `Coverage analysis: menjangkau ${r.new_reports} laporan dalam radius ${d.new_radius_m} m.` })}</div></div>`).join("")
        || '<p class="muted">Tidak ada kelompok laporan tak terlayani yang cukup besar.</p>'}</div>`;
  },

  async temporal(live) {
    const d = await api("/api/analytics/temporal" + query());
    if (!live()) return;
    if (!d.total) { panel().innerHTML = '<p class="card muted">Belum ada data terverifikasi pada filter ini.</p>'; return; }
    const t = d.trend;
    const change = d.prev_30_complete && d.prev_30 ? ` (${d.last_30 >= d.prev_30 ? "+" : ""}${fmt(100 * (d.last_30 - d.prev_30) / d.prev_30)}%)` : "";
    panel().innerHTML = `<div class="stats">${stat(fmt(d.total), "laporan dianalisis")}${stat(fmt(d.last_30) + change, "30 hari terakhir")}
      ${stat(esc(t.trend), "tren mingguan (Mann-Kendall)")}${stat(t.sen_slope === null ? "–" : fmt(t.sen_slope, 2), "Sen's slope (laporan/minggu)")}
      ${stat(t.p_value === null ? "–" : fmt(t.p_value, 3), "nilai p")}${stat(d.median_review_hours === null ? "–" : fmt(d.median_review_hours, 1) + " jam", "median waktu review (semua data)")}
      ${stat(d.median_resolve_hours === null ? "–" : fmt(d.median_resolve_hours / 24, 1) + " hari", "median waktu selesai (semua data)")}</div>
      <div class="charts">${["daily", "weekly", "monthly", "hour", "weekday", "sev"].map((k) => `<div class="card chart" id="c-${k}"></div>`).join("")}</div>`;
    const short = (s) => new Date(s + "T00:00:00").toLocaleDateString("id-ID", { day: "numeric", month: "short" });
    barChart($("#c-daily"), { title: "Laporan harian", labels: d.daily.map((x) => short(x.date)), values: d.daily.map((x) => x.count), line: d.daily.map((x) => x.ma7), lineName: "Rata-rata bergerak 7 hari" });
    barChart($("#c-weekly"), { title: "Laporan per minggu (minggu mulai)", labels: d.weekly.map((x) => short(x.start)), values: d.weekly.map((x) => x.count) });
    barChart($("#c-monthly"), { title: "Laporan per bulan (bulan di tepi bisa tidak penuh)", labels: d.monthly.map((x) => x.month), values: d.monthly.map((x) => x.count) });
    barChart($("#c-hour"), { title: "Jam pelaporan (WIB)", labels: d.by_hour.map((_, i) => String(i).padStart(2, "0")), values: d.by_hour });
    barChart($("#c-weekday"), { title: "Hari pelaporan", labels: d.weekday_labels, values: d.by_weekday });
    barChart($("#c-sev"), { title: "Sebaran tingkat keparahan", labels: Object.values(SEVERITY), values: d.by_severity });
  },

  async priority(live) {
    const [d, decisions] = await Promise.all([api("/api/analytics/priority" + query()), api("/api/decisions")]);
    if (!live()) return;
    d.items.forEach((p) => {
      if (!map) return;
      add(pin(p.lat, p.lng, "rec", p.rank)).bindPopup(`<b>Prioritas ${p.rank}</b><br>Skor ${p.score} (${p.category})<br>${p.open_reports} laporan terbuka`);
    });
    decisions.filter((x) => x.status !== "batal").forEach((x) => map && add(L.circleMarker([x.latitude, x.longitude], { radius: 18, color: "#059669", weight: 3, fill: false })).bindTooltip(esc(x.title)));
    const names = { kepadatan: "Kepadatan", keparahan: "Keparahan", kebaruan: "Kebaruan", kesenjangan: "Di luar layanan" };
    panel().innerHTML = controls([], "Skor 0–100 = " + Object.entries(d.weights).map(([k, w]) => `${w * 100}% ${names[k].toLowerCase()}`).join(" + ") +
      ". Hanya lokasi yang masih punya laporan belum ditangani. Lingkaran hijau = keputusan tercatat.") +
      `<div class="list">${d.items.slice(0, 15).map((p) => `<div class="item" data-lat="${p.lat}" data-lng="${p.lng}"><div>
        <b>#${p.rank} · skor ${fmt(p.score, 1)}</b> <span class="badge ${p.category}">${p.category}</span><br>
        <span class="muted">${p.open_reports} laporan terbuka (${p.kind}) · keparahan rata-rata ${fmt(p.mean_severity, 1)} · tertua ${p.oldest_open_days} hari</span>
        ${Object.entries(p.factors).map(([k, f]) => `<div class="factor"><span>${names[k]}</span><div><i style="width:${f * 100}%"></i></div><span>${fmt(f * 100)}</span></div>`).join("")}
        <p style="margin:.35rem 0">Saran: ${p.actions.map((a) => ACTIONS[a]).join(", ")}<br>
        <span class="muted">Laporan: ${p.report_ids.slice(0, 6).map((id) => `<a href="/review?id=${id}">#${id}</a>`).join(" ")}${p.report_ids.length > 6 ? " …" : ""}</span></p>
        ${decideButton({ title: `Penanganan lokasi prioritas ${p.rank}`, action_type: p.actions[0], latitude: p.lat, longitude: p.lng, priority_score: p.score,
          note: `${p.open_reports} laporan terbuka, skor ${p.score} (${p.category}).` })}</div></div>`).join("") || '<p class="card muted">Tidak ada lokasi terbuka yang perlu diprioritaskan.</p>'}</div>
      <div class="card"><h3>Keputusan petugas (${decisions.length})</h3><div class="list">${decisions.map((x) => `<div class="item" data-lat="${x.latitude}" data-lng="${x.longitude}"><div>
        <b>${esc(x.title)}</b><br><span class="muted">${ACTIONS[x.action_type]} · ${esc(x.petugas)} · ${fmtDate(x.created_at)}${x.due_date ? " · target " + fmtDay(x.due_date) : ""}</span>
        ${x.note ? `<br>${esc(x.note)}` : ""}<label style="margin:.35rem 0 0">Status<select data-decision="${x.id}">
        ${["rencana", "berjalan", "selesai", "batal"].map((s) => `<option ${s === x.status ? "selected" : ""}>${s}</option>`).join("")}</select></label></div></div>`).join("")
        || '<p class="muted">Belum ada keputusan.</p>'}</div></div>`;
    $$("[data-decision]").forEach((s) => {
      s.onclick = (e) => e.stopPropagation();
      s.onchange = () => api(`/api/decisions/${s.dataset.decision}`, { method: "PATCH", json: { status: s.value } })
        .then(() => { toast("Status keputusan diperbarui."); render(); }).catch(fail);
    });
  },

  async facilities(live) {
    const rows = await api("/api/facilities");
    if (!live()) return;
    drawFacilities(rows, true);
    panel().innerHTML = controls([], "Klik peta untuk mengisi koordinat fasilitas baru, atau ketik manual.") +
      `<form class="card" id="facility"><label>Nama<input name="name" required minlength="2" maxlength="120"></label>
      <label>Jenis<select name="type">${Object.entries(FACILITY_TYPES).map(([k, l]) => `<option value="${k}">${l}</option>`).join("")}</select></label>
      <div class="row"><label>Latitude<input name="latitude" type="number" step="any" required></label>
      <label>Longitude<input name="longitude" type="number" step="any" required></label></div>
      <label style="margin-top:.75rem">Radius layanan (m)<input name="service_radius_m" type="number" min="25" max="5000" value="250" required></label>
      <button type="submit">Tambah fasilitas</button></form>
      <div class="list">${rows.map((f) => `<div class="item" data-lat="${f.latitude}" data-lng="${f.longitude}"><div><b>${esc(f.name)}</b>
        ${f.is_demo ? '<span class="badge">demo</span>' : ""}<br><span class="muted">${FACILITY_TYPES[f.type]} · radius ${f.service_radius_m} m</span></div>
        <button class="small danger" data-remove="${f.id}">Nonaktifkan</button></div>`).join("") || '<p class="muted">Belum ada fasilitas.</p>'}</div>`;
    $("#facility").onsubmit = async (e) => {
      e.preventDefault();
      const body = Object.fromEntries(new FormData(e.target));
      ["latitude", "longitude", "service_radius_m"].forEach((k) => { body[k] = Number(body[k]); });
      try { await api("/api/facilities", { method: "POST", json: body }); toast("Fasilitas ditambahkan."); render(); } catch (err) { fail(err); }
    };
    $$("[data-remove]").forEach((b) => b.onclick = async (e) => {
      e.stopPropagation();
      if (!confirm("Nonaktifkan fasilitas ini?")) return;
      try { await api(`/api/facilities/${b.dataset.remove}`, { method: "DELETE" }); render(); } catch (err) { fail(err); }
    });
  },
};

function drawFacilities(rows, circles) {
  if (!map) return;
  rows.forEach((f) => {
    if (circles) add(L.circle([f.latitude, f.longitude], { radius: f.service_radius_m, color: "#059669", weight: 1, fillOpacity: 0.08, interactive: false }));
    add(pin(f.latitude, f.longitude, "fac", "T")).bindTooltip(esc(`${f.name} (${FACILITY_TYPES[f.type]})`));
  });
}

async function render() {
  const mine = ++token;
  const live = () => mine === token;
  $$("#tabs button").forEach((b) => b.setAttribute("aria-selected", b.dataset.tab === tab));
  $("#dash").classList.toggle("wide", tab === "temporal");
  panel().innerHTML = `<p class="card muted">Memuat…</p>`;
  layers?.clearLayers();
  map?.invalidateSize();
  try {
    await views[tab](live);
    if (!live()) return;
    bindControls(); bindFocus(); bindDecide();
  } catch (err) {
    if (!live()) return;
    panel().innerHTML = `<p class="notice error">${esc(err.message)}</p>`;
    console.error(err);
  }
}

async function loadSummary() {
  const s = await api("/api/dashboard/summary");
  $("#stats").innerHTML = stat(fmt(s.total), "total laporan") + stat(fmt(s.counts.menunggu), "menunggu review") +
    stat(fmt(s.counts.terverifikasi), "terverifikasi, belum ditangani") + stat(fmt(s.critical_open), "kritis belum ditangani") +
    stat(fmt(s.counts.selesai), "selesai") + stat(fmt(s.facilities), "tempat sampah/TPS");
  const warning = $("#demo-warning");
  warning.classList.toggle("hidden", !s.demo_reports);
  warning.textContent = `Mode demonstrasi: ${s.demo_reports} laporan adalah DATA SINTETIS, bukan kondisi nyata. Hapus dengan "python -m app.cli clear-demo".`;
}

(async () => {
  await requireUser("petugas", "/dashboard");
  config = await api("/api/config");
  map = createMap("map", config.boundary, { preferCanvas: false });
  if (map) {
    layers = L.layerGroup().addTo(map);
    map.on("click", (e) => {
      const form = $("#facility");
      if (tab !== "facilities" || !form) return;
      form.latitude.value = e.latlng.lat.toFixed(6);
      form.longitude.value = e.latlng.lng.toFixed(6);
    });
  }
  $("#tabs").innerHTML = Object.entries(TABS).map(([k, l]) => `<button role="tab" data-tab="${k}">${l}</button>`).join("");
  $$("#tabs button").forEach((b) => b.onclick = () => { tab = b.dataset.tab; history.replaceState(null, "", "#" + tab); render(); });
  $("#filters").onsubmit = (e) => { e.preventDefault(); render(); };
  const form = $("#decision-form");
  form.action_type.innerHTML = Object.entries(ACTIONS).map(([k, l]) => `<option value="${k}">${l}</option>`).join("");
  $("#decision-cancel").onclick = () => $("#decision").close();
  form.onsubmit = async (e) => {
    e.preventDefault();
    const body = { ...draft, ...Object.fromEntries(new FormData(form)) };
    if (!body.due_date) delete body.due_date;
    try {
      await api("/api/decisions", { method: "POST", json: body });
      $("#decision").close();
      toast("Keputusan disimpan.");
      if (tab === "priority") render();
    } catch (err) { $("#decision").close(); fail(err); }
  };
  if (views[location.hash.slice(1)]) tab = location.hash.slice(1);
  await loadSummary();
  await render();
})().catch(fail);
