/**
 * Kocaeli Haber İzleme Sistemi - Frontend App
 * Google Maps + Leaflet (fallback) entegrasyonu
 */

// ============ GLOBALS ============
let map = null;
let markers = [];
let markerNewsMap = []; // maps marker index -> filteredNews index
let allNews = [];
let filteredNews = [];
let activeInfoWindow = null;
let useLeaflet = false;
let usedCoords = new Set();

// Category colors & icons
const CATEGORY_CONFIG = {
    "Trafik Kazası": { color: "#e11d48", icon: "🚗", label: "T" },
    "Yangın": { color: "#ea580c", icon: "🔥", label: "Y" },
    "Elektrik Kesintisi": { color: "#ca8a04", icon: "⚡", label: "E" },
    "Hırsızlık": { color: "#7c3aed", icon: "🔒", label: "H" },
    "Kültürel Etkinlikler": { color: "#16a34a", icon: "🎭", label: "K" },
};

// Kocaeli center
const KOCAELI_CENTER = { lat: 40.7654, lng: 29.9408 };
const DEFAULT_ZOOM = 11;

// ============ MAP INITIALIZATION ============
function initMap() {
    useLeaflet = window.USE_LEAFLET || false;
    if (useLeaflet) {
        initLeafletMap();
    } else {
        initGoogleMap();
    }
    // İlk yükleme: TÜM haberleri çek (tarih filtresi olmadan)
    loadAllNews();
}

function initGoogleMap() {
    map = new google.maps.Map(document.getElementById("map"), {
        center: KOCAELI_CENTER,
        zoom: DEFAULT_ZOOM,
        styles: getMapStyles(),
        mapTypeControl: true,
        mapTypeControlOptions: { position: google.maps.ControlPosition.TOP_RIGHT },
        fullscreenControl: true,
        streetViewControl: false,
        zoomControl: true,
        zoomControlOptions: { position: google.maps.ControlPosition.RIGHT_CENTER },
    });
}

function initLeafletMap() {
    map = L.map("map", {
        center: [KOCAELI_CENTER.lat, KOCAELI_CENTER.lng],
        zoom: DEFAULT_ZOOM,
        zoomControl: true,
    });
    L.tileLayer("https://{s}.basemaps.cartocdn.com/rastertiles/voyager/{z}/{x}/{y}{r}.png", {
        attribution: '&copy; <a href="https://carto.com/">CARTO</a>',
        maxZoom: 19,
    }).addTo(map);
}

// ============ DATA LOADING ============
async function loadAllNews() {
    try {
        // District filtresi varsa server'a gönder, tarih filtresi client-side
        const params = {};
        const district = document.getElementById("district-filter").value;
        if (district) params.district = district;

        const queryString = new URLSearchParams(params).toString();
        const response = await fetch(`/api/news/all?${queryString}`);
        const data = await response.json();

        allNews = data.news || [];
        applyAllFilters();
    } catch (error) {
        console.error("Haber yükleme hatası:", error);
    }
}

async function loadStats() {
    try {
        const response = await fetch("/api/news/stats");
        const data = await response.json();
        // Stats are now updated via updateCounts()
    } catch (error) {
        console.error("İstatistik hatası:", error);
    }
}

// ============ FILTERING ============
function applyAllFilters() {
    /**
     * Tüm filtreleri CLIENT-SIDE uygula:
     * 1. Kategori checkbox'ları
     * 2. Tarih aralığı
     * 3. İlçe (zaten server-side filtrelenmiş olabilir)
     * Harita yeniden yüklenmeden filtre uygulanır.
     */
    let result = [...allNews];

    // 1. Kategori filtresi
    const checkboxes = document.querySelectorAll("#category-filters input[type=checkbox]");
    const selectedCats = new Set();
    checkboxes.forEach(cb => {
        if (cb.checked) selectedCats.add(cb.value);
    });
    if (selectedCats.size > 0 && selectedCats.size < checkboxes.length) {
        result = result.filter(n => selectedCats.has(n.category));
    } else if (selectedCats.size === 0) {
        result = [];
    }

    // 2. Tarih filtresi (client-side)
    const startDate = document.getElementById("start-date").value;
    const endDate = document.getElementById("end-date").value;
    if (startDate) {
        const startMs = new Date(startDate).getTime();
        result = result.filter(n => {
            if (!n.published_date) return true;
            const newsDate = new Date(n.published_date).getTime();
            return newsDate >= startMs;
        });
    }
    if (endDate) {
        const endMs = new Date(endDate).getTime() + 86400000; // +1 gün (inclusive)
        result = result.filter(n => {
            if (!n.published_date) return true;
            const newsDate = new Date(n.published_date).getTime();
            return newsDate <= endMs;
        });
    }

    filteredNews = result;
    updateMarkers();
    updateNewsList();
    updateCounts();
}

function applyFilters() {
    /**
     * Filtre değişikliklerinde çağrılır.
     * İlçe değiştiğinde server'dan yeniden çek.
     * Kategori/tarih değişikliği client-side.
     */
    const district = document.getElementById("district-filter").value;

    // İlçe filtresi server-side, bu değiştiğinde yeniden fetch
    loadAllNews();
}

function resetFilters() {
    document.querySelectorAll("#category-filters input[type=checkbox]").forEach(cb => cb.checked = true);
    document.getElementById("district-filter").value = "";
    document.getElementById("start-date").value = "";
    document.getElementById("end-date").value = "";
    document.querySelectorAll(".quick-date-buttons .btn").forEach(b => b.classList.remove("active"));
    loadAllNews();
}

function setDateRange(days, btn) {
    const end = new Date();
    const start = new Date();
    start.setDate(start.getDate() - days);
    document.getElementById("start-date").value = formatDate(start);
    document.getElementById("end-date").value = formatDate(end);
    document.querySelectorAll(".quick-date-buttons .btn").forEach(b => b.classList.remove("active"));
    if (btn) btn.classList.add("active");
    // Client-side tarih filtresi — anında güncellenir
    applyAllFilters();
}

function formatDate(date) {
    const y = date.getFullYear();
    const m = String(date.getMonth() + 1).padStart(2, "0");
    const d = String(date.getDate()).padStart(2, "0");
    return `${y}-${m}-${d}`;
}

// ============ MARKERS ============
function updateMarkers() {
    clearMarkers();
    markerNewsMap = [];
    let markerIdx = 0;
    filteredNews.forEach((news, index) => {
        if (news.lat && news.lng) {
            addMarker(news, index, markerIdx);
            markerNewsMap.push(index);
            markerIdx++;
        }
    });
}

function clearMarkers() {
    markers.forEach(m => {
        if (useLeaflet) { map.removeLayer(m); }
        else { m.setMap(null); }
    });
    markers = [];
    markerNewsMap = [];
    usedCoords.clear();
    if (activeInfoWindow) {
        if (!useLeaflet) activeInfoWindow.close();
        activeInfoWindow = null;
    }
}

function getJitteredCoord(lat, lng) {
    let key = `${lat.toFixed(5)},${lng.toFixed(5)}`;
    let newLat = lat;
    let newLng = lng;
    let attempts = 0;

    while (usedCoords.has(key) && attempts < 50) {
        const angle = attempts * 0.5;
        const radius = 0.0003 + (attempts * 0.0001);
        newLat = lat + Math.cos(angle) * radius;
        newLng = lng + Math.sin(angle) * radius;
        key = `${newLat.toFixed(5)},${newLng.toFixed(5)}`;
        attempts++;
    }

    usedCoords.add(key);
    return { lat: newLat, lng: newLng };
}

function addMarker(news, newsIndex, markerIdx) {
    const config = CATEGORY_CONFIG[news.category] || { color: "#ec4899", icon: "📰", label: "?" };
    if (useLeaflet) {
        addLeafletMarker(news, config, newsIndex);
    } else {
        addGoogleMarker(news, config, newsIndex);
    }
}

function createMarkerSVG(color, emoji) {
    // Create a pin-shaped SVG with emoji inside
    const svg = `
        <svg xmlns="http://www.w3.org/2000/svg" width="40" height="48" viewBox="0 0 40 48">
            <defs>
                <filter id="shadow" x="-20%" y="-10%" width="140%" height="130%">
                    <feDropShadow dx="0" dy="2" stdDeviation="2" flood-color="#000" flood-opacity="0.3"/>
                </filter>
            </defs>
            <path d="M20 47 C20 47 2 28 2 18 C2 8 10 1 20 1 C30 1 38 8 38 18 C38 28 20 47 20 47Z"
                  fill="${color}" stroke="white" stroke-width="2" filter="url(#shadow)"/>
            <circle cx="20" cy="18" r="11" fill="white" opacity="0.25"/>
            <text x="20" y="23" text-anchor="middle" font-size="16">${emoji}</text>
        </svg>`;
    return 'data:image/svg+xml;charset=UTF-8,' + encodeURIComponent(svg);
}

function addGoogleMarker(news, config, newsIndex) {
    const pos = getJitteredCoord(news.lat, news.lng);
    const marker = new google.maps.Marker({
        position: pos,
        map: map,
        title: news.title,
        icon: {
            url: createMarkerSVG(config.color, config.icon),
            scaledSize: new google.maps.Size(36, 43),
            anchor: new google.maps.Point(18, 43),
        },
        animation: google.maps.Animation.DROP,
    });

    const infoWindow = new google.maps.InfoWindow({
        content: buildInfoWindowContent(news),
    });

    marker.addListener("click", () => {
        if (activeInfoWindow) activeInfoWindow.close();
        infoWindow.open(map, marker);
        activeInfoWindow = infoWindow;
        highlightNewsCard(newsIndex);
    });

    markers.push(marker);
}

function addLeafletMarker(news, config, newsIndex) {
    const icon = L.divIcon({
        className: "custom-marker",
        html: `<div style="
            width: 32px; height: 32px;
            background: ${config.color};
            border: 2.5px solid white;
            border-radius: 50%;
            display: flex; align-items: center; justify-content: center;
            font-size: 15px;
            box-shadow: 0 2px 8px rgba(0,0,0,0.3);
            cursor: pointer;
        ">${config.icon}</div>`,
        iconSize: [32, 32],
        iconAnchor: [16, 16],
    });

    const pos = getJitteredCoord(news.lat, news.lng);
    const marker = L.marker([pos.lat, pos.lng], { icon: icon })
        .addTo(map)
        .bindPopup(buildInfoWindowContent(news), {
            maxWidth: 320,
            className: "custom-popup",
        });

    marker.on("click", () => highlightNewsCard(newsIndex));
    markers.push(marker);
}

function buildInfoWindowContent(news) {
    const config = CATEGORY_CONFIG[news.category] || { color: "#ec4899", icon: "📰" };

    // Sources section
    let sourcesHTML = "";
    if (news.sources && news.sources.length > 1) {
        const sourceLinks = news.sources.map(s =>
            `<a class="source-link" href="${escapeHtml(s.url)}" target="_blank" rel="noopener noreferrer">
                <span class="source-tag">${escapeHtml(s.source_name)}</span>
            </a>`
        ).join("");
        sourcesHTML = `
            <div class="info-window-sources">
                <div class="source-label">Kaynaklar (${news.sources.length}):</div>
                <div class="source-list">${sourceLinks}</div>
            </div>
        `;
    }

    const primaryUrl = news.url || (news.all_urls && news.all_urls[0]) || "#";

    return `
        <div class="info-window">
            <div class="info-window-category" style="background: ${config.color}18; color: ${config.color}; border: 1px solid ${config.color}30;">
                ${config.icon} ${news.category || "Diğer"}
            </div>
            <div class="info-window-title">${escapeHtml(news.title)}</div>
            <div class="info-window-details">
                <div class="detail-row">📅 <strong>Tarih:</strong> ${news.published_date || "Bilinmiyor"}</div>
                <div class="detail-row">📍 <strong>Konum:</strong> ${escapeHtml(news.district || "")}${news.neighborhood ? ", " + escapeHtml(news.neighborhood) : ""}</div>
                <div class="detail-row">📰 <strong>Kaynak:</strong> ${escapeHtml(news.source_name || "Bilinmiyor")}</div>
            </div>
            ${sourcesHTML}
            <a class="btn-link" href="${escapeHtml(primaryUrl)}" target="_blank" rel="noopener noreferrer">
                🔗 Habere Git
            </a>
        </div>
    `;
}

// ============ NEWS LIST ============
function updateNewsList() {
    const container = document.getElementById("news-list");

    if (!filteredNews || filteredNews.length === 0) {
        container.innerHTML = `
            <div class="empty-state">
                <div class="empty-icon">📰</div>
                <p><strong>Haber bulunamadı</strong></p>
                <p>"Haberleri Çek" butonuna tıklayın</p>
            </div>
        `;
        return;
    }

    container.innerHTML = filteredNews.map((news, index) => {
        const config = CATEGORY_CONFIG[news.category] || { color: "#ec4899", icon: "📰" };
        const hasLocation = news.lat && news.lng;
        return `
        <div class="news-card ${!hasLocation ? 'no-location' : ''}" data-category="${escapeHtml(news.category || '')}" data-index="${index}"
             onclick="focusOnNews(${index})">
            <div class="news-card-header">
                <div class="news-card-title">${escapeHtml(news.title)}</div>
                <span class="news-card-badge" style="background: ${config.color}12; color: ${config.color}; border: 1px solid ${config.color}25;">
                    ${config.icon} ${escapeHtml(news.category || "Diğer")}
                </span>
            </div>
            <div class="news-card-meta">
                <span>📅 ${news.published_date || "Tarih yok"}</span>
                <span>📍 ${escapeHtml(news.district || "Konum yok")}</span>
                <span>📰 ${escapeHtml(news.source_name || "")}${news.sources && news.sources.length > 1 ? ` (+${news.sources.length - 1})` : ''}</span>
            </div>
        </div>
    `}).join("");
}

function updateCounts() {
    const count = filteredNews ? filteredNews.length : 0;
    const mapCount = filteredNews ? filteredNews.filter(n => n.lat && n.lng).length : 0;
    document.getElementById("filtered-count").textContent = count;
    document.getElementById("total-news-count").textContent = allNews.length;
    document.getElementById("map-news-count").textContent = mapCount;
    const badge = document.getElementById("news-badge");
    if (badge) badge.textContent = count;
}

function focusOnNews(index) {
    const news = filteredNews[index];
    if (!news) return;

    if (!news.lat || !news.lng) {
        // No location — just highlight the card
        highlightNewsCard(index);
        return;
    }

    // Find which marker corresponds to this news index
    const markerIdx = markerNewsMap.indexOf(index);

    if (useLeaflet) {
        map.setView([news.lat, news.lng], 14);
        if (markerIdx >= 0 && markers[markerIdx]) markers[markerIdx].openPopup();
    } else {
        map.setCenter({ lat: news.lat, lng: news.lng });
        map.setZoom(14);
        if (markerIdx >= 0 && markers[markerIdx]) google.maps.event.trigger(markers[markerIdx], "click");
    }
    highlightNewsCard(index);
}

function highlightNewsCard(index) {
    document.querySelectorAll(".news-card.active").forEach(el => el.classList.remove("active"));
    const card = document.querySelector(`.news-card[data-index="${index}"]`);
    if (card) {
        card.classList.add("active");
        card.scrollIntoView({ behavior: "smooth", block: "nearest" });
    }
}

// ============ SCRAPING ============
async function triggerScrape() {
    const btn = document.getElementById("btn-scrape");
    const banner = document.getElementById("scraping-banner");
    const msg = document.getElementById("scraping-message");

    btn.disabled = true;
    document.getElementById("btn-clear-scrape").disabled = true;
    banner.classList.remove("hidden");
    msg.textContent = "Haberler çekiliyor... Bu işlem birkaç dakika sürebilir.";

    try {
        const days = document.getElementById("scrape-days").value || 3;
        const response = await fetch(`/api/scrape?days=${days}`, { method: "POST" });
        const data = await response.json();

        if (data.status === "already_running") {
            msg.textContent = "Scraping zaten devam ediyor...";
        } else {
            msg.textContent = "Scraping başlatıldı, haberler çekiliyor...";
        }
        pollScrapeStatus();
    } catch (error) {
        msg.textContent = "Hata: Scraping başlatılamadı.";
        btn.disabled = false;
        document.getElementById("btn-clear-scrape").disabled = false;
        setTimeout(() => banner.classList.add("hidden"), 3000);
    }
}

async function clearAndScrape() {
    const btn = document.getElementById("btn-clear-scrape");
    const banner = document.getElementById("scraping-banner");
    const msg = document.getElementById("scraping-message");

    if (!confirm("Veritabanındaki tüm haberler silinecek ve yeniden çekilecek. Devam etmek istiyor musunuz?")) {
        return;
    }

    btn.disabled = true;
    document.getElementById("btn-scrape").disabled = true;
    banner.classList.remove("hidden");
    msg.textContent = "Veritabanı temizleniyor ve haberler yeniden çekiliyor...";

    try {
        const days = document.getElementById("scrape-days").value || 3;
        const response = await fetch(`/api/clear-and-scrape?days=${days}`, { method: "POST" });
        const data = await response.json();

        if (data.status === "already_running") {
            msg.textContent = "Scraping zaten devam ediyor...";
        } else {
            msg.textContent = data.message || "Yeniden çekiliyor...";
        }
        pollScrapeStatus();
    } catch (error) {
        msg.textContent = "Hata: İşlem başlatılamadı.";
        btn.disabled = false;
        document.getElementById("btn-scrape").disabled = false;
        setTimeout(() => banner.classList.add("hidden"), 3000);
    }
}

async function pollScrapeStatus() {
    const btn = document.getElementById("btn-scrape");
    const btnClear = document.getElementById("btn-clear-scrape");
    const banner = document.getElementById("scraping-banner");
    const msg = document.getElementById("scraping-message");

    const poll = setInterval(async () => {
        try {
            const response = await fetch("/api/scrape/status");
            const data = await response.json();
            msg.textContent = data.message || "İşleniyor...";

            if (!data.running) {
                clearInterval(poll);
                btn.disabled = false;
                btnClear.disabled = false;
                await loadAllNews();
                setTimeout(() => banner.classList.add("hidden"), 5000);
            }
        } catch (error) {
            clearInterval(poll);
            btn.disabled = false;
            btnClear.disabled = false;
            msg.textContent = "Durum kontrol edilemedi.";
            setTimeout(() => banner.classList.add("hidden"), 3000);
        }
    }, 2000);
}

// ============ UTILITIES ============
function escapeHtml(text) {
    if (!text) return "";
    const div = document.createElement("div");
    div.textContent = text;
    return div.innerHTML;
}

// ============ MAP STYLES (Soft Light Theme) ============
function getMapStyles() {
    return [
        { elementType: "geometry", stylers: [{ color: "#f5f5f5" }] },
        { elementType: "labels.text.fill", stylers: [{ color: "#6b21a8" }] },
        { elementType: "labels.text.stroke", stylers: [{ color: "#ffffff" }] },
        { featureType: "administrative", elementType: "geometry.stroke", stylers: [{ color: "#e9d5ff" }] },
        { featureType: "landscape.man_made", elementType: "geometry.fill", stylers: [{ color: "#fce7f3" }] },
        { featureType: "landscape.natural", elementType: "geometry.fill", stylers: [{ color: "#f0fdf4" }] },
        { featureType: "poi", elementType: "geometry.fill", stylers: [{ color: "#e8f5e9" }] },
        { featureType: "poi", elementType: "labels.text.fill", stylers: [{ color: "#7c3aed" }] },
        { featureType: "poi.park", elementType: "geometry.fill", stylers: [{ color: "#dcfce7" }] },
        { featureType: "road", elementType: "geometry.fill", stylers: [{ color: "#ffffff" }] },
        { featureType: "road", elementType: "geometry.stroke", stylers: [{ color: "#fce7f3" }] },
        { featureType: "road", elementType: "labels.text.fill", stylers: [{ color: "#831843" }] },
        { featureType: "road.highway", elementType: "geometry.fill", stylers: [{ color: "#fbcfe8" }] },
        { featureType: "road.highway", elementType: "geometry.stroke", stylers: [{ color: "#f9a8d4" }] },
        { featureType: "transit", elementType: "labels.text.fill", stylers: [{ color: "#9d174d" }] },
        { featureType: "water", elementType: "geometry.fill", stylers: [{ color: "#dbeafe" }] },
        { featureType: "water", elementType: "labels.text.fill", stylers: [{ color: "#3b82f6" }] },
    ];
}

// ============ INITIALIZATION ============
// Sayfa yüklendiğinde tarih filtresi boş bırak — TÜM haberler gösterilsin
// Kullanıcı isterse tarih butonlarıyla filtreler
document.addEventListener("DOMContentLoaded", () => {
    // Tarih filtresi boş — tüm haberler gösterilir
    document.getElementById("start-date").value = "";
    document.getElementById("end-date").value = "";
});
