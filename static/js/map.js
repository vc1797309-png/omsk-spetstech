(() => {
  const container = document.querySelector("#omsk-map");
  if (!container) return;

  let data;
  try {
    data = JSON.parse(container.dataset.mapData || "{}");
  } catch {
    return;
  }

  const center = data.center || {
    lat: Number(container.dataset.centerLat) || 54.9893,
    lon: Number(container.dataset.centerLon) || 73.3682,
  };
  const vehicles = Array.isArray(data.vehicles) ? data.vehicles : [];
  const orders = Array.isArray(data.orders) ? data.orders : [];
  const points = [
    ...vehicles.map((item) => ({ ...item, kind: "Техника" })),
    ...orders.map((item) => ({ ...item, kind: "Заявка" })),
  ].filter((item) => Number.isFinite(Number(item.lat)) && Number.isFinite(Number(item.lon)));

  const escapeHtml = (value) =>
    String(value ?? "")
      .replaceAll("&", "&amp;")
      .replaceAll("<", "&lt;")
      .replaceAll(">", "&gt;")
      .replaceAll('"', "&quot;")
      .replaceAll("'", "&#39;");

  function contentFor(point) {
    const title = point.title || point.category || point.kind;
    const detail = point.address || point.district || "Омск";
    return `<strong>${escapeHtml(title)}</strong><br><span>${escapeHtml(point.kind)} · ${escapeHtml(detail)}</span>`;
  }

  function showFallback() {
    const notice = document.createElement("p");
    notice.className = "map-loading";
    notice.setAttribute("role", "status");
    notice.textContent = "Интерактивная карта временно недоступна. Центр карты: Омск, 54.9893, 73.3682.";
    container.append(notice);
  }

  function renderLeaflet() {
    if (!window.L) {
      showFallback();
      return;
    }
    container.replaceChildren();
    const map = window.L.map(container, { scrollWheelZoom: false }).setView(
      [Number(center.lat), Number(center.lon)],
      11,
    );
    window.L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
      maxZoom: 19,
      attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>',
    }).addTo(map);
    points.forEach((point) => {
      const isOrder = point.kind === "Заявка";
      window.L.circleMarker([Number(point.lat), Number(point.lon)], {
        radius: isOrder ? 8 : 7,
        color: isOrder ? "#bd572f" : "#17352f",
        weight: 2,
        fillColor: isOrder ? "#e77a4c" : "#477969",
        fillOpacity: 0.94,
      })
        .addTo(map)
        .bindPopup(contentFor(point));
    });
    window.setTimeout(() => map.invalidateSize(), 120);
  }

  function renderYandex() {
    if (!window.ymaps) {
      renderLeaflet();
      return;
    }
    window.ymaps.ready(() => {
      container.replaceChildren();
      const map = new window.ymaps.Map(container, {
        center: [Number(center.lat), Number(center.lon)],
        zoom: 11,
        controls: ["zoomControl", "typeSelector"],
      });
      points.forEach((point) => {
        const placemark = new window.ymaps.Placemark(
          [Number(point.lat), Number(point.lon)],
          { balloonContent: contentFor(point) },
          {
            preset: point.kind === "Заявка" ? "islands#orangeCircleDotIcon" : "islands#darkGreenCircleDotIcon",
          },
        );
        map.geoObjects.add(placemark);
      });
    });
  }

  if (window.ymaps) {
    renderYandex();
  } else if (window.L) {
    renderLeaflet();
  } else {
    window.addEventListener("load", () => {
      if (window.ymaps) renderYandex();
      else renderLeaflet();
    }, { once: true });
  }
})();
