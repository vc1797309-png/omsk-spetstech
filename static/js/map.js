(() => {
  const container = document.querySelector("#omsk-map");
  if (!container) return;

  let data;
  try {
    data = JSON.parse(container.dataset.mapData || "{}");
  } catch {
    container.textContent = "Не удалось загрузить список техники.";
    return;
  }

  const center = data.center || {
    lat: Number(container.dataset.centerLat) || 54.9893,
    lon: Number(container.dataset.centerLon) || 73.3682,
  };
  const points = (Array.isArray(data.vehicles) ? data.vehicles : [])
    .filter((point) => Number.isFinite(Number(point.lat)) && Number.isFinite(Number(point.lon)))
    .map((point) => ({ ...point, id: String(point.id) }));
  const list = document.querySelector("[data-map-vehicle-list]");
  const listItems = [...(list?.querySelectorAll("[data-map-vehicle]") || [])];
  const count = document.querySelector(".map-list-count");
  const filterButtons = [...document.querySelectorAll("[data-district-filter]")];
  const basePath = container.dataset.basePath || "";
  const markers = new Map();
  let activeDistrict = "";
  let mapInstance = null;

  const escapeHtml = (value) =>
    String(value ?? "")
      .replaceAll("&", "&amp;")
      .replaceAll("<", "&lt;")
      .replaceAll(">", "&gt;")
      .replaceAll('"', "&quot;")
      .replaceAll("'", "&#39;");

  const isFree = (point) => point.status === "free";

  function orderUrl(point) {
    if (point.order_url) return point.order_url;
    return `${basePath}/orders/new?category=${encodeURIComponent(point.category || "")}`;
  }

  function popupContent(point) {
    const status = isFree(point) ? "Свободен" : point.status === "busy" ? "На объекте" : "На обслуживании";
    const statusClass = isFree(point) ? "map-popup-status-free" : "map-popup-status-busy";
    return `<div class="map-popup-content"><strong>${escapeHtml(point.title || point.category)}</strong><span>${escapeHtml(point.district || "Омск")}</span><div class="map-popup-price">${Number(point.price_per_hour || 0).toLocaleString("ru-RU")} ₽ <small>/ час</small></div><span class="${statusClass}">${status}</span><a href="${escapeHtml(orderUrl(point))}">Заказать технику <b>→</b></a></div>`;
  }

  function setSelected(id) {
    listItems.forEach((item) => {
      item.classList.toggle("is-selected", item.dataset.mapVehicle === id);
    });
  }

  function matchesDistrict(point) {
    return !activeDistrict || point.district === activeDistrict;
  }

  function applyFilter() {
    let visibleCount = 0;
    listItems.forEach((item) => {
      const visible = !activeDistrict || item.dataset.district === activeDistrict;
      item.hidden = !visible;
      if (visible) visibleCount += 1;
    });
    if (count) count.textContent = String(visibleCount);
    filterButtons.forEach((button) => {
      const active = button.dataset.districtFilter === activeDistrict;
      button.classList.toggle("is-active", active);
      button.setAttribute("aria-pressed", String(active));
    });

    markers.forEach(({ point, marker, added }) => {
      const visible = matchesDistrict(point);
      if (window.L && marker) {
        if (visible && !added.value) {
          marker.addTo(mapInstance);
          added.value = true;
        } else if (!visible && added.value) {
          marker.remove();
          added.value = false;
        }
      } else if (window.ymaps && marker) {
        if (visible && !added.value) {
          mapInstance.geoObjects.add(marker);
          added.value = true;
        } else if (!visible && added.value) {
          mapInstance.geoObjects.remove(marker);
          added.value = false;
        }
      }
    });
  }

  function focusPoint(id) {
    const entry = markers.get(id);
    if (!entry || !mapInstance) return;
    const { point, marker } = entry;
    setSelected(id);

    if (window.L) {
      mapInstance.flyTo([Number(point.lat), Number(point.lon)], 14, { duration: 0.65 });
      marker.openPopup();
    } else if (window.ymaps) {
      mapInstance.setCenter([Number(point.lat), Number(point.lon)], 14, { duration: 250 });
      marker.balloon.open();
    }
  }

  filterButtons.forEach((button) => {
    button.addEventListener("click", () => {
      activeDistrict = button.dataset.districtFilter || "";
      applyFilter();
    });
  });

  listItems.forEach((item) => {
    item.addEventListener("click", () => focusPoint(item.dataset.mapVehicle));
  });

  function showFallback() {
    container.replaceChildren();
    const fallback = document.createElement("div");
    fallback.className = "map-fallback";
    fallback.innerHTML = `<strong>Карта временно недоступна</strong><span>Координаты техники указаны как демонстрационный пример для Омска.</span>`;
    container.append(fallback);
  }

  function renderLeaflet() {
    if (!window.L) {
      showFallback();
      return;
    }
    container.replaceChildren();
    mapInstance = window.L.map(container, { scrollWheelZoom: false }).setView(
      [Number(center.lat), Number(center.lon)],
      11,
    );
    window.L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
      maxZoom: 19,
      attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>',
    }).addTo(mapInstance);

    points.forEach((point) => {
      const marker = window.L.circleMarker([Number(point.lat), Number(point.lon)], {
        radius: 9,
        color: isFree(point) ? "#17352f" : "#a95b31",
        weight: 3,
        fillColor: isFree(point) ? "#4d9777" : "#e89152",
        fillOpacity: 0.96,
      }).bindPopup(popupContent(point), { className: "omsk-map-popup" });
      const added = { value: true };
      marker.addTo(mapInstance);
      marker.on("click", () => setSelected(point.id));
      markers.set(point.id, { point, marker, added });
    });
    applyFilter();
    window.setTimeout(() => mapInstance.invalidateSize(), 140);
  }

  function renderYandex() {
    if (!window.ymaps) {
      renderLeaflet();
      return;
    }
    window.ymaps.ready(() => {
      container.replaceChildren();
      mapInstance = new window.ymaps.Map(container, {
        center: [Number(center.lat), Number(center.lon)],
        zoom: 11,
        controls: ["zoomControl", "typeSelector"],
      });
      points.forEach((point) => {
        const marker = new window.ymaps.Placemark(
          [Number(point.lat), Number(point.lon)],
          { balloonContent: popupContent(point), hintContent: point.title || point.category },
          {
            preset: isFree(point) ? "islands#darkGreenCircleDotIcon" : "islands#orangeCircleDotIcon",
          },
        );
        const added = { value: true };
        mapInstance.geoObjects.add(marker);
        marker.events.add("click", () => setSelected(point.id));
        markers.set(point.id, { point, marker, added });
      });
      applyFilter();
    });
  }

  function initialize() {
    if (window.ymaps) renderYandex();
    else if (window.L) renderLeaflet();
    else showFallback();
  }

  if (window.ymaps || window.L) initialize();
  else window.addEventListener("load", initialize, { once: true });
})();
