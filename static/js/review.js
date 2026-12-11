"use strict";

const RUBRIC = {
  1: "Beberapa kantong/serakan kecil, di bawah ±0,5 m³, tidak mengganggu akses.",
  2: "Tumpukan jelas ±0,5–2 m³, mulai berbau atau mengganggu pejalan kaki.",
  3: "Tumpukan besar ±2–5 m³, menutup sebagian jalan/trotoar atau dekat saluran air.",
  4: "Lebih dari ±5 m³, menyumbat saluran/sungai, ada limbah berbahaya, atau dibakar.",
};
const BUTTONS = {
  menunggu: [["terverifikasi", "Verifikasi", ""], ["ditolak", "Tolak", "danger"]],
  terverifikasi: [["terverifikasi", "Simpan penilaian", ""], ["selesai", "Tandai selesai ditangani", "ghost"], ["ditolak", "Batalkan (tolak)", "danger"]],
  ditolak: [["terverifikasi", "Verifikasi", ""]],
  selesai: [["terverifikasi", "Buka kembali", "ghost"]],
};
let status = "menunggu", page = 1, current = null, config, map, layer;

async function loadQueue() {
  const data = await api(`/api/review/queue?status=${status}&page=${page}`);
  $("#tabs").innerHTML = Object.entries(STATUS).map(([key, label]) =>
    `<button role="tab" aria-selected="${key === status}" data-status="${key}">${label} (${data.counts[key]})</button>`).join("");
  $$("#tabs button").forEach((b) => b.onclick = () => {
    status = b.dataset.status; page = 1; close(); loadQueue().catch(fail);
  });
  $("#queue").innerHTML = data.items.length ? data.items.map((r) => `
    <button class="item ${current === r.id ? "active" : ""}" data-id="${r.id}">
      <img src="/api/reports/${r.id}/photo?thumb=true" alt="" loading="lazy">
      <div><b>#${r.id}</b> ${r.severity ? `<span class="badge sev${r.severity}">${SEVERITY[r.severity]}</span>` : ""}
        ${r.is_demo ? '<span class="badge">demo</span>' : ""}<br>
        <span class="muted">${fmtDate(r.created_at)}<br>${esc(r.pelapor)}</span></div>
    </button>`).join("") : '<p class="muted">Tidak ada laporan pada status ini.</p>';
  $$("#queue .item").forEach((b) => b.onclick = () => open(Number(b.dataset.id)).catch(fail));
  $("#prev").disabled = page <= 1;
  $("#next").disabled = page * data.per_page >= data.counts[status];
}

function close() {
  current = null;
  $("#detail").classList.add("hidden");
  $("#empty").classList.remove("hidden");
}

async function open(id) {
  current = id;
  const { report: r, nearby, logs } = await api(`/api/review/${id}`);
  if (current !== id) return;
  $$("#queue .item").forEach((b) => b.classList.toggle("active", Number(b.dataset.id) === id));
  $("#empty").classList.add("hidden");
  $("#detail").classList.remove("hidden");
  const warnings = [];
  if (r.location_source === "manual") warnings.push("Lokasi dipilih manual (mode uji), bukan dari GPS.");
  if (r.exif_distance_m > 200) warnings.push(`Koordinat di metadata foto berjarak ${fmt(r.exif_distance_m)} m dari lokasi laporan.`);
  if (nearby.filter((n) => n.same_reporter).length) warnings.push("Pelapor yang sama punya laporan lain di sekitar titik ini.");
  $("#info").innerHTML = `<h2>Laporan #${r.id} ${badges(r)}</h2>
    <p class="muted">${esc(r.pelapor)} · ${esc(r.is_demo ? "akun demo" : r.no_hp)} · ${fmtDate(r.created_at)}<br>
    ${r.latitude.toFixed(6)}, ${r.longitude.toFixed(6)} · ${r.gps_accuracy_m ? "akurasi GPS ±" + fmt(r.gps_accuracy_m) + " m" : "tanpa data akurasi"}<br>
    Berkas lokal: <code>${esc(r.photo_path)}</code></p>
    ${r.description ? `<p>${esc(r.description)}</p>` : ""}
    ${warnings.map((w) => `<p class="notice warn">${esc(w)}</p>`).join("")}`;
  $("#photo").src = `/api/reports/${id}/photo`;
  $("#photolink").href = `/api/reports/${id}/photo`;
  $("#severity").innerHTML = Object.entries(config.severity_labels).map(([v, label]) => `
    <label><input type="radio" name="severity" value="${v}" ${Number(v) === r.severity ? "checked" : ""}>
      <span><span class="badge sev${v}">${v} · ${esc(label)}</span> ${RUBRIC[v]}</span></label>`).join("");
  $("#volume").value = r.volume_m3 ?? "";
  $("#note").value = r.review_note || "";
  $("#buttons").innerHTML = BUTTONS[r.status].map(([to, label, cls]) =>
    `<button type="button" class="${cls}" data-to="${to}">${label}</button>`).join("");
  $$("#buttons button").forEach((b) => b.onclick = () => submit(id, b.dataset.to));
  $("#nearby").innerHTML = nearby.length ? `<h3>Laporan lain dalam radius 75 m (${nearby.length})</h3>
    <div class="table-wrap"><table><tr><th>ID</th><th>Waktu</th><th class="num">Jarak (m)</th><th>Pelapor</th><th>Status</th></tr>
    ${nearby.slice(0, 10).map((n) => `<tr><td><a href="/api/reports/${n.id}/photo" target="_blank">#${n.id}</a></td>
      <td>${fmtDate(n.created_at)}</td><td class="num">${fmt(n.distance_m)}</td>
      <td>${n.same_reporter ? "orang yang sama" : "orang lain"}</td><td>${badges(n)}</td></tr>`).join("")}</table></div>` : "";
  $("#logs").innerHTML = logs.length ? `<h3>Riwayat review</h3><ul class="muted">${logs.map((l) =>
    `<li>${fmtDate(l.created_at)} — ${esc(l.petugas)}: ${esc(l.from_status)} → ${esc(l.to_status)}${l.note ? " · " + esc(l.note) : ""}</li>`).join("")}</ul>` : "";
  if (map) {
    map.invalidateSize();
    layer.clearLayers();
    nearby.forEach((n) => reportPin(n).bindTooltip(`#${n.id}`).addTo(layer));
    L.circle([r.latitude, r.longitude], { radius: 75, weight: 1, fill: false }).addTo(layer);
    L.marker([r.latitude, r.longitude]).addTo(layer);
    map.setView([r.latitude, r.longitude], 18);
  }
}

async function submit(id, to) {
  const checked = $("input[name=severity]:checked");
  const body = { status: to, note: $("#note").value, volume_m3: $("#volume").value === "" ? null : Number($("#volume").value) };
  if (checked) body.severity = Number(checked.value);
  if (to === "terverifikasi" && !checked) return toast("Pilih tingkat keparahan terlebih dahulu.", true);
  if (to === "ditolak" && !body.note.trim()) return toast("Tulis alasan penolakan pada catatan.", true);
  $$("#buttons button").forEach((b) => { b.disabled = true; });
  try {
    await api(`/api/review/${id}`, { method: "POST", json: body });
    toast(`Laporan #${id}: ${STATUS[to]}.`);
    close();
    await loadQueue();
    const nextItem = $("#queue .item");
    if (status === "menunggu" && nextItem) await open(Number(nextItem.dataset.id));
  } catch (err) {
    fail(err);
    $$("#buttons button").forEach((b) => { b.disabled = false; });
  }
}

(async () => {
  await requireUser("petugas", "/review");
  config = await api("/api/config");
  $("#detail").classList.remove("hidden");
  map = createMap("minimap", config.boundary);
  if (map) layer = L.layerGroup().addTo(map);
  $("#detail").classList.add("hidden");
  $("#form").onsubmit = (e) => e.preventDefault();
  $("#prev").onclick = () => { page--; loadQueue().catch(fail); };
  $("#next").onclick = () => { page++; loadQueue().catch(fail); };
  await loadQueue();
  const wanted = Number(new URLSearchParams(location.search).get("id"));
  if (wanted) await open(wanted);
})().catch(fail);
