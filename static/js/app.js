(() => {
  const map = L.map("map", { zoomControl: true }).setView([46.6, 2.5], 6);

  L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
    attribution: "© OpenStreetMap",
    maxZoom: 19,
  }).addTo(map);

  const cluster = L.markerClusterGroup({ showCoverageOnHover: false });
  map.addLayer(cluster);

  const icon = L.divIcon({
    className: "",
    html: '<div style="width:14px;height:14px;border-radius:50%;background:#7a5a24;border:2px solid #fff;box-shadow:0 0 0 1px rgba(0,0,0,.3);"></div>',
    iconSize: [14, 14],
    iconAnchor: [7, 7],
  });

  const $ = (s) => document.querySelector(s);
  const listEl = $("#list");
  const countEl = $("#count");
  const qEl = $("#f-q");
  const regionEl = $("#f-region");
  const nositeEl = $("#f-nosite");
  const viewList = $("#view-list");
  const viewMap = $("#view-map");
  const mapEl = $("#map");

  function escapeHtml(s) {
    return String(s ?? "").replace(/[&<>"']/g, (c) => ({
      "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
    }[c]));
  }

  function renderCard(c) {
    const phone = c.phone ? `<div>☎ <b>${escapeHtml(c.phone)}</b></div>` : "";
    const city = [c.postal_code, c.city].filter(Boolean).join(" ");
    return `
      <div class="card">
        <div class="thumb">✦</div>
        <div class="info">
          <div class="name">${escapeHtml(c.name)}</div>
          <div class="meta">
            ${city ? `<div>📍 ${escapeHtml(city)}</div>` : ""}
            ${phone}
            ${c.region ? `<div>${escapeHtml(c.region)}</div>` : ""}
          </div>
        </div>
        <button class="btn" data-lat="${c.latitude ?? ""}" data-lon="${c.longitude ?? ""}">Voir</button>
      </div>`;
  }

  function renderPopup(c) {
    const phone = c.phone ? `<div class="popup-phone">☎ ${escapeHtml(c.phone)}</div>` : "";
    const city = [c.postal_code, c.city].filter(Boolean).join(" ");
    return `
      <div class="popup-name">${escapeHtml(c.name)}</div>
      <div class="popup-meta">
        ${city ? `<div>${escapeHtml(city)}</div>` : ""}
        ${c.address ? `<div>${escapeHtml(c.address)}</div>` : ""}
        ${phone}
      </div>`;
  }

  async function loadRegions() {
    const r = await fetch("/api/regions").then((x) => x.json());
    r.forEach((name) => {
      const opt = document.createElement("option");
      opt.value = name;
      opt.textContent = name;
      regionEl.appendChild(opt);
    });
  }

  async function refresh() {
    const params = new URLSearchParams({
      q: qEl.value,
      region: regionEl.value,
      no_site: nositeEl.value,
    });
    const { count, companies } = await fetch(`/api/companies?${params}`).then((x) => x.json());
    countEl.textContent = count;

    listEl.innerHTML = companies.map(renderCard).join("") || '<div style="padding:40px;text-align:center;color:#888">Aucun résultat — lancez le scraper.</div>';
    listEl.querySelectorAll("button.btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        const lat = parseFloat(btn.dataset.lat), lon = parseFloat(btn.dataset.lon);
        if (!Number.isNaN(lat) && !Number.isNaN(lon)) map.flyTo([lat, lon], 14);
      });
    });

    cluster.clearLayers();
    const markers = [];
    for (const c of companies) {
      if (c.latitude == null || c.longitude == null) continue;
      const m = L.marker([c.latitude, c.longitude], { icon }).bindPopup(renderPopup(c));
      markers.push(m);
    }
    cluster.addLayers(markers);
  }

  viewList.addEventListener("click", () => {
    viewList.classList.add("active"); viewMap.classList.remove("active");
    mapEl.style.display = "none";
    document.querySelector(".content").style.gridTemplateColumns = "1fr";
  });
  viewMap.addEventListener("click", () => {
    viewMap.classList.add("active"); viewList.classList.remove("active");
    mapEl.style.display = "";
    document.querySelector(".content").style.gridTemplateColumns = "380px 1fr";
    setTimeout(() => map.invalidateSize(), 50);
  });

  let t;
  qEl.addEventListener("input", () => { clearTimeout(t); t = setTimeout(refresh, 250); });
  regionEl.addEventListener("change", refresh);
  nositeEl.addEventListener("change", refresh);
  $("#reset").addEventListener("click", () => {
    qEl.value = ""; regionEl.value = ""; nositeEl.value = "1"; refresh();
  });

  loadRegions().then(refresh);
})();
