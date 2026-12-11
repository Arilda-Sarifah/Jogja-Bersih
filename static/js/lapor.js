"use strict";

const MAX_AGE_MS = 5 * 60 * 1000; // lokasi dianggap basi setelah 5 menit
let config, map, marker, circle, position = null, watchId = null, watchTimer, quotaOk = false, manualMode = false;

function setGps(message, kind = "") {
  const el = $("#gps");
  el.textContent = message;
  el.className = "notice " + kind;
}

function updateButton() {
  $("#send").disabled = !($("#photo").files.length && position && quotaOk);
}

function showOnMap() {
  if (!map) return;
  const at = [position.lat, position.lng];
  marker?.remove(); circle?.remove();
  marker = L.marker(at).addTo(map);
  circle = position.accuracy ? L.circle(at, { radius: position.accuracy, weight: 1 }).addTo(map) : null;
  map.setView(at, 17);
}

let quotaSeq = 0;
async function checkQuota() {
  const seq = ++quotaSeq;
  const q = await api(`/api/reports/quota?latitude=${position.lat}&longitude=${position.lng}`);
  if (seq !== quotaSeq || !position) return; // jawaban lama diabaikan
  const el = $("#quota");
  quotaOk = q.inside_area && q.remaining > 0;
  el.className = "notice" + (quotaOk ? "" : " error"); // sekaligus menampilkan kotak
  el.textContent = !q.inside_area ? "Titik ini berada di luar wilayah layanan Kota Yogyakarta."
    : q.remaining > 0 ? `Sisa kuota Anda di sekitar titik ini (radius ${q.radius_m} m): ${q.remaining} dari ${q.limit} laporan.`
      : `Anda sudah melapor ${q.used} kali dalam radius ${q.radius_m} m dari titik ini. Batas maksimal ${q.limit} laporan.`;
  updateButton();
}

function stopWatch() {
  if (watchId !== null) navigator.geolocation.clearWatch(watchId);
  watchId = null;
  clearTimeout(watchTimer);
}

function finishDetection() {
  stopWatch();
  if (!position) {
    setGps("Lokasi belum didapat. Aktifkan GPS lalu deteksi ulang.", "error");
    return;
  }
  const good = position.accuracy <= config.max_gps_accuracy_m;
  setGps(`${position.lat.toFixed(6)}, ${position.lng.toFixed(6)} · akurasi ±${Math.round(position.accuracy)} m` +
    (good ? "" : ` — terlalu rendah (maksimal ±${config.max_gps_accuracy_m} m). Pindah ke area terbuka lalu deteksi ulang.`),
    good ? "" : "warn");
  showOnMap();
  if (!good) { position = null; updateButton(); return; }
  checkQuota().catch(fail);
}

function detect() {
  manualMode = false;
  position = null; quotaOk = false; quotaSeq++;
  $("#quota").classList.add("hidden");
  updateButton();
  stopWatch();
  if (!window.isSecureContext) {
    setGps("GPS browser hanya aktif lewat HTTPS atau localhost. Buka aplikasi melalui alamat https://.", "error");
    return;
  }
  if (!navigator.geolocation) { setGps("Browser ini tidak mendukung deteksi lokasi.", "error"); return; }
  setGps("Mendeteksi lokasi… tunggu sebentar.");
  // ambil pembacaan paling akurat selama maksimal 15 detik
  watchId = navigator.geolocation.watchPosition((p) => {
    const reading = { lat: p.coords.latitude, lng: p.coords.longitude, accuracy: p.coords.accuracy, source: "gps", at: Date.now() };
    if (!position || reading.accuracy < position.accuracy) {
      position = reading;
      setGps(`Mempertajam lokasi… akurasi sekarang ±${Math.round(reading.accuracy)} m`);
    }
    if (reading.accuracy <= 20) finishDetection();
  }, (err) => {
    if (err.code === err.PERMISSION_DENIED) {
      stopWatch();
      setGps("Izin lokasi ditolak. Izinkan akses lokasi pada pengaturan browser, lalu deteksi ulang.", "error");
    }
  }, { enableHighAccuracy: true, maximumAge: 0, timeout: 15000 });
  watchTimer = setTimeout(finishDetection, 15000);
}

async function loadHistory() {
  const rows = await api("/api/reports/mine");
  $("#history").innerHTML = rows.length ? rows.map((r) => `
    <div class="item">
      <img src="/api/reports/${r.id}/photo?thumb=true" alt="Foto laporan ${r.id}" loading="lazy">
      <div><b>Laporan #${r.id}</b> ${badges(r)}<br>
        <span class="muted">${fmtDate(r.created_at)} · ${r.latitude.toFixed(5)}, ${r.longitude.toFixed(5)}</span>
        ${r.description ? `<br>${esc(r.description)}` : ""}
        ${r.review_note ? `<br><span class="muted">Catatan petugas: ${esc(r.review_note)}</span>` : ""}</div>
    </div>`).join("") : '<p class="muted">Belum ada laporan.</p>';
}

(async () => {
  window.NO_REDIRECT = true;
  let user = null;
  try { user = await api("/api/auth/me"); } catch { /* belum login */ }
  renderHeader("/lapor", user);
  if (!user || user.role !== "warga") {
    $("#app").classList.add("hidden");
    $("#officer-note").classList.toggle("hidden", !user);
    $("#auth").classList.toggle("hidden", !!user);
    $$("[data-show]").forEach((b) => b.onclick = () => {
      $("#login").classList.toggle("hidden", b.dataset.show !== "login");
      $("#register").classList.toggle("hidden", b.dataset.show !== "register");
      $$("[data-show]").forEach((x) => x.setAttribute("aria-selected", x === b));
    });
    for (const id of ["login", "register"]) {
      $("#" + id).addEventListener("submit", async (e) => {
        e.preventDefault();
        const button = $("button[type=submit]", e.target);
        button.disabled = true;
        try {
          await api("/api/auth/" + id, { method: "POST", json: Object.fromEntries(new FormData(e.target)) });
          location.reload();
        } catch (err) { fail(err); button.disabled = false; }
      });
    }
    return;
  }
  config = await api("/api/config");
  $("#rule").textContent = `Maksimal ${config.max_reports_per_place} laporan per orang dalam radius ${config.same_place_radius_m} m. ` +
    "Foto yang sama tidak dapat dikirim dua kali. Laporan dianalisis setelah diverifikasi petugas.";
  map = createMap("minimap", config.boundary);
  if (config.allow_manual_location && map) {
    $("#manual").classList.remove("hidden");
    $("#manual").onclick = () => {
      stopWatch(); manualMode = true; position = null; quotaOk = false; updateButton();
      setGps("Mode uji: klik titik lokasi pada peta.", "warn");
    };
    map.on("click", (e) => {
      if (!manualMode) return;
      position = { lat: e.latlng.lat, lng: e.latlng.lng, accuracy: null, source: "manual", at: Date.now() };
      setGps(`Manual (mode uji): ${position.lat.toFixed(6)}, ${position.lng.toFixed(6)}`, "warn");
      showOnMap();
      checkQuota().catch(fail);
    });
  }
  $("#detect").onclick = detect;
  $("#photo").onchange = (e) => {
    const file = e.target.files[0];
    const img = $("#preview");
    if (img.src) URL.revokeObjectURL(img.src);
    img.classList.toggle("hidden", !file);
    if (!file) { updateButton(); return; }
    if (file.size > config.max_upload_mb * 1024 * 1024) {
      toast(`Ukuran foto maksimal ${config.max_upload_mb} MB.`, true);
      e.target.value = ""; img.classList.add("hidden"); updateButton(); return;
    }
    img.src = URL.createObjectURL(file);
    if (!manualMode) detect(); else updateButton();
  };
  $("#form").addEventListener("submit", async (e) => {
    e.preventDefault();
    if (!position) return;
    if (Date.now() - position.at > MAX_AGE_MS) { toast("Lokasi sudah lebih dari 5 menit, dideteksi ulang.", true); detect(); return; }
    const form = new FormData();
    form.append("photo", $("#photo").files[0]);
    form.append("latitude", position.lat);
    form.append("longitude", position.lng);
    if (position.accuracy !== null) form.append("accuracy", position.accuracy);
    form.append("source", position.source);
    form.append("description", $("#description").value);
    $("#send").disabled = true;
    try {
      const result = await api("/api/reports", { method: "POST", form });
      toast(`Laporan #${result.id} terkirim dan menunggu review petugas.`);
      e.target.reset(); $("#preview").classList.add("hidden"); $("#quota").classList.add("hidden");
      position = null; quotaOk = false; manualMode = false;
      setGps("Lokasi dideteksi setelah foto dipilih.");
      await loadHistory();
    } catch (err) { fail(err); }
    updateButton();
  });
  await loadHistory();
})().catch(fail);
