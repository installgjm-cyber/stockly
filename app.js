const initialPrinters = [
  { id: "p-1001", name: "Canon imageRUNNER C3226i", location: "Lantai 1 · Ruang Admin", address: "192.168.1.40", type: "Warna · A3", status: "online", jobs: 3 },
  { id: "p-1002", name: "HP LaserJet Pro M404dn", location: "Lantai 1 · Resepsionis", address: "192.168.1.42", type: "Monokrom · A4", status: "online", jobs: 0 },
  { id: "p-1003", name: "Epson EcoTank L6290", location: "Lantai 2 · Ruang Marketing", address: "192.168.1.51", type: "Warna · A4", status: "online", jobs: 5 },
  { id: "p-1004", name: "Brother MFC-L8900CDW", location: "Lantai 2 · Ruang Finance", address: "192.168.1.53", type: "Warna · A4", status: "warning", jobs: 2 },
  { id: "p-1005", name: "Xerox VersaLink C405", location: "Lantai 3 · Ruang Meeting", address: "192.168.1.60", type: "Warna · A3", status: "offline", jobs: 0 }
];

const initialJobs = [
  { id: "JOB-2408", document: "Laporan Penjualan Q4.pdf", user: "Dimas Pratama", initials: "DP", printerId: "p-1001", pages: 24, copies: 2, time: "09:42", status: "queued" },
  { id: "JOB-2407", document: "Proposal Kerja Sama.docx", user: "Rina Amalia", initials: "RA", printerId: "p-1003", pages: 12, copies: 1, time: "09:38", status: "processing" },
  { id: "JOB-2406", document: "Invoice November.xlsx", user: "Siti Rahmawati", initials: "SR", printerId: "p-1002", pages: 3, copies: 1, time: "09:31", status: "queued" },
  { id: "JOB-2405", document: "Materi Presentasi.pdf", user: "Andi Wijaya", initials: "AW", printerId: "p-1004", pages: 18, copies: 3, time: "09:24", status: "queued" }
];

const initialUsers = [
  { name: "Rina Amalia", email: "rina.amalia@mamam.co.id", role: "Administrator", initials: "RA", color: "" , status: "active", jobs: 146 },
  { name: "Dimas Pratama", email: "dimas.pratama@mamam.co.id", role: "Pengguna", initials: "DP", color: "blue", status: "active", jobs: 89 },
  { name: "Siti Rahmawati", email: "siti.rahmawati@mamam.co.id", role: "Pengguna", initials: "SR", color: "peach", status: "active", jobs: 72 },
  { name: "Andi Wijaya", email: "andi.wijaya@mamam.co.id", role: "Pengguna", initials: "AW", color: "green", status: "active", jobs: 54 }
];

const icons = {
  printer: '<svg viewBox="0 0 24 24" fill="none" aria-hidden="true"><path d="M7 8V4h10v4M7 17H5a2 2 0 0 1-2-2v-4a3 3 0 0 1 3-3h12a3 3 0 0 1 3 3v4a2 2 0 0 1-2 2h-2M7 14h10v6H7z" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"/><circle cx="18" cy="11.5" r="1" fill="currentColor"/></svg>',
  document: '<svg viewBox="0 0 24 24" fill="none" aria-hidden="true"><path d="M7 3h7l5 5v13H7a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2Z" stroke="currentColor" stroke-width="1.7" stroke-linejoin="round"/><path d="M14 3v5h5M9 13h6M9 17h6" stroke="currentColor" stroke-width="1.7" stroke-linecap="round"/></svg>',
  users: '<svg viewBox="0 0 24 24" fill="none" aria-hidden="true"><path d="M16 21v-2a4 4 0 0 0-4-4H8a4 4 0 0 0-4 4v2M10 11a4 4 0 1 0 0-8 4 4 0 0 0 0 8ZM20 8v6M23 11h-6" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"/></svg>',
  pages: '<svg viewBox="0 0 24 24" fill="none" aria-hidden="true"><path d="M8 3H5a2 2 0 0 0-2 2v13a2 2 0 0 0 2 2h11a2 2 0 0 0 2-2v-3M8 3v4h4M8 3l4 4m3-2h3a2 2 0 0 1 2 2v10a2 2 0 0 1-2 2h-8a2 2 0 0 1-2-2V9a2 2 0 0 1 2-2Z" stroke="currentColor" stroke-width="1.7" stroke-linejoin="round"/></svg>',
  plus: '<svg viewBox="0 0 24 24" fill="none" aria-hidden="true"><path d="M12 5v14M5 12h14" stroke="currentColor" stroke-width="1.8" stroke-linecap="round"/></svg>',
  search: '<svg viewBox="0 0 24 24" fill="none" aria-hidden="true"><circle cx="11" cy="11" r="7" stroke="currentColor" stroke-width="1.7"/><path d="m16 16 4 4" stroke="currentColor" stroke-width="1.7" stroke-linecap="round"/></svg>',
  check: '<svg viewBox="0 0 24 24" fill="none" aria-hidden="true"><path d="m5 12 4 4L19 6" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/></svg>',
  close: '<svg viewBox="0 0 24 24" fill="none" aria-hidden="true"><path d="m6 6 12 12M18 6 6 18" stroke="currentColor" stroke-width="1.8" stroke-linecap="round"/></svg>',
  play: '<svg viewBox="0 0 24 24" fill="none" aria-hidden="true"><path d="m8 5 11 7-11 7V5Z" stroke="currentColor" stroke-width="1.7" stroke-linejoin="round"/></svg>'
};

const state = {
  printers: loadList("cetakku-printers", initialPrinters),
  jobs: loadList("cetakku-jobs", initialJobs),
  users: loadList("cetakku-users", initialUsers),
  page: "overview",
  jobFilter: "all",
  globalSearch: ""
};

const pageContainer = document.getElementById("page-container");
const modalRoot = document.getElementById("modal-root");
const toastRegion = document.getElementById("toast-region");
const pageNames = {
  overview: "Ringkasan",
  printers: "Printer",
  jobs: "Antrean cetak",
  users: "Pengguna",
  settings: "Pengaturan",
  help: "Pusat bantuan"
};

function loadList(key, fallback) {
  try {
    const saved = localStorage.getItem(key);
    if (!saved) return structuredClone(fallback);
    const parsed = JSON.parse(saved);
    if (!Array.isArray(parsed)) throw new Error("Format data tersimpan tidak valid.");
    return parsed;
  } catch (error) {
    console.error(`Gagal memuat ${key}:`, error);
    return structuredClone(fallback);
  }
}

function saveList(key, value) {
  try {
    localStorage.setItem(key, JSON.stringify(value));
  } catch (error) {
    console.error(`Gagal menyimpan ${key}:`, error);
    showToast("Perubahan tidak dapat disimpan di browser ini.", true);
  }
}

function escapeHtml(value) {
  return String(value).replace(/[&<>"']/g, (character) => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"
  })[character]);
}

function printerById(id) {
  return state.printers.find((printer) => printer.id === id);
}

function statusLabel(status) {
  return ({
    online: "Online", offline: "Offline", warning: "Perlu perhatian",
    queued: "Menunggu", processing: "Diproses", completed: "Selesai", failed: "Gagal", active: "Aktif"
  })[status] || status;
}

function statusClass(status) {
  return `status-${status}`;
}

function setPage(page) {
  if (!pageNames[page]) return;
  state.page = page;
  document.querySelectorAll(".nav-item[data-page]").forEach((item) => {
    item.classList.toggle("active", item.dataset.page === page);
  });
  document.getElementById("breadcrumb-current").textContent = pageNames[page];
  document.getElementById("sidebar").classList.remove("open");
  render();
}

function heading(title, description, action = "") {
  return `<div class="page-heading"><div><div class="eyebrow">MAMAK OFFICE / PANEL ADMIN</div><h1>${title}</h1><p>${description}</p></div>${action}</div>`;
}

function render() {
  const views = {
    overview: renderOverview,
    printers: renderPrinters,
    jobs: renderJobs,
    users: renderUsers,
    settings: renderSettings,
    help: renderHelp
  };
  document.getElementById("footer-year").textContent = `© ${new Date().getFullYear()} Maz-Print`;
  pageContainer.innerHTML = views[state.page]();
  document.getElementById("printer-nav-count").textContent = state.printers.length;
  document.getElementById("jobs-nav-count").textContent = state.jobs.filter((job) => job.status === "queued" || job.status === "processing").length;
  bindPageEvents();
}

function renderOverview() {
  const onlineCount = state.printers.filter((printer) => printer.status === "online").length;
  const pendingCount = state.jobs.filter((job) => job.status === "queued" || job.status === "processing").length;
  const recentJobs = state.jobs.slice(0, 4);
  const recentPrinters = state.printers.slice(0, 4);
  const today = new Intl.DateTimeFormat("id-ID", {
    day: "2-digit", month: "short", year: "numeric"
  }).format(new Date());
  const days = [
    { day: "Sen", color: 54, mono: 75 }, { day: "Sel", color: 72, mono: 60 },
    { day: "Rab", color: 48, mono: 90 }, { day: "Kam", color: 88, mono: 69 },
    { day: "Jum", color: 64, mono: 82 }, { day: "Sab", color: 33, mono: 45 },
    { day: "Min", color: 24, mono: 32 }
  ];
  return `${heading("Selamat pagi, Rina 👋", "Berikut ringkasan aktivitas cetak di workspace Anda hari ini.", `<div class="date-pill"><svg viewBox="0 0 24 24" fill="none" aria-hidden="true"><rect x="3" y="5" width="18" height="16" rx="2" stroke="currentColor" stroke-width="1.7"/><path d="M16 3v4M8 3v4M3 10h18" stroke="currentColor" stroke-width="1.7" stroke-linecap="round"/></svg>${today}</div>`)}
    <section class="stats-grid" aria-label="Statistik workspace">
      ${statCard("Total printer", state.printers.length, "printer", "purple", `${onlineCount} printer online`, "icon-green")}
      ${statCard("Antrean aktif", pendingCount, "document", "orange", "Pekerjaan menunggu", "icon-orange")}
      ${statCard("Halaman tercetak", "1.248", "pages", "blue", "+12,5% dari minggu lalu", "icon-blue", true)}
      ${statCard("Pengguna aktif", state.users.length, "users", "green", "Di workspace ini", "icon-purple")}
    </section>
    <section class="dashboard-grid">
      <article class="panel">
        <div class="panel-header"><div><div class="panel-title">Aktivitas cetak</div><div class="panel-subtitle">Volume cetak selama 7 hari terakhir</div></div><select class="select-small" aria-label="Rentang aktivitas"><option>7 hari terakhir</option><option>30 hari terakhir</option></select></div>
        <div class="chart-area"><div class="chart-ylabels"><span>100</span><span>75</span><span>50</span><span>25</span><span>0</span></div><div class="chart-grid"><span></span><span></span><span></span><span></span><span></span></div><div class="chart-bars">${days.map((item) => `<div class="bar-group" title="${item.day}: ${item.color + item.mono} halaman"><div class="bar-pair"><i class="bar primary" style="height:${item.color}%"></i><i class="bar" style="height:${item.mono}%"></i></div><span>${item.day}</span></div>`).join("")}</div></div>
        <div class="chart-legend"><span class="legend-item"><i class="legend-dot primary"></i>Berwarna</span><span class="legend-item"><i class="legend-dot"></i>Hitam putih</span></div>
      </article>
      <article class="panel"><div class="panel-header"><div><div class="panel-title">Aktivitas terbaru</div><div class="panel-subtitle">Pembaruan pekerjaan cetak</div></div><button class="small-link" type="button" data-page="jobs">Lihat semua <span>→</span></button></div><div class="activity-list">${recentJobs.length ? recentJobs.map((job, index) => activityItem(job, index)).join("") : emptyState("Belum ada aktivitas", "Pekerjaan cetak terbaru akan muncul di sini.")}</div></article>
    </section>
    <section class="bottom-grid">
      <article class="panel"><div class="panel-header"><div><div class="panel-title">Printer Anda</div><div class="panel-subtitle">Status dan antrean printer</div></div><button class="small-link" type="button" data-page="printers">Kelola printer <span>→</span></button></div><div class="printer-list">${recentPrinters.map(printerRow).join("")}</div></article>
      <article class="panel"><div class="panel-header"><div><div class="panel-title">Akses cepat</div><div class="panel-subtitle">Kelola workspace Anda</div></div></div><div class="activity-list">
        <div class="activity-item"><span class="activity-mark icon-purple">${icons.printer}</span><div class="activity-copy"><strong>Tambahkan printer</strong><small>Hubungkan printer ke workspace</small></div><button class="small-link" type="button" data-action="add-printer" aria-label="Tambahkan printer">＋</button></div>
        <div class="activity-item"><span class="activity-mark icon-blue">${icons.users}</span><div class="activity-copy"><strong>Kelola pengguna</strong><small>Atur akses dan izin pengguna</small></div><button class="small-link" type="button" data-page="users" aria-label="Kelola pengguna">→</button></div>
        <div class="activity-item"><span class="activity-mark icon-orange">${icons.document}</span><div class="activity-copy"><strong>Lihat antrean cetak</strong><small>${pendingCount} pekerjaan membutuhkan perhatian</small></div><button class="small-link" type="button" data-page="jobs" aria-label="Lihat antrean cetak">→</button></div>
      </div></article>
    </section>`;
}

function statCard(label, value, icon, iconClass, foot, changeClass, showChange = false) {
  return `<article class="stat-card"><div class="stat-head"><span>${label}</span><span class="stat-icon ${iconClass}">${icons[icon]}</span></div><div class="stat-value">${value}${showChange ? '<span class="stat-change">↗ 12,5%</span>' : ""}</div><div class="stat-foot">${foot}</div></article>`;
}

function activityItem(job, index) {
  const printer = printerById(job.printerId);
  return `<div class="activity-item"><span class="activity-mark ${index % 2 ? "icon-blue" : "icon-purple"}">${icons.document}</span><div class="activity-copy"><strong>${escapeHtml(job.document)}</strong><small>${escapeHtml(job.user)} · ${printer ? escapeHtml(printer.name) : "Printer dihapus"}</small></div><span class="activity-time">${escapeHtml(job.time)}</span></div>`;
}

function printerRow(printer) {
  return `<div class="printer-row"><span class="printer-symbol">${icons.printer}</span><div class="printer-copy"><strong>${escapeHtml(printer.name)}</strong><small>${escapeHtml(printer.location)} · ${printer.jobs} pekerjaan</small></div><span class="status-pill ${statusClass(printer.status)}">${statusLabel(printer.status)}</span></div>`;
}

function emptyState(title, message) {
  return `<div class="empty-state"><strong>${title}</strong>${message}</div>`;
}

function renderPrinters() {
  const query = state.globalSearch.trim().toLowerCase();
  const printers = state.printers.filter((printer) => `${printer.name} ${printer.location} ${printer.address}`.toLowerCase().includes(query));
  const rows = printers.map((printer) => `<tr><td><div class="table-primary"><span class="table-icon">${icons.printer}</span><span><strong>${escapeHtml(printer.name)}</strong><small class="table-secondary">${escapeHtml(printer.type)}</small></span></div></td><td>${escapeHtml(printer.location)}</td><td>${escapeHtml(printer.address)}</td><td><span class="status-pill ${statusClass(printer.status)}">${statusLabel(printer.status)}</span></td><td>${printer.jobs}</td><td><div class="table-actions"><button class="table-action" type="button" data-action="toggle-printer" data-id="${escapeHtml(printer.id)}" title="Ubah status printer" aria-label="Ubah status ${escapeHtml(printer.name)}">${icons.check}</button><button class="table-action" type="button" data-action="remove-printer" data-id="${escapeHtml(printer.id)}" title="Hapus printer" aria-label="Hapus ${escapeHtml(printer.name)}">${icons.close}</button></div></td></tr>`).join("");
  return `${heading("Printer", "Kelola printer yang terhubung ke workspace Anda.", `<button class="primary-button" type="button" data-action="add-printer">${icons.plus} Tambah printer</button>`)}
    <div class="table-card"><div class="table-toolbar"><div><strong class="panel-title">Semua printer</strong><span class="panel-subtitle" style="margin-left:8px">${state.printers.length} perangkat terdaftar</span></div><label class="search-box">${icons.search}<input class="table-search" type="search" placeholder="Cari printer..." aria-label="Cari printer"></label></div>
    <div class="table-scroll"><table><thead><tr><th>Nama printer</th><th>Lokasi</th><th>Alamat IP</th><th>Status</th><th>Antrean</th><th></th></tr></thead><tbody>${rows || `<tr><td colspan="6">${emptyState("Printer tidak ditemukan", "Coba kata kunci pencarian lain.")}</td></tr>`}</tbody></table></div>
    <div class="table-footer"><span>Menampilkan ${printers.length} dari ${state.printers.length} printer</span><div class="pagination"><button class="page-number active" type="button" aria-label="Halaman 1">1</button></div></div></div>`;
}

function renderJobs() {
  const tabs = [["all", "Semua"], ["queued", "Menunggu"], ["processing", "Diproses"], ["completed", "Selesai"]];
  const query = state.globalSearch.trim().toLowerCase();
  const jobs = state.jobs.filter((job) => (state.jobFilter === "all" || job.status === state.jobFilter) && `${job.document} ${job.user} ${job.id}`.toLowerCase().includes(query));
  const rows = jobs.map((job) => {
    const printer = printerById(job.printerId);
    return `<tr><td><div class="table-primary"><span class="table-icon">${icons.document}</span><span><strong>${escapeHtml(job.document)}</strong><small class="table-secondary">${escapeHtml(job.id)}</small></span></div></td><td><div class="table-primary"><span class="user-avatar">${escapeHtml(job.initials)}</span><strong>${escapeHtml(job.user)}</strong></div></td><td>${printer ? escapeHtml(printer.name) : "Printer dihapus"}</td><td>${job.pages} hlm · ${job.copies} salinan</td><td>${escapeHtml(job.time)}</td><td><span class="status-pill ${statusClass(job.status)}">${statusLabel(job.status)}</span></td><td><div class="table-actions">${job.status === "queued" ? `<button class="table-action" type="button" data-action="release-job" data-id="${escapeHtml(job.id)}" title="Lepaskan pekerjaan" aria-label="Lepaskan ${escapeHtml(job.document)}">${icons.play}</button>` : ""}${job.status === "queued" || job.status === "processing" ? `<button class="table-action" type="button" data-action="cancel-job" data-id="${escapeHtml(job.id)}" title="Batalkan pekerjaan" aria-label="Batalkan ${escapeHtml(job.document)}">${icons.close}</button>` : ""}</div></td></tr>`;
  }).join("");
  return `${heading("Antrean cetak", "Pantau dan kelola pekerjaan cetak di seluruh printer.", '<button class="secondary-button" type="button" data-action="refresh-jobs">↻ Perbarui antrean</button>')}
    <div class="table-card"><div class="table-toolbar"><div class="filter-tabs">${tabs.map(([key, label]) => `<button class="filter-tab ${state.jobFilter === key ? "active" : ""}" type="button" data-filter="${key}">${label}${key === "queued" ? ` (${state.jobs.filter((job) => job.status === "queued").length})` : ""}</button>`).join("")}</div><label class="search-box">${icons.search}<input class="table-search" type="search" placeholder="Cari pekerjaan..." aria-label="Cari pekerjaan"></label></div>
    <div class="table-scroll"><table><thead><tr><th>Dokumen</th><th>Pengguna</th><th>Printer</th><th>Halaman</th><th>Waktu</th><th>Status</th><th></th></tr></thead><tbody>${rows || `<tr><td colspan="7">${emptyState("Tidak ada pekerjaan", "Belum ada pekerjaan pada kategori ini.")}</td></tr>`}</tbody></table></div>
    <div class="table-footer"><span>Menampilkan ${jobs.length} pekerjaan</span><div class="pagination"><button class="page-number active" type="button" aria-label="Halaman 1">1</button></div></div></div>`;
}

function renderUsers() {
  const query = state.globalSearch.trim().toLowerCase();
  const users = state.users.filter((user) => `${user.name} ${user.email} ${user.role}`.toLowerCase().includes(query));
  const rows = users.map((user) => `<tr><td><div class="table-primary"><span class="user-avatar ${user.color}">${escapeHtml(user.initials)}</span><span><strong>${escapeHtml(user.name)}</strong><small class="table-secondary">${escapeHtml(user.email)}</small></span></div></td><td>${escapeHtml(user.role)}</td><td>${user.jobs}</td><td><span class="status-pill status-active">Aktif</span></td><td><div class="table-actions"><button class="table-action" type="button" data-action="edit-user" data-id="${escapeHtml(user.email)}" title="Info pengguna" aria-label="Info ${escapeHtml(user.name)}">⋯</button></div></td></tr>`).join("");
  return `${heading("Pengguna", "Lihat pengguna yang memiliki akses ke workspace.", '<button class="primary-button" type="button" data-action="invite-user">＋ Undang pengguna</button>')}
    <div class="table-card"><div class="table-toolbar"><div><strong class="panel-title">Semua pengguna</strong><span class="panel-subtitle" style="margin-left:8px">${state.users.length} anggota</span></div><label class="search-box">${icons.search}<input class="table-search" type="search" placeholder="Cari pengguna..." aria-label="Cari pengguna"></label></div>
    <div class="table-scroll"><table><thead><tr><th>Nama pengguna</th><th>Peran</th><th>Pekerjaan cetak</th><th>Status</th><th></th></tr></thead><tbody>${rows || `<tr><td colspan="5">${emptyState("Pengguna tidak ditemukan", "Coba kata kunci pencarian lain.")}</td></tr>`}</tbody></table></div>
    <div class="table-footer"><span>Menampilkan ${users.length} dari ${state.users.length} pengguna</span><div class="pagination"><button class="page-number active" type="button" aria-label="Halaman 1">1</button></div></div></div>`;
}

function renderSettings() {
  const switches = [
    ["Temukan printer secara otomatis", "Izinkan pengguna di jaringan kantor menemukan printer yang tersedia.", true],
    ["Lepas pekerjaan saat pengguna hadir", "Pekerjaan cetak ditahan hingga pengguna mengonfirmasi rilis.", false],
    ["Kirim notifikasi status printer", "Beri tahu administrator ketika printer offline atau butuh perhatian.", true],
    ["Hapus pekerjaan selesai otomatis", "Bersihkan antrean dari pekerjaan yang selesai setelah 7 hari.", true]
  ];
  return `${heading("Pengaturan", "Atur preferensi cetak untuk workspace Anda.")}
    <div class="settings-layout"><aside class="panel settings-nav"><button class="active" type="button">Umum</button><button type="button" data-action="settings-not-ready">Kebijakan cetak</button><button type="button" data-action="settings-not-ready">Notifikasi</button><button type="button" data-action="settings-not-ready">Keamanan</button></aside>
    <section class="panel settings-card"><h2>Preferensi workspace</h2><p class="settings-description">Pengaturan ini berlaku untuk semua printer dan pengguna.</p>${switches.map(([title, detail, enabled], index) => `<div class="setting-row"><div><strong>${title}</strong><small>${detail}</small></div><button class="toggle" type="button" role="switch" aria-checked="${enabled}" aria-label="${title}" data-action="toggle-setting" data-index="${index}"></button></div>`).join("")}<div class="info-banner">${icons.document}<span>Pengaturan ini adalah contoh antarmuka. Fitur penemuan jaringan dan rilis pekerjaan belum terhubung ke layanan cetak.</span></div></section></div>`;
}

function renderHelp() {
  return `${heading("Pusat bantuan", "Panduan singkat untuk memulai dengan Maz-Print.")}
    <div class="help-page-grid"><article class="help-tile"><span class="stat-icon icon-purple">${icons.printer}</span><strong>Menambahkan printer</strong><p>Daftarkan printer berdasarkan nama, lokasi, dan alamat jaringan untuk menampilkannya di workspace.</p></article><article class="help-tile"><span class="stat-icon icon-blue">${icons.users}</span><strong>Mengelola pengguna</strong><p>Tinjau daftar anggota yang memiliki akses ke workspace dan peran mereka.</p></article><article class="help-tile"><span class="stat-icon icon-orange">${icons.document}</span><strong>Mengatur antrean</strong><p>Lihat status pekerjaan, lepaskan pekerjaan menunggu, atau batalkan pekerjaan dari antrean demo.</p></article></div>
    <article class="panel settings-card" style="margin-top:16px"><h2>Tentang versi demo ini</h2><p class="settings-description">Maz-Print adalah prototipe dashboard manajemen cetak. Data disimpan lokal di browser ini. Penemuan printer jaringan, autentikasi pengguna, pengiriman dokumen, dan pencetakan fisik belum tersedia.</p><div class="info-banner">${icons.document}<span>Jangan masukkan dokumen rahasia atau data pribadi ke dalam demo ini. Gunakan hanya data contoh hingga layanan backend dan kontrol keamanan diimplementasikan.</span></div></article>`;
}

function bindPageEvents() {
  const pageSearch = pageContainer.querySelector(".table-search");
  if (pageSearch) {
    pageSearch.value = state.globalSearch;
    pageSearch.addEventListener("input", () => {
      state.globalSearch = pageSearch.value;
      const position = pageSearch.selectionStart;
      render();
      const replacement = pageContainer.querySelector(".table-search");
      replacement.focus();
      replacement.setSelectionRange(position, position);
    });
  }
}

function showToast(message, isError = false) {
  const toast = document.createElement("div");
  toast.className = `toast${isError ? " error" : ""}`;
  toast.innerHTML = `<span class="toast-mark">${isError ? "!" : "✓"}</span><span>${escapeHtml(message)}</span>`;
  toastRegion.appendChild(toast);
  window.setTimeout(() => toast.remove(), 3200);
}

function showModal(title, description, fields, onSubmit, submitLabel = "Simpan") {
  modalRoot.innerHTML = `<form class="modal" id="modal-form"><div class="modal-header"><div><h2>${title}</h2><p>${description}</p></div><button class="modal-close" type="button" data-action="close-modal" aria-label="Tutup">${icons.close}</button></div><div class="modal-body">${fields}<div class="form-error" id="form-error" role="alert"></div></div><div class="modal-footer"><button class="secondary-button" type="button" data-action="close-modal">Batal</button><button class="primary-button" type="submit">${submitLabel}</button></div></form>`;
  modalRoot.querySelector("#modal-form").addEventListener("submit", (event) => {
    event.preventDefault();
    const result = onSubmit(new FormData(event.currentTarget));
    if (result !== false) modalRoot.innerHTML = "";
  });
  modalRoot.querySelector("[data-action='close-modal']").focus();
}

function addPrinterModal() {
  const fields = `<div class="field"><label for="printer-name">Nama printer</label><input id="printer-name" name="name" required maxlength="70" placeholder="Contoh: HP LaserJet Pro M404dn"></div><div class="field"><label for="printer-location">Lokasi</label><input id="printer-location" name="location" required maxlength="70" placeholder="Contoh: Lantai 1 · Ruang Admin"></div><div class="field"><label for="printer-address">Alamat IP</label><input id="printer-address" name="address" required maxlength="45" placeholder="192.168.1.100"></div><div class="field"><label for="printer-type">Jenis printer</label><select id="printer-type" name="type"><option>Monokrom · A4</option><option>Warna · A4</option><option>Warna · A3</option></select></div>`;
  showModal("Tambah printer", "Tambahkan perangkat ke workspace Anda.", fields, (form) => {
    const name = String(form.get("name") || "").trim();
    const location = String(form.get("location") || "").trim();
    const address = String(form.get("address") || "").trim();
    const error = document.getElementById("form-error");
    const validAddress = /^(?:(?:25[0-5]|2[0-4]\d|1\d\d|[1-9]?\d)\.){3}(?:25[0-5]|2[0-4]\d|1\d\d|[1-9]?\d)$/.test(address);
    if (!name || !location || !address) {
      error.textContent = "Lengkapi semua kolom yang wajib diisi.";
      return false;
    }
    if (!validAddress) {
      error.textContent = "Masukkan alamat IPv4 yang valid.";
      return false;
    }
    if (state.printers.some((printer) => printer.address === address)) {
      error.textContent = "Alamat IP tersebut sudah terdaftar.";
      return false;
    }
    state.printers.unshift({
      id: `p-${Date.now()}`, name, location, address,
      type: String(form.get("type")), status: "online", jobs: 0
    });
    saveList("cetakku-printers", state.printers);
    showToast("Printer berhasil ditambahkan.");
    render();
    return true;
  }, "Tambah printer");
}

function inviteUserModal() {
  const fields = `<div class="field"><label for="invite-name">Nama pengguna</label><input id="invite-name" name="name" required maxlength="70" placeholder="Nama lengkap"></div><div class="field"><label for="invite-email">Alamat email</label><input id="invite-email" name="email" type="email" required maxlength="120" placeholder="nama@perusahaan.co.id"></div>`;
  showModal("Undang pengguna", "Tambahkan anggota ke daftar demo workspace.", fields, (form) => {
    const name = String(form.get("name") || "").trim();
    const email = String(form.get("email") || "").trim().toLowerCase();
    const error = document.getElementById("form-error");
    if (!name || !email || !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email)) {
      error.textContent = "Masukkan nama dan alamat email yang valid.";
      return false;
    }
    if (state.users.some((user) => user.email.toLowerCase() === email)) {
      error.textContent = "Pengguna dengan email tersebut sudah ada.";
      return false;
    }
    const initials = name.split(/\s+/).slice(0, 2).map((part) => part[0]).join("").toUpperCase();
    state.users.push({ name, email, role: "Pengguna", initials, color: "blue", status: "active", jobs: 0 });
    saveList("cetakku-users", state.users);
    showToast("Pengguna berhasil ditambahkan.");
    render();
    return true;
  }, "Undang pengguna");
}

function confirmAction(title, message, confirmLabel, action) {
  const fields = `<p style="margin:0;color:#778394;font-size:10px;line-height:1.6">${message}</p>`;
  showModal(title, "Tindakan ini hanya mengubah data demo di browser.", fields, () => {
    action();
    return true;
  }, confirmLabel);
}

function handleAction(button) {
  const { action, id } = button.dataset;
  if (action === "add-printer") return addPrinterModal();
  if (action === "invite-user") return inviteUserModal();
  if (action === "close-modal") return (modalRoot.innerHTML = "");
  if (action === "remove-printer") {
    const printer = printerById(id);
    if (!printer) return;
    return confirmAction("Hapus printer?", `${printer.name} akan dihapus dari daftar demo. Pekerjaan terkait tetap ada di antrean.`, "Hapus printer", () => {
      state.printers = state.printers.filter((item) => item.id !== id);
      saveList("cetakku-printers", state.printers);
      showToast("Printer berhasil dihapus.");
      render();
    });
  }
  if (action === "toggle-printer") {
    const printer = printerById(id);
    if (!printer) return;
    printer.status = printer.status === "online" ? "offline" : "online";
    saveList("cetakku-printers", state.printers);
    showToast(`Status demo ${printer.name} diubah menjadi ${statusLabel(printer.status)}.`);
    return render();
  }
  if (action === "release-job") {
    const job = state.jobs.find((item) => item.id === id);
    if (!job) return;
    if (printerById(job.printerId)?.status === "offline") {
      showToast("Printer sedang offline. Pekerjaan belum bisa dilepas.", true);
      return;
    }
    job.status = "processing";
    saveList("cetakku-jobs", state.jobs);
    showToast("Pekerjaan dipindahkan ke status diproses (demo).");
    return render();
  }
  if (action === "cancel-job") {
    const job = state.jobs.find((item) => item.id === id);
    if (!job) return;
    return confirmAction("Batalkan pekerjaan?", `${job.document} akan dihapus dari antrean aktif.`, "Batalkan pekerjaan", () => {
      state.jobs = state.jobs.filter((item) => item.id !== id);
      saveList("maz_print-jobs", state.jobs);
      showToast("Pekerjaan dibatalkan.");
      render();
    });
  }
  if (action === "refresh-jobs") {
    showToast("Antrean demo sudah diperbarui.");
    return;
  }
  if (action === "toggle-setting") {
    button.setAttribute("aria-checked", button.getAttribute("aria-checked") !== "true");
    return showToast("Preferensi demo diperbarui.");
  }
  if (action === "settings-not-ready") return showToast("Bagian ini belum tersedia di versi demo.");
  if (action === "edit-user") {
    const user = state.users.find((item) => item.email === id);
    if (user) showToast(`${user.name} · ${user.role} · ${user.jobs} pekerjaan cetak.`);
  }
}

document.addEventListener("click", (event) => {
  const target = event.target.closest("[data-page], [data-action], [data-filter]");
  if (!target) {
    if (event.target === modalRoot) modalRoot.innerHTML = "";
    return;
  }
  if (target.dataset.page) {
    event.preventDefault();
    return setPage(target.dataset.page);
  }
  if (target.dataset.filter) {
    state.jobFilter = target.dataset.filter;
    return render();
  }
  if (target.dataset.action) return handleAction(target);
});

document.getElementById("global-search").addEventListener("input", (event) => {
  state.globalSearch = event.target.value;
  if (["printers", "jobs", "users"].includes(state.page)) render();
});

document.getElementById("global-search").addEventListener("keydown", (event) => {
  if (event.key === "Escape") {
    event.target.value = "";
    state.globalSearch = "";
    render();
  }
});

document.getElementById("mobile-menu").addEventListener("click", () => {
  document.getElementById("sidebar").classList.toggle("open");
});

document.addEventListener("keydown", (event) => {
  if (event.key === "Escape" && modalRoot.innerHTML) modalRoot.innerHTML = "";
  if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === "k") {
    event.preventDefault();
    document.getElementById("global-search").focus();
  }
});

render();
