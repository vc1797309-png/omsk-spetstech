document.addEventListener('alpine:init', () => {
  Alpine.data('priceCalculator', (initialRate = 0, initialMinimum = 4) => ({
    rate: Number(initialRate) || 0,
    hours: 4,
    minimum: Number(initialMinimum) || 4,
    outsideCity: false,
    distanceKm: 0,
    updateVehicle(event) {
      const option = event.target.selectedOptions[0];
      this.rate = Number(option?.value) || 0;
      this.minimum = Number(option?.dataset.minimum) || 4;
    },
    formatTotal() {
      const hours = Math.max(1, Number(this.hours) || 1);
      const rate = Math.max(0, Number(this.rate) || 0);
      const billableHours = Math.max(hours, this.minimum);
      const travel = this.outsideCity ? Math.max(0, Number(this.distanceKm) || 0) * 75 : 0;
      return rate ? new Intl.NumberFormat('ru-RU').format(billableHours * rate + travel) + ' ₽' : '—';
    }
  }));
});

document.addEventListener('DOMContentLoaded', () => {
  const map = document.querySelector('#catalog-map');
  if (!map) return;
  const markers = [...map.querySelectorAll('.catalog-map-marker')].map((element) => ({
    element,
    lat: Number(element.dataset.lat),
    lon: Number(element.dataset.lon)
  })).filter((marker) => Number.isFinite(marker.lat) && Number.isFinite(marker.lon));
  if (!markers.length) return;
  const latitudes = markers.map((marker) => marker.lat);
  const longitudes = markers.map((marker) => marker.lon);
  const minLat = Math.min(...latitudes);
  const maxLat = Math.max(...latitudes);
  const minLon = Math.min(...longitudes);
  const maxLon = Math.max(...longitudes);
  markers.forEach(({ element, lat, lon }) => {
    const x = maxLon === minLon ? 50 : 15 + ((lon - minLon) / (maxLon - minLon)) * 70;
    const y = maxLat === minLat ? 50 : 17 + ((maxLat - lat) / (maxLat - minLat)) * 66;
    element.style.setProperty('--marker-left', `${x}%`);
    element.style.setProperty('--marker-top', `${y}%`);
  });
});
