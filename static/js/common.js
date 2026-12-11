"use strict";

const $ = (sel, root = document) => root.querySelector(sel);
const $$ = (sel, root = document) => [...root.querySelectorAll(sel)];

const SEVERITY = { 1: "Ringan", 2: "Sedang", 3: "Berat", 4: "Kritis" };
const STATUS = { menunggu: "Menunggu review", terverifikasi: "Terverifikasi", ditolak: "Ditolak", selesai: "Selesai ditangani" };
const ACTIONS = {
  tambah_tempat_sampah: "Tambah tempat sampah/TPS", angkut: "Jadwalkan pengangkutan",
  patroli: "Patroli & pengawasan", edukasi: "Edukasi warga", lainnya: "Lainnya",
};

/** Semua teks dari server wajib lewat esc() sebelum masuk innerHTML. */
const esc = (v) => String(v ?? "").replace(/[&<>"']/g,
  (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const fmt = (n, d = 0) => (n === null || n === undefined) ? "–" :
  Number(n).toLocaleString("id-ID", { maximumFractionDigits: d, minimumFractionDigits: d });
const fmtDate = (iso) => iso ? new Date(iso).toLocaleString("id-ID",
  { timeZone: "Asia/Jakarta", day: "numeric", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit" }) + " WIB" : "–";
const fmtDay = (iso) => iso ? new Date(iso + "T00:00:00").toLocaleDateString("id-ID", { day: "numeric", month: "short", year: "numeric" }) : "–";

async function api(path, { method = "GET", json, form } = {}) {
  const options = { method, credentials: "same-origin", headers: {} };
  if (json !== undefined) {
    options.headers["Content-Type"] = "application/json";
    options.body = JSON.stringify(json);
  }
  if (form) options.body = form;
  let response;
  try {
    response = await fetch(path, options);
  } catch {
    throw new Error("Server tidak dapat dihubungi. Periksa koneksi Anda.");
  }
  const data = await response.json().catch(() => null);
  if (!response.ok) {
    if (response.status === 401 && !path.startsWith("/api/auth/") && !window.NO_REDIRECT) location.href = window.LOGIN_URL || "/admin";
    const detail = data && data.detail;
    const message = Array.isArray(detail)
      ? detail.map((d) => `${d.loc?.at(-1) ?? ""}: ${d.msg}`).join("; ") : detail;
    throw new Error(message || `Permintaan gagal (${response.status}).`);
  }
  return data;
}

let toastTimer;
function toast(message, isError = false) {
  const el = $("#toast");
  el.textContent = message;
  el.className = "show" + (isError ? " error" : "");
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => { el.className = ""; }, isError ? 8000 : 4000);
}
const fail = (err) => { console.error(err); toast(err.message, true); };

function badges(r) {
  return `<span class="badge ${esc(r.status)}">${esc(STATUS[r.status])}</span>` +
    (r.severity ? ` <span class="badge sev${r.severity}">${r.severity} · ${SEVERITY[r.severity]}</span>` : "");
}

const LOGO = '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M12 21s-6.5-5.6-6.5-11a6.5 6.5 0 0 1 13 0C18.5 15.4 12 21 12 21z"/><path d="M9 10.5c1.2 1.6 3.4 1.9 5 .5"/></svg>';

const CHEVRON = '<svg class="chev" width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="m6 9 6 6 6-6"/></svg>';
const BURGER = '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" aria-hidden="true"><path d="M4 7h16M4 12h16M4 17h16"/></svg>';
const PAGE_LABELS = { "/": "Beranda", "/lapor": "Lapor Sampah", "/admin": "Masuk Petugas", "/dashboard": "Analisis", "/review": "Review Laporan" };

/** Dropdown aksesibel: klik/Enter membuka, Esc menutup, panah atas/bawah berpindah item. */
function setupDropdown(root) {
  const button = $(".dd-btn", root), menu = $(".dd-menu", root);
  const items = () => $$("a, button.dd-item", menu);
  const close = (refocus) => { menu.hidden = true; button.setAttribute("aria-expanded", "false"); if (refocus) button.focus(); };
  const open = () => {
    $$(".dd-menu").forEach((m) => { if (m !== menu) m.hidden = true; });
    $$(".dd-btn").forEach((b) => { if (b !== button) b.setAttribute("aria-expanded", "false"); });
    menu.hidden = false; button.setAttribute("aria-expanded", "true");
  };
  button.onclick = () => (menu.hidden ? open() : close(false));
  root.addEventListener("keydown", (e) => {
    if (e.key === "Escape" && !menu.hidden) { e.preventDefault(); close(true); return; }
    if (e.key !== "ArrowDown" && e.key !== "ArrowUp") return;
    e.preventDefault();
    if (menu.hidden) open();
    const list = items(), at = list.indexOf(document.activeElement);
    list[(at + (e.key === "ArrowDown" ? 1 : -1) + list.length) % list.length].focus();
  });
}
document.addEventListener("click", (e) => {
  $$(".dropdown").forEach((d) => {
    if (d.contains(e.target)) return;
    $(".dd-menu", d).hidden = true;
    $(".dd-btn", d).setAttribute("aria-expanded", "false");
  });
});

/** Header seragam semua halaman. user = null untuk pengunjung. */
function renderHeader(active, user) {
  const link = (href, label) => `<a role="menuitem" href="${href}" ${href === active ? 'aria-current="page"' : ""}>${label}</a>`;
  const isOfficer = user && user.role === "petugas";
  $("header.top").innerHTML = `<a class="brand" href="/"><span class="mark">${LOGO}</span>Jogja Bersih</a>
    <div class="header-actions">
      <div class="dropdown" id="dd-nav">
        <button type="button" class="dd-btn" aria-haspopup="menu" aria-expanded="false" aria-controls="menu-nav">${BURGER}<span>${esc(PAGE_LABELS[active] || "Menu")}</span>${CHEVRON}</button>
        <div class="dd-menu" id="menu-nav" role="menu" aria-label="Navigasi utama" hidden>
          <div class="dd-group" role="presentation">Umum</div>${link("/", "Beranda")}
          <div class="dd-group" role="presentation">Tampilan warga</div>${link("/lapor", "Lapor Sampah")}
          <div class="dd-group" role="presentation">Tampilan admin</div>
          ${isOfficer ? link("/dashboard", "Analisis") + link("/review", "Review Laporan") : link("/admin", "Masuk petugas")}
        </div>
      </div>
      ${user ? `<div class="dropdown" id="dd-user">
        <button type="button" class="dd-btn" aria-haspopup="menu" aria-expanded="false" aria-controls="menu-user">
          <span class="dd-name">${esc(user.nama)}</span>${CHEVRON}</button>
        <div class="dd-menu" id="menu-user" role="menu" hidden>
          <div class="dd-group" role="presentation">${esc(user.role === "petugas" ? "Petugas" : "Warga")}</div>
          <button type="button" class="dd-item" role="menuitem" id="logout">Keluar</button>
        </div></div>` : ""}
    </div>`;
  $$("header.top .dropdown").forEach(setupDropdown);
  const out = $("#logout");
  if (out) out.onclick = async () => { await api("/api/auth/logout", { method: "POST" }); location.href = "/"; };
}

async function requireUser(role, active) {
  window.LOGIN_URL = role === "petugas" ? "/admin" : "/lapor";
  const user = await api("/api/auth/me");
  if (role && user.role !== role) {
    location.href = user.role === "petugas" ? "/dashboard" : "/lapor";
    throw new Error("Mengalihkan…");
  }
  renderHeader(active, user);
  return user;
}

/** Peta Leaflet + garis batas wilayah. Mengembalikan null bila Leaflet gagal dimuat. */
function createMap(id, boundary, options = {}) {
  const el = document.getElementById(id);
  if (!window.L) {
    el.classList.add("map-missing");
    el.textContent = "Peta tidak dapat dimuat (Leaflet memerlukan koneksi internet).";
    return null;
  }
  const map = L.map(el, options);
  L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
    maxZoom: 19, attribution: '&copy; kontributor <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>',
  }).addTo(map);
  const style = { color: "#059669", weight: 2, dashArray: "6 6", fill: false, interactive: false };
  if (boundary.polygons) {
    boundary.polygons.forEach((poly) => L.polygon(poly.map((ring) => ring.map(([x, y]) => [y, x])), style).addTo(map));
  } else {
    L.rectangle(boundary.bounds, style).addTo(map);
  }
  map.fitBounds(boundary.bounds);
  return map;
}

function pin(lat, lng, cls, text) {
  const big = cls.includes("rec") ? 30 : 24;
  return L.marker([lat, lng], {
    icon: L.divIcon({ className: "", html: `<div class="pin ${cls}">${text}</div>`, iconSize: [big, big], iconAnchor: [big / 2, big / 2] }),
  });
}

function reportPin(r) {
  if (r.status === "terverifikasi") return pin(r.latitude, r.longitude, "sev" + r.severity, r.severity);
  const symbol = { menunggu: "?", ditolak: "×", selesai: "✓" }[r.status];
  return pin(r.latitude, r.longitude, r.status, symbol);
}
